import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

GOLD_COLOR = 0xD4AF37
EST_TZ = ZoneInfo("America/New_York")
SCHEDULE_DATA_FILE = Path("schedule_data.json")

DEFAULT_SCHEDULE_CHANNEL_ID = 1546299359287836762      # 🗓️│match-schedule
DEFAULT_AVAILABILITY_CHANNEL_ID = 1542646321817587852  # ⏱️│weekly-availability

DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _parse_est_timestamp(date_str: str, time_str: str) -> Optional[int]:
    """Parse YYYY-MM-DD + '9:00 PM' (or '21:00') in America/New_York to Unix timestamp."""
    d_clean = date_str.strip()
    t_clean = re.sub(r"\s*(EST|EDT|ET)\s*$", "", time_str.strip(), flags=re.IGNORECASE).strip().upper()
    t_clean = re.sub(r"(AM|PM)$", r" \1", t_clean).strip()
    t_clean = re.sub(r"\s+", " ", t_clean)

    for fmt in ("%Y-%m-%d %I:%M %p", "%Y-%m-%d %I %p", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(f"{d_clean} {t_clean}", fmt).replace(tzinfo=EST_TZ)
            return int(dt.timestamp())
        except ValueError:
            continue
    return None


def _default_guild_schedule() -> dict:
    return {
        "channel_id": DEFAULT_SCHEDULE_CHANNEL_ID,
        "availability_channel_id": DEFAULT_AVAILABILITY_CHANNEL_ID,
        "last_message_id": None,
        "week_label": "DEC 28 – JAN 3",
        "status_note": "Sunday NAPC opponents pending.",
        "offday_note": "On off days, we’ll be running division grind — stay active!",
        "completed_leagues": [
            {"name": "NAL League", "badge": "🏆", "result": "CHAMPIONS"},
            {"name": "DPL League", "badge": "🥈", "result": "FINALISTS"},
        ],
        "active_leagues": [
            {"name": "PCA", "summary": "3 of 3 Scheduled (Sat)", "prize": "$500 Prize", "standing": "#5"},
            {"name": "NAPC", "summary": "3 Games TBD (Sun)", "prize": "$350 Prize", "standing": "#6"},
        ],
        "days": {
            "Saturday": {
                "date_label": "JAN 2",
                "league": "PCA",
                "matches": [
                    {
                        "time_label": "9:00 PM EST",
                        "timestamp": 1798941600,
                        "opponent": "Real Vendetta",
                        "home_away": "Home",
                        "note": "",
                    },
                    {
                        "time_label": "9:30 PM EST",
                        "timestamp": 1798943400,
                        "opponent": "Orion FC",
                        "home_away": "Away",
                        "note": "",
                    },
                    {
                        "time_label": "10:00 PM EST",
                        "timestamp": 1798945200,
                        "opponent": "P3SOS",
                        "home_away": "Home",
                        "note": "",
                    },
                ],
                "tbd_text": "",
                "tbd_timestamp": None,
                "tbd_time_label": "",
            },
            "Sunday": {
                "date_label": "JAN 3",
                "league": "NAPC",
                "matches": [],
                "tbd_time_label": "3 Games starting at 8:00 PM EST",
                "tbd_timestamp": 1799024400,
                "tbd_text": "TBD — schedule will update in-place once fixtures drop.",
            },
        },
    }


class ScheduleCog(commands.Cog):
    schedule_group = app_commands.Group(
        name="schedule",
        description="Manage and post the weekly Nexus Royals FC match calendar",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.data: dict = self._load_data()

    def _load_data(self) -> dict:
        if SCHEDULE_DATA_FILE.exists():
            try:
                return json.loads(SCHEDULE_DATA_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"guilds": {}}

    def _save_data(self) -> None:
        SCHEDULE_DATA_FILE.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def _guild_cfg(self, guild: discord.Guild) -> dict:
        guilds = self.data.setdefault("guilds", {})
        gid = str(guild.id)
        if gid not in guilds:
            guilds[gid] = _default_guild_schedule()
            self._save_data()
        return guilds[gid]

    def _find_active_league(self, cfg: dict, league_name: str) -> Optional[dict]:
        for lg in cfg.get("active_leagues", []):
            if lg["name"].strip().lower() == league_name.strip().lower():
                return lg
        return None

    def build_schedule_embed(self, cfg: dict) -> discord.Embed:
        now_est = datetime.now(EST_TZ)
        updated_str = now_est.strftime("%A, %b %d").replace(" 0", " ")
        avail_cid = cfg.get("availability_channel_id", DEFAULT_AVAILABILITY_CHANNEL_ID)
        status_note = cfg.get("status_note", "").strip()
        header_meta = f"*Last Updated: {updated_str}" + (f" — {status_note}*" if status_note else "*")
        offday = cfg.get("offday_note", "").strip()

        desc = (
            f"{header_meta}\n"
            f"Update your availability in <#{avail_cid}> as early as possible."
            + (f" {offday}" if offday else "")
            + "\n\u200b"
        )

        embed = discord.Embed(
            title=f"📅 WEEKLY MATCH CALENDAR ({cfg.get('week_label', 'THIS WEEK').upper()})",
            description=desc,
            color=GOLD_COLOR,
        )
        embed.set_author(name="NEXUS ROYALS FC • MATCHDAY OPERATIONS")

        fields: List[tuple] = []

        # 1. Completed Seasons
        completed = cfg.get("completed_leagues") or []
        if completed:
            c_lines = [
                f"{c.get('badge', '🏆')} **{c['name']}** — **{c['result']}** *(Season Completed)*"
                for c in completed
            ]
            fields.append(("▸ COMPLETED SEASONS", "\n".join(c_lines)))

        # 2. Active This Week
        active = cfg.get("active_leagues") or []
        if active:
            a_lines = []
            for lg in active:
                parts = [f"• **{lg['name']}:** {lg.get('summary', 'Scheduled')}"]
                if lg.get("prize"):
                    parts.append(f"💰 **{lg['prize']}**")
                if lg.get("standing"):
                    parts.append(f"📊 **{lg['standing']}**")
                a_lines.append(" | ".join(parts))
            fields.append(("▸ ACTIVE THIS WEEK", "\n".join(a_lines)))

        # 3. Matchdays (Mon -> Sun)
        days_map: Dict[str, dict] = cfg.get("days") or {}
        for day_name in DAY_ORDER:
            d = days_map.get(day_name)
            if not d:
                continue
            matches = d.get("matches") or []
            tbd_text = (d.get("tbd_text") or "").strip()
            if not matches and not tbd_text:
                continue

            lg_name = d.get("league") or "Matchday"
            lg_meta = self._find_active_league(cfg, lg_name)
            header_parts = [f"🏆 **{lg_name} League**"]
            if lg_meta:
                if lg_meta.get("prize"):
                    header_parts.append(f"💰 **{lg_meta['prize']}**")
                if lg_meta.get("standing"):
                    header_parts.append(f"📊 **Standing: {lg_meta['standing']}**")

            body_lines = [" | ".join(header_parts), ""]

            if matches:
                blocks = []
                for m in sorted(matches, key=lambda x: int(x.get("timestamp") or 0)):
                    ts = m.get("timestamp")
                    t_label = m.get("time_label") or "TBD"
                    time_line = (
                        f"> ⚽ **{t_label}** | <t:{ts}:t> Local (<t:{ts}:R>)"
                        if ts
                        else f"> ⚽ **{t_label}**"
                    )
                    ha = (m.get("home_away") or "Home").strip().lower()
                    opp = m.get("opponent") or "TBD"
                    if ha == "away":
                        fixture = f"{opp} vs **Nexus Royals FC** *(Away)*"
                    elif ha == "home":
                        fixture = f"**Nexus Royals FC** vs {opp} *(Home)*"
                    else:
                        fixture = f"**Nexus Royals FC** vs {opp}"
                    note = (m.get("note") or "").strip()
                    if note:
                        fixture += f" — *{note}*"
                    blocks.append(f"{time_line}\n> {fixture}")
                body_lines.append("\n>\n".join(blocks))
            elif tbd_text:
                tbd_ts = d.get("tbd_timestamp")
                tbd_tlabel = (d.get("tbd_time_label") or "Kickoff TBD").strip()
                if tbd_ts:
                    body_lines.append(f"> ⏳ **{tbd_tlabel}** | <t:{tbd_ts}:t> Local (<t:{tbd_ts}:R>)")
                else:
                    body_lines.append(f"> ⏳ **{tbd_tlabel}**")
                body_lines.append(f"> **Opponents:** {tbd_text}")

            date_suffix = f", {d['date_label'].upper()}" if d.get("date_label") else ""
            field_title = f"🗓️ {day_name.upper()}{date_suffix} — {lg_name.upper()} LEAGUE"
            fields.append((field_title, "\n".join(body_lines)))

        # Clean mobile spacing between all fields except the last
        for idx, (fname, fval) in enumerate(fields):
            if idx < len(fields) - 1:
                val = fval[:1020] + "\n\u200b"
            else:
                val = fval[:1024]
            embed.add_field(name=fname, value=val, inline=False)

        embed.set_footer(text=f"👑 Advantage Royals! • Week of {cfg.get('week_label', 'This Week')}")
        return embed

    # ==========================================================================
    # SLASH COMMANDS (/schedule ...)
    # ==========================================================================
    @schedule_group.command(name="preview", description="Privately preview the current weekly calendar card")
    async def schedule_preview(self, interaction: discord.Interaction):
        cfg = self._guild_cfg(interaction.guild)
        embed = self.build_schedule_embed(cfg)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @schedule_group.command(name="post", description="Post the weekly match calendar to #match-schedule (no ping)")
    @app_commands.describe(channel="Optional override channel (defaults to #🗓️│match-schedule)")
    async def schedule_post(
        self,
        interaction: discord.Interaction,
        channel: Optional[discord.TextChannel] = None,
    ):
        cfg = self._guild_cfg(interaction.guild)
        target = channel or interaction.guild.get_channel(int(cfg.get("channel_id", DEFAULT_SCHEDULE_CHANNEL_ID)))
        if not isinstance(target, discord.TextChannel):
            await interaction.response.send_message("Could not find `#match-schedule`. Pass `channel:` explicitly.", ephemeral=True)
            return

        embed = self.build_schedule_embed(cfg)
        sent = await target.send(
            embed=embed,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        cfg["channel_id"] = target.id
        cfg["last_message_id"] = sent.id
        self._save_data()
        await interaction.response.send_message(
            f"Posted weekly calendar in {target.mention} without pinging (Message ID `{sent.id}`). Use `/schedule update` anytime to edit it in-place.",
            ephemeral=True,
        )

    @schedule_group.command(name="update", description="Edit the live weekly match calendar in-place")
    @app_commands.describe(message_id="Optional message ID if editing a specific existing bot post")
    async def schedule_update(self, interaction: discord.Interaction, message_id: Optional[str] = None):
        cfg = self._guild_cfg(interaction.guild)
        target = interaction.guild.get_channel(int(cfg.get("channel_id", DEFAULT_SCHEDULE_CHANNEL_ID)))
        mid = int(message_id.strip()) if (message_id and message_id.strip().isdigit()) else cfg.get("last_message_id")
        if not isinstance(target, discord.TextChannel) or not mid:
            await interaction.response.send_message(
                "No saved weekly calendar message found yet. Run `/schedule post` first (or pass `message_id:`).",
                ephemeral=True,
            )
            return

        try:
            msg = await target.fetch_message(int(mid))
            embed = self.build_schedule_embed(cfg)
            await msg.edit(embed=embed)
            cfg["last_message_id"] = msg.id
            self._save_data()
            await interaction.response.send_message(f"Updated weekly calendar in-place in {target.mention}.", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"Could not edit message `{mid}`: `{e}`", ephemeral=True)

    @schedule_group.command(name="week", description="Set the week date range & status note (optionally reset matches for a new week)")
    @app_commands.describe(
        week_label="e.g. Jan 4 – Jan 10",
        status_note="Short status line (e.g. 'Sunday NAPC opponents pending.' or 'Schedule locked!')",
        reset_days="Clear all previous week's matchdays to start fresh? (default: False)",
    )
    async def schedule_week(
        self,
        interaction: discord.Interaction,
        week_label: str,
        status_note: Optional[str] = None,
        reset_days: bool = False,
    ):
        cfg = self._guild_cfg(interaction.guild)
        cfg["week_label"] = week_label.strip()
        if status_note is not None:
            cfg["status_note"] = status_note.strip()
        if reset_days:
            cfg["days"] = {}
        self._save_data()
        await interaction.response.send_message(
            f"Updated week to **`{cfg['week_label']}`**"
            + (" and cleared old matchdays." if reset_days else ".")
            + " Run `/schedule preview` to check it.",
            ephemeral=True,
        )

    @schedule_group.command(name="league", description="Add, update, or remove a league in Active or Completed Seasons")
    @app_commands.describe(
        section="Active This Week, Completed Seasons, or Remove",
        name="League name (e.g. PCA, NAPC, NAL League, DPL League)",
        standing_or_result="Standing (e.g. #5) for Active, or finish (e.g. CHAMPIONS / FINALISTS) for Completed",
        prize="Prize pool text for Active leagues (e.g. $500 Prize)",
        summary="Weekly summary for Active leagues (e.g. 3 of 3 Scheduled (Sat))",
        badge="Emoji badge for Completed Seasons (default 🏆)",
    )
    @app_commands.choices(
        section=[
            app_commands.Choice(name="Active This Week", value="active"),
            app_commands.Choice(name="Completed Seasons", value="completed"),
            app_commands.Choice(name="Remove League", value="remove"),
        ]
    )
    async def schedule_league(
        self,
        interaction: discord.Interaction,
        section: app_commands.Choice[str],
        name: str,
        standing_or_result: Optional[str] = None,
        prize: Optional[str] = None,
        summary: Optional[str] = None,
        badge: Optional[str] = None,
    ):
        cfg = self._guild_cfg(interaction.guild)
        lname = name.strip()

        if section.value == "remove":
            cfg["active_leagues"] = [x for x in cfg.get("active_leagues", []) if x["name"].lower() != lname.lower()]
            cfg["completed_leagues"] = [x for x in cfg.get("completed_leagues", []) if x["name"].lower() != lname.lower()]
            self._save_data()
            await interaction.response.send_message(f"Removed **`{lname}`** from the weekly calendar.", ephemeral=True)
            return

        if section.value == "completed":
            lst = cfg.setdefault("completed_leagues", [])
            existing = next((x for x in lst if x["name"].lower() == lname.lower()), None)
            if existing:
                if standing_or_result:
                    existing["result"] = standing_or_result.strip()
                if badge:
                    existing["badge"] = badge.strip()
            else:
                lst.append(
                    {
                        "name": lname,
                        "badge": (badge or "��").strip(),
                        "result": (standing_or_result or "COMPLETED").strip(),
                    }
                )
            self._save_data()
            await interaction.response.send_message(f"Saved **`{lname}`** in Completed Seasons.", ephemeral=True)
            return

        lst = cfg.setdefault("active_leagues", [])
        existing = next((x for x in lst if x["name"].lower() == lname.lower()), None)
        if existing:
            if standing_or_result is not None:
                existing["standing"] = standing_or_result.strip()
            if prize is not None:
                existing["prize"] = prize.strip()
            if summary is not None:
                existing["summary"] = summary.strip()
        else:
            lst.append(
                {
                    "name": lname,
                    "summary": (summary or "Scheduled").strip(),
                    "prize": (prize or "").strip(),
                    "standing": (standing_or_result or "").strip(),
                }
            )
        self._save_data()
        await interaction.response.send_message(f"Saved **`{lname}`** in Active This Week.", ephemeral=True)

    @schedule_group.command(name="add_match", description="Add a scheduled match to a day (auto-converts EST to local Discord time)")
    @app_commands.describe(
        day="Day of the week",
        league="League name (e.g. PCA, NAPC, NACL Pro)",
        date_est="Match date in YYYY-MM-DD (e.g. 2027-01-03)",
        time_est="Kickoff time in EST (e.g. 8:00 PM)",
        opponent="Opponent club name",
        home_away="Home, Away, or Neutral",
        note="Optional tag (e.g. Round 4, Leg 1)",
    )
    @app_commands.choices(
        day=[app_commands.Choice(name=d, value=d) for d in DAY_ORDER],
        home_away=[
            app_commands.Choice(name="Home", value="Home"),
            app_commands.Choice(name="Away", value="Away"),
            app_commands.Choice(name="Neutral", value="Neutral"),
        ],
    )
    async def schedule_add_match(
        self,
        interaction: discord.Interaction,
        day: app_commands.Choice[str],
        league: str,
        date_est: str,
        time_est: str,
        opponent: str,
        home_away: app_commands.Choice[str],
        note: Optional[str] = None,
    ):
        ts = _parse_est_timestamp(date_est, time_est)
        if ts is None:
            await interaction.response.send_message(
                "Invalid date/time format. Use `date_est: 2027-01-03` and `time_est: 8:00 PM`.",
                ephemeral=True,
            )
            return

        dt_obj = datetime.fromtimestamp(ts, tz=EST_TZ)
        date_label = dt_obj.strftime("%b %d").replace(" 0", " ").upper()
        time_label = dt_obj.strftime("%I:%M %p EST").lstrip("0")

        cfg = self._guild_cfg(interaction.guild)
        days = cfg.setdefault("days", {})
        entry = days.setdefault(
            day.value,
            {"date_label": date_label, "league": league.strip(), "matches": [], "tbd_text": ""},
        )
        entry["date_label"] = date_label
        entry["league"] = league.strip()
        entry["tbd_text"] = ""
        entry.setdefault("matches", []).append(
            {
                "time_label": time_label,
                "timestamp": ts,
                "opponent": opponent.strip(),
                "home_away": home_away.value,
                "note": (note or "").strip(),
            }
        )
        self._save_data()
        await interaction.response.send_message(
            f"Added **{day.value} ({date_label})** — **{time_label}** vs **{opponent.strip()}** ({home_away.value}). "
            f"Run `/schedule update` or `/schedule preview`.",
            ephemeral=True,
        )

    @schedule_group.command(name="set_tbd", description="Set a TBD/pending fixture block for a matchday")
    @app_commands.describe(
        day="Day of the week",
        league="League name (e.g. NAPC)",
        date_est="Match date in YYYY-MM-DD (e.g. 2027-01-03)",
        start_time_est="Start time in EST (e.g. 8:00 PM)",
        label="Headline (e.g. '3 Games starting at 8:00 PM EST')",
        details="Details line (e.g. 'TBD — schedule will update in-place once fixtures drop.')",
    )
    @app_commands.choices(day=[app_commands.Choice(name=d, value=d) for d in DAY_ORDER])
    async def schedule_set_tbd(
        self,
        interaction: discord.Interaction,
        day: app_commands.Choice[str],
        league: str,
        date_est: str,
        start_time_est: str,
        label: str,
        details: str = "TBD — schedule will update in-place once fixtures drop.",
    ):
        ts = _parse_est_timestamp(date_est, start_time_est)
        date_label = ""
        if ts is not None:
            date_label = datetime.fromtimestamp(ts, tz=EST_TZ).strftime("%b %d").replace(" 0", " ").upper()

        cfg = self._guild_cfg(interaction.guild)
        cfg.setdefault("days", {})[day.value] = {
            "date_label": date_label,
            "league": league.strip(),
            "matches": [],
            "tbd_time_label": label.strip(),
            "tbd_timestamp": ts,
            "tbd_text": details.strip(),
        }
        self._save_data()
        await interaction.response.send_message(
            f"Saved TBD block for **{day.value}** ({league.strip()}). Run `/schedule preview` or `/schedule update`.",
            ephemeral=True,
        )

    @schedule_group.command(name="clear_day", description="Clear all matches/TBD for a specific day or the entire week")
    @app_commands.choices(
        day=[app_commands.Choice(name="ALL DAYS", value="ALL")] + [app_commands.Choice(name=d, value=d) for d in DAY_ORDER]
    )
    async def schedule_clear_day(self, interaction: discord.Interaction, day: app_commands.Choice[str]):
        cfg = self._guild_cfg(interaction.guild)
        if day.value == "ALL":
            cfg["days"] = {}
            self._save_data()
            await interaction.response.send_message("Cleared all matchdays from the weekly calendar.", ephemeral=True)
        else:
            cfg.setdefault("days", {}).pop(day.value, None)
            self._save_data()
            await interaction.response.send_message(f"Cleared **{day.value}** from the weekly calendar.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(ScheduleCog(bot))
