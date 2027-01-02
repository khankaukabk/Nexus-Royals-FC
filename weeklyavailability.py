import asyncio
import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks

# ==============================================================================
# CONFIG & CONSTANTS
# ==============================================================================

AVAIL_FILE = Path("availability_data.json")
CLUB_TZ = ZoneInfo("America/New_York")
GOLD_COLOR = 0xD4AF37

DEFAULT_GUILD_ID = 1392881628648308857
DEFAULT_AVAIL_CHANNEL_ID = 1542646321817587852  # #📋│weekly-availability

# Pre-seeded 20-player availability DM list (permanent Discord User IDs)
DEFAULT_REMIND_USER_IDS: List[int] = [
    704051942028083250,   # Alex | DM
    747934348510232649,   # Alfie | ST
    759187903246499911,   # Blackman | CB
    916565438228484136,   # Chaser | GK
    1189739347583447137,  # Codes | CB
    1015826330786484305,  # Diablo | RM
    614819315509755925,   # ImSpazix | RM
    1367987144320090296,  # Kay | CAM
    1508978430962827324,  # Matthew | GK
    1392297802263957524,  # Max | CB
    696800681088254013,   # Nappy | ST
    1294079440455860272,  # Oaks | CB
    1097322032812789811,  # Psephyr
    744998424591466516,   # Rosa | CM
    1520966061254639617,  # Solly | CB
    726292075435261964,   # Sosa | CB
    1317839101231239212,  # Stalker | GK
    1489481650013470810,  # Tortuga | ST
    519719726872526857,   # Unleash | DM
    1172077942831063131,  # Zerox | DM
]

DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DAY_UPPER = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]

TIME_RANGES: Dict[str, dict] = {
    "20:00-21:00": {
        "short": "8–9 PM",
        "label": "8:00 – 9:00 PM EST",
        "desc": "First hour only (Early)",
        "start_hm": (20, 0),
        "end_hm": (21, 0),
    },
    "20:00-21:30": {
        "short": "8–9:30 PM",
        "label": "8:00 – 9:30 PM EST",
        "desc": "First half only (Early)",
        "start_hm": (20, 0),
        "end_hm": (21, 30),
    },
    "20:00-22:00": {
        "short": "8–10 PM",
        "label": "8:00 – 10:00 PM EST",
        "desc": "First two hours",
        "start_hm": (20, 0),
        "end_hm": (22, 0),
    },
    "20:30-23:00": {
        "short": "8:30–11 PM",
        "label": "8:30 – 11:00 PM EST",
        "desc": "Joining 30 min late",
        "start_hm": (20, 30),
        "end_hm": (23, 0),
    },
    "21:00-23:00": {
        "short": "9–11 PM",
        "label": "9:00 – 11:00 PM EST",
        "desc": "Available from 9 PM EST",
        "start_hm": (21, 0),
        "end_hm": (23, 0),
    },
    "21:30-23:00": {
        "short": "9:30–11 PM",
        "label": "9:30 – 11:00 PM EST",
        "desc": "Late arrival / second half",
        "start_hm": (21, 30),
        "end_hm": (23, 0),
    },
    "22:00-23:00": {
        "short": "10–11 PM",
        "label": "10:00 – 11:00 PM EST",
        "desc": "Last hour only",
        "start_hm": (22, 0),
        "end_hm": (23, 0),
    },
    "21:30+": {
        "short": "9:30 PM+",
        "label": "9:30 PM+ EST (Sub Only)",
        "desc": "Late sub if needed",
        "start_hm": (21, 30),
        "end_hm": None,
    },
    "sub_only": {
        "short": "Sub Only",
        "label": "Standby / Sub Only",
        "desc": "Reach out if short on numbers",
        "start_hm": None,
        "end_hm": None,
    },
}

DEFAULT_LATE_CODE = "21:30-23:00"

POS_KEYWORDS = {
    "GK": {"gk", "goalkeeper", "goalkeepers", "keeper"},
    "DEF": {"cb", "cbs", "lcb", "rcb", "lb", "rb", "lwb", "rwb", "def", "defender", "defenders", "center-back", "centre-back", "fullback"},
    "MID": {"cdm", "dm", "dms", "ldm", "rdm", "cm", "cms", "lcm", "rcm", "cam", "cams", "lam", "ram", "lm", "rm", "mid", "midfielder", "midfielders", "winger", "wingers"},
    "ATT": {"st", "sts", "ls", "rs", "cf", "lw", "rw", "att", "attacker", "striker", "strikers", "fwd", "forward"},
}


# ==============================================================================
# DATE, TIME RANGE, POSITION & LARGE-FONT EMBED HELPERS
# ==============================================================================

def get_week_monday(ref: Optional[datetime] = None, next_week: bool = False) -> datetime:
    now = ref or datetime.now(CLUB_TZ)
    monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    if next_week:
        monday += timedelta(days=7)
    return monday


def get_week_dates(week_start_str: str) -> List[Tuple[str, str, str]]:
    start = datetime.strptime(week_start_str, "%Y-%m-%d").replace(tzinfo=CLUB_TZ)
    out: List[Tuple[str, str, str]] = []
    for i in range(7):
        dt = start + timedelta(days=i)
        out.append((dt.strftime("%Y-%m-%d"), f"{DAY_UPPER[i]} {dt.strftime('%b')} {dt.day}", DAY_SHORT[i]))
    return out


def format_week_range(week_start_str: str) -> str:
    start = datetime.strptime(week_start_str, "%Y-%m-%d").replace(tzinfo=CLUB_TZ)
    end = start + timedelta(days=6)
    return f"{start.strftime('%b')} {start.day} – {end.strftime('%b')} {end.day}"


def get_club_hours_timestamps(day_iso: str) -> Tuple[int, int, int]:
    start = datetime.strptime(day_iso, "%Y-%m-%d").replace(tzinfo=CLUB_TZ)
    t_start = start.replace(hour=20, minute=0, second=0, microsecond=0)
    t_end = start.replace(hour=23, minute=0, second=0, microsecond=0)
    t_late = start.replace(hour=21, minute=30, second=0, microsecond=0)
    return int(t_start.timestamp()), int(t_end.timestamp()), int(t_late.timestamp())


def get_range_short(code: Optional[str]) -> str:
    info = TIME_RANGES.get(code or "", TIME_RANGES["21:30+"])
    return info["short"]


def get_range_label(code: Optional[str]) -> str:
    info = TIME_RANGES.get(code or "", TIME_RANGES["21:30+"])
    return info["label"]


def format_range_with_local(day_iso: str, code: Optional[str]) -> str:
    info = TIME_RANGES.get(code or "", TIME_RANGES["21:30+"])
    if info["start_hm"] is None:
        return info["label"]
    base = datetime.strptime(day_iso, "%Y-%m-%d").replace(tzinfo=CLUB_TZ)
    sh, sm = info["start_hm"]
    ts_start = int(base.replace(hour=sh, minute=sm, second=0, microsecond=0).timestamp())
    if info["end_hm"] is None:
        return f"{info['short']} EST (<t:{ts_start}:t>+)"
    eh, em = info["end_hm"]
    ts_end = int(base.replace(hour=eh, minute=em, second=0, microsecond=0).timestamp())
    return f"{info['short']} EST (<t:{ts_start}:t>–<t:{ts_end}:t>)"


def classify_position_group(name: str, member: Optional[discord.Member] = None) -> Optional[str]:
    tokens = set(re.split(r"[^a-zA-Z0-9-]+", name.lower()))
    for group in ("GK", "DEF", "MID", "ATT"):
        if tokens & POS_KEYWORDS[group]:
            return group

    if member:
        for role in member.roles:
            rtokens = set(re.split(r"[^a-zA-Z0-9-]+", role.name.lower()))
            for group in ("GK", "DEF", "MID", "ATT"):
                if rtokens & POS_KEYWORDS[group]:
                    return group
    return None


def summarize_positions(entries: List[Tuple[str, Optional[str]]]) -> str:
    counts = {"GK": 0, "DEF": 0, "MID": 0, "ATT": 0}
    for _, grp in entries:
        if grp in counts:
            counts[grp] += 1
    parts = [f"{counts[k]} {k}" for k in ("GK", "DEF", "MID", "ATT") if counts[k] > 0]
    return " · ".join(parts)


def readiness_dot(count: int) -> str:
    if count >= 11:
        return "🟢"
    if count >= 8:
        return "🟡"
    return "🔴"


def render_week_embed(
    week_start: str,
    responses: Dict[str, dict],
    guild: Optional[discord.Guild] = None,
    is_test: bool = False,
    is_archive: bool = False,
) -> discord.Embed:
    rng = format_week_range(week_start)
    t_start, t_end, _ = get_club_hours_timestamps(week_start)
    days_info = get_week_dates(week_start)

    lines: List[str] = [
        f"Club Hours: **8:00–11:00 PM EST** (<t:{t_start}:t>–<t:{t_end}:t> your time)",
        "Tap **Set My Availability** — use **Late / Sub Only** for custom times.",
        "────────────────",
    ]

    for iso, heading, _ in days_info:
        full_entries: List[Tuple[str, Optional[str]]] = []
        late_entries: List[Tuple[str, str]] = []

        for uid_str, r in responses.items():
            if r.get("unavailable"):
                continue
            nm = r.get("name", "Player")
            if iso in r.get("days", []):
                grp = r.get("pos_group")
                if not grp:
                    member = guild.get_member(int(uid_str)) if (guild and uid_str.isdigit()) else None
                    grp = classify_position_group(nm, member)
                full_entries.append((nm, grp))
            elif iso in r.get("late_days", []):
                code = r.get("late_times", {}).get(iso, "21:30+")
                late_entries.append((nm, get_range_short(code)))

        full_entries.sort(key=lambda x: x[0].lower())
        late_entries.sort(key=lambda x: x[0].lower())

        cnt = len(full_entries)
        dot = readiness_dot(cnt)
        late_badge = f"  `+{len(late_entries)} Sub/Late`" if late_entries else ""
        pos_str = summarize_positions(full_entries)
        pos_tag = f"\n`{pos_str}`" if pos_str else ""

        # Larger ### heading for clean mobile & desktop scanning
        lines.append(f"### {dot} {heading} — `{cnt}`{late_badge}{pos_tag}")
        if full_entries:
            lines.append(" · ".join(nm for nm, _ in full_entries))
        else:
            lines.append("*No full-window players yet*")
        if late_entries:
            formatted_late = ", ".join(f"{nm} (`{rng_s}`)" for nm, rng_s in late_entries)
            lines.append(f"*Partial / Late:* {formatted_late}")
        lines.append("")

    unavail_names = sorted(
        [r["name"] for r in responses.values() if r.get("unavailable")],
        key=lambda s: s.lower(),
    )
    note_items: List[str] = []
    for r in responses.values():
        nt = " ".join(str(r.get("note", "") or "").split()).strip()
        if nt:
            note_items.append(f"**{r.get('name', 'Player')}:** {nt}")
    if note_items:
        lines.append("────────────────")
        lines.append("**Notes:** " + " · ".join(note_items))

    if unavail_names:
        lines.append("────────────────")
        lines.append(f"**Not Available ({len(unavail_names)}):** {', '.join(unavail_names)}")

    desc = "\n".join(lines).strip()
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    title_prefix = "Preview · Weekly Availability" if is_test else ("📂 Archived Availability" if is_archive else "Weekly Availability")
    embed = discord.Embed(
        title=f"{title_prefix} · {rng}",
        description=desc,
        color=GOLD_COLOR,
    )
    if guild and guild.icon:
        embed.set_author(name="NEXUS ROYALS FC", icon_url=guild.icon.url)
    else:
        embed.set_author(name="NEXUS ROYALS FC")

    total_responded = sum(
        1 for r in responses.values() if r.get("unavailable") or r.get("days") or r.get("late_days")
    )
    if is_test:
        embed.set_footer(text="🟢 11+ Full XI  •  🟡 8–10 Almost  •  🔴 0–7 Short  •  Preview")
    else:
        if is_archive:
            embed.set_footer(text=f"Archived Week  •  {total_responded} Responded  •  Visible only to you")
        else:
            embed.set_footer(text=f"🟢 11+ Full XI  •  🟡 8–10 Almost  •  🔴 0–7 Short  •  {total_responded} Responded")
    return embed


# ==============================================================================
# IN-DISCORD REMINDER LIST MANAGER (ADD / REMOVE PLAYERS ANYTIME)
# ==============================================================================

class ReminderListManagerView(discord.ui.View):
    def __init__(self, cog: "AvailabilityCog", guild: discord.Guild):
        super().__init__(timeout=600)
        self.cog = cog
        self.guild = guild
        self._build_items()

    def build_embed(self) -> discord.Embed:
        uids = self.cog.get_remind_user_ids(self.guild.id)
        lines = [
            "These players automatically receive an availability DM **on the posting day**, "
            "plus a **follow-up reminder 2 days later** if they haven't responded yet.",
            "",
        ]
        if uids:
            entries = []
            for uid in uids:
                m = self.guild.get_member(uid)
                entries.append(f"• **{m.display_name}** (<@{uid}>)" if m else f"• <@{uid}>")
            lines.append(f"**Active List ({len(uids)})**")
            lines.append("\n".join(entries))
        else:
            lines.append("*No players on the reminder list yet.*")

        embed = discord.Embed(
            title="Availability DM List",
            description="\n".join(lines),
            color=GOLD_COLOR,
        )
        embed.set_footer(text="Use the dropdowns below to add or remove players anytime")
        return embed

    def _build_items(self) -> None:
        self.clear_items()
        uids = self.cog.get_remind_user_ids(self.guild.id)

        # Row 0: Add player(s)
        add_sel = discord.ui.UserSelect(
            placeholder="Add player(s) to Availability DM List...",
            min_values=1,
            max_values=10,
            row=0,
        )
        add_sel.callback = self._on_add
        self.add_item(add_sel)

        # Row 1: Remove player(s) (only shown if list has members)
        if uids:
            rem_opts: List[discord.SelectOption] = []
            for uid in uids[:25]:
                m = self.guild.get_member(uid)
                label = m.display_name[:100] if m else f"User {uid}"
                rem_opts.append(discord.SelectOption(label=label, value=str(uid)))
            rem_sel = discord.ui.Select(
                placeholder="Remove player(s) from Availability DM List...",
                min_values=1,
                max_values=len(rem_opts),
                options=rem_opts,
                row=1,
            )
            rem_sel.callback = self._on_remove
            self.add_item(rem_sel)

        # Row 2: Reset to Default 20 + Done
        btn_reset = discord.ui.Button(label="Reset Default 20", style=discord.ButtonStyle.secondary, row=2)
        btn_reset.callback = self._on_reset
        self.add_item(btn_reset)

        btn_done = discord.ui.Button(label="Done", style=discord.ButtonStyle.primary, row=2)
        btn_done.callback = self._on_done
        self.add_item(btn_done)

    async def _on_add(self, interaction: discord.Interaction):
        chosen_ids = [int(v) for v in interaction.data["values"]]
        uids = self.cog.get_remind_user_ids(self.guild.id)
        for uid in chosen_ids:
            m = self.guild.get_member(uid)
            if m and m.bot:
                continue
            if uid not in uids:
                uids.append(uid)
        self.cog.set_remind_user_ids(self.guild.id, uids)
        self._build_items()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def _on_remove(self, interaction: discord.Interaction):
        to_remove = {int(v) for v in interaction.data["values"]}
        uids = [uid for uid in self.cog.get_remind_user_ids(self.guild.id) if uid not in to_remove]
        self.cog.set_remind_user_ids(self.guild.id, uids)
        self._build_items()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def _on_reset(self, interaction: discord.Interaction):
        self.cog.set_remind_user_ids(self.guild.id, list(DEFAULT_REMIND_USER_IDS))
        self._build_items()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def _on_done(self, interaction: discord.Interaction):
        uids = self.cog.get_remind_user_ids(self.guild.id)
        await interaction.response.edit_message(
            content=f"Saved! **{len(uids)}** player(s) are on the Availability DM List.",
            embed=None,
            view=None,
        )


# ==============================================================================
# SHARED MOBILE & DESKTOP PICKER BASE (LATE / SUB ONLY + TIME RANGE DROPDOWN)
# ==============================================================================


class AvailabilityNoteModal(discord.ui.Modal, title="Availability Note / Comment"):
    note_input = discord.ui.TextInput(
        label="Comment about lateness or availability",
        placeholder="e.g., Running 30m late on Wed, sub only Fri, off Sun",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=240,
    )

    def __init__(self, picker: "_BaseAvailabilityPickerView"):
        super().__init__()
        self.picker = picker
        if picker.note_locked:
            self.title = "Add Follow-Up Note (Locked)"
            self.note_input.label = "Add update (original note is locked)"
            self.note_input.placeholder = "Past 24h: original note cannot be removed. Type your new update here..."
            self.note_input.required = True
            self.note_input.max_length = 180
        elif picker.note:
            self.note_input.default = picker.note

    async def on_submit(self, interaction: discord.Interaction):
        cleaned = " ".join((self.note_input.value or "").split()).strip()
        if self.picker.note_locked:
            if cleaned:
                stamp = datetime.now(CLUB_TZ).strftime("%b %d %I:%M %p")
                self.picker.note = f"{self.picker.note} | [{stamp}] {cleaned}"
                self.picker.notice = "Follow-up added (original note locked) — tap Done to save."
            else:
                self.picker.notice = "Original note is locked (24h+) and cannot be removed."
        else:
            self.picker.note = cleaned
            if cleaned:
                if not self.picker.note_created_at:
                    self.picker.note_created_at = int(time.time())
                self.picker.notice = "Note updated — tap Done to save."
            else:
                self.picker.note_created_at = None
                self.picker.notice = "Note cleared — tap Done to save."
        self.picker._build_items()
        await interaction.response.edit_message(content=self.picker.build_content(), view=self.picker)


class _BaseAvailabilityPickerView(discord.ui.View):
    def __init__(self, week_start: str, existing: dict, is_preview: bool = False):
        super().__init__(timeout=600)
        self.week_start = week_start
        self.is_preview = is_preview
        self.days_info = get_week_dates(week_start)
        self.all_isos = [d[0] for d in self.days_info]

        self.full_days: Set[str] = set(existing.get("days", []))
        self.late_days: Set[str] = set(existing.get("late_days", []))
        self.late_times: Dict[str, str] = {
            iso: code
            for iso, code in existing.get("late_times", {}).items()
            if iso in self.late_days and code in TIME_RANGES
        }
        self.unavailable: bool = bool(existing.get("unavailable", False))
        self.note: str = " ".join(str(existing.get("note", "") or "").split()).strip()
        raw_ts = existing.get("note_created_at")
        if raw_ts is None and self.note:
            raw_ts = existing.get("updated_at")
        self.note_created_at: Optional[int] = int(raw_ts) if raw_ts else None
        self.notice: Optional[str] = None
        self._build_items()

    @property
    def note_locked(self) -> bool:
        return bool(self.note and self.note_created_at and (time.time() - self.note_created_at) >= 86400)

    def build_content(self) -> str:
        t_start, t_end, _ = get_club_hours_timestamps(self.week_start)
        rng = format_week_range(self.week_start)
        title_prefix = "Preview · " if self.is_preview else ""

        lines: List[str] = [
            f"**{title_prefix}Set Availability ({rng})**",
            f"Club hours: **8:00–11:00 PM EST** (<t:{t_start}:t>–<t:{t_end}:t> your time)",
        ]

        if self.unavailable:
            lines.append("Selected: **Not available this week**")
        else:
            full_lbls = [short for iso, _, short in self.days_info if iso in self.full_days]
            if full_lbls:
                lines.append(f"Available: **{', '.join(full_lbls)}**")
            else:
                lines.append("Selected: *None yet*")

        if self.note:
            lines.append(f"Note: *{self.note}*")

        if self.notice:
            lines.append(f"*{self.notice}*")

        lines.append("*Tap day buttons to toggle · Use **Add Note** for lateness or details*")
        return "\n".join(lines)

    def _day_button_style(self, iso: str) -> discord.ButtonStyle:
        if iso in self.full_days:
            return discord.ButtonStyle.success
        return discord.ButtonStyle.secondary

    def _build_items(self) -> None:
        self.clear_items()

        for idx in range(5):
            iso, _, short = self.days_info[idx]
            btn = discord.ui.Button(label=short, style=self._day_button_style(iso), row=0)
            btn.callback = self._make_day_cb(iso)
            self.add_item(btn)

        for idx in (5, 6):
            iso, _, short = self.days_info[idx]
            btn = discord.ui.Button(label=short, style=self._day_button_style(iso), row=1)
            btn.callback = self._make_day_cb(iso)
            self.add_item(btn)

        btn_all = discord.ui.Button(
            label="All Week",
            style=discord.ButtonStyle.success if len(self.full_days) == 7 else discord.ButtonStyle.secondary,
            row=1,
        )
        btn_all.callback = self._on_all_week
        self.add_item(btn_all)

        btn_same = discord.ui.Button(label="Copy Last", style=discord.ButtonStyle.secondary, row=1)
        btn_same.callback = self._on_copy_last
        self.add_item(btn_same)

        btn_note = discord.ui.Button(
            label="Add Follow-Up" if self.note_locked else ("Edit Note" if self.note else "Add Note"),
            style=discord.ButtonStyle.primary if self.note else discord.ButtonStyle.secondary,
            row=2,
        )
        btn_note.callback = self._on_open_note_modal
        self.add_item(btn_note)

        btn_unavail = discord.ui.Button(
            label="Unavailable",
            style=discord.ButtonStyle.danger if self.unavailable else discord.ButtonStyle.secondary,
            row=2,
        )
        btn_unavail.callback = self._on_unavailable
        self.add_item(btn_unavail)

        btn_done = discord.ui.Button(label="Done", style=discord.ButtonStyle.success, row=2)
        btn_done.callback = self._on_done
        self.add_item(btn_done)

    def _make_day_cb(self, iso: str):
        async def _cb(interaction: discord.Interaction):
            self.notice = None
            self.unavailable = False
            if iso in self.full_days:
                self.full_days.remove(iso)
            else:
                self.full_days.add(iso)
            self._build_items()
            await interaction.response.edit_message(content=self.build_content(), view=self)
        return _cb

    async def _on_all_week(self, interaction: discord.Interaction):
        self.notice = None
        self.unavailable = False
        if len(self.full_days) == 7:
            self.full_days.clear()
        else:
            self.full_days = set(self.all_isos)
        self._build_items()
        await interaction.response.edit_message(content=self.build_content(), view=self)

    async def _on_open_note_modal(self, interaction: discord.Interaction):
        await interaction.response.send_modal(AvailabilityNoteModal(self))

    async def _on_unavailable(self, interaction: discord.Interaction):
        self.notice = None
        self.full_days.clear()
        self.unavailable = True
        self._build_items()
        await interaction.response.edit_message(content=self.build_content(), view=self)

    async def _on_copy_last(self, interaction: discord.Interaction):
        raise NotImplementedError

    async def _on_done(self, interaction: discord.Interaction):
        raise NotImplementedError


# ==============================================================================
# QUICK-GLANCE EPHEMERAL DAY SWITCHER + ONE-TAP BUILD LINEUP
# ==============================================================================

class QuickGlanceDayView(discord.ui.View):
    def __init__(self, cog: "AvailabilityCog", week_key: str, selected_iso: str, guild: Optional[discord.Guild]):
        super().__init__(timeout=600)
        self.cog = cog
        self.week_key = week_key
        self.selected_iso = selected_iso
        self.guild = guild
        self._build_items()

    def build_embed(self) -> discord.Embed:
        week = self.cog.data["weeks"].get(self.week_key, {})
        week_start = week.get("week_start", get_week_monday().strftime("%Y-%m-%d"))
        days_info = get_week_dates(week_start)
        responses: Dict[str, dict] = week.get("responses", {})

        heading = next((h for iso, h, _ in days_info if iso == self.selected_iso), self.selected_iso)
        t_start, t_end, _ = get_club_hours_timestamps(self.selected_iso)

        full_rows: List[Tuple[str, str, Optional[str]]] = []
        late_rows: List[Tuple[str, str, str]] = []

        for uid_str, r in sorted(responses.items(), key=lambda kv: kv[1].get("name", "").lower()):
            if r.get("unavailable"):
                continue
            nm = r.get("name", "Player")
            if self.selected_iso in r.get("days", []):
                grp = r.get("pos_group")
                if not grp and self.guild and uid_str.isdigit():
                    grp = classify_position_group(nm, self.guild.get_member(int(uid_str)))
                full_rows.append((uid_str, nm, grp))
            elif self.selected_iso in r.get("late_days", []):
                code = r.get("late_times", {}).get(self.selected_iso, "21:30+")
                late_rows.append((uid_str, nm, code))

        pos_str = summarize_positions([(nm, grp) for _, nm, grp in full_rows])
        dot = readiness_dot(len(full_rows))

        desc_lines = [
            f"Window: **8:00–11:00 PM EST** (<t:{t_start}:t>–<t:{t_end}:t> your time)",
            f"Readiness: {dot} **{len(full_rows)} Full**" + (f"  ·  `{pos_str}`" if pos_str else ""),
            "",
            f"**Full Availability ({len(full_rows)})**",
            "\n".join(f"• **{nm}** (<@{uid}>)" for uid, nm, _ in full_rows) if full_rows else "*None yet*",
        ]

        if late_rows:
            desc_lines.extend([
                "",
                f"**Partial / Late / Sub Only ({len(late_rows)})**",
                "\n".join(
                    f"• **{nm}** (<@{uid}>) — {format_range_with_local(self.selected_iso, code)}"
                    for uid, nm, code in late_rows
                ),
            ])

        unavail_names = sorted([r["name"] for r in responses.values() if r.get("unavailable")], key=lambda s: s.lower())
        if unavail_names:
            desc_lines.extend(["", f"**Out All Week ({len(unavail_names)}):** {', '.join(unavail_names)}"])

        if self.guild:
            target_uids = self.cog.get_remind_user_ids(self.guild.id)
            responded_uids = {
                int(u) for u, r in responses.items()
                if r.get("unavailable") or r.get("days") or r.get("late_days")
            }
            missing = []
            for uid in target_uids:
                if uid not in responded_uids:
                    m = self.guild.get_member(uid)
                    missing.append(m.display_name if m else f"<@{uid}>")
            if missing:
                desc_lines.extend(["", f"**No Response Yet ({len(missing)}):** {', '.join(missing[:20])}"])

        embed = discord.Embed(
            title=f"Quick Glance · {heading}",
            description="\n".join(desc_lines),
            color=GOLD_COLOR,
        )
        embed.set_footer(text="Switch days below or tap Build Lineup to create a sheet")
        return embed

    def _build_items(self) -> None:
        self.clear_items()
        week = self.cog.data["weeks"].get(self.week_key, {})
        week_start = week.get("week_start", get_week_monday().strftime("%Y-%m-%d"))
        days_info = get_week_dates(week_start)
        responses: Dict[str, dict] = week.get("responses", {})
        today_iso = datetime.now(CLUB_TZ).strftime("%Y-%m-%d")

        opts: List[discord.SelectOption] = []
        for iso, heading, _ in days_info:
            cnt = sum(1 for r in responses.values() if not r.get("unavailable") and iso in r.get("days", []))
            late_cnt = sum(1 for r in responses.values() if not r.get("unavailable") and iso in r.get("late_days", []))
            prefix = "Today · " if iso == today_iso else ""
            late_str = f" (+{late_cnt} sub)" if late_cnt else ""
            opts.append(
                discord.SelectOption(
                    label=f"{prefix}{heading} — {cnt} full{late_str}",
                    value=iso,
                    default=(iso == self.selected_iso),
                )
            )

        sel = discord.ui.Select(placeholder="Switch Day...", options=opts, row=0)
        sel.callback = self._on_switch
        self.add_item(sel)

        btn_build = discord.ui.Button(label="Build Lineup", style=discord.ButtonStyle.success, row=1)
        btn_build.callback = self._on_build_lineup
        self.add_item(btn_build)

    async def _on_switch(self, interaction: discord.Interaction):
        self.selected_iso = interaction.data["values"][0]
        self._build_items()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def _on_build_lineup(self, interaction: discord.Interaction):
        lineups_cog = self.cog.bot.get_cog("LineupsCog")
        if not lineups_cog:
            await interaction.response.send_message("Lineups system is not loaded.", ephemeral=True)
            return
        await lineups_cog.open_details_modal(interaction, default_date=self.selected_iso)


# ==============================================================================
# SANDBOX TEST VIEW (/availability test — ZERO PUBLIC SPAM)
# ==============================================================================

class SandboxTestCardView(discord.ui.View):
    def __init__(self, week_start: str, guild: Optional[discord.Guild], tester: discord.Member):
        super().__init__(timeout=600)
        self.week_start = week_start
        self.guild = guild
        days = [d[0] for d in get_week_dates(week_start)]
        self.sample_responses: Dict[str, dict] = {
            "1": {"name": "Chaser | GK", "pos_group": "GK", "days": days[:6], "late_days": [days[6]], "late_times": {days[6]: "21:00-23:00"}, "unavailable": False},
            "2": {"name": "Solly | CB", "pos_group": "DEF", "days": days, "late_days": [], "late_times": {}, "unavailable": False},
            "3": {"name": "Codes | CB", "pos_group": "DEF", "days": days[:5], "late_days": [days[5]], "late_times": {days[5]: "21:30+"}, "unavailable": False},
            "4": {"name": "Max | CB", "pos_group": "DEF", "days": [days[0], days[1], days[2], days[3], days[6]], "late_days": [], "late_times": {}, "unavailable": False},
            "5": {"name": "Zerox | DM", "pos_group": "MID", "days": days, "late_days": [], "late_times": {}, "unavailable": False},
            "6": {"name": "Unleash | DM", "pos_group": "MID", "days": days[:5], "late_days": [], "late_times": {}, "unavailable": False},
            "7": {"name": "Kay | CAM", "pos_group": "MID", "days": [days[0], days[1], days[3], days[4]], "late_days": [days[2]], "late_times": {days[2]: "20:00-21:00"}, "unavailable": False},
            "8": {"name": "Psephyr", "pos_group": "MID", "days": days, "late_days": [], "late_times": {}, "unavailable": False},
            "9": {"name": "Diablo | RM", "pos_group": "MID", "days": [days[1], days[2], days[3], days[5]], "late_days": [], "late_times": {}, "unavailable": False},
            "10": {"name": "Tortuga | ST", "pos_group": "ATT", "days": [days[0], days[1], days[3], days[6]], "late_days": [], "late_times": {}, "unavailable": False},
            "11": {"name": "Alfie | ST", "pos_group": "ATT", "days": [days[1], days[3], days[4]], "late_days": [days[0]], "late_times": {days[0]: "21:00-23:00"}, "unavailable": False},
            str(tester.id): {
                "name": tester.display_name,
                "pos_group": classify_position_group(tester.display_name, tester),
                "days": [days[1], days[3]],
                "late_days": [days[4]],
                "late_times": {days[4]: "21:00-23:00"},
                "unavailable": False,
            },
        }

    @discord.ui.button(label="Set My Availability", style=discord.ButtonStyle.primary)
    async def test_open_picker(self, interaction: discord.Interaction, button: discord.ui.Button):
        existing = self.sample_responses.get(str(interaction.user.id), {})
        picker = SandboxPickerView(self, interaction.user, existing)
        await interaction.response.edit_message(content=picker.build_content(), embed=None, view=picker)


class SandboxPickerView(_BaseAvailabilityPickerView):
    def __init__(self, parent_card: SandboxTestCardView, user: discord.abc.User, existing: dict):
        super().__init__(parent_card.week_start, existing, is_preview=True)
        self.parent_card = parent_card
        self.user = user

    async def _on_copy_last(self, interaction: discord.Interaction):
        self.unavailable = False
        self.full_days = {self.all_isos[0], self.all_isos[2]}
        self.late_days = {self.all_isos[3]}
        self.late_times = {self.all_isos[3]: "21:00-23:00"}
        self.late_target_days = set()
        self.notice = "Loaded sample previous week pattern (live sheets copy your real saved week)."
        self._build_items()
        await interaction.response.edit_message(content=self.build_content(), view=self)

    async def _on_done(self, interaction: discord.Interaction):
        ordered_full = [iso for iso in self.all_isos if iso in self.full_days]
        ordered_late = [iso for iso in self.all_isos if iso in self.late_days]
        saved_times = {iso: self.late_times.get(iso, "21:30+") for iso in ordered_late}
        member = self.user if isinstance(self.user, discord.Member) else None
        self.parent_card.sample_responses[str(self.user.id)] = {
            "name": self.user.display_name,
            "pos_group": classify_position_group(self.user.display_name, member),
            "days": ordered_full,
            "late_days": ordered_late,
            "late_times": saved_times,
            "unavailable": self.unavailable,
            "note": self.note,
            "note_created_at": self.note_created_at,
        }
        embed = render_week_embed(
            self.parent_card.week_start,
            self.parent_card.sample_responses,
            self.parent_card.guild,
            is_test=True,
        )
        await interaction.response.edit_message(
            content="Preview updated! Check how it looks on phone & PC:",
            embed=embed,
            view=self.parent_card,
        )


# ==============================================================================
# LIVE PUBLIC CARD VIEW & EPHEMERAL PICKER
# ==============================================================================

class AvailabilityPublicView(discord.ui.View):
    def __init__(self, cog: "AvailabilityCog", guild_id: Optional[int] = None, active_week_key: Optional[str] = None):
        super().__init__(timeout=None)
        self.cog = cog
        if guild_id is not None:
            past_weeks = self.cog.get_past_weeks(guild_id, exclude_week_key=active_week_key)
            if past_weeks:
                opts: List[discord.SelectOption] = []
                for wk, info in past_weeks[:25]:
                    rng = format_week_range(info["week_start"])
                    resp_cnt = sum(
                        1 for r in info.get("responses", {}).values()
                        if r.get("unavailable") or r.get("days") or r.get("late_days")
                    )
                    opts.append(
                        discord.SelectOption(
                            label=f"Week: {rng}"[:100],
                            value=wk,
                            description=f"{resp_cnt} player{'s' if resp_cnt != 1 else ''} responded"[:100],
                        )
                    )
                self.add_item(
                    discord.ui.Select(
                        placeholder="📂 Past Weeks History — pick a week to view…",
                        min_values=1,
                        max_values=1,
                        options=opts,
                        custom_id="nrfc_avail:history",
                        row=1,
                    )
                )

    @discord.ui.button(
        label="Set My Availability",
        style=discord.ButtonStyle.primary,
        custom_id="nrfc_avail:open",
        row=0,
    )
    async def open_picker_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        week_key = None
        if interaction.guild_id:
            week_key = self.cog.latest_week_key(interaction.guild_id)
        if not week_key:
            week_key = self.cog.find_week_by_message(interaction.message.id)
        if not week_key:
            await interaction.response.send_message("This availability sheet is no longer active.", ephemeral=True)
            return
        await self.cog.open_picker(interaction, week_key)


class AvailabilityPickerView(_BaseAvailabilityPickerView):
    def __init__(self, cog: "AvailabilityCog", week_key: str, user_id: int):
        self.cog = cog
        self.week_key = week_key
        self.user_id = user_id
        week = self.cog.data["weeks"][week_key]
        existing = week.get("responses", {}).get(str(user_id), {})
        super().__init__(week["week_start"], existing, is_preview=False)

    async def _on_copy_last(self, interaction: discord.Interaction):
        prev_full_idxs, prev_late_map, prev_unavail = self.cog.get_user_previous_pattern(self.week_key, self.user_id)
        if prev_full_idxs is None:
            self.notice = "No previous week found for you yet."
        else:
            self.unavailable = prev_unavail
            self.full_days = {self.all_isos[i] for i in prev_full_idxs if 0 <= i < 7}
            self.late_days = {self.all_isos[i] for i in prev_late_map.keys() if 0 <= i < 7}
            self.late_times = {
                self.all_isos[i]: (code if code in TIME_RANGES else "21:30+")
                for i, code in prev_late_map.items()
                if 0 <= i < 7
            }
            self.late_target_days = set()
            self.late_panel_open = bool(self.late_days)
            self.notice = "Copied your availability from last week — tap Done to save!"
        self._build_items()
        await interaction.response.edit_message(content=self.build_content(), view=self)

    async def _on_done(self, interaction: discord.Interaction):
        await interaction.response.defer()
        week = self.cog.data["weeks"].get(self.week_key)
        if not week:
            await interaction.edit_original_response(content="This availability sheet is no longer active.", view=None)
            return

        guild = self.cog.bot.get_guild(int(week["guild_id"]))
        member = guild.get_member(self.user_id) if guild else None
        display_name = member.display_name if member else interaction.user.display_name
        pos_group = classify_position_group(display_name, member)

        ordered_full = [iso for iso in self.all_isos if iso in self.full_days]
        ordered_late = [iso for iso in self.all_isos if iso in self.late_days]
        saved_times = {iso: self.late_times.get(iso, "21:30+") for iso in ordered_late}

        week.setdefault("responses", {})[str(self.user_id)] = {
            "name": display_name,
            "pos_group": pos_group,
            "days": ordered_full,
            "late_days": ordered_late,
            "late_times": saved_times,
            "unavailable": self.unavailable,
            "note": self.note,
            "note_created_at": self.note_created_at,
            "updated_at": int(time.time()),
        }
        self.cog.save_data()
        await self.cog.refresh_week_message(self.week_key)

        if self.unavailable:
            summary = "Saved! Marked as **Not available this week**."
        elif ordered_full or ordered_late:
            parts = []
            if ordered_full:
                parts.append("Full (8–11 PM): **" + ", ".join(s for i, _, s in self.days_info if i in self.full_days) + "**")
            if ordered_late:
                late_bits = [
                    f"**{s}** ({format_range_with_local(i, saved_times[i])})"
                    for i, _, s in self.days_info if i in self.late_days
                ]
                parts.append("Partial / Late: " + ", ".join(late_bits))
            summary = "Saved!\n" + "\n".join(parts)
        else:
            summary = "Saved! Your availability has been cleared."

        await interaction.edit_original_response(content=summary, view=None)


# ==============================================================================
# MAIN AVAILABILITY COG (/availability ...)
# ==============================================================================

class AvailabilityCog(commands.Cog):
    avail_group = app_commands.Group(
        name="availability",
        description="Manage weekly player availability, quick-glance checks, and DM reminders",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.data: dict = {"config": {}, "weeks": {}, "auto_posted": {}}
        self.load_data()

        self.bot.add_view(AvailabilityPublicView(self))
        self.weekly_automation_loop.start()

    def cog_unload(self) -> None:
        self.weekly_automation_loop.cancel()

    def load_data(self) -> None:
        if AVAIL_FILE.exists():
            try:
                loaded = json.loads(AVAIL_FILE.read_text(encoding="utf-8"))
                self.data["config"] = loaded.get("config", {})
                self.data["weeks"] = loaded.get("weeks", {})
                self.data["auto_posted"] = loaded.get("auto_posted", {})
            except Exception:
                pass

    def save_data(self) -> None:
        AVAIL_FILE.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def get_guild_cfg(self, guild_id: int) -> dict:
        gkey = str(guild_id)
        cfg = self.data["config"].setdefault(gkey, {})
        if "channel_id" not in cfg and guild_id == DEFAULT_GUILD_ID:
            cfg["channel_id"] = DEFAULT_AVAIL_CHANNEL_ID
        if "remind_user_ids" not in cfg:
            cfg["remind_user_ids"] = list(DEFAULT_REMIND_USER_IDS)
        return cfg

    def get_remind_user_ids(self, guild_id: int) -> List[int]:
        cfg = self.get_guild_cfg(guild_id)
        return [int(u) for u in cfg.get("remind_user_ids", [])]

    def set_remind_user_ids(self, guild_id: int, user_ids: List[int]) -> None:
        cfg = self.get_guild_cfg(guild_id)
        cfg["remind_user_ids"] = [int(u) for u in user_ids]
        self.save_data()

    def find_week_by_message(self, message_id: int) -> Optional[str]:
        for wk, info in self.data["weeks"].items():
            if int(info.get("message_id", 0)) == message_id:
                return wk
        return None

    def latest_week_key(self, guild_id: int) -> Optional[str]:
        matches = [
            (info.get("week_start", ""), info.get("created_at", 0), wk)
            for wk, info in self.data["weeks"].items()
            if int(info.get("guild_id", 0)) == guild_id
        ]
        if not matches:
            return None
        matches.sort(reverse=True)
        return matches[0][2]

    def get_user_previous_pattern(
        self,
        current_week_key: str,
        user_id: int,
    ) -> Tuple[Optional[List[int]], Dict[int, str], bool]:
        cur = self.data["weeks"].get(current_week_key)
        if not cur:
            return None, {}, False
        gid = int(cur["guild_id"])
        candidates = [
            (info.get("week_start", ""), info)
            for wk, info in self.data["weeks"].items()
            if wk != current_week_key
            and int(info.get("guild_id", 0)) == gid
            and str(user_id) in info.get("responses", {})
        ]
        if not candidates:
            return None, {}, False
        candidates.sort(key=lambda x: x[0], reverse=True)
        prev_info = candidates[0][1]
        resp = prev_info["responses"][str(user_id)]
        prev_isos = [d[0] for d in get_week_dates(prev_info["week_start"])]
        prev_times = resp.get("late_times", {})

        full_idxs = [prev_isos.index(d) for d in resp.get("days", []) if d in prev_isos]
        late_map = {
            prev_isos.index(d): prev_times.get(d, "21:30+")
            for d in resp.get("late_days", [])
            if d in prev_isos
        }
        return full_idxs, late_map, bool(resp.get("unavailable", False))

    def build_public_embed(self, week_key: str) -> discord.Embed:
        week = self.data["weeks"][week_key]
        guild = self.bot.get_guild(int(week["guild_id"]))
        return render_week_embed(week["week_start"], week.get("responses", {}), guild=guild, is_test=False)

    def get_past_weeks(self, guild_id: int, exclude_week_key: Optional[str] = None) -> List[Tuple[str, dict]]:
        items = [
            (wk, info)
            for wk, info in self.data["weeks"].items()
            if int(info.get("guild_id", 0)) == guild_id and wk != exclude_week_key
        ]
        items.sort(key=lambda pair: pair[1].get("week_start", ""), reverse=True)
        return items

    async def post_week_sheet(
        self,
        guild_id: int,
        channel: discord.abc.Messageable,
        week_start_str: str,
    ) -> Tuple[str, discord.Message]:
        week_key = f"{guild_id}:{week_start_str}"
        existing = self.data["weeks"].get(week_key, {})
        now_ts = int(time.time())
        cfg = self.get_guild_cfg(guild_id)

        # Find the single live message to reuse (edit in-place)
        live_mid = cfg.get("live_message_id")
        if not live_mid:
            prev_wk = self.latest_week_key(guild_id)
            if prev_wk and int(self.data["weeks"][prev_wk].get("channel_id", 0)) == channel.id:
                live_mid = self.data["weeks"][prev_wk].get("message_id")

        self.data["weeks"][week_key] = {
            "guild_id": guild_id,
            "channel_id": channel.id,
            "message_id": int(live_mid) if live_mid else 0,
            "week_start": week_start_str,
            "created_at": existing.get("created_at", now_ts),
            "posted_at": now_ts,
            "reminded_2d": False,
            "responses": existing.get("responses", {}),
        }

        embed = self.build_public_embed(week_key)
        view = AvailabilityPublicView(self, guild_id=guild_id, active_week_key=week_key)

        msg = None
        if live_mid and int(cfg.get("channel_id", channel.id)) == channel.id:
            try:
                old_msg = await channel.fetch_message(int(live_mid))
                await old_msg.edit(embed=embed, view=view)
                msg = old_msg
            except Exception:
                msg = None

        if msg is None:
            msg = await channel.send(embed=embed, view=view)

        self.data["weeks"][week_key]["message_id"] = msg.id
        cfg["channel_id"] = channel.id
        cfg["live_message_id"] = msg.id
        self.save_data()
        return week_key, msg

    async def refresh_week_message(self, week_key: str) -> None:
        week = self.data["weeks"].get(week_key)
        if not week:
            return
        gid = int(week["guild_id"])
        # Only edit the public card if this is the currently displayed live week
        if self.latest_week_key(gid) != week_key:
            return
        channel = self.bot.get_channel(int(week["channel_id"]))
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(int(week["channel_id"]))
            except Exception:
                return
        try:
            msg = await channel.fetch_message(int(week["message_id"]))
            view = AvailabilityPublicView(self, guild_id=gid, active_week_key=week_key)
            await msg.edit(embed=self.build_public_embed(week_key), view=view)
        except Exception:
            pass

    async def open_picker(self, interaction: discord.Interaction, week_key: str) -> None:
        view = AvailabilityPickerView(self, week_key, interaction.user.id)
        await interaction.response.send_message(content=view.build_content(), view=view, ephemeral=True)

    # --- Send Initial Post-Day DMs or 2-Day Non-Responder Follow-Up DMs ---
    async def send_availability_dms(
        self,
        guild: discord.Guild,
        week_key: Optional[str] = None,
        mode: str = "reminder",
    ) -> Tuple[str, List[str], List[str]]:
        wk = week_key or self.latest_week_key(guild.id)
        if not wk or wk not in self.data["weeks"]:
            return "No active weekly availability sheet found. Run `/availability create` first.", [], []

        target_uids = self.get_remind_user_ids(guild.id)
        if not target_uids:
            return "No players are on the Availability DM List yet. Run `/availability list` to add players.", [], []

        week = self.data["weeks"][wk]
        responses = week.get("responses", {})
        responded_uids = {
            int(uid) for uid, r in responses.items()
            if r.get("unavailable") or r.get("days") or r.get("late_days")
        }

        missing_uids = [uid for uid in target_uids if uid not in responded_uids]
        if not missing_uids:
            return f"Everyone on your **{len(target_uids)}**-player list has already submitted availability for **{format_week_range(week['week_start'])}**!", [], []

        rng = format_week_range(week["week_start"])
        t_start, t_end, _ = get_club_hours_timestamps(week["week_start"])
        jump_url = f"https://discord.com/channels/{week['guild_id']}/{week['channel_id']}/{week['message_id']}"

        if mode == "initial":
            title = f"Weekly Availability Open · {rng}"
            desc = (
                "The new weekly availability calendar is live! Please select the days you can play so management can plan the lineups.\n\n"
                f"**Club Hours:** 8:00–11:00 PM EST (<t:{t_start}:t>–<t:{t_end}:t> your time)\n"
                "Tap **Set My Availability** below to choose full days or custom/late time ranges right here."
            )
            prefix = "Post-day DMs"
        else:
            title = f"Availability Reminder · {rng}"
            desc = (
                "Friendly reminder — we haven't received your availability for this week yet. "
                "Please fill it out so management can finalize the lineups.\n\n"
                f"**Club Hours:** 8:00–11:00 PM EST (<t:{t_start}:t>–<t:{t_end}:t> your time)\n"
                "Tap **Set My Availability** below to select your days right here."
            )
            prefix = "Reminder DMs"

        embed = discord.Embed(title=title, description=desc, color=GOLD_COLOR)
        if guild.icon:
            embed.set_author(name="NEXUS ROYALS FC", icon_url=guild.icon.url)

        sent_mentions: List[str] = []
        failed_mentions: List[str] = []

        for uid in missing_uids:
            user = guild.get_member(uid) or self.bot.get_user(uid)
            if user is None:
                try:
                    user = await self.bot.fetch_user(uid)
                except Exception:
                    failed_mentions.append(f"<@{uid}>")
                    continue
            if getattr(user, "bot", False):
                continue

            view = discord.ui.View(timeout=None)
            view.add_item(
                discord.ui.Button(
                    label="Set My Availability",
                    style=discord.ButtonStyle.primary,
                    custom_id=f"nrfc_avail_dm:{wk}",
                )
            )
            view.add_item(discord.ui.Button(label="View Calendar", style=discord.ButtonStyle.link, url=jump_url))
            try:
                await user.send(embed=embed, view=view)
                sent_mentions.append(f"<@{uid}>")
                await asyncio.sleep(0.35)
            except Exception:
                failed_mentions.append(f"<@{uid}>")

        lines = []
        if sent_mentions:
            lines.append(f"{prefix} sent (**{len(sent_mentions)}**): {', '.join(sent_mentions)}")
        if failed_mentions:
            lines.append(f"Could not DM (DMs disabled): {', '.join(failed_mentions)}")
        return "\n".join(lines), sent_mentions, failed_mentions

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component:
            return
        custom_id = (interaction.data or {}).get("custom_id", "")
        if custom_id == "nrfc_avail:history":
            vals = (interaction.data or {}).get("values") or []
            wk = vals[0] if vals else ""
            info = self.data["weeks"].get(wk)
            if not info:
                await interaction.response.send_message("That archived week is no longer available.", ephemeral=True)
                return
            guild = self.bot.get_guild(int(info["guild_id"]))
            embed = render_week_embed(
                info["week_start"],
                info.get("responses", {}),
                guild=guild,
                is_test=False,
                is_archive=True,
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        if not custom_id.startswith("nrfc_avail_dm:"):
            return
        week_key = custom_id.split(":", 1)[1]
        if week_key not in self.data["weeks"]:
            await interaction.response.send_message("That availability calendar is no longer active.", ephemeral=True)
            return
        await self.open_picker(interaction, week_key)

    # --- Automation Loop: Sunday 12 PM Auto-Post (+ Immediate DM) & 48-Hour Follow-Up DM ---
    @tasks.loop(minutes=5)
    async def weekly_automation_loop(self) -> None:
        now = datetime.now(CLUB_TZ)
        now_ts = int(time.time())

        guild_ids: Set[int] = {DEFAULT_GUILD_ID}
        for gid_str in self.data["config"].keys():
            try:
                guild_ids.add(int(gid_str))
            except ValueError:
                pass

        # 1. Sunday at/after 12:00 PM EST: Auto-post upcoming Mon-Sun sheet & immediately DM the 20-player list
        if now.weekday() == 6 and now.hour >= 12:
            next_monday = (now + timedelta(days=1)).strftime("%Y-%m-%d")
            for gid in guild_ids:
                if self.data["auto_posted"].get(str(gid)) == next_monday:
                    continue
                cfg = self.get_guild_cfg(gid)
                cid = cfg.get("channel_id")
                if not cid:
                    continue
                channel = self.bot.get_channel(int(cid))
                if channel is None:
                    try:
                        channel = await self.bot.fetch_channel(int(cid))
                    except Exception:
                        continue
                try:
                    wk, _ = await self.post_week_sheet(gid, channel, next_monday)
                    self.data["auto_posted"][str(gid)] = next_monday
                    self.save_data()
                    guild = self.bot.get_guild(gid)
                    if guild:
                        _, sent, _ = await self.send_availability_dms(guild, week_key=wk, mode="initial")
                        print(f"[Availability] Auto-posted {next_monday} and DM'd {len(sent)} players in {guild.name}", flush=True)
                except Exception as e:
                    print(f"[Availability] Auto-post failed for guild {gid}: {e}", flush=True)

        # 2. 48-Hour (2-Day) Non-Responder Follow-Up DM for any active posted week
        changed = False
        for wk, info in list(self.data["weeks"].items()):
            if info.get("reminded_2d"):
                continue
            posted_at = int(info.get("posted_at") or info.get("created_at") or 0)
            if not posted_at:
                continue
            # Fire once 48 hours have elapsed since posting, as long as week is still current (< 7 days old)
            elapsed = now_ts - posted_at
            if 48 * 3600 <= elapsed <= 6 * 86400:
                guild = self.bot.get_guild(int(info["guild_id"]))
                if guild:
                    try:
                        _, sent, _ = await self.send_availability_dms(guild, week_key=wk, mode="reminder")
                        info["reminded_2d"] = True
                        changed = True
                        print(f"[Availability] 2-day follow-up sent {len(sent)} DMs for {wk} in {guild.name}", flush=True)
                    except Exception as e:
                        print(f"[Availability] 2-day follow-up failed for {wk}: {e}", flush=True)

        # 3. Prune weeks older than 28 days
        cutoff = (now - timedelta(days=180)).strftime("%Y-%m-%d")
        old_keys = [wk for wk, info in self.data["weeks"].items() if info.get("week_start", "") < cutoff]
        if old_keys:
            for wk in old_keys:
                self.data["weeks"].pop(wk, None)
            changed = True

        if changed:
            self.save_data()

    @weekly_automation_loop.before_loop
    async def before_auto_loop(self) -> None:
        await self.bot.wait_until_ready()

    # --- Reusable Action Methods (for both /availability commands & /nrfc Dashboard) ---
    async def open_test_preview(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("Run this inside a server channel.", ephemeral=True)
            return
        week_start = get_week_monday().strftime("%Y-%m-%d")
        sandbox_view = SandboxTestCardView(week_start, interaction.guild, interaction.user)
        embed = render_week_embed(week_start, sandbox_view.sample_responses, interaction.guild, is_test=True)
        await interaction.response.send_message(
            content="Private preview — tap **Set My Availability** and **Add Note** to test the comment modal:",
            embed=embed,
            view=sandbox_view,
            ephemeral=True,
        )

    async def open_quick_glance(self, interaction: discord.Interaction, choice_val: str = "today") -> None:
        week_key = self.latest_week_key(interaction.guild_id)
        if not week_key:
            await interaction.response.send_message(
                "No live weekly availability calendar posted yet. Run `/availability test` to preview or `/availability create` to post.",
                ephemeral=True,
            )
            return

        week = self.data["weeks"][week_key]
        days_info = get_week_dates(week["week_start"])
        isos = [d[0] for d in days_info]
        now_est = datetime.now(CLUB_TZ)

        if choice_val == "today":
            target_iso = now_est.strftime("%Y-%m-%d")
        elif choice_val == "tomorrow":
            target_iso = (now_est + timedelta(days=1)).strftime("%Y-%m-%d")
        else:
            idx = int(choice_val)
            target_iso = isos[idx] if 0 <= idx < len(isos) else isos[0]

        if target_iso not in isos:
            target_iso = isos[0]

        view = QuickGlanceDayView(self, week_key, target_iso, interaction.guild)
        await interaction.response.send_message(embed=view.build_embed(), view=view, ephemeral=True)

    async def open_reminder_list_manager(self, interaction: discord.Interaction) -> None:
        if not interaction.guild:
            await interaction.response.send_message("Run this inside the server.", ephemeral=True)
            return
        view = ReminderListManagerView(self, interaction.guild)
        await interaction.response.send_message(embed=view.build_embed(), view=view, ephemeral=True)

    async def build_status_text(self, guild: discord.Guild) -> str:
        cfg = self.get_guild_cfg(guild.id)
        cid = cfg.get("channel_id")
        target_uids = self.get_remind_user_ids(guild.id)
        week_key = self.latest_week_key(guild.id)

        lines = [
            f"**Auto-Post:** Every Sunday 12:00 PM EST → {f'<#{cid}>' if cid else 'Not set'} *(DMs list immediately)*",
            f"**Auto-Follow-Up:** 2 days (48h) after posting → non-responders from your **{len(target_uids)}**-player list",
        ]

        if week_key:
            week = self.data["weeks"][week_key]
            responses = week.get("responses", {})
            responded_uids = {
                int(uid) for uid, r in responses.items()
                if r.get("unavailable") or r.get("days") or r.get("late_days")
            }
            posted_at = int(week.get("posted_at") or week.get("created_at") or 0)
            followup_ts = posted_at + 48 * 3600 if posted_at else 0
            followup_status = "Sent" if week.get("reminded_2d") else (f"Scheduled <t:{followup_ts}:R>" if followup_ts else "Pending")

            lines.append(f"**Active Week:** {format_week_range(week['week_start'])} (`{len(responded_uids)}` responded · 2-day reminder: {followup_status})")
            missing = [f"<@{uid}>" for uid in target_uids if uid not in responded_uids]
            lines.append(f"**Waiting On ({len(missing)}):** {', '.join(missing) if missing else 'Everyone responded!'}")
        else:
            lines.append("**Active Week:** None yet (run `/availability create`)")
        return "\n".join(lines)

    # --- Slash Commands: /availability ... ---
    @avail_group.command(name="test", description="Preview the weekly availability card & time-range dropdown privately")
    async def avail_test(self, interaction: discord.Interaction):
        await self.open_test_preview(interaction)

    @avail_group.command(name="check", description="Private quick-glance of available players (+ Build Lineup shortcut)")
    @app_commands.describe(day="Pick a day to inspect (defaults to Today in EST)")
    @app_commands.choices(
        day=[
            app_commands.Choice(name="Today (EST)", value="today"),
            app_commands.Choice(name="Tomorrow (EST)", value="tomorrow"),
            app_commands.Choice(name="Monday", value="0"),
            app_commands.Choice(name="Tuesday", value="1"),
            app_commands.Choice(name="Wednesday", value="2"),
            app_commands.Choice(name="Thursday", value="3"),
            app_commands.Choice(name="Friday", value="4"),
            app_commands.Choice(name="Saturday", value="5"),
            app_commands.Choice(name="Sunday", value="6"),
        ]
    )
    async def avail_check(self, interaction: discord.Interaction, day: app_commands.Choice[str] = None):
        await self.open_quick_glance(interaction, day.value if day else "today")

    @avail_group.command(name="create", description="Post a live weekly availability sheet now & DM your player list")
    @app_commands.describe(
        week="Which Monday–Sunday week to post",
        channel="Channel to post in (defaults to #weekly-availability)",
    )
    @app_commands.choices(
        week=[
            app_commands.Choice(name="This Week (Mon–Sun)", value="this"),
            app_commands.Choice(name="Next Week (Mon–Sun)", value="next"),
        ]
    )
    async def avail_create(
        self,
        interaction: discord.Interaction,
        week: app_commands.Choice[str] = None,
        channel: Optional[discord.TextChannel] = None,
    ):
        await interaction.response.defer(ephemeral=True)
        is_next = (week.value == "next") if week else False
        week_start_str = get_week_monday(next_week=is_next).strftime("%Y-%m-%d")

        cfg = self.get_guild_cfg(interaction.guild_id)
        target_channel = channel
        if target_channel is None and cfg.get("channel_id"):
            target_channel = interaction.guild.get_channel(int(cfg["channel_id"]))
        if target_channel is None:
            target_channel = interaction.channel

        cfg["channel_id"] = target_channel.id
        self.save_data()

        wk, msg = await self.post_week_sheet(interaction.guild_id, target_channel, week_start_str)
        dm_report, _, _ = await self.send_availability_dms(interaction.guild, week_key=wk, mode="initial")
        await interaction.followup.send(
            f"Posted **Weekly Availability ({format_week_range(week_start_str)})** in {target_channel.mention}.\n"
            f"{msg.jump_url}\n\n{dm_report}\n"
            "*(Non-responders will automatically receive a follow-up DM in 2 days.)*",
            ephemeral=True,
        )

    @avail_group.command(name="list", description="View or edit the exact players who receive availability DMs")
    async def avail_list(self, interaction: discord.Interaction):
        await self.open_reminder_list_manager(interaction)

    @avail_group.command(name="remind", description="DM only players on your list who haven't submitted availability yet")
    async def avail_remind(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        report, _, _ = await self.send_availability_dms(interaction.guild, mode="reminder")
        await interaction.followup.send(report, ephemeral=True)

    @avail_group.command(name="status", description="Check auto-post schedule, 2-day reminder countdown, and non-responders")
    async def avail_status(self, interaction: discord.Interaction):
        txt = await self.build_status_text(interaction.guild)
        await interaction.response.send_message(txt, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(AvailabilityCog(bot))
