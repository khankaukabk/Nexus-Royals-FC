import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import discord
from curl_cffi import requests as cffi_requests
from discord import app_commands
from discord.ext import commands, tasks

ROYAL_GOLD = 0xC9A227
ALERT_RED = 0xD9534F

# Hardcoded Nexus Royals FC configuration
NRFC_CLUB_ID = "59014"
PLATFORM = "common-gen5"
EST = ZoneInfo("America/New_York")
CLUB_HOUR_START = 20  # 8:00 PM EST
CLUB_HOUR_END = 23    # 11:00 PM EST

# Optional: hardcode suspected rival/league club IDs (as strings) to cross-check on alerts
WATCHED_CLUB_IDS: List[str] = []

# Auto-resolves to your Management channel unless overridden with /watch channel
ALERT_CHANNEL_KEYWORDS = ("management-team", "management", "admin", "staff", "mod", "bot-log", "logs")

CONFIG_FILE = Path(".watch_config.json")
EA_BASE = "https://proclubs.ea.com/api/fc"
EA_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.ea.com/",
    "Origin": "https://www.ea.com",
}


def _is_admin(user: discord.abc.User) -> bool:
    if not isinstance(user, discord.Member):
        return False
    perms = user.guild_permissions
    return perms.administrator or perms.manage_guild


def _norm_tracked(val: Any) -> Dict[str, Optional[str]]:
    if isinstance(val, dict):
        return {
            "ea_name": str(val.get("ea_name") or val.get("name") or ""),
            "display_name": val.get("display_name"),
            "discord_id": str(val["discord_id"]) if val.get("discord_id") else None,
        }
    return {"ea_name": str(val), "display_name": None, "discord_id": None}


def _format_player_label(meta: Dict[str, Optional[str]], ea_fallback: str) -> str:
    ea = meta.get("ea_name") or ea_fallback
    disp = meta.get("display_name")
    did = meta.get("discord_id")
    if disp and did:
        return f"**{disp}** (<@{did}>) · EA: `{ea}`"
    if disp:
        return f"**{disp}** · EA: `{ea}`"
    return f"**{ea}**"


def _ea_get_sync(path: str, params: Dict[str, Any]) -> Any:
    resp = cffi_requests.get(
        f"{EA_BASE}/{path}",
        params=params,
        headers=EA_HEADERS,
        impersonate="chrome",
        timeout=18,
    )
    resp.raise_for_status()
    return resp.json()


async def ea_get(path: str, params: Dict[str, Any]) -> Any:
    return await asyncio.to_thread(_ea_get_sync, path, params)


async def fetch_roster_totals(club_id: str = NRFC_CLUB_ID) -> Dict[str, Dict[str, Any]]:
    season_raw, career_raw = await asyncio.gather(
        ea_get("members/stats", {"platform": PLATFORM, "clubId": club_id}),
        ea_get("members/career/stats", {"platform": PLATFORM, "clubId": club_id}),
    )
    roster: Dict[str, Dict[str, Any]] = {}
    for m in season_raw.get("members", []):
        name = m.get("name")
        if not name:
            continue
        roster[name.lower()] = {
            "name": name,
            "club_games": int(m.get("gamesPlayed", 0) or 0),
            "career_games": 0,
        }
    for m in career_raw.get("members", []):
        name = m.get("name")
        if not name:
            continue
        key = name.lower()
        entry = roster.setdefault(
            key,
            {"name": name, "club_games": 0, "career_games": 0},
        )
        entry["career_games"] = int(m.get("gamesPlayed", 0) or 0)
    return roster


async def fetch_club_all_matches(club_id: str) -> List[Dict[str, Any]]:
    match_types = ("leagueMatch", "playoffMatch", "friendlyMatch")
    results = await asyncio.gather(
        *[
            ea_get(
                "clubs/matches",
                {
                    "platform": PLATFORM,
                    "clubIds": str(club_id),
                    "matchType": mt,
                    "maxResultCount": "10",
                },
            )
            for mt in match_types
        ],
        return_exceptions=True,
    )
    combined: List[Dict[str, Any]] = []
    seen_ids = set()
    for mt, res in zip(match_types, results):
        if isinstance(res, Exception) or not isinstance(res, list):
            continue
        for match in res:
            mid = str(match.get("matchId", ""))
            if mid and mid in seen_ids:
                continue
            if mid:
                seen_ids.add(mid)
            match["_matchType"] = mt
            combined.append(match)
    combined.sort(key=lambda x: int(x.get("timestamp", 0) or 0), reverse=True)
    return combined


def _in_club_hours_dt(dt: datetime) -> bool:
    est = dt.astimezone(EST)
    if est.hour == CLUB_HOUR_END and est.minute <= 5:
        return True
    return CLUB_HOUR_START <= est.hour < CLUB_HOUR_END


def _in_club_hours_ts(ts: int) -> bool:
    return _in_club_hours_dt(datetime.fromtimestamp(ts, tz=timezone.utc))


def _fmt_est(ts: int) -> str:
    dt = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(EST)
    return dt.strftime("%b %d · %I:%M %p EST")


class IntegrityCog(commands.Cog):
    watch_group = app_commands.Group(
        name="watch",
        description="Management-only starter tracker & EA match integrity",
        default_permissions=discord.Permissions(manage_guild=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.roster_cache: List[str] = []
        self.config: Dict[str, Any] = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        default = {
            "tracked": {},        # lower_ea_name -> {ea_name, display_name, discord_id}
            "baselines": {},      # lower_ea_name -> {name, club_games, career_games, updated_ts}
            "alert_channel_id": None,
            "mode": "club_hours",  # "club_hours" or "always"
        }
        if CONFIG_FILE.exists():
            try:
                loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                for k, v in default.items():
                    loaded.setdefault(k, v)
                return loaded
            except Exception:
                pass
        CONFIG_FILE.write_text(json.dumps(default, indent=2), encoding="utf-8")
        return default

    def _save_config(self) -> None:
        CONFIG_FILE.write_text(json.dumps(self.config, indent=2), encoding="utf-8")

    def _resolve_alert_channel(self, guild: discord.Guild) -> Optional[discord.TextChannel]:
        cid = self.config.get("alert_channel_id")
        if cid:
            ch = guild.get_channel(int(cid))
            if isinstance(ch, discord.TextChannel):
                return ch
        for kw in ALERT_CHANNEL_KEYWORDS:
            for ch in guild.text_channels:
                if kw in ch.name.lower():
                    perms = ch.permissions_for(guild.me)
                    if perms.send_messages and perms.embed_links:
                        return ch
        return None

    async def cog_load(self) -> None:
        self.live_monitor.start()

    async def cog_unload(self) -> None:
        self.live_monitor.cancel()

    async def _check_rival_match_hit(self, player_key: str, since_ts: int) -> Optional[str]:
        if not WATCHED_CLUB_IDS:
            return None
        for cid in WATCHED_CLUB_IDS:
            try:
                matches = await fetch_club_all_matches(str(cid))
                for m in matches:
                    mts = int(m.get("timestamp", 0) or 0)
                    if mts < since_ts:
                        continue
                    p_map = m.get("players", {}).get(str(cid), {})
                    for pdata in p_map.values():
                        pname = (pdata.get("playername") or pdata.get("name") or "").lower()
                        if pname == player_key:
                            info = await ea_get("clubs/info", {"platform": PLATFORM, "clubIds": str(cid)})
                            cname = info.get(str(cid), {}).get("name", f"Club {cid}")
                            return f"**{cname}** (`{_fmt_est(mts)}`)"
            except Exception:
                continue
        return None

    @tasks.loop(minutes=5)
    async def live_monitor(self) -> None:
        try:
            roster = await fetch_roster_totals(NRFC_CLUB_ID)
            self.roster_cache = sorted(v["name"] for v in roster.values())
        except Exception as exc:
            print(f"[WatchPlayer] Live poll failed: {exc}")
            return

        tracked: Dict[str, Any] = self.config.get("tracked", {})
        if not tracked:
            return

        now_utc = datetime.now(timezone.utc)
        now_ts = int(now_utc.timestamp())
        in_hours = _in_club_hours_dt(now_utc)
        mode = self.config.get("mode", "club_hours")
        baselines: Dict[str, Dict[str, Any]] = self.config.setdefault("baselines", {})

        alerts: List[Dict[str, Any]] = []
        changed = False

        for key, raw_meta in list(tracked.items()):
            meta = _norm_tracked(raw_meta)
            cur = roster.get(key)
            if not cur:
                continue

            prev = baselines.get(key)
            if not prev:
                baselines[key] = {
                    "name": cur["name"],
                    "club_games": cur["club_games"],
                    "career_games": cur["career_games"],
                    "updated_ts": now_ts,
                }
                changed = True
                continue

            if mode == "club_hours" and not in_hours:
                if (
                    prev.get("club_games") != cur["club_games"]
                    or prev.get("career_games") != cur["career_games"]
                ):
                    baselines[key] = {
                        "name": cur["name"],
                        "club_games": cur["club_games"],
                        "career_games": cur["career_games"],
                        "updated_ts": now_ts,
                    }
                    changed = True
                continue

            d_club = cur["club_games"] - int(prev.get("club_games", 0))
            d_career = cur["career_games"] - int(prev.get("career_games", 0))
            outside = d_career - max(d_club, 0)

            if outside > 0:
                rival_hit = await self._check_rival_match_hit(key, int(prev.get("updated_ts", now_ts - 900)))
                alerts.append(
                    {
                        "label": _format_player_label(meta, cur["name"]),
                        "outside": outside,
                        "d_club": max(d_club, 0),
                        "prev_career": prev.get("career_games", 0),
                        "cur_career": cur["career_games"],
                        "since_ts": int(prev.get("updated_ts", now_ts)),
                        "rival_hit": rival_hit,
                    }
                )
                baselines[key] = {
                    "name": cur["name"],
                    "club_games": cur["club_games"],
                    "career_games": cur["career_games"],
                    "updated_ts": now_ts,
                }
                changed = True
            elif d_club != 0 or d_career != 0:
                baselines[key] = {
                    "name": cur["name"],
                    "club_games": cur["club_games"],
                    "career_games": cur["career_games"],
                    "updated_ts": now_ts,
                }
                changed = True

        if changed:
            self._save_config()

        if alerts:
            window_tag = "DURING CLUB HOURS (8–11 PM EST)" if in_hours else "OUTSIDE CLUB HOURS"
            lines = [
                "# Outside Activity Detected",
                f"-# Detected at **{_fmt_est(now_ts)}** · **{window_tag}**",
                "",
            ]
            for a in alerts:
                lines.append(
                    f"• {a['label']} — **`+{a['outside']}` outside game(s)**\n"
                    f"  -# NRFC: `+{a['d_club']}` · Career: `{a['prev_career']} → {a['cur_career']}` (since `{_fmt_est(a['since_ts'])}`)"
                )
                if a["rival_hit"]:
                    lines.append(f"  -# Matched Rival Club: {a['rival_hit']}")

            lines.extend(
                [
                    "",
                    "-# Career counter increments for matches in other Clubs or Drop-Ins. Verify via EA Connect or `/watch club`.",
                ]
            )

            for guild in self.bot.guilds:
                ch = self._resolve_alert_channel(guild)
                if not ch:
                    continue
                embed = discord.Embed(description="\n".join(lines), color=ALERT_RED)
                icon_url = guild.icon.url if guild.icon else None
                embed.set_author(name="NEXUS ROYALS FC  —  INSTANT INTEGRITY ALERT", icon_url=icon_url)
                embed.set_footer(text="Management Confidential  •  Live 5-Min Monitor", icon_url=icon_url)
                try:
                    await ch.send(embed=embed)
                except Exception as exc:
                    print(f"[WatchPlayer] Failed sending alert to {ch.name}: {exc}")

    @live_monitor.before_loop
    async def before_live_monitor(self) -> None:
        await self.bot.wait_until_ready()

    async def _roster_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> List[app_commands.Choice[str]]:
        q = current.lower().strip()
        matches = [n for n in self.roster_cache if q in n.lower()][:25]
        return [app_commands.Choice(name=n, value=n) for n in matches]

    async def _tracked_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> List[app_commands.Choice[str]]:
        q = current.lower().strip()
        choices: List[app_commands.Choice[str]] = []
        for raw_meta in self.config.get("tracked", {}).values():
            meta = _norm_tracked(raw_meta)
            ea = meta["ea_name"] or ""
            disp = meta.get("display_name")
            label = f"{disp} ({ea})" if disp else ea
            if q in label.lower():
                choices.append(app_commands.Choice(name=label[:100], value=ea))
        return choices[:25]

    @watch_group.command(name="add", description="Add a starter/player to automatic outside-game tracking")
    @app_commands.describe(
        gamertag="Player's EA / console gamertag from Nexus Royals FC",
        member="Optional Discord member to link for alerts",
    )
    @app_commands.autocomplete(gamertag=_roster_autocomplete)
    async def watch_add(
        self,
        interaction: discord.Interaction,
        gamertag: str,
        member: Optional[discord.Member] = None,
    ):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Management only.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            roster = await fetch_roster_totals(NRFC_CLUB_ID)
            self.roster_cache = sorted(v["name"] for v in roster.values())
        except Exception as exc:
            await interaction.followup.send(f"EA API request failed: `{exc}`", ephemeral=True)
            return

        key = gamertag.strip().lower()
        hit = roster.get(key)
        if not hit:
            for k, v in roster.items():
                if key in k:
                    key = k
                    hit = v
                    break

        if not hit:
            await interaction.followup.send(
                f"Could not find **{gamertag}** on Nexus Royals FC's active EA roster.",
                ephemeral=True,
            )
            return

        now_ts = int(datetime.now(timezone.utc).timestamp())
        entry = {
            "ea_name": hit["name"],
            "display_name": member.display_name if member else None,
            "discord_id": str(member.id) if member else None,
        }
        self.config.setdefault("tracked", {})[key] = entry
        self.config.setdefault("baselines", {})[key] = {
            "name": hit["name"],
            "club_games": hit["club_games"],
            "career_games": hit["career_games"],
            "updated_ts": now_ts,
        }
        self._save_config()

        alert_ch = self._resolve_alert_channel(interaction.guild) if interaction.guild else None
        ch_note = alert_ch.mention if alert_ch else "**not set yet** (run `/watch channel`)"
        await interaction.followup.send(
            f"Now tracking {_format_player_label(entry, hit['name'])} (`NRFC: {hit['club_games']}` · `Career: {hit['career_games']}`).\n"
            f"Instant alerts will be sent to {ch_note} the moment outside games are detected.",
            ephemeral=True,
        )

    @watch_group.command(name="remove", description="Remove a player from automatic tracking")
    @app_commands.describe(gamertag="Tracked player to remove")
    @app_commands.autocomplete(gamertag=_tracked_autocomplete)
    async def watch_remove(self, interaction: discord.Interaction, gamertag: str):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Management only.", ephemeral=True)
            return
        q = gamertag.strip().lower()
        tracked = self.config.get("tracked", {})
        found_key = q if q in tracked else None
        if not found_key:
            for k, raw_meta in tracked.items():
                meta = _norm_tracked(raw_meta)
                if q in k or (meta.get("display_name") and q in meta["display_name"].lower()):
                    found_key = k
                    break
        if not found_key:
            await interaction.response.send_message(f"**{gamertag}** is not currently on the tracking list.", ephemeral=True)
            return

        removed_meta = _norm_tracked(tracked.pop(found_key))
        self.config.get("baselines", {}).pop(found_key, None)
        self._save_config()
        await interaction.response.send_message(
            f"Removed {_format_player_label(removed_meta, found_key)} from automatic tracking.",
            ephemeral=True,
        )

    @watch_group.command(name="list", description="View all tracked players, alert channel, and monitoring mode")
    async def watch_list(self, interaction: discord.Interaction):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Management only.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        tracked = self.config.get("tracked", {})
        alert_ch = self._resolve_alert_channel(interaction.guild) if interaction.guild else None
        mode_label = "Club Hours Only (`8:00 PM – 11:00 PM EST`)" if self.config.get("mode") == "club_hours" else "24/7 Always On"

        roster = {}
        try:
            roster = await fetch_roster_totals(NRFC_CLUB_ID)
            self.roster_cache = sorted(v["name"] for v in roster.values())
        except Exception:
            pass

        lines = [
            f"# Tracked Starters Watchlist ({len(tracked)})",
            f"-# Alert Channel: {alert_ch.mention if alert_ch else '**Not Set (use `/watch channel`)**'}  ·  Mode: {mode_label}",
            "",
        ]
        if not tracked:
            lines.append("• No players tracked yet. Use `/watch add` to add your starters.")
        else:
            items = [(k, _norm_tracked(v)) for k, v in tracked.items()]
            items.sort(key=lambda kv: (kv[1].get("display_name") or kv[1]["ea_name"] or kv[0]).lower())
            for key, meta in items:
                live = roster.get(key)
                label = _format_player_label(meta, live["name"] if live else key)
                if live:
                    lines.append(f"• {label} — NRFC: `{live['club_games']}` · Career: `{live['career_games']}`")
                else:
                    lines.append(f"• {label} — *(not currently on EA roster)*")

        embed = discord.Embed(description="\n".join(lines)[:4000], color=ROYAL_GOLD)
        icon_url = interaction.guild.icon.url if (interaction.guild and interaction.guild.icon) else None
        embed.set_author(name="NEXUS ROYALS FC  —  ROSTER INTEGRITY", icon_url=icon_url)
        embed.set_footer(text="Checks EA every 5 minutes automatically", icon_url=icon_url)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @watch_group.command(name="channel", description="Set the Management channel where instant alerts are sent")
    @app_commands.describe(channel="Private Management / Admin channel for alerts")
    async def watch_channel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Management only.", ephemeral=True)
            return
        self.config["alert_channel_id"] = str(channel.id)
        self._save_config()
        await interaction.response.send_message(
            f"Instant integrity alerts will now be sent to {channel.mention}.",
            ephemeral=True,
        )

    @watch_group.command(name="mode", description="Choose whether instant alerts fire only during 8–11 PM EST or 24/7")
    @app_commands.choices(
        schedule=[
            app_commands.Choice(name="Club Hours Only (8:00 PM – 11:00 PM EST)", value="club_hours"),
            app_commands.Choice(name="24/7 Always On", value="always"),
        ]
    )
    async def watch_mode(self, interaction: discord.Interaction, schedule: app_commands.Choice[str]):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Management only.", ephemeral=True)
            return
        self.config["mode"] = schedule.value
        self._save_config()
        await interaction.response.send_message(
            f"Monitoring mode set to **{schedule.name}**.",
            ephemeral=True,
        )

    @watch_group.command(name="check", description="Run an instant manual check right now on all tracked players")
    async def watch_check(self, interaction: discord.Interaction):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Management only.", ephemeral=True)
            return
        tracked = self.config.get("tracked", {})
        if not tracked:
            await interaction.response.send_message("No players tracked yet — add starters with `/watch add`.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        try:
            roster = await fetch_roster_totals(NRFC_CLUB_ID)
        except Exception as exc:
            await interaction.followup.send(f"EA API request failed: `{exc}`", ephemeral=True)
            return

        baselines = self.config.get("baselines", {})
        now_ts = int(datetime.now(timezone.utc).timestamp())
        flagged: List[str] = []
        clean: List[str] = []

        for key, raw_meta in sorted(tracked.items(), key=lambda kv: kv[0]):
            meta = _norm_tracked(raw_meta)
            cur = roster.get(key)
            prev = baselines.get(key)
            if not cur or not prev:
                continue
            d_club = cur["club_games"] - int(prev.get("club_games", 0))
            d_career = cur["career_games"] - int(prev.get("career_games", 0))
            outside = d_career - max(d_club, 0)
            if outside > 0:
                flagged.append(
                    f"• {_format_player_label(meta, cur['name'])} — **`+{outside}` outside game(s)** "
                    f"*(NRFC: `+{max(d_club, 0)}` · Career: `{prev['career_games']} → {cur['career_games']}`)*"
                )
            else:
                clean.append(f"`{meta.get('display_name') or cur['name']}`")

        lines = [
            "# Live Tracked Players Check",
            f"-# Checked at **{_fmt_est(now_ts)}**",
            "",
        ]
        if flagged:
            lines.append("### Outside Games Detected")
            lines.extend(flagged)
        else:
            lines.append("### Status")
            lines.append("• All tracked players are clean since the last baseline check.")
        if clean:
            lines.extend(["", "### Clean", ", ".join(clean)])

        embed = discord.Embed(description="\n".join(lines)[:4000], color=ALERT_RED if flagged else ROYAL_GOLD)
        icon_url = interaction.guild.icon.url if (interaction.guild and interaction.guild.icon) else None
        embed.set_author(name="NEXUS ROYALS FC  —  MANUAL CHECK", icon_url=icon_url)
        embed.set_footer(text="Visible only to you  •  Club ID 59014", icon_url=icon_url)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @watch_group.command(name="club", description="Scan a suspected club's roster and last 30 matches for NRFC players")
    @app_commands.describe(club_name="Exact or partial in-game EA Club name to inspect")
    async def watch_club(self, interaction: discord.Interaction, club_name: str):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Management only.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            nrfc_roster = await fetch_roster_totals(NRFC_CLUB_ID)
            search_res = await ea_get(
                "allTimeLeaderboard/search",
                {"platform": PLATFORM, "clubName": club_name.strip()},
            )
        except Exception as exc:
            await interaction.followup.send(f"EA API request failed: `{exc}`", ephemeral=True)
            return

        if not search_res:
            await interaction.followup.send(f"No EA Pro Clubs found matching **{club_name}**.", ephemeral=True)
            return

        lines = [
            f"# Club Cross-Check: {club_name}",
            "-# Comparing suspected club(s) against active Nexus Royals FC gamertags.",
            "",
        ]
        found_any = False

        for c in search_res[:3]:
            cid = str(c.get("clubId", ""))
            if not cid or cid == NRFC_CLUB_ID:
                continue
            cname = (c.get("clubInfo") or {}).get("name") or c.get("name") or f"Club {cid}"
            wins = c.get("wins", "?")

            overlap_roster: List[str] = []
            try:
                other_members = await ea_get("members/stats", {"platform": PLATFORM, "clubId": cid})
                for m in other_members.get("members", []):
                    mname = m.get("name") or ""
                    if mname.lower() in nrfc_roster:
                        overlap_roster.append(f"**{mname}** (`{m.get('gamesPlayed', 0)}` games)")
            except Exception:
                pass

            match_hits: List[str] = []
            try:
                matches = await fetch_club_all_matches(cid)
                for m in matches:
                    mts = int(m.get("timestamp", 0) or 0)
                    p_map = m.get("players", {}).get(cid, {})
                    for pdata in p_map.values():
                        pname = pdata.get("playername") or pdata.get("name") or ""
                        if pname.lower() in nrfc_roster:
                            flag = " · **DURING 8–11 PM EST**" if _in_club_hours_ts(mts) else ""
                            mtype = m.get("_matchType", "match").replace("Match", "").title()
                            match_hits.append(f"  ◦ **{pname}** — `{_fmt_est(mts)}` ({mtype}){flag}")
            except Exception:
                pass

            lines.append(f"### {cname} (`ID {cid}` · {wins} Wins)")
            if overlap_roster:
                found_any = True
                lines.append("• **On Active Roster:** " + ", ".join(overlap_roster))
            if match_hits:
                found_any = True
                lines.append("• **Recent Match Appearances:**")
                lines.extend(match_hits[:10])
            if not overlap_roster and not match_hits:
                lines.append("• No Nexus Royals FC players found on roster or in recent matches.")
            lines.append("")

        embed = discord.Embed(
            description="\n".join(lines).strip()[:4000],
            color=ALERT_RED if found_any else ROYAL_GOLD,
        )
        icon_url = interaction.guild.icon.url if (interaction.guild and interaction.guild.icon) else None
        embed.set_author(name="NEXUS ROYALS FC  —  SUSPECT CLUB SCANNER", icon_url=icon_url)
        embed.set_footer(text="Visible only to you  •  Checks last 10 League, Playoff & Friendly games", icon_url=icon_url)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @watch_group.command(name="player", description="Pull a specific NRFC player's recent club matches and career totals")
    @app_commands.describe(gamertag="Player's EA / console gamertag")
    @app_commands.autocomplete(gamertag=_roster_autocomplete)
    async def watch_player(self, interaction: discord.Interaction, gamertag: str):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Management only.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            roster, matches = await asyncio.gather(
                fetch_roster_totals(NRFC_CLUB_ID),
                fetch_club_all_matches(NRFC_CLUB_ID),
            )
            self.roster_cache = sorted(v["name"] for v in roster.values())
        except Exception as exc:
            await interaction.followup.send(f"EA API request failed: `{exc}`", ephemeral=True)
            return

        key = gamertag.strip().lower()
        p_info = roster.get(key)
        if not p_info:
            for k, v in roster.items():
                if key in k:
                    key = k
                    p_info = v
                    break

        display_name = p_info["name"] if p_info else gamertag.strip()
        lines = [f"# {display_name}"]

        if p_info:
            outside_total = max(p_info["career_games"] - p_info["club_games"], 0)
            tracked_badge = " · **TRACKED**" if key in self.config.get("tracked", {}) else ""
            lines.append(
                f"-# NRFC Games: **{p_info['club_games']}**  ·  "
                f"Overall Career: **{p_info['career_games']}**  ·  "
                f"Other Clubs/Drop-Ins: **{outside_total}**{tracked_badge}"
            )
        else:
            lines.append("-# Not currently listed on Nexus Royals FC's active 30-man roster.")

        lines.extend(["", "### Recent Nexus Royals FC Matches"])
        appearances: List[str] = []

        for m in matches:
            mts = int(m.get("timestamp", 0) or 0)
            clubs_dict = m.get("clubs", {})
            our_club = clubs_dict.get(NRFC_CLUB_ID, {})
            opp_id = next((cid for cid in clubs_dict if str(cid) != NRFC_CLUB_ID), None)
            opp_club = clubs_dict.get(opp_id, {}) if opp_id else {}
            opp_name = (opp_club.get("details") or {}).get("name") or "Opponent"
            our_g = our_club.get("goals", "?")
            opp_g = opp_club.get("goals", "?")

            p_map = m.get("players", {}).get(NRFC_CLUB_ID, {})
            hit = None
            for pdata in p_map.values():
                pname = (pdata.get("playername") or pdata.get("name") or "").lower()
                if pname == key:
                    hit = pdata
                    break

            if hit:
                rating = hit.get("rating", "-")
                goals = hit.get("goals", "0")
                assists = hit.get("assists", "0")
                passes = hit.get("passesmade", "0")
                tackles = hit.get("tacklesmade", "0")
                mtype = m.get("_matchType", "match").replace("Match", "").title()
                motm = " · **MOTM**" if str(hit.get("mom", "0")) == "1" else ""
                appearances.append(
                    f"• **`{_fmt_est(mts)}`** vs **{opp_name}** (`{our_g}–{opp_g}` · {mtype})\n"
                    f"  -# Rating **{rating}** · `{goals}G` `{assists}A` · `{passes}` Passes · `{tackles}` Tackles{motm}"
                )

        if appearances:
            lines.extend(appearances[:10])
        else:
            lines.append("• No appearances in Nexus Royals FC's last 30 matches (10 League / 10 Playoff / 10 Friendly).")

        embed = discord.Embed(description="\n".join(lines)[:4000], color=ROYAL_GOLD)
        icon_url = interaction.guild.icon.url if (interaction.guild and interaction.guild.icon) else None
        embed.set_author(name="NEXUS ROYALS FC  —  PLAYER MATCH LOG", icon_url=icon_url)
        embed.set_footer(text="Visible only to you  •  Live EA Pro Clubs Data", icon_url=icon_url)
        await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(IntegrityCog(bot))
