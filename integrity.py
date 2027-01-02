import asyncio
import json
from datetime import datetime, time as dt_time, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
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

# Optional: hardcode suspected rival/league club IDs (as strings) to auto-scan nightly at 11:05 PM EST
WATCHED_CLUB_IDS: List[str] = []

# Private channel keyword for automated 11:05 PM EST alerts (matches first channel containing one of these)
ALERT_CHANNEL_KEYWORDS = ("admin", "management", "staff", "mod", "bot-log", "logs")

SNAPSHOT_FILE = Path(".watch_snapshot.json")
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


async def fetch_roster_totals(club_id: str = NRFC_CLUB_ID) -> Dict[str, Dict[str, int]]:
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


def _in_club_hours(ts: int) -> bool:
    dt = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(EST)
    return CLUB_HOUR_START <= dt.hour < CLUB_HOUR_END


def _fmt_est(ts: int) -> str:
    dt = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(EST)
    return dt.strftime("%b %d · %I:%M %p EST")


def _find_alert_channel(guild: discord.Guild) -> Optional[discord.TextChannel]:
    for kw in ALERT_CHANNEL_KEYWORDS:
        for ch in guild.text_channels:
            if kw in ch.name.lower():
                perms = ch.permissions_for(guild.me)
                if perms.send_messages and perms.embed_links:
                    return ch
    return None


@app_commands.default_permissions(manage_guild=True)
class WatchGroup(app_commands.Group):
    def __init__(self, cog: "IntegrityCog"):
        super().__init__(
            name="watch",
            description="Management-only roster integrity & recent match tracker",
        )
        self.cog = cog


class IntegrityCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.roster_cache: List[str] = []
        self.watch_group = WatchGroup(self)
        self._register_commands()

    async def cog_load(self) -> None:
        self.bot.tree.add_command(self.watch_group)
        self.pre_window_snapshot.start()
        self.post_window_report.start()
        asyncio.create_task(self._warm_roster_cache())

    async def cog_unload(self) -> None:
        self.bot.tree.remove_command(self.watch_group.name)
        self.pre_window_snapshot.cancel()
        self.post_window_report.cancel()

    async def _warm_roster_cache(self) -> None:
        try:
            roster = await fetch_roster_totals(NRFC_CLUB_ID)
            self.roster_cache = sorted(v["name"] for v in roster.values())
        except Exception:
            pass

    def _save_snapshot(self, label: str, roster: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        payload = {
            "label": label,
            "timestamp": int(datetime.now(timezone.utc).timestamp()),
            "players": roster,
        }
        SNAPSHOT_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        self.roster_cache = sorted(v["name"] for v in roster.values())
        return payload

    def _load_snapshot(self) -> Optional[Dict[str, Any]]:
        if not SNAPSHOT_FILE.exists():
            return None
        try:
            return json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8"))
        except Exception:
            return None

    async def _build_delta_embed(
        self,
        baseline: Dict[str, Any],
        current: Dict[str, Dict[str, Any]],
        guild: Optional[discord.Guild],
    ) -> Tuple[discord.Embed, int]:
        base_ts = int(baseline.get("timestamp", 0))
        now_ts = int(datetime.now(timezone.utc).timestamp())
        base_players: Dict[str, Dict[str, Any]] = baseline.get("players", {})

        flagged_lines: List[str] = []
        nrfc_active_lines: List[str] = []

        for key, cur in sorted(current.items(), key=lambda item: item[1]["name"].lower()):
            prev = base_players.get(key)
            if not prev:
                continue
            d_club = cur["club_games"] - int(prev.get("club_games", 0))
            d_career = cur["career_games"] - int(prev.get("career_games", 0))
            outside = d_career - max(d_club, 0)

            if outside > 0:
                flagged_lines.append(
                    f"• **{cur['name']}** — `+{outside}` outside game(s)  "
                    f"*(NRFC: `+{max(d_club, 0)}` · Career: `{prev['career_games']} → {cur['career_games']}`)*"
                )
            elif d_club > 0:
                nrfc_active_lines.append(f"`{cur['name']} (+{d_club})`")

        watched_hits: List[str] = []
        if WATCHED_CLUB_IDS:
            nrfc_keys = set(current.keys())
            for cid in WATCHED_CLUB_IDS:
                try:
                    info = await ea_get("clubs/info", {"platform": PLATFORM, "clubIds": str(cid)})
                    cname = info.get(str(cid), {}).get("name", f"Club {cid}")
                    matches = await fetch_club_all_matches(str(cid))
                    for m in matches:
                        mts = int(m.get("timestamp", 0) or 0)
                        if mts < base_ts:
                            continue
                        p_map = m.get("players", {}).get(str(cid), {})
                        for pdata in p_map.values():
                            pname = pdata.get("playername") or pdata.get("name") or ""
                            if pname.lower() in nrfc_keys:
                                tag = " **[CLUB HOURS]**" if _in_club_hours(mts) else ""
                                watched_hits.append(
                                    f"• **{pname}** played for **{cname}** (`{_fmt_est(mts)}`){tag}"
                                )
                except Exception:
                    continue

        has_alerts = bool(flagged_lines or watched_hits)
        lines = [
            "# Club-Hours Activity Report",
            f"-# Window: **{_fmt_est(base_ts)}**  →  **{_fmt_est(now_ts)}**",
            "",
        ]

        if flagged_lines:
            lines.append("### Outside Games Detected")
            lines.extend(flagged_lines)
            lines.append(
                "-# Career totals jumped without matching Nexus Royals FC appearances (includes other Clubs or Drop-Ins)."
            )
        else:
            lines.append("### Outside Games Detected")
            lines.append("• None — zero roster members logged outside career games during this window.")

        if watched_hits:
            lines.extend(["", "### Watched Rival Club Matches"])
            lines.extend(watched_hits)

        if nrfc_active_lines:
            lines.extend(
                [
                    "",
                    "### Active With Nexus Royals FC",
                    ", ".join(nrfc_active_lines[:25]),
                ]
            )

        embed = discord.Embed(
            description="\n".join(lines),
            color=ALERT_RED if has_alerts else ROYAL_GOLD,
        )
        icon_url = guild.icon.url if (guild and guild.icon) else None
        embed.set_author(name="NEXUS ROYALS FC  —  ROSTER INTEGRITY", icon_url=icon_url)
        embed.set_footer(text="Management Confidential  •  Club ID 59014", icon_url=icon_url)
        return embed, len(flagged_lines) + len(watched_hits)

    @tasks.loop(time=dt_time(hour=19, minute=55, tzinfo=EST))
    async def pre_window_snapshot(self) -> None:
        try:
            roster = await fetch_roster_totals(NRFC_CLUB_ID)
            self._save_snapshot("Auto 7:55 PM EST Pre-Club Baseline", roster)
        except Exception as exc:
            print(f"[Integrity] 7:55 PM snapshot failed: {exc}")

    @tasks.loop(time=dt_time(hour=23, minute=5, tzinfo=EST))
    async def post_window_report(self) -> None:
        baseline = self._load_snapshot()
        if not baseline:
            return
        try:
            current = await fetch_roster_totals(NRFC_CLUB_ID)
        except Exception as exc:
            print(f"[Integrity] 11:05 PM fetch failed: {exc}")
            return

        for guild in self.bot.guilds:
            ch = _find_alert_channel(guild)
            if not ch:
                continue
            embed, alert_count = await self._build_delta_embed(baseline, current, guild)
            if alert_count > 0:
                await ch.send(embed=embed)

    async def _player_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> List[app_commands.Choice[str]]:
        q = current.lower().strip()
        matches = [n for n in self.roster_cache if q in n.lower()][:25]
        return [app_commands.Choice(name=n, value=n) for n in matches]

    def _register_commands(self) -> None:
        @self.watch_group.command(
            name="snapshot",
            description="Take a baseline snapshot of all NRFC players' club vs. career games right now",
        )
        async def watch_snapshot(interaction: discord.Interaction):
            if not _is_admin(interaction.user):
                await interaction.response.send_message("Management only.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            try:
                roster = await fetch_roster_totals(NRFC_CLUB_ID)
                snap = self._save_snapshot(f"Manual by {interaction.user.display_name}", roster)
                await interaction.followup.send(
                    f"Baseline snapshot saved for **{len(roster)}** Nexus Royals FC players (`{_fmt_est(snap['timestamp'])}`).\n"
                    f"Run `/watch check` later tonight to see anyone who logged outside games.",
                    ephemeral=True,
                )
            except Exception as exc:
                await interaction.followup.send(f"EA API request failed: `{exc}`", ephemeral=True)

        @self.watch_group.command(
            name="check",
            description="Compare live EA stats against the active snapshot to catch outside games",
        )
        async def watch_check(interaction: discord.Interaction):
            if not _is_admin(interaction.user):
                await interaction.response.send_message("Management only.", ephemeral=True)
                return
            baseline = self._load_snapshot()
            if not baseline:
                await interaction.response.send_message(
                    "No baseline snapshot yet — run `/watch snapshot` first (or wait for the automatic 7:55 PM EST baseline).",
                    ephemeral=True,
                )
                return
            await interaction.response.defer(ephemeral=True)
            try:
                current = await fetch_roster_totals(NRFC_CLUB_ID)
                embed, _ = await self._build_delta_embed(baseline, current, interaction.guild)
                await interaction.followup.send(embed=embed, ephemeral=True)
            except Exception as exc:
                await interaction.followup.send(f"EA API request failed: `{exc}`", ephemeral=True)

        @self.watch_group.command(
            name="club",
            description="Scan a suspected club's roster and last 30 matches for any NRFC players",
        )
        @app_commands.describe(club_name="Exact or partial in-game EA Club name to inspect")
        async def watch_club(interaction: discord.Interaction, club_name: str):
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
                                flag = " · **DURING 8–11 PM EST**" if _in_club_hours(mts) else ""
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

        @self.watch_group.command(
            name="player",
            description="Pull a specific NRFC player's recent club matches and club vs. career totals",
        )
        @app_commands.describe(gamertag="Player's EA / console gamertag")
        @app_commands.autocomplete(gamertag=self._player_autocomplete)
        async def watch_player(interaction: discord.Interaction, gamertag: str):
            if not _is_admin(interaction.user):
                await interaction.response.send_message("Management only.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            try:
                roster, matches = await asyncio.gather(
                    fetch_roster_totals(NRFC_CLUB_ID),
                    fetch_club_all_matches(NRFC_CLUB_ID),
                )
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
                lines.append(
                    f"-# NRFC Games: **{p_info['club_games']}**  ·  "
                    f"Overall Career: **{p_info['career_games']}**  ·  "
                    f"Other Clubs/Drop-Ins: **{outside_total}**"
                )
            else:
                lines.append("-# Not currently listed on Nexus Royals FC's active 30-man roster.")

            baseline = self._load_snapshot()
            if baseline and p_info:
                prev = baseline.get("players", {}).get(key)
                if prev:
                    d_club = p_info["club_games"] - int(prev.get("club_games", 0))
                    d_career = p_info["career_games"] - int(prev.get("career_games", 0))
                    d_out = d_career - max(d_club, 0)
                    lines.append(
                        f"-# Since `{_fmt_est(int(baseline['timestamp']))}`: "
                        f"NRFC `+{max(d_club, 0)}` · Outside `+{max(d_out, 0)}`"
                    )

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
