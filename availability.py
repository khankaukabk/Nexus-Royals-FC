import json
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
DEFAULT_AVAIL_CHANNEL_ID = 1542646321817587852  # #📋│teamsheet-rsvp

DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DAY_UPPER = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


# ==============================================================================
# DATE & EMBED HELPERS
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
        iso = dt.strftime("%Y-%m-%d")
        heading = f"{DAY_UPPER[i]} {dt.strftime('%b')} {dt.day}"
        short = DAY_SHORT[i]
        out.append((iso, heading, short))
    return out


def format_week_range(week_start_str: str) -> str:
    start = datetime.strptime(week_start_str, "%Y-%m-%d").replace(tzinfo=CLUB_TZ)
    end = start + timedelta(days=6)
    return f"{start.strftime('%b')} {start.day} – {end.strftime('%b')} {end.day}"


def get_club_hours_timestamps(week_start_str: str) -> Tuple[int, int]:
    start = datetime.strptime(week_start_str, "%Y-%m-%d").replace(tzinfo=CLUB_TZ)
    t_start = start.replace(hour=20, minute=0, second=0, microsecond=0)
    t_end = start.replace(hour=23, minute=0, second=0, microsecond=0)
    return int(t_start.timestamp()), int(t_end.timestamp())


def render_week_embed(
    week_start: str,
    responses: Dict[str, dict],
    guild: Optional[discord.Guild] = None,
    is_test: bool = False,
) -> discord.Embed:
    rng = format_week_range(week_start)
    t_start, t_end = get_club_hours_timestamps(week_start)
    days_info = get_week_dates(week_start)

    lines: List[str] = [
        f"Club hours: **8:00 PM – 11:00 PM EST** (<t:{t_start}:t> – <t:{t_end}:t> your time)",
        "Tap **Set My Availability** below — lineups build from everyone's answers.",
        "",
    ]

    for iso, heading, _ in days_info:
        players = [
            r["name"]
            for r in responses.values()
            if not r.get("unavailable") and iso in r.get("days", [])
        ]
        players.sort(key=lambda s: s.lower())
        lines.append(f"**{heading}** — `{len(players)}`")
        lines.append(" · ".join(players) if players else "*No players yet*")
        lines.append("")

    unavail_names = sorted(
        [r["name"] for r in responses.values() if r.get("unavailable")],
        key=lambda s: s.lower(),
    )
    if unavail_names:
        lines.append(f"**Not Available This Week ({len(unavail_names)}):** {', '.join(unavail_names)}")

    title_prefix = "Preview · Weekly Availability" if is_test else "Weekly Availability"
    embed = discord.Embed(
        title=f"{title_prefix} · {rng}",
        description="\n".join(lines).strip(),
        color=GOLD_COLOR,
    )
    if guild and guild.icon:
        embed.set_author(name="NEXUS ROYALS FC", icon_url=guild.icon.url)
    else:
        embed.set_author(name="NEXUS ROYALS FC")

    total_responded = sum(1 for r in responses.values() if r.get("unavailable") or r.get("days"))
    footer_note = "Test Preview (Only you can see this)" if is_test else f"Responses submitted: {total_responded}  •  Updates live"
    embed.set_footer(text=footer_note)
    return embed


# ==============================================================================
# QUICK-GLANCE EPHEMERAL DAY SWITCHER (/availability check)
# ==============================================================================

class QuickGlanceDayView(discord.ui.View):
    def __init__(self, cog: "AvailabilityCog", week_key: str, selected_iso: str, guild: Optional[discord.Guild]):
        super().__init__(timeout=600)
        self.cog = cog
        self.week_key = week_key
        self.selected_iso = selected_iso
        self.guild = guild
        self._build_select()

    def build_embed(self) -> discord.Embed:
        week = self.cog.data["weeks"].get(self.week_key, {})
        week_start = week.get("week_start", get_week_monday().strftime("%Y-%m-%d"))
        days_info = get_week_dates(week_start)
        responses: Dict[str, dict] = week.get("responses", {})

        heading = next((h for iso, h, _ in days_info if iso == self.selected_iso), self.selected_iso)
        t_start, t_end = get_club_hours_timestamps(self.selected_iso)

        avail_entries: List[str] = []
        for uid_str, r in sorted(responses.items(), key=lambda kv: kv[1].get("name", "").lower()):
            if not r.get("unavailable") and self.selected_iso in r.get("days", []):
                avail_entries.append(f"• **{r['name']}** (<@{uid_str}>)")

        unavail_names = sorted(
            [r["name"] for r in responses.values() if r.get("unavailable")],
            key=lambda s: s.lower(),
        )

        desc_lines = [
            f"Window: **8:00 PM – 11:00 PM EST** (<t:{t_start}:t> – <t:{t_end}:t> your time)",
            "",
            f"**Available Players ({len(avail_entries)})**",
            "\n".join(avail_entries) if avail_entries else "*No one has marked available for this day yet.*",
        ]

        if unavail_names:
            desc_lines.extend(["", f"**Out All Week ({len(unavail_names)}):** {', '.join(unavail_names)}"])

        # Also check non-responders if reminder role is configured
        if self.guild:
            cfg = self.cog.get_guild_cfg(self.guild.id)
            rid = cfg.get("remind_role_id")
            if rid:
                role = self.guild.get_role(int(rid))
                if role:
                    responded_uids = {int(u) for u, r in responses.items() if r.get("unavailable") or r.get("days")}
                    missing = [m.display_name for m in role.members if not m.bot and m.id not in responded_uids]
                    if missing:
                        desc_lines.extend(["", f"**No Response Yet ({len(missing)}):** {', '.join(missing[:20])}"])

        embed = discord.Embed(
            title=f"Quick Glance · {heading}",
            description="\n".join(desc_lines),
            color=GOLD_COLOR,
        )
        embed.set_footer(text="Use the dropdown below to switch days")
        return embed

    def _build_select(self) -> None:
        self.clear_items()
        week = self.cog.data["weeks"].get(self.week_key, {})
        week_start = week.get("week_start", get_week_monday().strftime("%Y-%m-%d"))
        days_info = get_week_dates(week_start)
        responses: Dict[str, dict] = week.get("responses", {})
        today_iso = datetime.now(CLUB_TZ).strftime("%Y-%m-%d")

        opts: List[discord.SelectOption] = []
        for iso, heading, _ in days_info:
            cnt = sum(1 for r in responses.values() if not r.get("unavailable") and iso in r.get("days", []))
            prefix = "Today · " if iso == today_iso else ""
            opts.append(
                discord.SelectOption(
                    label=f"{prefix}{heading} — {cnt} available",
                    value=iso,
                    default=(iso == self.selected_iso),
                )
            )

        sel = discord.ui.Select(placeholder="Switch Day...", options=opts, row=0)
        sel.callback = self._on_switch
        self.add_item(sel)

    async def _on_switch(self, interaction: discord.Interaction):
        self.selected_iso = interaction.data["values"][0]
        self._build_select()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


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
            "1": {"name": "Zerox | DM", "days": days[:6], "unavailable": False},
            "2": {"name": "Psephyr", "days": days, "unavailable": False},
            "3": {"name": "Tortuga | ST", "days": [days[0], days[1], days[3], days[6]], "unavailable": False},
            "4": {"name": "Solly | CB", "days": days[:5], "unavailable": False},
            "5": {"name": "Chaser | GK", "days": [days[1], days[2], days[4], days[6]], "unavailable": False},
            str(tester.id): {"name": tester.display_name, "days": [days[1], days[3]], "unavailable": False},
        }

    @discord.ui.button(label="Set My Availability", style=discord.ButtonStyle.primary)
    async def test_open_picker(self, interaction: discord.Interaction, button: discord.ui.Button):
        picker = SandboxPickerView(self, interaction.user)
        await interaction.response.edit_message(
            content=picker.build_content(),
            embed=None,
            view=picker,
        )


class SandboxPickerView(discord.ui.View):
    def __init__(self, parent_card: SandboxTestCardView, user: discord.abc.User):
        super().__init__(timeout=600)
        self.parent_card = parent_card
        self.user = user
        self.days_info = get_week_dates(parent_card.week_start)
        self.all_isos = [d[0] for d in self.days_info]
        existing = parent_card.sample_responses.get(str(user.id), {})
        self.selected: Set[str] = set(existing.get("days", []))
        self.unavailable: bool = bool(existing.get("unavailable", False))
        self._build_items()

    def build_content(self) -> str:
        t_start, t_end = get_club_hours_timestamps(self.parent_card.week_start)
        rng = format_week_range(self.parent_card.week_start)
        if self.unavailable:
            status = "Selected: **Not available this week**"
        elif self.selected:
            chosen = [short for iso, _, short in self.days_info if iso in self.selected]
            status = f"Selected (**{len(chosen)}/7**): **{', '.join(chosen)}**"
        else:
            status = "Selected: *None yet — tap the days you can play*"

        return (
            f"**Preview · Set Your Availability ({rng})**\n"
            f"Club hours: **8:00 PM – 11:00 PM EST** (<t:{t_start}:t> – <t:{t_end}:t> your time)\n"
            f"{status}\n"
            "Tap days to toggle, then hit **Done** to return to the preview card."
        )

    def _build_items(self) -> None:
        self.clear_items()
        for idx in range(5):
            iso, _, short = self.days_info[idx]
            btn = discord.ui.Button(
                label=short,
                style=discord.ButtonStyle.success if iso in self.selected else discord.ButtonStyle.secondary,
                row=0,
            )
            btn.callback = self._make_cb(iso)
            self.add_item(btn)

        for idx in (5, 6):
            iso, _, short = self.days_info[idx]
            btn = discord.ui.Button(
                label=short,
                style=discord.ButtonStyle.success if iso in self.selected else discord.ButtonStyle.secondary,
                row=1,
            )
            btn.callback = self._make_cb(iso)
            self.add_item(btn)

        btn_all = discord.ui.Button(
            label="All Week",
            style=discord.ButtonStyle.primary if len(self.selected) == 7 else discord.ButtonStyle.secondary,
            row=1,
        )
        btn_all.callback = self._on_all
        self.add_item(btn_all)

        btn_unavail = discord.ui.Button(
            label="Not Available",
            style=discord.ButtonStyle.danger if self.unavailable else discord.ButtonStyle.secondary,
            row=2,
        )
        btn_unavail.callback = self._on_unavail
        self.add_item(btn_unavail)

        btn_done = discord.ui.Button(label="Done", style=discord.ButtonStyle.primary, row=2)
        btn_done.callback = self._on_done
        self.add_item(btn_done)

    def _make_cb(self, iso: str):
        async def _cb(interaction: discord.Interaction):
            self.unavailable = False
            if iso in self.selected:
                self.selected.remove(iso)
            else:
                self.selected.add(iso)
            self._build_items()
            await interaction.response.edit_message(content=self.build_content(), view=self)
        return _cb

    async def _on_all(self, interaction: discord.Interaction):
        self.unavailable = False
        if len(self.selected) == 7:
            self.selected.clear()
        else:
            self.selected = set(self.all_isos)
        self._build_items()
        await interaction.response.edit_message(content=self.build_content(), view=self)

    async def _on_unavail(self, interaction: discord.Interaction):
        self.selected.clear()
        self.unavailable = True
        self._build_items()
        await interaction.response.edit_message(content=self.build_content(), view=self)

    async def _on_done(self, interaction: discord.Interaction):
        ordered = [iso for iso in self.all_isos if iso in self.selected]
        self.parent_card.sample_responses[str(self.user.id)] = {
            "name": self.user.display_name,
            "days": ordered,
            "unavailable": self.unavailable,
        }
        embed = render_week_embed(
            self.parent_card.week_start,
            self.parent_card.sample_responses,
            self.parent_card.guild,
            is_test=True,
        )
        await interaction.response.edit_message(
            content="Preview updated! Check how it looks on mobile & desktop:",
            embed=embed,
            view=self.parent_card,
        )


# ==============================================================================
# LIVE PUBLIC CARD VIEW & EPHEMERAL PICKER
# ==============================================================================

class AvailabilityPublicView(discord.ui.View):
    def __init__(self, cog: "AvailabilityCog"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Set My Availability",
        style=discord.ButtonStyle.primary,
        custom_id="nrfc_avail:open",
    )
    async def open_picker_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        week_key = self.cog.find_week_by_message(interaction.message.id)
        if not week_key:
            await interaction.response.send_message("This availability sheet is no longer active.", ephemeral=True)
            return
        await self.cog.open_picker(interaction, week_key)


class AvailabilityPickerView(discord.ui.View):
    def __init__(self, cog: "AvailabilityCog", week_key: str, user_id: int):
        super().__init__(timeout=600)
        self.cog = cog
        self.week_key = week_key
        self.user_id = user_id

        week = self.cog.data["weeks"][week_key]
        self.week_start = week["week_start"]
        self.days_info = get_week_dates(self.week_start)
        self.all_isos = [d[0] for d in self.days_info]

        existing = week.get("responses", {}).get(str(user_id), {})
        self.selected: Set[str] = set(existing.get("days", []))
        self.unavailable: bool = bool(existing.get("unavailable", False))
        self._build_items()

    def build_content(self) -> str:
        t_start, t_end = get_club_hours_timestamps(self.week_start)
        rng = format_week_range(self.week_start)
        if self.unavailable:
            status = "Selected: **Not available this week**"
        elif self.selected:
            chosen = [short for iso, _, short in self.days_info if iso in self.selected]
            status = f"Selected (**{len(chosen)}/7**): **{', '.join(chosen)}**"
        else:
            status = "Selected: *None yet — tap the days you can play*"

        return (
            f"**Set Your Availability ({rng})**\n"
            f"Club hours: **8:00 PM – 11:00 PM EST** (<t:{t_start}:t> – <t:{t_end}:t> your time)\n"
            f"{status}\n"
            "Tap days to toggle, then hit **Done**."
        )

    def _build_items(self) -> None:
        self.clear_items()

        for idx in range(5):
            iso, _, short = self.days_info[idx]
            btn = discord.ui.Button(
                label=short,
                style=discord.ButtonStyle.success if iso in self.selected else discord.ButtonStyle.secondary,
                row=0,
            )
            btn.callback = self._make_day_cb(iso)
            self.add_item(btn)

        for idx in (5, 6):
            iso, _, short = self.days_info[idx]
            btn = discord.ui.Button(
                label=short,
                style=discord.ButtonStyle.success if iso in self.selected else discord.ButtonStyle.secondary,
                row=1,
            )
            btn.callback = self._make_day_cb(iso)
            self.add_item(btn)

        btn_all = discord.ui.Button(
            label="All Week",
            style=discord.ButtonStyle.primary if len(self.selected) == 7 else discord.ButtonStyle.secondary,
            row=1,
        )
        btn_all.callback = self._on_all_week
        self.add_item(btn_all)

        btn_unavail = discord.ui.Button(
            label="Not Available",
            style=discord.ButtonStyle.danger if self.unavailable else discord.ButtonStyle.secondary,
            row=2,
        )
        btn_unavail.callback = self._on_unavailable
        self.add_item(btn_unavail)

        btn_done = discord.ui.Button(label="Done", style=discord.ButtonStyle.primary, row=2)
        btn_done.callback = self._on_done
        self.add_item(btn_done)

    def _make_day_cb(self, iso: str):
        async def _cb(interaction: discord.Interaction):
            self.unavailable = False
            if iso in self.selected:
                self.selected.remove(iso)
            else:
                self.selected.add(iso)
            self._build_items()
            await interaction.response.edit_message(content=self.build_content(), view=self)
        return _cb

    async def _on_all_week(self, interaction: discord.Interaction):
        self.unavailable = False
        if len(self.selected) == 7:
            self.selected.clear()
        else:
            self.selected = set(self.all_isos)
        self._build_items()
        await interaction.response.edit_message(content=self.build_content(), view=self)

    async def _on_unavailable(self, interaction: discord.Interaction):
        self.selected.clear()
        self.unavailable = True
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

        ordered_days = [iso for iso in self.all_isos if iso in self.selected]
        week.setdefault("responses", {})[str(self.user_id)] = {
            "name": display_name,
            "days": ordered_days,
            "unavailable": self.unavailable,
            "updated_at": int(time.time()),
        }
        self.cog.save_data()
        await self.cog.refresh_week_message(self.week_key)

        if self.unavailable:
            summary = "Saved! Marked as **Not available this week**."
        elif ordered_days:
            chosen = [short for iso, _, short in self.days_info if iso in self.selected]
            summary = f"Saved! Your availability: **{', '.join(chosen)}**."
        else:
            summary = "Saved! Your availability has been cleared."

        await interaction.edit_original_response(content=summary, view=None)


# ==============================================================================
# MAIN AVAILABILITY COG
# ==============================================================================

class AvailabilityCog(commands.Cog):
    avail_group = app_commands.Group(
        name="availability",
        description="Manage weekly player availability sheets, previews, and quick-glance checks",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.data: dict = {"config": {}, "weeks": {}, "auto_posted": {}}
        self.load_data()

        self.bot.add_view(AvailabilityPublicView(self))
        self.weekly_auto_post_loop.start()

    def cog_unload(self) -> None:
        self.weekly_auto_post_loop.cancel()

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
        return cfg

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

    def build_public_embed(self, week_key: str) -> discord.Embed:
        week = self.data["weeks"][week_key]
        guild = self.bot.get_guild(int(week["guild_id"]))
        return render_week_embed(
            week["week_start"],
            week.get("responses", {}),
            guild=guild,
            is_test=False,
        )

    async def post_week_sheet(
        self,
        guild_id: int,
        channel: discord.abc.Messageable,
        week_start_str: str,
    ) -> Tuple[str, discord.Message]:
        week_key = f"{guild_id}:{week_start_str}"
        existing_responses = self.data["weeks"].get(week_key, {}).get("responses", {})

        self.data["weeks"][week_key] = {
            "guild_id": guild_id,
            "channel_id": channel.id,
            "message_id": 0,
            "week_start": week_start_str,
            "created_at": int(time.time()),
            "responses": existing_responses,
        }

        embed = self.build_public_embed(week_key)
        msg = await channel.send(embed=embed, view=AvailabilityPublicView(self))
        self.data["weeks"][week_key]["message_id"] = msg.id
        self.save_data()
        return week_key, msg

    async def refresh_week_message(self, week_key: str) -> None:
        week = self.data["weeks"].get(week_key)
        if not week:
            return
        channel = self.bot.get_channel(int(week["channel_id"]))
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(int(week["channel_id"]))
            except Exception:
                return
        try:
            msg = await channel.fetch_message(int(week["message_id"]))
            await msg.edit(embed=self.build_public_embed(week_key), view=AvailabilityPublicView(self))
        except Exception:
            pass

    async def open_picker(self, interaction: discord.Interaction, week_key: str) -> None:
        view = AvailabilityPickerView(self, week_key, interaction.user.id)
        await interaction.response.send_message(content=view.build_content(), view=view, ephemeral=True)

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component:
            return
        custom_id = (interaction.data or {}).get("custom_id", "")
        if not custom_id.startswith("nrfc_avail_dm:"):
            return
        week_key = custom_id.split(":", 1)[1]
        if week_key not in self.data["weeks"]:
            await interaction.response.send_message("That availability sheet is no longer active.", ephemeral=True)
            return
        await self.open_picker(interaction, week_key)

    # --- Auto-Post Every Sunday at 12:00 PM EST ---
    @tasks.loop(minutes=5)
    async def weekly_auto_post_loop(self) -> None:
        now = datetime.now(CLUB_TZ)
        if now.weekday() != 6 or now.hour < 12:
            return

        next_monday = (now + timedelta(days=1)).strftime("%Y-%m-%d")
        guild_ids: Set[int] = {DEFAULT_GUILD_ID}
        for gid_str in self.data["config"].keys():
            try:
                guild_ids.add(int(gid_str))
            except ValueError:
                pass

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
                await self.post_week_sheet(gid, channel, next_monday)
                self.data["auto_posted"][str(gid)] = next_monday
                self.save_data()
            except Exception as e:
                print(f"[Availability] Auto-post failed for guild {gid}: {e}", flush=True)

        cutoff = (now - timedelta(days=28)).strftime("%Y-%m-%d")
        old_keys = [wk for wk, info in self.data["weeks"].items() if info.get("week_start", "") < cutoff]
        if old_keys:
            for wk in old_keys:
                self.data["weeks"].pop(wk, None)
            self.save_data()

    @weekly_auto_post_loop.before_loop
    async def before_auto_post(self) -> None:
        await self.bot.wait_until_ready()

    # --- Slash Commands ---

    @avail_group.command(name="test", description="Preview the weekly availability card & toggle buttons privately (mobile & PC test)")
    async def avail_test(self, interaction: discord.Interaction):
        if not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("Run this inside a server channel.", ephemeral=True)
            return
        week_start = get_week_monday().strftime("%Y-%m-%d")
        sandbox_view = SandboxTestCardView(week_start, interaction.guild, interaction.user)
        embed = render_week_embed(week_start, sandbox_view.sample_responses, interaction.guild, is_test=True)
        await interaction.response.send_message(
            content="Private interactive preview — tap **Set My Availability** below to test the day buttons:",
            embed=embed,
            view=sandbox_view,
            ephemeral=True,
        )

    @avail_group.command(name="check", description="Quick hidden glance of everyone available on a selected day")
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
        week_key = self.latest_week_key(interaction.guild_id)
        if not week_key:
            await interaction.response.send_message(
                "No live weekly availability sheet posted yet. Run `/availability test` to preview or `/availability create` to post.",
                ephemeral=True,
            )
            return

        week = self.data["weeks"][week_key]
        days_info = get_week_dates(week["week_start"])
        isos = [d[0] for d in days_info]
        now_est = datetime.now(CLUB_TZ)
        choice_val = day.value if day else "today"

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

    @avail_group.command(name="create", description="Post a live weekly availability sheet now")
    @app_commands.describe(
        week="Which Monday–Sunday week to post",
        channel="Channel to post in (defaults to #teamsheet-rsvp)",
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
        if target_channel is None:
            default_cid = cfg.get("channel_id")
            if default_cid:
                target_channel = interaction.guild.get_channel(int(default_cid))
        if target_channel is None:
            target_channel = interaction.channel

        cfg["channel_id"] = target_channel.id
        self.save_data()

        _, msg = await self.post_week_sheet(interaction.guild_id, target_channel, week_start_str)
        await interaction.followup.send(
            f"Posted **Weekly Availability ({format_week_range(week_start_str)})** in {target_channel.mention}.\n{msg.jump_url}",
            ephemeral=True,
        )

    @avail_group.command(name="role", description="Set the role used for non-responder availability reminder DMs")
    @app_commands.describe(role="Role whose members receive availability reminders if they haven't responded")
    async def avail_role(self, interaction: discord.Interaction, role: discord.Role):
        cfg = self.get_guild_cfg(interaction.guild_id)
        cfg["remind_role_id"] = role.id
        self.save_data()

        if self.bot.intents.members and not interaction.guild.chunked:
            try:
                await interaction.guild.chunk(cache=True)
            except Exception:
                pass
        count = sum(1 for m in role.members if not m.bot)
        await interaction.response.send_message(
            f"Saved {role.mention} (**{count}** members) for `/availability remind` non-responder DMs.",
            ephemeral=True,
        )

    @avail_group.command(name="remind", description="DM only players in the configured role who haven't submitted availability yet")
    async def avail_remind(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        cfg = self.get_guild_cfg(interaction.guild_id)
        role_id = cfg.get("remind_role_id")
        if not role_id:
            await interaction.followup.send("No reminder role is set yet. Run `/availability role @Role` first.", ephemeral=True)
            return

        week_key = self.latest_week_key(interaction.guild_id)
        if not week_key:
            await interaction.followup.send("No active weekly availability sheet found. Run `/availability create` first.", ephemeral=True)
            return

        role = interaction.guild.get_role(int(role_id))
        if not role:
            await interaction.followup.send("The configured reminder role was deleted. Set a new one with `/availability role @Role`.", ephemeral=True)
            return

        if self.bot.intents.members and not interaction.guild.chunked:
            try:
                await interaction.guild.chunk(cache=True)
            except Exception:
                pass

        week = self.data["weeks"][week_key]
        responses = week.get("responses", {})
        responded_uids = {int(uid) for uid, r in responses.items() if r.get("unavailable") or r.get("days")}

        missing_members = [m for m in role.members if not m.bot and m.id not in responded_uids]
        if not missing_members:
            await interaction.followup.send(
                f"Everyone in {role.mention} has already submitted their availability for **{format_week_range(week['week_start'])}**!",
                ephemeral=True,
            )
            return

        rng = format_week_range(week["week_start"])
        t_start, t_end = get_club_hours_timestamps(week["week_start"])
        jump_url = f"https://discord.com/channels/{week['guild_id']}/{week['channel_id']}/{week['message_id']}"

        embed = discord.Embed(
            title=f"Weekly Availability Reminder · {rng}",
            description=(
                "Please submit your availability for this week so management can build the matchday lineups.\n\n"
                f"**Club Hours:** 8:00 PM – 11:00 PM EST (<t:{t_start}:t> – <t:{t_end}:t> your time)\n"
                "Tap **Set My Availability** below to select your days right here."
            ),
            color=GOLD_COLOR,
        )
        if interaction.guild.icon:
            embed.set_author(name="NEXUS ROYALS FC", icon_url=interaction.guild.icon.url)

        sent_mentions: List[str] = []
        failed_mentions: List[str] = []

        for member in missing_members:
            view = discord.ui.View(timeout=None)
            view.add_item(
                discord.ui.Button(
                    label="Set My Availability",
                    style=discord.ButtonStyle.primary,
                    custom_id=f"nrfc_avail_dm:{week_key}",
                )
            )
            view.add_item(discord.ui.Button(label="View Sheet", style=discord.ButtonStyle.link, url=jump_url))
            try:
                await member.send(embed=embed, view=view)
                sent_mentions.append(member.mention)
            except Exception:
                failed_mentions.append(member.mention)

        lines = []
        if sent_mentions:
            lines.append(f"Reminder DMs sent (**{len(sent_mentions)}**): {', '.join(sent_mentions)}")
        if failed_mentions:
            lines.append(f"Could not DM (DMs disabled): {', '.join(failed_mentions)}")
        await interaction.followup.send("\n".join(lines), ephemeral=True)

    @avail_group.command(name="status", description="Check auto-post channel, reminder role, and non-responders")
    async def avail_status(self, interaction: discord.Interaction):
        cfg = self.get_guild_cfg(interaction.guild_id)
        cid = cfg.get("channel_id")
        rid = cfg.get("remind_role_id")
        week_key = self.latest_week_key(interaction.guild_id)

        lines = [
            f"**Auto-Post Schedule:** Every Sunday at 12:00 PM EST → {f'<#{cid}>' if cid else 'Not set'}",
            f"**Reminder Role:** {f'<@&{rid}>' if rid else 'Not set (run `/availability role`)'}",
        ]

        if week_key:
            week = self.data["weeks"][week_key]
            responses = week.get("responses", {})
            responded_uids = {int(uid) for uid, r in responses.items() if r.get("unavailable") or r.get("days")}
            lines.append(f"**Active Week:** {format_week_range(week['week_start'])} (`{len(responded_uids)}` responded)")
            if rid:
                role = interaction.guild.get_role(int(rid))
                if role:
                    if self.bot.intents.members and not interaction.guild.chunked:
                        try:
                            await interaction.guild.chunk(cache=True)
                        except Exception:
                            pass
                    missing = [m.mention for m in role.members if not m.bot and m.id not in responded_uids]
                    lines.append(f"**Waiting On ({len(missing)}):** {', '.join(missing) if missing else 'Everyone responded!'}")
        else:
            lines.append("**Active Week:** None yet (run `/availability create`)")

        await interaction.response.send_message("\n".join(lines), ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(AvailabilityCog(bot))
    for guild in bot.guilds:
        try:
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            names = [c.name for c in synced]
            print(f"[NRFC] Synced {len(synced)} commands to {guild.name}: {names}", flush=True)
        except Exception as e:
            print(f"[NRFC] Guild sync failed for {guild.name}: {e}", flush=True)
