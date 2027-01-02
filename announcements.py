import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

from leaguerules import get_league_profile

ROYAL_GOLD = 0xC9A227
EST_TZ = ZoneInfo("America/New_York")

SCHEDULE_DATA_FILE = Path("schedule_data.json")
ANNOUNCE_CONFIG_FILE = Path(".announce_config.json")
DEFAULT_AVAILABILITY_CHANNEL_ID = 1542646321817587852
STARTER_SCHEDULE_THREAD_ID = 1584821661759176837

DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_ABBR = {
    "Monday": "MON",
    "Tuesday": "TUE",
    "Wednesday": "WED",
    "Thursday": "THU",
    "Friday": "FRI",
    "Saturday": "SAT",
    "Sunday": "SUN",
}

ANNOUNCE_CHANNEL_KEYWORDS = ("announcement", "announcements", "matchday-announce")
MAIN_CHANNEL_KEYWORDS = ("club-chat", "main-chat", "general")
STREAMS_CHANNEL_KEYWORDS = ("live-streams", "streams")


def _is_admin(user: discord.abc.User) -> bool:
    if not isinstance(user, discord.Member):
        return False
    perms = user.guild_permissions
    return perms.administrator or perms.manage_guild


def _find_comp_role_mention(guild: Optional[discord.Guild]) -> str:
    if not guild:
        return "**@Comp**"
    for target in ("comp", "comp player", "comp players", "competitive"):
        for role in guild.roles:
            if role.name.strip().lower() == target:
                return role.mention
    for kw in ("comp player", "competitive", "comp"):
        for role in guild.roles:
            rname = role.name.strip().lower()
            if rname.startswith(kw) or f" {kw}" in rname:
                return role.mention
    return "**@Comp**"


def _find_channel_by_keywords(
    guild: Optional[discord.Guild], keywords: tuple[str, ...]
) -> Optional[discord.TextChannel]:
    if not guild:
        return None
    for kw in keywords:
        for ch in guild.text_channels:
            if kw in ch.name.lower():
                perms = ch.permissions_for(guild.me)
                if perms.send_messages and perms.embed_links:
                    return ch
    return None


def _load_schedule_guild(guild_id: int) -> Optional[Dict[str, Any]]:
    if not SCHEDULE_DATA_FILE.exists():
        return None
    try:
        data = json.loads(SCHEDULE_DATA_FILE.read_text(encoding="utf-8"))
        return (data.get("guilds") or {}).get(str(guild_id))
    except Exception:
        return None


def _find_active_league_meta(sched_cfg: Dict[str, Any], league_name: str) -> Optional[Dict[str, Any]]:
    target = (league_name or "").strip().lower()
    for lg in sched_cfg.get("active_leagues", []):
        if (lg.get("name") or "").strip().lower() == target:
            return lg
    return None


def _default_intro(
    day_name: str,
    league_name: str,
    event_type: str,
    matches: List[Dict[str, Any]],
    prize: str,
    standing: str,
) -> str:
    real_opps = [
        m.get("opponent", "TBD")
        for m in matches
        if (m.get("home_away") or "").strip().lower() != "ff"
    ]
    prize_bit = f" with **{prize}** on the line" if prize else ""
    standing_bit = f" (**{standing}**)" if standing else ""

    if event_type == "final":
        opp_str = f" vs **{real_opps[0]}**" if len(real_opps) == 1 else ""
        return (
            f"This is what we worked for, Advantage Royals! {day_name} night is the "
            f"**{league_name} Final**{opp_str}{prize_bit}. Bring 100% energy and composure from kickoff — let's bring the trophy home! 👑🔥"
        )
    if event_type == "playoffs":
        g_cnt = len(real_opps)
        g_txt = f"{g_cnt} playoff match{'es' if g_cnt != 1 else ''}" if g_cnt else "playoff action"
        return (
            f"Playoff football is here, Advantage Royals! {day_name} night we have {g_txt} in **{league_name}**{prize_bit}. "
            f"Stay sharp, stay disciplined, and advance! 👑🔥"
        )

    g_cnt = len(real_opps)
    g_txt = f"**{g_cnt}** match{'es' if g_cnt != 1 else ''}" if g_cnt else "matchday action"
    return (
        f"Matchday is here, Advantage Royals! {day_name} night we play {g_txt} in **{league_name}**{standing_bit}"
        f"{prize_bit}. Bring full focus, clean comms, and discipline from the opening whistle! 👑🔥"
    )


def _default_format_block(event_type: str) -> str:
    if event_type == "final":
        return (
            "• **Format:** Final rules apply — verify tiebreakers before kickoff.\n"
            "• **Tiebreaker:** Follow league Extra Time & Penalties if level after 90'."
        )
    if event_type == "playoffs":
        return "• **Knockout Stakes:** Stay locked in across every leg — check aggregate, ET, and Game 3 rules."
    return ""


def _compute_warmup_display(warmup_str: str, matches: List[Dict[str, Any]]) -> str:
    cleaned = (warmup_str or "").strip()
    valid_ts = sorted(int(m["timestamp"]) for m in matches if m.get("timestamp"))
    if not cleaned:
        if valid_ts:
            w_ts = valid_ts[0] - 1800
            w_lbl = datetime.fromtimestamp(w_ts, tz=EST_TZ).strftime("%I:%M %p EST").lstrip("0")
            return f"**{w_lbl}** • <t:{w_ts}:t> (<t:{w_ts}:R>)"
        return "**8:00 PM EST**"

    if valid_ts:
        base_dt = datetime.fromtimestamp(valid_ts[0], tz=EST_TZ)
        t_clean = re.sub(r"\s*(EST|EDT|ET)\s*$", "", cleaned, flags=re.IGNORECASE).strip().upper()
        t_clean = re.sub(r"(AM|PM)$", r" \1", t_clean).strip()
        t_clean = re.sub(r"\s+", " ", t_clean)
        for fmt in ("%I:%M %p", "%I %p", "%H:%M"):
            try:
                parsed = datetime.strptime(t_clean, fmt)
                w_dt = base_dt.replace(hour=parsed.hour, minute=parsed.minute, second=0)
                w_ts = int(w_dt.timestamp())
                w_lbl = w_dt.strftime("%I:%M %p EST").lstrip("0")
                return f"**{w_lbl}** • <t:{w_ts}:t> (<t:{w_ts}:R>)"
            except ValueError:
                continue
    return f"**{cleaned}**"


LEAGUE_DISPLAY_NAMES = {
    "pca": ("PCA LEAGUE", "PCA"),
    "napc": ("NAPC SUNDAY CIRCUIT", "NAPC"),
    "nacl": ("NACL PRO LEAGUE", "NACL PRO"),
    "nacl pro": ("NACL PRO LEAGUE", "NACL PRO"),
    "nacl-cas": ("NACL CASUAL LEAGUE", "NACL CASUAL"),
    "nacl cas": ("NACL CASUAL LEAGUE", "NACL CASUAL"),
    "dpl": ("DPL LEAGUE", "DPL"),
    "nal": ("NAL LEAGUE", "NAL"),
}


def _format_headline(league_name: str, event_type: str, prize: str) -> str:
    clean = (league_name or "Matchday").strip()
    key = clean.lower()
    if key in LEAGUE_DISPLAY_NAMES:
        full_title, short_title = LEAGUE_DISPLAY_NAMES[key]
    else:
        up = clean.upper()
        short_title = up
        if any(w in key for w in ("league", "circuit", "cup", "open", "west")):
            full_title = up
        else:
            full_title = f"{up} LEAGUE"

    prize_clean = (prize or "").strip()
    prize_suffix = ""
    if prize_clean:
        p_up = prize_clean.upper()
        prize_suffix = f" — {p_up}" if "PRIZE" in p_up else f" — {p_up} PRIZE"

    if event_type == "final":
        return f"👑 {short_title} FINAL{prize_suffix}"
    if event_type == "playoffs":
        return f"🏆 {short_title} PLAYOFFS{prize_suffix}"
    return f"🏆 {full_title}{prize_suffix}"


def build_announcement_embed(
    draft: Dict[str, Any],
    guild: Optional[discord.Guild] = None,
    is_preview: bool = False,
) -> discord.Embed:
    day_name: str = draft["day_name"]
    date_label: str = draft.get("date_label", "")
    league_name: str = draft.get("league_name", "Matchday")
    event_type: str = draft.get("event_type", "regular")
    standing: str = draft.get("standing", "")
    prize: str = draft.get("prize", "")
    matches: List[Dict[str, Any]] = draft.get("matches", [])
    tbd_text: str = draft.get("tbd_text", "")
    tbd_ts: Optional[int] = draft.get("tbd_timestamp")
    tbd_tlabel: str = draft.get("tbd_time_label", "")
    intro: str = draft.get("intro", "").strip()
    format_block: str = draft.get("format_block", "").strip()
    reserves_on: bool = bool(draft.get("reserves_shoutout", True))
    warmup_display: str = draft.get("warmup_display", "**8:00 PM EST**")

    day_short = DAY_ABBR.get(day_name, day_name[:3].upper())
    date_tag = f"{day_short}, {date_label}" if date_label else day_name.upper()

    headline = _format_headline(league_name, event_type, prize)

    real_match_cnt = sum(
        1 for m in matches if (m.get("home_away") or "").strip().lower() != "ff"
    )
    meta_bits = [date_tag]
    if standing:
        meta_bits.append(f"Standing {standing}")
    if real_match_cnt:
        meta_bits.append(f"{real_match_cnt} Match" if real_match_cnt == 1 else f"{real_match_cnt} Matches")

    lines: List[str] = [
        f"## {headline}",
        f"-# {'  •  '.join(meta_bits)}",
        "",
    ]
    if intro:
        lines.extend([intro, ""])

    if format_block:
        fmt_title = "⚡ FINAL FORMAT" if event_type == "final" else "⚡ PLAYOFF FORMAT"
        lines.extend([f"### {fmt_title}", format_block, ""])

    lines.extend(
        [
            f"📋 **Starters & Subs:** Check your starting spot in <#{STARTER_SCHEDULE_THREAD_ID}>. Even if you aren't starting today, please stay ready on the bench in case a starter calls off — next man up!",
            "",
        ]
    )

    if reserves_on:
        lines.extend(
            [
                "🙌 **Reserves:** Huge respect to our reserves for staying ready and backing the squad — every spot is earned, and you're always in the mix when you step up.",
                "",
            ]
        )

    # Pull league rules & channel links from leaguerules.py
    lg_profile = get_league_profile(league_name)
    lg_channels = (lg_profile or {}).get("channels") or {}
    chk = (lg_profile or {}).get("matchday_checklist") or {}

    rules_ch_id = lg_channels.get("rules_channel_id")
    scoreboard_ch_id = lg_channels.get("scoreboard_channel_id")
    fixture_ch_id = lg_channels.get("fixture_channel_id") or draft.get("schedule_channel_id")
    avail_ch_id = draft.get("availability_channel_id") or DEFAULT_AVAILABILITY_CHANNEL_ID
    streams_ch = _find_channel_by_keywords(guild, STREAMS_CHANNEL_KEYWORDS)

    rules_ref = f"<#{rules_ch_id}>" if rules_ch_id else f"`/leaguerules view` ({league_name})"
    scoreboard_ref = f"<#{scoreboard_ch_id}>" if scoreboard_ch_id else f"<#{STARTER_SCHEDULE_THREAD_ID}>"
    fixture_ref = f"<#{fixture_ch_id}>" if fixture_ch_id else "Match Schedule"
    streams_ref = streams_ch.mention if streams_ch else "`#live-streams`"

    lines.append("━━━━━━━━━━━━━━")
    lines.append("### ⚠️ MATCHDAY REQUIREMENTS")
    if chk.get("builds"):
        lines.append(f"📏 **Builds:** {chk['builds']}")
    if chk.get("kickoff"):
        lines.append(f"⏳ **Grace:** {chk['kickoff']}")
    if chk.get("minimums"):
        lines.append(f"⚖️ **Minimums:** {chk['minimums']}")
    if chk.get("subs_exploits"):
        lines.append(f"🚫 **Gameplay:** {chk['subs_exploits']}")
    if chk.get("lobby"):
        lines.append(f"🔌 **Lobby:** {chk['lobby']}")

    lines.append(
        f"⏱️ **Warm-Up:** Starts at {warmup_display}. No-show from {scoreboard_ref} = reserve steps straight in."
    )
    if chk.get("streaming"):
        lines.append(f"📹 **Stream:** {chk['streaming']} Post links in {streams_ref}.")
    else:
        lines.append(f"📹 **Stream:** 1+ player must stream 0:00–FT — post links in {streams_ref}.")

    lines.append(f"📋 **RSVP & Rules:** Log in <#{avail_ch_id}> · Read {rules_ref}.")
    lines.append("🔒 **Commitment:** Don't leave mid-session — stay locked in through the final whistle.")

    lines.extend(["", "━━━━━━━━━━━━━━"])
    lines.append(f"### ⚽ {day_name.upper()}'S FIXTURES ({fixture_ref})")
    lines.append(f"• **Warm-Up:** {warmup_display}")
    lines.append("")

    if matches:
        for m in sorted(matches, key=lambda x: int(x.get("timestamp") or 0)):
            ts = m.get("timestamp")
            t_label = m.get("time_label") or "TBD"
            time_str = f"**{t_label}** • <t:{ts}:t> (<t:{ts}:R>)" if ts else f"**{t_label}**"
            ha = (m.get("home_away") or "Home").strip().lower()
            opp = m.get("opponent") or "TBD"
            if ha == "ff":
                fix_line = f"> ⏭️ **{opp}**"
            elif ha == "away":
                fix_line = f"> {opp} vs **Nexus Royals FC** *(A)*"
            elif ha == "home":
                fix_line = f"> **Nexus Royals FC** vs {opp} *(H)*"
            else:
                fix_line = f"> **Nexus Royals FC** vs {opp}"
            note = (m.get("note") or "").strip()
            if note:
                fix_line += f"\n-# {note}"
            icon = "🏆" if event_type == "final" else "⚽"
            lines.append(f"{icon} {time_str}\n{fix_line}")
            lines.append("")
    elif tbd_text:
        t_str = f"**{tbd_tlabel or 'Kickoff TBD'}** • <t:{tbd_ts}:t> (<t:{tbd_ts}:R>)" if tbd_ts else f"**{tbd_tlabel or 'Kickoff TBD'}**"
        lines.append(f"⏳ {t_str}\n> **{tbd_text}**")
        lines.append("")
    else:
        lines.append("• Fixtures pending in `#match-schedule`.")

    desc = "\n".join(lines).strip()
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    embed = discord.Embed(description=desc, color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    author_lbl = (
        "NEXUS ROYALS FC  •  OFFICIAL MATCHDAY (PREVIEW)"
        if is_preview
        else "NEXUS ROYALS FC  •  OFFICIAL MATCHDAY"
    )
    embed.set_author(name=author_lbl, icon_url=icon_url)
    embed.set_footer(
        text=f"👑 Advantage Royals!  •  {league_name} ({date_tag})",
        icon_url=icon_url,
    )
    return embed


class AnnounceEditModal(discord.ui.Modal, title="Edit Matchday Announcement"):
    intro_input = discord.ui.TextInput(
        label="Hype / Intro Paragraph",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=700,
    )
    warmup_input = discord.ui.TextInput(
        label="Warm-Up Time (EST, e.g. 8:00 PM EST)",
        style=discord.TextStyle.short,
        required=False,
        max_length=40,
    )
    format_input = discord.ui.TextInput(
        label="Optional Format / Tiebreaker Note",
        placeholder="Leave blank for regular season, or enter Final/Playoff format",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=400,
    )

    def __init__(self, parent_view: "AnnouncePreviewView"):
        super().__init__()
        self.parent_view = parent_view
        self.intro_input.default = parent_view.draft.get("intro", "")[:700]
        self.warmup_input.default = parent_view.draft.get("warmup_raw", "")[:40]
        self.format_input.default = parent_view.draft.get("format_block", "")[:400]

    async def on_submit(self, interaction: discord.Interaction):
        d = self.parent_view.draft
        d["intro"] = self.intro_input.value.strip()
        d["warmup_raw"] = (self.warmup_input.value or "").strip()
        d["warmup_display"] = _compute_warmup_display(d["warmup_raw"], d.get("matches", []))
        d["format_block"] = (self.format_input.value or "").strip()

        embed = build_announcement_embed(d, interaction.guild, is_preview=True)
        header = self.parent_view.header_text(interaction.guild)
        await interaction.response.edit_message(content=header, embed=embed, view=self.parent_view)


class AnnouncePreviewView(discord.ui.View):
    def __init__(
        self,
        cog: "AnnouncementsCog",
        announce_channel_id: int,
        main_channel_id: Optional[int],
        draft: Dict[str, Any],
    ):
        super().__init__(timeout=600)
        self.cog = cog
        self.announce_channel_id = announce_channel_id
        self.main_channel_id = main_channel_id
        self.draft = draft
        self._build_items()

    def header_text(self, guild: Optional[discord.Guild]) -> str:
        ann_ch = guild.get_channel(self.announce_channel_id) if guild else None
        main_ch = guild.get_channel(self.main_channel_id) if (guild and self.main_channel_id) else None
        post_main = bool(self.draft.get("post_main_chat", True)) and main_ch is not None and main_ch.id != self.announce_channel_id

        ann_lbl = ann_ch.mention if ann_ch else "**Unknown**"
        target_lbl = f"{ann_lbl} + {main_ch.mention}" if post_main else ann_lbl

        ping_on = bool(self.draft.get("ping_comp", True))
        if ping_on:
            ping_lbl = f"{_find_comp_role_mention(guild)} (in {ann_lbl})" if post_main else _find_comp_role_mention(guild)
        else:
            ping_lbl = "`No Ping`"

        lg_match = get_league_profile(self.draft.get("league_name", ""))
        rules_status = f"`{lg_match['code']}` rules synced" if lg_match else "No matching rulebook"
        return (
            f"**Matchday Preview**\n"
            f"• **Channels:** {target_lbl}\n"
            f"• **Ping:** {ping_lbl} · {rules_status}\n"
            "-# Review on phone below, then tap **Post** when ready:"
        )

    def _build_items(self) -> None:
        self.clear_items()
        post_main = bool(self.draft.get("post_main_chat", True)) and (
            self.main_channel_id is not None and self.main_channel_id != self.announce_channel_id
        )

        btn_post = discord.ui.Button(
            label="Post to Both" if post_main else "Post Announce",
            style=discord.ButtonStyle.success,
            row=0,
        )
        btn_post.callback = self._on_post
        self.add_item(btn_post)

        btn_edit = discord.ui.Button(label="Edit", style=discord.ButtonStyle.secondary, row=0)
        btn_edit.callback = self._on_edit
        self.add_item(btn_edit)

        btn_cancel = discord.ui.Button(label="Discard", style=discord.ButtonStyle.danger, row=0)
        btn_cancel.callback = self._on_discard
        self.add_item(btn_cancel)

        btn_main = discord.ui.Button(
            label=f"Main Chat: {'ON' if post_main else 'OFF'}",
            style=discord.ButtonStyle.secondary,
            disabled=(self.main_channel_id is None or self.main_channel_id == self.announce_channel_id),
            row=1,
        )
        btn_main.callback = self._on_toggle_main
        self.add_item(btn_main)

        res_on = bool(self.draft.get("reserves_shoutout", True))
        btn_res = discord.ui.Button(
            label=f"Reserves: {'ON' if res_on else 'OFF'}",
            style=discord.ButtonStyle.secondary,
            row=1,
        )
        btn_res.callback = self._on_toggle_reserves
        self.add_item(btn_res)

        ping_on = bool(self.draft.get("ping_comp", True))
        btn_ping = discord.ui.Button(
            label=f"Ping: {'ON' if ping_on else 'OFF'}",
            style=discord.ButtonStyle.secondary,
            row=1,
        )
        btn_ping.callback = self._on_toggle_ping
        self.add_item(btn_ping)

    async def _on_post(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        ann_ch = guild.get_channel(self.announce_channel_id) if guild else None
        if not isinstance(ann_ch, discord.TextChannel):
            await interaction.edit_original_response(content="Could not find target announcement channel.", embed=None, view=None)
            return

        embed = build_announcement_embed(self.draft, guild, is_preview=False)
        ping_on = bool(self.draft.get("ping_comp", True))
        ping_content = _find_comp_role_mention(guild) if ping_on else None
        ping_mentions = discord.AllowedMentions(roles=True, users=False, everyone=False) if ping_on else discord.AllowedMentions.none()

        sent_ann = await ann_ch.send(content=ping_content, embed=embed, allowed_mentions=ping_mentions)
        posted_notes = [f"{ann_ch.mention} (`{sent_ann.id}`)"]

        post_main = bool(self.draft.get("post_main_chat", True))
        main_ch = guild.get_channel(self.main_channel_id) if (guild and self.main_channel_id) else None
        if post_main and isinstance(main_ch, discord.TextChannel) and main_ch.id != ann_ch.id:
            try:
                sent_main = await main_ch.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
                posted_notes.append(f"{main_ch.mention} (`{sent_main.id}`)")
            except Exception as exc:
                posted_notes.append(f"⚠️ Failed in {main_ch.mention}: `{exc}`")

        await interaction.edit_original_response(
            content=f"Posted **{self.draft['league_name']} ({self.draft['day_name']})** to: " + " and ".join(posted_notes) + ".",
            embed=None,
            view=None,
        )

    async def _on_edit(self, interaction: discord.Interaction):
        await interaction.response.send_modal(AnnounceEditModal(self))

    async def _on_toggle_main(self, interaction: discord.Interaction):
        self.draft["post_main_chat"] = not self.draft.get("post_main_chat", True)
        self._build_items()
        embed = build_announcement_embed(self.draft, interaction.guild, is_preview=True)
        await interaction.response.edit_message(content=self.header_text(interaction.guild), embed=embed, view=self)

    async def _on_toggle_reserves(self, interaction: discord.Interaction):
        self.draft["reserves_shoutout"] = not self.draft.get("reserves_shoutout", True)
        self._build_items()
        embed = build_announcement_embed(self.draft, interaction.guild, is_preview=True)
        await interaction.response.edit_message(content=self.header_text(interaction.guild), embed=embed, view=self)

    async def _on_toggle_ping(self, interaction: discord.Interaction):
        self.draft["ping_comp"] = not self.draft.get("ping_comp", True)
        self._build_items()
        embed = build_announcement_embed(self.draft, interaction.guild, is_preview=True)
        await interaction.response.edit_message(content=self.header_text(interaction.guild), embed=embed, view=self)

    async def _on_discard(self, interaction: discord.Interaction):
        await interaction.response.edit_message(content="Matchday announcement draft discarded.", embed=None, view=None)


class AnnouncementsCog(commands.Cog):
    announce_group = app_commands.Group(
        name="announce",
        description="Auto-synced Matchday Announcements from #match-schedule & League Rules",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.config: Dict[str, Any] = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        if ANNOUNCE_CONFIG_FILE.exists():
            try:
                return json.loads(ANNOUNCE_CONFIG_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"guilds": {}}

    def _save_config(self) -> None:
        ANNOUNCE_CONFIG_FILE.write_text(json.dumps(self.config, indent=2), encoding="utf-8")

    def _resolve_announce_channel(
        self, guild: discord.Guild, fallback: Optional[discord.abc.GuildChannel]
    ) -> Optional[discord.TextChannel]:
        gcfg = (self.config.get("guilds") or {}).get(str(guild.id), {})
        cid = gcfg.get("channel_id")
        if cid:
            ch = guild.get_channel(int(cid))
            if isinstance(ch, discord.TextChannel):
                return ch
        auto = _find_channel_by_keywords(guild, ANNOUNCE_CHANNEL_KEYWORDS)
        if auto:
            return auto
        if isinstance(fallback, discord.TextChannel):
            return fallback
        return None

    def _resolve_main_channel(self, guild: discord.Guild) -> Optional[discord.TextChannel]:
        gcfg = (self.config.get("guilds") or {}).get(str(guild.id), {})
        cid = gcfg.get("main_channel_id")
        if cid:
            ch = guild.get_channel(int(cid))
            if isinstance(ch, discord.TextChannel):
                return ch
        return _find_channel_by_keywords(guild, MAIN_CHANNEL_KEYWORDS)

    @announce_group.command(name="channel", description="Set the default Announcements and Main Chat channels")
    @app_commands.describe(
        channel="Your server's Announcements channel",
        main_chat="Optional Main Chat channel (defaults to #club-chat)",
    )
    async def announce_channel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        main_chat: Optional[discord.TextChannel] = None,
    ):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Club Management only.", ephemeral=True)
            return
        gcfg = self.config.setdefault("guilds", {}).setdefault(str(interaction.guild_id), {})
        gcfg["channel_id"] = str(channel.id)
        if main_chat is not None:
            gcfg["main_channel_id"] = str(main_chat.id)
        self._save_config()

        resolved_main = self._resolve_main_channel(interaction.guild) if interaction.guild else None
        main_lbl = resolved_main.mention if resolved_main else "*Not set*"
        await interaction.response.send_message(
            f"Saved Matchday Announcement channels:\n• **Announcements:** {channel.mention}\n• **Main Chat:** {main_lbl}",
            ephemeral=True,
        )

    @announce_group.command(
        name="matchday",
        description="Auto-pull fixtures from #match-schedule & league rules into a mobile-ready announcement",
    )
    @app_commands.describe(
        day="Matchday to pull from schedule (defaults to today in EST)",
        event_type="Regular Season, Playoffs, or Final layout",
        warmup="Optional warm-up time in EST (defaults to 30 mins before Game 1)",
        channel="Optional announcements channel override",
    )
    @app_commands.choices(
        day=[app_commands.Choice(name="Today (Auto EST)", value="TODAY")]
        + [app_commands.Choice(name=d, value=d) for d in DAY_ORDER],
        event_type=[
            app_commands.Choice(name="Regular Season", value="regular"),
            app_commands.Choice(name="Playoffs", value="playoffs"),
            app_commands.Choice(name="Championship Final", value="final"),
        ],
    )
    async def announce_matchday(
        self,
        interaction: discord.Interaction,
        day: Optional[app_commands.Choice[str]] = None,
        event_type: Optional[app_commands.Choice[str]] = None,
        warmup: Optional[str] = None,
        channel: Optional[discord.TextChannel] = None,
    ):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Club Management only.", ephemeral=True)
            return

        guild = interaction.guild
        if not guild:
            await interaction.response.send_message("Run this inside your server.", ephemeral=True)
            return

        sched_cfg = None
        sched_cog = self.bot.get_cog("ScheduleCog")
        if sched_cog and hasattr(sched_cog, "_guild_cfg"):
            try:
                sched_cfg = sched_cog._guild_cfg(guild)
            except Exception:
                sched_cfg = None
        if not sched_cfg:
            sched_cfg = _load_schedule_guild(guild.id)

        if not sched_cfg:
            await interaction.response.send_message(
                "No schedule found yet. Add matches with `/schedule add_match` first.",
                ephemeral=True,
            )
            return

        chosen_day = day.value if day else "TODAY"
        if chosen_day == "TODAY":
            chosen_day = datetime.now(EST_TZ).strftime("%A")

        day_data = (sched_cfg.get("days") or {}).get(chosen_day)
        if not day_data or (not day_data.get("matches") and not day_data.get("tbd_text")):
            avail_days = [
                d for d in DAY_ORDER
                if (sched_cfg.get("days") or {}).get(d)
                and (sched_cfg["days"][d].get("matches") or sched_cfg["days"][d].get("tbd_text"))
            ]
            hint = f" Scheduled days right now: **{', '.join(avail_days)}**." if avail_days else ""
            await interaction.response.send_message(
                f"No fixtures found for **{chosen_day}** in `#match-schedule`.{hint}",
                ephemeral=True,
            )
            return

        ann_ch = channel or self._resolve_announce_channel(guild, interaction.channel)
        if not ann_ch:
            await interaction.response.send_message(
                "Could not find your Announcements channel. Set it once with `/announce channel`.",
                ephemeral=True,
            )
            return

        main_ch = self._resolve_main_channel(guild)

        league_name = (day_data.get("league") or "Matchday").strip()
        lg_meta = _find_active_league_meta(sched_cfg, league_name) or {}
        ev_type = event_type.value if event_type else "regular"
        matches = day_data.get("matches") or []
        warmup_raw = (warmup or "").strip()

        draft = {
            "day_name": chosen_day,
            "date_label": day_data.get("date_label", ""),
            "league_name": league_name,
            "event_type": ev_type,
            "standing": lg_meta.get("standing", ""),
            "prize": lg_meta.get("prize", ""),
            "matches": matches,
            "tbd_text": day_data.get("tbd_text", ""),
            "tbd_timestamp": day_data.get("tbd_timestamp"),
            "tbd_time_label": day_data.get("tbd_time_label", ""),
            "schedule_channel_id": sched_cfg.get("channel_id"),
            "availability_channel_id": sched_cfg.get("availability_channel_id", DEFAULT_AVAILABILITY_CHANNEL_ID),
            "warmup_raw": warmup_raw,
            "warmup_display": _compute_warmup_display(warmup_raw, matches),
            "intro": _default_intro(
                chosen_day,
                league_name,
                ev_type,
                matches,
                lg_meta.get("prize", ""),
                lg_meta.get("standing", ""),
            ),
            "format_block": _default_format_block(ev_type),
            "reserves_shoutout": True,
            "ping_comp": True,
            "post_main_chat": True,
        }

        view = AnnouncePreviewView(self, ann_ch.id, main_ch.id if main_ch else None, draft)
        embed = build_announcement_embed(draft, guild, is_preview=True)
        await interaction.response.send_message(
            content=view.header_text(guild),
            embed=embed,
            view=view,
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(AnnouncementsCog(bot))
