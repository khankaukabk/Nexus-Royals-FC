import asyncio
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import discord
from discord import app_commands
from discord.ext import commands

POLLS_FILE = Path("polls_data.json")
ROYAL_GOLD = 0xC9A227
CHARCOAL = 0x2B2D31
DEFAULT_STICKY_THRESHOLD = 6
STICKY_COOLDOWN_SECONDS = 30

MAIN_CHANNEL_KEYWORDS = ("club-chat", "main-chat", "general")


def _is_admin(user: discord.abc.User, guild: Optional[discord.Guild] = None) -> bool:
    member: Optional[discord.Member] = None
    if isinstance(user, discord.Member):
        member = user
    elif guild is not None:
        member = guild.get_member(user.id)
    if not member:
        return False
    perms = member.guild_permissions
    return perms.administrator or perms.manage_guild


def _find_main_channel(guild: Optional[discord.Guild]) -> Optional[discord.TextChannel]:
    if not guild:
        return None
    for kw in MAIN_CHANNEL_KEYWORDS:
        for ch in guild.text_channels:
            if kw in ch.name.lower():
                perms = ch.permissions_for(guild.me)
                if perms.send_messages and perms.embed_links:
                    return ch
    return None


def _find_default_dm_role(guild: Optional[discord.Guild]) -> Optional[discord.Role]:
    if not guild:
        return None
    exact_names = ("comp", "comp player", "comp players", "competitive")
    for target in exact_names:
        for role in guild.roles:
            if role.name.strip().lower() == target:
                return role
    for kw in ("comp player", "competitive", "comp"):
        for role in guild.roles:
            rname = role.name.strip().lower()
            if rname.startswith(kw) or f" {kw}" in rname:
                return role
    return None


def _collect_dm_targets(guild: Optional[discord.Guild], role_ids: List[str]) -> Tuple[List[discord.Member], List[discord.Role]]:
    if not guild:
        return [], []
    roles: List[discord.Role] = []
    for rid in role_ids:
        if str(rid).isdigit():
            r = guild.get_role(int(rid))
            if r:
                roles.append(r)

    seen_ids = set()
    members: List[discord.Member] = []
    if roles:
        for r in roles:
            if r.is_default():
                pool = guild.members
            else:
                pool = r.members
            for m in pool:
                if not m.bot and m.id not in seen_ids:
                    seen_ids.add(m.id)
                    members.append(m)
    else:
        for m in guild.members:
            if not m.bot and m.id not in seen_ids:
                seen_ids.add(m.id)
                members.append(m)
    return members, roles


def _sleek_bar(count: int, total: int, width: int = 14) -> str:
    if total <= 0:
        return "─" * width
    filled = round((count / total) * width)
    filled = max(0, min(width, filled))
    return ("━" * filled) + ("─" * (width - filled))


def _short_btn_label(idx: int, text: str, max_len: int = 38) -> str:
    prefix = f"{idx + 1:02d} · "
    clean = " ".join(text.split())
    avail = max_len - len(prefix)
    if len(clean) > avail:
        clean = clean[: avail - 1].rstrip() + "…"
    return f"{prefix}{clean}"


def build_poll_embed(
    poll: dict,
    guild: Optional[discord.Guild] = None,
    is_preview: bool = False,
) -> discord.Embed:
    options: List[str] = poll.get("options", [])
    votes: Dict[str, List[int]] = poll.get("votes", {})
    closed: bool = bool(poll.get("closed", False))
    multi: bool = bool(poll.get("multi", False))
    note: str = (poll.get("note") or "").strip()

    counts = [0] * len(options)
    unique_voters = 0
    for _, picks in votes.items():
        valid = [i for i in picks if 0 <= i < len(options)]
        if valid:
            unique_voters += 1
            for i in valid:
                counts[i] += 1

    total_votes = sum(counts)
    max_count = max(counts) if counts else 0

    status_tag = "CLOSED" if closed else ("PREVIEW" if is_preview else "OPEN")
    mode_txt = "Select one or more answers" if multi else "Select one answer"
    question = (poll.get("question") or "Club Ballot").strip()

    lines: List[str] = [
        f"# {question}",
        f"-# {mode_txt}  ·  All votes are anonymous and protected.",
    ]
    if note:
        lines.append(f"-# *{note}*")
    lines.append("")

    for idx, opt in enumerate(options):
        c = counts[idx]
        pct = round((c / total_votes) * 100) if total_votes > 0 else 0
        bar = _sleek_bar(c, total_votes, width=12)
        v_word = "vote" if c == 1 else "votes"
        lead_tag = ""
        if total_votes > 0 and c == max_count:
            lead_tag = "  `RESULT`" if closed else "  `LEADING`"
        lines.append(f"### {idx + 1:02d} · {opt}{lead_tag}")
        lines.append(f"-# `{bar}`  **{pct}%** · {c} {v_word}")

    lines.extend(["", "\u200b", "\u200b"])
    if closed:
        lines.append("-# Voting has concluded. Final results are locked.")
    else:
        lines.append("-# Tap your choice below to cast or change your vote.")

    desc = "\n".join(lines).strip()
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    embed = discord.Embed(
        description=desc,
        color=CHARCOAL if closed else ROYAL_GOLD,
        timestamp=datetime.fromtimestamp(poll.get("created_at", time.time()), tz=timezone.utc),
    )

    icon_url = guild.icon.url if (guild and guild.icon) else None
    if icon_url:
        embed.set_author(name=f"NEXUS ROYALS FC  —  {status_tag}", icon_url=icon_url)
        embed.set_thumbnail(url=icon_url)
    else:
        embed.set_author(name=f"NEXUS ROYALS FC  —  {status_tag}")

    voter_lbl = f"{unique_voters} vote" if unique_voters == 1 else f"{unique_voters} votes"
    footer_text = f"{voter_lbl}  •  Anonymous & Protected"
    embed.set_footer(text=footer_text, icon_url=icon_url)
    return embed


def build_voters_embed(poll: dict, guild: Optional[discord.Guild] = None) -> discord.Embed:
    options: List[str] = poll.get("options", [])
    votes: Dict[str, List[int]] = poll.get("votes", {})
    by_opt: List[List[str]] = [[] for _ in options]
    unique_voters = 0

    for uid_str, picks in votes.items():
        valid = [i for i in picks if 0 <= i < len(options)]
        if not valid:
            continue
        unique_voters += 1
        if uid_str.isdigit():
            member = guild.get_member(int(uid_str)) if guild else None
            label = f"{member.display_name} (<@{uid_str}>)" if member else f"<@{uid_str}>"
        else:
            label = uid_str
        for i in valid:
            by_opt[i].append(label)

    lines: List[str] = [
        f"`CONFIDENTIAL AUDIT`  ·  **{unique_voters}** total responses",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    for idx, opt in enumerate(options):
        voters_list = by_opt[idx]
        lines.append(f"`{idx + 1:02d}`  **{opt}** — `{len(voters_list)}`")
        if voters_list:
            lines.append(", ".join(voters_list))
        else:
            lines.append("*No responses*")
        lines.append("")

    desc = "\n".join(lines).strip()
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    embed = discord.Embed(
        title=f"Management Audit — {poll.get('question', 'Ballot')[:180]}",
        description=desc,
        color=ROYAL_GOLD,
    )
    embed.set_footer(text="Visible only to you  •  Keep player responses confidential")
    return embed


def _draft_summary_header(draft: dict, guild: Optional[discord.Guild], channel_id: int) -> str:
    delivery = draft.get("delivery", "main_and_dm")
    ch = guild.get_channel(channel_id) if guild else None
    ch_label = ch.mention if ch else "**Main Chat**"

    members, roles = _collect_dm_targets(guild, draft.get("dm_role_ids", []))
    role_label = ", ".join(r.mention for r in roles) if roles else "**All Server Members**"

    if delivery == "dm_only":
        mode_line = "• **Delivery:** `Send to DM Only` *(nothing posted in chat)*"
    else:
        mode_line = f"• **Delivery:** `Post in Main Chat + Send to DM` ({ch_label})"

    return (
        "**Private Ballot Draft Preview**\n"
        f"{mode_line}\n"
        f"• **DM Recipients:** {role_label} (**{len(members)}** players)\n"
        "-# Adjust delivery or DM role below, then tap **Publish** when ready:"
    )


class PollDraftModal(discord.ui.Modal, title="New Club Ballot"):
    question_input = discord.ui.TextInput(
        label="Question",
        placeholder="e.g., Preferred Matchday Warmup Time?",
        style=discord.TextStyle.short,
        required=True,
        max_length=200,
    )
    options_input = discord.ui.TextInput(
        label="Options (one per line, 2 to 10)",
        placeholder="7:30 PM EST (30m warmup)\n7:45 PM EST (15m warmup)\n8:00 PM EST (Kickoff only)",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=900,
    )
    note_input = discord.ui.TextInput(
        label="Subheading / Note (optional)",
        placeholder="e.g., Responses are confidential. Closes Sunday 8 PM EST.",
        style=discord.TextStyle.short,
        required=False,
        max_length=240,
    )
    sticky_input = discord.ui.TextInput(
        label="Sticky Repost (messages, 0 = off)",
        placeholder="6 (silently moves main-chat ballot to bottom every 6 messages)",
        style=discord.TextStyle.short,
        required=False,
        max_length=3,
    )

    def __init__(
        self,
        cog: "PollsCog",
        channel_id: int,
        initial_delivery: str = "main_and_dm",
        initial_role_ids: Optional[List[str]] = None,
        existing_draft: Optional[dict] = None,
    ):
        super().__init__()
        self.cog = cog
        self.channel_id = channel_id
        self.initial_delivery = initial_delivery
        self.initial_role_ids = initial_role_ids or []
        self.existing_draft = existing_draft

        if existing_draft:
            self.title = "Edit Ballot Draft"
            self.question_input.default = existing_draft.get("question", "")
            self.options_input.default = "\n".join(existing_draft.get("options", []))
            self.note_input.default = existing_draft.get("note", "")
            thresh = existing_draft.get("sticky_threshold", DEFAULT_STICKY_THRESHOLD)
            self.sticky_input.default = str(thresh if existing_draft.get("sticky", True) else 0)
        else:
            self.sticky_input.default = "0" if initial_delivery == "dm_only" else str(DEFAULT_STICKY_THRESHOLD)

    async def on_submit(self, interaction: discord.Interaction):
        question = " ".join(self.question_input.value.split()).strip()
        raw_opts = [line.strip() for line in self.options_input.value.splitlines() if line.strip()]
        if len(raw_opts) < 2 or len(raw_opts) > 10:
            await interaction.response.send_message(
                "Please provide between **2 and 10 options** (one per line).",
                ephemeral=True,
            )
            return

        note = " ".join((self.note_input.value or "").split()).strip()
        raw_thresh = (self.sticky_input.value or "").strip()
        thresh = int(raw_thresh) if raw_thresh.isdigit() else DEFAULT_STICKY_THRESHOLD
        sticky_on = thresh > 0

        delivery = (
            self.existing_draft.get("delivery", self.initial_delivery)
            if self.existing_draft
            else self.initial_delivery
        )
        role_ids = (
            list(self.existing_draft.get("dm_role_ids", self.initial_role_ids))
            if self.existing_draft
            else list(self.initial_role_ids)
        )

        draft = {
            "question": question,
            "options": raw_opts,
            "note": note,
            "delivery": delivery,
            "dm_role_ids": role_ids,
            "sticky": False if delivery == "dm_only" else sticky_on,
            "sticky_threshold": max(1, thresh) if sticky_on else DEFAULT_STICKY_THRESHOLD,
            "multi": bool(self.existing_draft.get("multi", False)) if self.existing_draft else False,
            "closed": False,
            "votes": {},
        }
        view = PollDraftPreviewView(self.cog, self.channel_id, draft)
        embed = build_poll_embed(draft, interaction.guild, is_preview=True)
        header = _draft_summary_header(draft, interaction.guild, self.channel_id)
        if self.existing_draft:
            await interaction.response.edit_message(content=header, embed=embed, view=view)
        else:
            await interaction.response.send_message(content=header, embed=embed, view=view, ephemeral=True)


class PollDraftPreviewView(discord.ui.View):
    def __init__(self, cog: "PollsCog", channel_id: int, draft: dict):
        super().__init__(timeout=600)
        self.cog = cog
        self.channel_id = channel_id
        self.draft = draft
        self._build_items()

    def _build_items(self) -> None:
        self.clear_items()
        delivery = self.draft.get("delivery", "main_and_dm")
        is_dm_only = delivery == "dm_only"

        mode_select = discord.ui.Select(
            placeholder="Choose delivery option…",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label="Post in Main Chat + Send to DM",
                    value="main_and_dm",
                    description="Posts ballot in main chat and DMs target players",
                    default=(delivery == "main_and_dm"),
                ),
                discord.SelectOption(
                    label="Send to DM Only",
                    value="dm_only",
                    description="Private DM ballot only — nothing posted in chat",
                    default=(delivery == "dm_only"),
                ),
            ],
            row=0,
        )
        mode_select.callback = self._on_select_delivery
        self.add_item(mode_select)

        role_select = discord.ui.RoleSelect(
            placeholder="Change DM recipient role(s) (default: @Comp)…",
            min_values=1,
            max_values=5,
            row=1,
        )
        role_select.callback = self._on_select_roles
        self.add_item(role_select)

        btn_pub = discord.ui.Button(label="Publish", style=discord.ButtonStyle.success, row=2)
        btn_pub.callback = self._on_publish
        self.add_item(btn_pub)

        btn_edit = discord.ui.Button(label="Edit", style=discord.ButtonStyle.secondary, row=2)
        btn_edit.callback = self._on_edit
        self.add_item(btn_edit)

        btn_cancel = discord.ui.Button(label="Discard", style=discord.ButtonStyle.danger, row=2)
        btn_cancel.callback = self._on_cancel
        self.add_item(btn_cancel)

        sticky_on = bool(self.draft.get("sticky", False)) and not is_dm_only
        sticky_lbl = "Sticky: N/A (DM)" if is_dm_only else f"Sticky: {'ON' if sticky_on else 'OFF'}"
        btn_sticky = discord.ui.Button(
            label=sticky_lbl,
            style=discord.ButtonStyle.secondary,
            disabled=is_dm_only,
            row=3,
        )
        btn_sticky.callback = self._on_toggle_sticky
        self.add_item(btn_sticky)

        multi_on = bool(self.draft.get("multi", False))
        btn_multi = discord.ui.Button(
            label=f"Multi-Choice: {'ON' if multi_on else 'OFF'}",
            style=discord.ButtonStyle.secondary,
            row=3,
        )
        btn_multi.callback = self._on_toggle_multi
        self.add_item(btn_multi)

    async def _on_select_delivery(self, interaction: discord.Interaction):
        chosen = interaction.data["values"][0]
        self.draft["delivery"] = chosen
        if chosen == "dm_only":
            self.draft["sticky"] = False
        self._build_items()
        header = _draft_summary_header(self.draft, interaction.guild, self.channel_id)
        embed = build_poll_embed(self.draft, interaction.guild, is_preview=True)
        await interaction.response.edit_message(content=header, embed=embed, view=self)

    async def _on_select_roles(self, interaction: discord.Interaction):
        chosen_ids = [str(v) for v in interaction.data.get("values", [])]
        self.draft["dm_role_ids"] = chosen_ids
        self._build_items()
        header = _draft_summary_header(self.draft, interaction.guild, self.channel_id)
        embed = build_poll_embed(self.draft, interaction.guild, is_preview=True)
        await interaction.response.edit_message(content=header, embed=embed, view=self)

    async def _on_publish(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        if not guild:
            await interaction.edit_original_response(content="Ballots must be created inside a server.", embed=None, view=None)
            return

        delivery = self.draft.get("delivery", "main_and_dm")
        is_dm_only = delivery == "dm_only"

        channel = guild.get_channel(self.channel_id) if not is_dm_only else None
        if not is_dm_only and not isinstance(channel, (discord.TextChannel, discord.Thread)):
            await interaction.edit_original_response(content="Could not find target main chat channel.", embed=None, view=None)
            return

        poll_id = uuid.uuid4().hex[:8]
        poll = {
            "id": poll_id,
            "guild_id": str(guild.id),
            "channel_id": "" if is_dm_only else str(channel.id),
            "message_id": "",
            "delivery": delivery,
            "dm_role_ids": list(self.draft.get("dm_role_ids", [])),
            "dm_messages": {},
            "creator_id": str(interaction.user.id),
            "created_at": int(time.time()),
            "question": self.draft["question"],
            "options": self.draft["options"],
            "note": self.draft.get("note", ""),
            "sticky": False if is_dm_only else bool(self.draft.get("sticky", False)),
            "sticky_threshold": int(self.draft.get("sticky_threshold", DEFAULT_STICKY_THRESHOLD)),
            "multi": bool(self.draft.get("multi", False)),
            "closed": False,
            "votes": {},
        }
        self.cog.data.setdefault("polls", {})[poll_id] = poll

        view = PollPublicView(self.cog, poll_id)
        embed = build_poll_embed(poll, guild, is_preview=False)
        self.cog.bot.add_view(view)

        if not is_dm_only and channel is not None:
            sent = await channel.send(embed=embed, view=view)
            poll["message_id"] = str(sent.id)
            self.cog.last_bump[poll_id] = time.time()
            self.cog.msg_counts[poll_id] = 0

        self.cog.save_data()

        # Deliver DMs to target players
        if not guild.chunked:
            try:
                await guild.chunk(cache=True)
            except Exception:
                pass

        targets, roles = _collect_dm_targets(guild, poll["dm_role_ids"])
        role_txt = ", ".join(r.mention for r in roles) if roles else "server members"

        await interaction.edit_original_response(
            content=f"Sending DMs to **{len(targets)}** players ({role_txt})…",
            embed=None,
            view=None,
        )

        dm_intro = (
            f"**{guild.name} — Official Club Ballot**\n"
            f"-# Cast your confidential vote directly below:"
        )
        sent_dm = 0
        failed_names: List[str] = []

        for member in targets:
            try:
                dm_msg = await member.send(content=dm_intro, embed=embed, view=view)
                poll["dm_messages"][str(member.id)] = {
                    "channel_id": str(dm_msg.channel.id),
                    "message_id": str(dm_msg.id),
                }
                sent_dm += 1
            except (discord.Forbidden, discord.HTTPException):
                failed_names.append(member.display_name)
            await asyncio.sleep(0.25)

        self.cog.save_data()

        summary_lines = []
        if is_dm_only:
            summary_lines.append(f"**DM-Only Ballot Published** (`{poll_id}`)")
        else:
            summary_lines.append(f"**Ballot Published in {channel.mention} + Sent via DM** (`{poll_id}`)")

        summary_lines.append(f"• **DMs Delivered:** `{sent_dm}/{len(targets)}` ({role_txt})")
        if failed_names:
            preview_failed = ", ".join(failed_names[:12])
            extra = f" (+{len(failed_names) - 12} more)" if len(failed_names) > 12 else ""
            summary_lines.append(f"• **DMs Closed/Blocked:** {preview_failed}{extra}")
        summary_lines.append("-# Use `/poll manage` anytime to audit voters, edit options, or close voting.")

        await interaction.edit_original_response(
            content="\n".join(summary_lines),
            embed=None,
            view=None,
        )

    async def _on_edit(self, interaction: discord.Interaction):
        await interaction.response.send_modal(
            PollDraftModal(self.cog, self.channel_id, existing_draft=self.draft)
        )

    async def _on_toggle_sticky(self, interaction: discord.Interaction):
        if self.draft.get("delivery") == "dm_only":
            self.draft["sticky"] = False
        else:
            self.draft["sticky"] = not self.draft.get("sticky", False)
        self._build_items()
        header = _draft_summary_header(self.draft, interaction.guild, self.channel_id)
        embed = build_poll_embed(self.draft, interaction.guild, is_preview=True)
        await interaction.response.edit_message(content=header, embed=embed, view=self)

    async def _on_toggle_multi(self, interaction: discord.Interaction):
        self.draft["multi"] = not self.draft.get("multi", False)
        self._build_items()
        header = _draft_summary_header(self.draft, interaction.guild, self.channel_id)
        embed = build_poll_embed(self.draft, interaction.guild, is_preview=True)
        await interaction.response.edit_message(content=header, embed=embed, view=self)

    async def _on_cancel(self, interaction: discord.Interaction):
        await interaction.response.edit_message(content="Ballot draft discarded.", embed=None, view=None)


class PollEditModal(discord.ui.Modal, title="Edit Live Ballot"):
    question_input = discord.ui.TextInput(
        label="Question",
        style=discord.TextStyle.short,
        required=True,
        max_length=200,
    )
    options_input = discord.ui.TextInput(
        label="Options (one per line, 2 to 10)",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=900,
    )
    note_input = discord.ui.TextInput(
        label="Subheading / Note (optional)",
        style=discord.TextStyle.short,
        required=False,
        max_length=240,
    )
    sticky_input = discord.ui.TextInput(
        label="Sticky Repost (messages, 0 = off)",
        style=discord.TextStyle.short,
        required=False,
        max_length=3,
    )

    def __init__(self, poll: dict, on_save_cb):
        super().__init__()
        self.poll = poll
        self.on_save_cb = on_save_cb
        self.question_input.default = poll.get("question", "")
        self.options_input.default = "\n".join(poll.get("options", []))
        self.note_input.default = poll.get("note", "")
        thresh = poll.get("sticky_threshold", DEFAULT_STICKY_THRESHOLD)
        self.sticky_input.default = str(thresh if poll.get("sticky", False) else 0)

    async def on_submit(self, interaction: discord.Interaction):
        question = " ".join(self.question_input.value.split()).strip()
        raw_opts = [line.strip() for line in self.options_input.value.splitlines() if line.strip()]
        if len(raw_opts) < 2 or len(raw_opts) > 10:
            await interaction.response.send_message(
                "Please provide between **2 and 10 options** (one per line).",
                ephemeral=True,
            )
            return

        note = " ".join((self.note_input.value or "").split()).strip()
        raw_thresh = (self.sticky_input.value or "").strip()
        thresh = int(raw_thresh) if raw_thresh.isdigit() else self.poll.get("sticky_threshold", DEFAULT_STICKY_THRESHOLD)

        self.poll["question"] = question
        self.poll["options"] = raw_opts
        self.poll["note"] = note
        if self.poll.get("delivery") == "dm_only":
            self.poll["sticky"] = False
        else:
            self.poll["sticky"] = thresh > 0
            if thresh > 0:
                self.poll["sticky_threshold"] = max(1, thresh)

        new_len = len(raw_opts)
        cleaned_votes: Dict[str, List[int]] = {}
        for uid, picks in self.poll.get("votes", {}).items():
            kept = [i for i in picks if 0 <= i < new_len]
            if kept:
                cleaned_votes[uid] = kept
        self.poll["votes"] = cleaned_votes

        await self.on_save_cb(interaction)


class PollStaffPanelView(discord.ui.View):
    def __init__(self, cog: "PollsCog", poll_id: str, guild: Optional[discord.Guild]):
        super().__init__(timeout=300)
        self.cog = cog
        self.poll_id = poll_id
        self.guild = guild
        self._build_items()

    def _build_items(self) -> None:
        self.clear_items()
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            return
        closed = bool(poll.get("closed", False))
        is_dm_only = poll.get("delivery") == "dm_only"
        sticky = bool(poll.get("sticky", False)) and not is_dm_only

        btn_voters = discord.ui.Button(label="View Voters", style=discord.ButtonStyle.secondary, row=0)
        btn_voters.callback = self._on_voters
        self.add_item(btn_voters)

        btn_edit = discord.ui.Button(label="Edit Ballot", style=discord.ButtonStyle.secondary, row=0)
        btn_edit.callback = self._on_edit
        self.add_item(btn_edit)

        sticky_lbl = "Sticky: N/A (DM)" if is_dm_only else f"Sticky: {'ON' if sticky else 'OFF'}"
        btn_sticky = discord.ui.Button(
            label=sticky_lbl,
            style=discord.ButtonStyle.secondary,
            disabled=is_dm_only,
            row=1,
        )
        btn_sticky.callback = self._on_sticky
        self.add_item(btn_sticky)

        btn_close = discord.ui.Button(
            label="Reopen Ballot" if closed else "Close Ballot",
            style=discord.ButtonStyle.success if closed else discord.ButtonStyle.danger,
            row=1,
        )
        btn_close.callback = self._on_toggle_close
        self.add_item(btn_close)

    async def _on_voters(self, interaction: discord.Interaction):
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            await interaction.response.send_message("Ballot not found.", ephemeral=True)
            return
        embed = build_voters_embed(poll, self.guild)
        await interaction.response.edit_message(content=None, embed=embed, view=self)

    async def _on_edit(self, interaction: discord.Interaction):
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            await interaction.response.send_message("Ballot not found.", ephemeral=True)
            return

        async def _after_edit(modal_inter: discord.Interaction):
            self.cog.save_data()
            new_view = PollPublicView(self.cog, self.poll_id)
            self.cog.bot.add_view(new_view)
            await self.cog.refresh_poll_message(self.poll_id, new_view)
            asyncio.create_task(self.cog.refresh_dm_messages(self.poll_id, new_view))
            self._build_items()
            await modal_inter.response.edit_message(content="Ballot updated live (syncing DMs in background).", embed=None, view=self)

        await interaction.response.send_modal(PollEditModal(poll, _after_edit))

    async def _on_sticky(self, interaction: discord.Interaction):
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            await interaction.response.send_message("Ballot not found.", ephemeral=True)
            return
        if poll.get("delivery") == "dm_only":
            await interaction.response.send_message("Sticky mode only applies to main-chat ballots.", ephemeral=True)
            return
        poll["sticky"] = not poll.get("sticky", False)
        self.cog.save_data()
        self.cog.msg_counts[self.poll_id] = 0
        self._build_items()
        state = f"ON (silent repost every {poll.get('sticky_threshold', DEFAULT_STICKY_THRESHOLD)} messages)" if poll["sticky"] else "OFF"
        await interaction.response.edit_message(content=f"Sticky mode is now **{state}**.", embed=None, view=self)

    async def _on_toggle_close(self, interaction: discord.Interaction):
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            await interaction.response.send_message("Ballot not found.", ephemeral=True)
            return
        poll["closed"] = not poll.get("closed", False)
        if poll["closed"]:
            poll["sticky"] = False
        self.cog.save_data()
        new_view = PollPublicView(self.cog, self.poll_id)
        self.cog.bot.add_view(new_view)
        await self.cog.refresh_poll_message(self.poll_id, new_view)
        asyncio.create_task(self.cog.refresh_dm_messages(self.poll_id, new_view))
        self._build_items()
        status_txt = "Ballot closed and locked (syncing DMs in background)." if poll["closed"] else "Ballot reopened (syncing DMs in background)."
        await interaction.response.edit_message(content=status_txt, embed=None, view=self)


class PollPublicView(discord.ui.View):
    def __init__(self, cog: "PollsCog", poll_id: str):
        super().__init__(timeout=None)
        self.cog = cog
        self.poll_id = poll_id
        self._build_items()

    def _resolve_guild(self, interaction: discord.Interaction, poll: dict) -> Optional[discord.Guild]:
        if interaction.guild:
            return interaction.guild
        gid = poll.get("guild_id")
        if gid and str(gid).isdigit():
            return self.cog.bot.get_guild(int(gid))
        return None

    def _build_items(self) -> None:
        self.clear_items()
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            return

        options: List[str] = poll.get("options", [])
        closed: bool = bool(poll.get("closed", False))

        if len(options) <= 4:
            for idx, opt in enumerate(options):
                btn = discord.ui.Button(
                    label=_short_btn_label(idx, opt, max_len=70),
                    style=discord.ButtonStyle.secondary,
                    disabled=closed,
                    custom_id=f"nrfc_poll:{self.poll_id}:vote:{idx}",
                    row=idx,
                )
                btn.callback = self._make_vote_cb(idx)
                self.add_item(btn)
            staff_row = len(options)
        else:
            multi = bool(poll.get("multi", False))
            sel_opts = [
                discord.SelectOption(label=f"{idx + 1:02d} · {opt[:90]}", value=str(idx))
                for idx, opt in enumerate(options[:10])
            ]
            sel = discord.ui.Select(
                placeholder="Select your answer...",
                min_values=1,
                max_values=len(sel_opts) if multi else 1,
                options=sel_opts,
                disabled=closed,
                custom_id=f"nrfc_poll:{self.poll_id}:select",
                row=0,
            )
            sel.callback = self._on_select_vote
            self.add_item(sel)
            staff_row = 1

        btn_staff = discord.ui.Button(
            label="Management",
            style=discord.ButtonStyle.secondary,
            custom_id=f"nrfc_poll:{self.poll_id}:staff",
            row=staff_row,
        )
        btn_staff.callback = self._on_staff
        self.add_item(btn_staff)

    def _make_vote_cb(self, idx: int):
        async def _cb(interaction: discord.Interaction):
            poll = self.cog.data.get("polls", {}).get(self.poll_id)
            if not poll:
                await interaction.response.send_message("This ballot is no longer active.", ephemeral=True)
                return
            guild = self._resolve_guild(interaction, poll)
            if poll.get("closed"):
                closed_view = PollPublicView(self.cog, self.poll_id)
                await interaction.response.edit_message(
                    embed=build_poll_embed(poll, guild, is_preview=False),
                    view=closed_view,
                )
                await interaction.followup.send("This ballot is closed.", ephemeral=True)
                return

            uid = str(interaction.user.id)
            votes = poll.setdefault("votes", {})
            current = list(votes.get(uid, []))
            multi = bool(poll.get("multi", False))

            if multi:
                if idx in current:
                    current.remove(idx)
                    action_txt = f"Removed selection: **{idx + 1:02d} · {poll['options'][idx]}**"
                else:
                    current.append(idx)
                    action_txt = f"Vote recorded: **{idx + 1:02d} · {poll['options'][idx]}**"
            else:
                if current == [idx]:
                    current = []
                    action_txt = "Your vote has been cleared."
                else:
                    current = [idx]
                    action_txt = f"Vote recorded: **{idx + 1:02d} · {poll['options'][idx]}**"

            if current:
                votes[uid] = sorted(set(current))
            else:
                votes.pop(uid, None)

            self.cog.save_data()
            embed = build_poll_embed(poll, guild, is_preview=False)
            await interaction.response.edit_message(embed=embed, view=self)

            # If voted from DM, immediately sync the Main Chat card too
            if interaction.guild is None and poll.get("message_id"):
                asyncio.create_task(self.cog.refresh_poll_message(self.poll_id))

            await interaction.followup.send(
                f"{action_txt}\n*Your response is private and never shown publicly.*",
                ephemeral=True,
            )
        return _cb

    async def _on_select_vote(self, interaction: discord.Interaction):
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            await interaction.response.send_message("This ballot is no longer active.", ephemeral=True)
            return
        guild = self._resolve_guild(interaction, poll)
        if poll.get("closed"):
            closed_view = PollPublicView(self.cog, self.poll_id)
            await interaction.response.edit_message(
                embed=build_poll_embed(poll, guild, is_preview=False),
                view=closed_view,
            )
            await interaction.followup.send("This ballot is closed.", ephemeral=True)
            return

        uid = str(interaction.user.id)
        chosen = sorted({int(v) for v in interaction.data.get("values", []) if str(v).isdigit()})
        poll.setdefault("votes", {})[uid] = chosen
        self.cog.save_data()
        picked_txt = ", ".join(f"**{i + 1:02d} · {poll['options'][i]}**" for i in chosen if 0 <= i < len(poll["options"]))
        embed = build_poll_embed(poll, guild, is_preview=False)
        await interaction.response.edit_message(embed=embed, view=self)

        if interaction.guild is None and poll.get("message_id"):
            asyncio.create_task(self.cog.refresh_poll_message(self.poll_id))

        await interaction.followup.send(
            f"Vote recorded: {picked_txt}\n*Your response is private and never shown publicly.*",
            ephemeral=True,
        )

    async def _on_staff(self, interaction: discord.Interaction):
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        guild = self._resolve_guild(interaction, poll or {})
        if not _is_admin(interaction.user, guild):
            await interaction.response.send_message(
                "This menu is restricted to Club Management. Your vote remains confidential.",
                ephemeral=True,
            )
            return
        panel = PollStaffPanelView(self.cog, self.poll_id, guild)
        await interaction.response.send_message(
            content="**Management Controls** — private to you:",
            view=panel,
            ephemeral=True,
        )


class PollSandboxStaffView(discord.ui.View):
    def __init__(self, parent: "PollSandboxPreviewView"):
        super().__init__(timeout=300)
        self.parent = parent
        self._build_items()

    def _build_items(self) -> None:
        self.clear_items()
        closed = bool(self.parent.poll["closed"])
        sticky = bool(self.parent.poll["sticky"])

        btn_voters = discord.ui.Button(label="View Voters", style=discord.ButtonStyle.secondary, row=0)
        btn_voters.callback = self._on_voters
        self.add_item(btn_voters)

        btn_edit = discord.ui.Button(label="Edit Ballot", style=discord.ButtonStyle.secondary, row=0)
        btn_edit.callback = self._on_edit
        self.add_item(btn_edit)

        btn_sticky = discord.ui.Button(
            label=f"Sticky: {'ON' if sticky else 'OFF'}",
            style=discord.ButtonStyle.secondary,
            row=1,
        )
        btn_sticky.callback = self._on_sticky
        self.add_item(btn_sticky)

        btn_close = discord.ui.Button(
            label="Reopen Ballot" if closed else "Close Ballot",
            style=discord.ButtonStyle.success if closed else discord.ButtonStyle.danger,
            row=1,
        )
        btn_close.callback = self._on_toggle_close
        self.add_item(btn_close)

    async def _on_voters(self, interaction: discord.Interaction):
        embed = build_voters_embed(self.parent.poll, self.parent.guild)
        await interaction.response.edit_message(content=None, embed=embed, view=self)

    async def _on_edit(self, interaction: discord.Interaction):
        async def _after_edit(modal_inter: discord.Interaction):
            self.parent._build_items()
            self._build_items()
            await modal_inter.response.edit_message(content="Preview ballot updated.", embed=None, view=self)

        await interaction.response.send_modal(PollEditModal(self.parent.poll, _after_edit))

    async def _on_sticky(self, interaction: discord.Interaction):
        self.parent.poll["sticky"] = not self.parent.poll["sticky"]
        self._build_items()
        state = "ON" if self.parent.poll["sticky"] else "OFF"
        await interaction.response.edit_message(content=f"Sticky mode is now **{state}**.", embed=None, view=self)

    async def _on_toggle_close(self, interaction: discord.Interaction):
        self.parent.poll["closed"] = not self.parent.poll["closed"]
        if self.parent.poll["closed"]:
            self.parent.poll["sticky"] = False
        self.parent._build_items()
        self._build_items()
        status_txt = "Preview ballot closed." if self.parent.poll["closed"] else "Preview ballot reopened."
        await interaction.response.edit_message(content=status_txt, embed=None, view=self)


class PollSandboxPreviewView(discord.ui.View):
    def __init__(self, guild: Optional[discord.Guild], tester: discord.abc.User):
        super().__init__(timeout=600)
        self.guild = guild
        self.poll = {
            "question": "Preferred Matchday Warmup Time?",
            "note": "Confidential club ballot — supports Main Chat + DM or DM Only.",
            "options": ["7:30 PM EST (30m warmup)", "7:45 PM EST (15m warmup)", "8:00 PM EST (Kickoff only)"],
            "sticky": True,
            "sticky_threshold": DEFAULT_STICKY_THRESHOLD,
            "multi": False,
            "closed": False,
            "votes": {
                "Alfie | ST": [0],
                "Kay | CAM": [0],
                "Zerox | DM": [0],
                "Solly | CB": [1],
                "Chaser | GK": [1],
                "Psephyr | LM": [2],
            },
        }
        self._build_items()

    def _build_items(self) -> None:
        self.clear_items()
        options = self.poll["options"]
        closed = bool(self.poll["closed"])

        for idx, opt in enumerate(options[:4]):
            btn = discord.ui.Button(
                label=_short_btn_label(idx, opt, max_len=70),
                style=discord.ButtonStyle.secondary,
                disabled=closed,
                row=idx,
            )
            btn.callback = self._make_vote_cb(idx)
            self.add_item(btn)

        staff_row = min(len(options), 4)
        btn_staff = discord.ui.Button(label="Management", style=discord.ButtonStyle.secondary, row=staff_row)
        btn_staff.callback = self._on_staff
        self.add_item(btn_staff)

    def _make_vote_cb(self, idx: int):
        async def _cb(interaction: discord.Interaction):
            uid = str(interaction.user.id)
            votes = self.poll["votes"]
            if votes.get(uid) == [idx]:
                votes.pop(uid, None)
            else:
                votes[uid] = [idx]
            embed = build_poll_embed(self.poll, self.guild, is_preview=True)
            await interaction.response.edit_message(embed=embed, view=self)
        return _cb

    async def _on_staff(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            content="**Management Controls (Preview)** — private to you:",
            view=PollSandboxStaffView(self),
            ephemeral=True,
        )


class PollsCog(commands.Cog):
    poll_group = app_commands.Group(
        name="poll",
        description="Create, preview, and manage confidential club ballots",
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.data: dict = self._load_data()
        self.msg_counts: Dict[str, int] = {}
        self.last_bump: Dict[str, float] = {}
        self._locks: Dict[str, asyncio.Lock] = {}

    def _load_data(self) -> dict:
        if POLLS_FILE.exists():
            try:
                return json.loads(POLLS_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"polls": {}}

    def save_data(self) -> None:
        POLLS_FILE.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    async def cog_load(self) -> None:
        for poll_id in list(self.data.get("polls", {}).keys()):
            self.bot.add_view(PollPublicView(self, poll_id))

    async def refresh_poll_message(self, poll_id: str, view: Optional[discord.ui.View] = None) -> None:
        poll = self.data.get("polls", {}).get(poll_id)
        if not poll or not poll.get("message_id") or not poll.get("channel_id"):
            return
        guild = self.bot.get_guild(int(poll["guild_id"]))
        if not guild:
            return
        channel = guild.get_channel(int(poll["channel_id"]))
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            return
        try:
            msg = await channel.fetch_message(int(poll["message_id"]))
            embed = build_poll_embed(poll, guild, is_preview=False)
            await msg.edit(embed=embed, view=view or PollPublicView(self, poll_id))
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass

    async def refresh_dm_messages(self, poll_id: str, view: Optional[discord.ui.View] = None) -> None:
        poll = self.data.get("polls", {}).get(poll_id)
        if not poll:
            return
        dm_map: Dict[str, Dict[str, str]] = poll.get("dm_messages", {})
        if not dm_map:
            return
        guild = self.bot.get_guild(int(poll["guild_id"])) if poll.get("guild_id") else None
        embed = build_poll_embed(poll, guild, is_preview=False)
        target_view = view or PollPublicView(self, poll_id)

        for uid_str, ref in list(dm_map.items()):
            try:
                user = self.bot.get_user(int(uid_str)) or await self.bot.fetch_user(int(uid_str))
                dm_ch = user.dm_channel or await user.create_dm()
                msg = await dm_ch.fetch_message(int(ref["message_id"]))
                await msg.edit(embed=embed, view=target_view)
            except Exception:
                pass
            await asyncio.sleep(0.3)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return

        cid = str(message.channel.id)
        active_sticky_ids = [
            pid
            for pid, p in self.data.get("polls", {}).items()
            if p.get("channel_id") == cid
            and p.get("message_id")
            and p.get("delivery") != "dm_only"
            and p.get("sticky")
            and not p.get("closed")
        ]
        if not active_sticky_ids:
            return

        for pid in active_sticky_ids:
            lock = self._locks.setdefault(pid, asyncio.Lock())
            async with lock:
                poll = self.data.get("polls", {}).get(pid)
                if not poll or not poll.get("sticky") or poll.get("closed"):
                    continue

                self.msg_counts[pid] = self.msg_counts.get(pid, 0) + 1
                threshold = int(poll.get("sticky_threshold", DEFAULT_STICKY_THRESHOLD))
                now = time.time()
                elapsed = now - self.last_bump.get(pid, 0.0)

                if self.msg_counts[pid] < threshold or elapsed < STICKY_COOLDOWN_SECONDS:
                    continue

                self.msg_counts[pid] = 0
                self.last_bump[pid] = now

                old_mid = poll.get("message_id")
                if old_mid and str(old_mid).isdigit():
                    try:
                        old_msg = await message.channel.fetch_message(int(old_mid))
                        await old_msg.delete()
                    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                        pass

                view = PollPublicView(self, pid)
                embed = build_poll_embed(poll, message.guild, is_preview=False)
                try:
                    sent = await message.channel.send(embed=embed, view=view, silent=True)
                    poll["message_id"] = str(sent.id)
                    self.save_data()
                    self.bot.add_view(view)
                except (discord.Forbidden, discord.HTTPException):
                    pass

    async def _poll_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> List[app_commands.Choice[str]]:
        gid = str(interaction.guild_id or "")
        q = current.lower().strip()
        polls = [
            p
            for p in self.data.get("polls", {}).values()
            if p.get("guild_id") == gid
        ]
        polls.sort(key=lambda x: int(x.get("created_at", 0)), reverse=True)
        choices: List[app_commands.Choice[str]] = []
        for p in polls:
            pid = p.get("id", "")
            status = "CLOSED" if p.get("closed") else "OPEN"
            mode_tag = "DM" if p.get("delivery") == "dm_only" else "MAIN+DM"
            v_cnt = len(p.get("votes", {}))
            label = f"[{status} · {mode_tag}] {p.get('question', 'Ballot')[:55]} ({v_cnt} votes)"
            if not q or q in label.lower() or q in pid.lower():
                choices.append(app_commands.Choice(name=label[:100], value=pid))
        return choices[:25]

    @poll_group.command(name="preview", description="Preview the confidential club ballot privately")
    async def poll_preview(self, interaction: discord.Interaction):
        view = PollSandboxPreviewView(interaction.guild, interaction.user)
        embed = build_poll_embed(view.poll, interaction.guild, is_preview=True)
        await interaction.response.send_message(
            embed=embed,
            view=view,
            ephemeral=True,
        )

    @poll_group.command(name="create", description="Create a ballot (Post in Main Chat + DM, or Send to DM Only)")
    @app_commands.describe(
        delivery="Choose whether to post in Main Chat + DM or send to DM only",
        dm_role="Optional role to receive DMs (defaults to @Comp)",
        channel="Optional main chat channel override (defaults to #club-chat)",
    )
    @app_commands.choices(
        delivery=[
            app_commands.Choice(name="Post in Main Chat + Send to DM", value="main_and_dm"),
            app_commands.Choice(name="Send to DM Only", value="dm_only"),
        ]
    )
    async def poll_create(
        self,
        interaction: discord.Interaction,
        delivery: Optional[app_commands.Choice[str]] = None,
        dm_role: Optional[discord.Role] = None,
        channel: Optional[discord.TextChannel] = None,
    ):
        if not _is_admin(interaction.user, interaction.guild):
            await interaction.response.send_message("Only Club Management can create ballots.", ephemeral=True)
            return

        main_ch = channel or _find_main_channel(interaction.guild)
        target_id = main_ch.id if main_ch else interaction.channel_id
        chosen_delivery = delivery.value if delivery else "main_and_dm"

        default_role = dm_role or _find_default_dm_role(interaction.guild)
        role_ids = [str(default_role.id)] if default_role else []

        await interaction.response.send_modal(
            PollDraftModal(
                self,
                target_id,
                initial_delivery=chosen_delivery,
                initial_role_ids=role_ids,
            )
        )

    @poll_group.command(name="manage", description="View voters, edit, or close any active or DM-only ballot")
    @app_commands.describe(ballot="Select a ballot to audit or manage")
    @app_commands.autocomplete(ballot=_poll_autocomplete)
    async def poll_manage(self, interaction: discord.Interaction, ballot: str):
        if not _is_admin(interaction.user, interaction.guild):
            await interaction.response.send_message("Only Club Management can manage ballots.", ephemeral=True)
            return
        poll = self.data.get("polls", {}).get(ballot.strip())
        if not poll:
            await interaction.response.send_message("Ballot not found.", ephemeral=True)
            return
        embed = build_poll_embed(poll, interaction.guild, is_preview=False)
        panel = PollStaffPanelView(self, poll["id"], interaction.guild)
        await interaction.response.send_message(
            content=f"**Management Controls** — Ballot `{poll['id']}`:",
            embed=embed,
            view=panel,
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(PollsCog(bot))
