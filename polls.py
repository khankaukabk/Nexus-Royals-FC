import asyncio
import json
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands

POLLS_FILE = Path("polls_data.json")
GOLD_COLOR = 0xD4AF37
CLOSED_COLOR = 0x6C757D
DEFAULT_STICKY_THRESHOLD = 6
STICKY_COOLDOWN_SECONDS = 30
NUM_EMOJIS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]


def _is_admin(user: discord.abc.User) -> bool:
    if not isinstance(user, discord.Member):
        return False
    perms = user.guild_permissions
    return perms.administrator or perms.manage_guild or perms.manage_messages


def _progress_bar(count: int, total: int, width: int = 12) -> str:
    if total <= 0:
        return "░" * width
    filled = round((count / total) * width)
    filled = max(0, min(width, filled))
    return ("█" * filled) + ("░" * (width - filled))


def _short_btn_label(idx: int, text: str, max_len: int = 38) -> str:
    prefix = f"{idx + 1} · "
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
    sticky: bool = bool(poll.get("sticky", False))
    multi: bool = bool(poll.get("multi", False))
    note: str = (poll.get("note") or "").strip()

    counts = [0] * len(options)
    unique_voters = 0
    for uid, picks in votes.items():
        valid = [i for i in picks if 0 <= i < len(options)]
        if valid:
            unique_voters += 1
            for i in valid:
                counts[i] += 1

    total_votes = sum(counts)

    badges: List[str] = [
        "🔴 Closed" if closed else "🟢 Live",
        "🔒 Anonymous",
        "☑️ Multi-Vote" if multi else "1️⃣ Single Vote",
    ]
    if sticky and not closed:
        badges.append("📌 Sticky")
    if is_preview:
        badges.append("👀 Preview")

    lines: List[str] = [" • ".join(badges)]
    if note:
        lines.append(f"*{note}*")
    lines.append("────────────────")

    for idx, opt in enumerate(options):
        c = counts[idx]
        pct = round((c / total_votes) * 100) if total_votes > 0 else 0
        bar = _progress_bar(c, total_votes, width=12)
        num_icon = NUM_EMOJIS[idx] if idx < len(NUM_EMOJIS) else f"`{idx + 1}.`"
        v_word = "vote" if c == 1 else "votes"
        lines.append(f"{num_icon} **{opt}**")
        lines.append(f"`{bar}` **{pct}%** · {c} {v_word}")
        lines.append("")

    desc = "\n".join(lines).strip()
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    title_prefix = "📊 " if not closed else "🏁 "
    embed = discord.Embed(
        title=f"{title_prefix}{poll.get('question', 'Club Poll')}",
        description=desc,
        color=CLOSED_COLOR if closed else GOLD_COLOR,
    )

    if guild and guild.icon:
        embed.set_author(name="NEXUS ROYALS FC", icon_url=guild.icon.url)
    else:
        embed.set_author(name="NEXUS ROYALS FC")

    voter_lbl = f"{unique_voters} voter" if unique_voters == 1 else f"{unique_voters} voters"
    if closed:
        footer_text = f"Poll Ended  •  {voter_lbl} ({total_votes} total)  •  Voters hidden (Admin-only)"
    elif is_preview:
        footer_text = f"Preview Mode  •  {voter_lbl}  •  Tap buttons below to test"
    else:
        footer_text = f"{voter_lbl}  •  Tap a button to vote  •  Voters hidden (Admin-only)"
    embed.set_footer(text=footer_text)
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

    lines: List[str] = [f"**Total Unique Voters:** `{unique_voters}`", "────────────────"]
    for idx, opt in enumerate(options):
        num_icon = NUM_EMOJIS[idx] if idx < len(NUM_EMOJIS) else f"`{idx + 1}.`"
        voters_list = by_opt[idx]
        lines.append(f"{num_icon} **{opt}** (`{len(voters_list)}`)")
        if voters_list:
            lines.append(", ".join(voters_list))
        else:
            lines.append("*No votes yet*")
        lines.append("")

    desc = "\n".join(lines).strip()
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    embed = discord.Embed(
        title=f"👁️ Admin Voter Breakdown — {poll.get('question', 'Poll')[:180]}",
        description=desc,
        color=GOLD_COLOR,
    )
    embed.set_footer(text="Only visible to you (Admin-only)")
    return embed


class PollDraftModal(discord.ui.Modal, title="Create New Poll"):
    question_input = discord.ui.TextInput(
        label="Poll Question",
        placeholder="e.g., Best night for NACL Pro practice?",
        style=discord.TextStyle.short,
        required=True,
        max_length=200,
    )
    options_input = discord.ui.TextInput(
        label="Options (one per line, 2 to 10)",
        placeholder="Monday 9 PM EST\nWednesday 9 PM EST\nFriday 9 PM EST",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=900,
    )
    note_input = discord.ui.TextInput(
        label="Details / Note (optional)",
        placeholder="e.g., Vote before Sunday 8 PM EST",
        style=discord.TextStyle.short,
        required=False,
        max_length=240,
    )
    sticky_input = discord.ui.TextInput(
        label="Sticky Bump (messages, 0 = off)",
        placeholder="6 (reposts silently at bottom every 6 chat messages)",
        style=discord.TextStyle.short,
        required=False,
        max_length=3,
    )

    def __init__(
        self,
        cog: "PollsCog",
        channel_id: int,
        existing_draft: Optional[dict] = None,
    ):
        super().__init__()
        self.cog = cog
        self.channel_id = channel_id
        self.existing_draft = existing_draft
        if existing_draft:
            self.title = "Edit Poll Draft"
            self.question_input.default = existing_draft.get("question", "")
            self.options_input.default = "\n".join(existing_draft.get("options", []))
            self.note_input.default = existing_draft.get("note", "")
            thresh = existing_draft.get("sticky_threshold", DEFAULT_STICKY_THRESHOLD)
            self.sticky_input.default = str(thresh if existing_draft.get("sticky", True) else 0)
        else:
            self.sticky_input.default = str(DEFAULT_STICKY_THRESHOLD)

    async def on_submit(self, interaction: discord.Interaction):
        question = " ".join(self.question_input.value.split()).strip()
        raw_opts = [line.strip() for line in self.options_input.value.splitlines() if line.strip()]
        if len(raw_opts) < 2 or len(raw_opts) > 10:
            await interaction.response.send_message(
                "Please enter between **2 and 10 options** (one per line).",
                ephemeral=True,
            )
            return

        note = " ".join((self.note_input.value or "").split()).strip()
        raw_thresh = (self.sticky_input.value or "").strip()
        if raw_thresh.isdigit():
            thresh = int(raw_thresh)
        else:
            thresh = DEFAULT_STICKY_THRESHOLD

        sticky_on = thresh > 0
        draft = {
            "question": question,
            "options": raw_opts,
            "note": note,
            "sticky": sticky_on,
            "sticky_threshold": max(1, thresh) if sticky_on else DEFAULT_STICKY_THRESHOLD,
            "multi": bool(self.existing_draft.get("multi", False)) if self.existing_draft else False,
            "closed": False,
            "votes": {},
        }
        view = PollDraftPreviewView(self.cog, self.channel_id, draft)
        embed = build_poll_embed(draft, interaction.guild, is_preview=True)
        msg = "Private preview — adjust settings or tap **Publish Poll** to post it live:"
        if self.existing_draft:
            await interaction.response.edit_message(content=msg, embed=embed, view=view)
        else:
            await interaction.response.send_message(content=msg, embed=embed, view=view, ephemeral=True)


class PollDraftPreviewView(discord.ui.View):
    def __init__(self, cog: "PollsCog", channel_id: int, draft: dict):
        super().__init__(timeout=600)
        self.cog = cog
        self.channel_id = channel_id
        self.draft = draft
        self._build_items()

    def _build_items(self) -> None:
        self.clear_items()

        btn_pub = discord.ui.Button(label="Publish Poll", emoji="🚀", style=discord.ButtonStyle.success, row=0)
        btn_pub.callback = self._on_publish
        self.add_item(btn_pub)

        btn_edit = discord.ui.Button(label="Edit Draft", emoji="✏️", style=discord.ButtonStyle.secondary, row=0)
        btn_edit.callback = self._on_edit
        self.add_item(btn_edit)

        sticky_on = bool(self.draft.get("sticky", False))
        btn_sticky = discord.ui.Button(
            label=f"Sticky: {'ON' if sticky_on else 'OFF'}",
            emoji="📌",
            style=discord.ButtonStyle.primary if sticky_on else discord.ButtonStyle.secondary,
            row=0,
        )
        btn_sticky.callback = self._on_toggle_sticky
        self.add_item(btn_sticky)

        multi_on = bool(self.draft.get("multi", False))
        btn_multi = discord.ui.Button(
            label=f"Multi-Vote: {'ON' if multi_on else 'OFF'}",
            emoji="☑️",
            style=discord.ButtonStyle.primary if multi_on else discord.ButtonStyle.secondary,
            row=1,
        )
        btn_multi.callback = self._on_toggle_multi
        self.add_item(btn_multi)

        btn_cancel = discord.ui.Button(label="Cancel", style=discord.ButtonStyle.danger, row=1)
        btn_cancel.callback = self._on_cancel
        self.add_item(btn_cancel)

    async def _on_publish(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            await interaction.edit_original_response(content="Could not find target channel.", embed=None, view=None)
            return

        poll_id = uuid.uuid4().hex[:8]
        poll = {
            "id": poll_id,
            "guild_id": str(interaction.guild_id),
            "channel_id": str(channel.id),
            "message_id": "",
            "creator_id": str(interaction.user.id),
            "created_at": int(time.time()),
            "question": self.draft["question"],
            "options": self.draft["options"],
            "note": self.draft.get("note", ""),
            "sticky": bool(self.draft.get("sticky", False)),
            "sticky_threshold": int(self.draft.get("sticky_threshold", DEFAULT_STICKY_THRESHOLD)),
            "multi": bool(self.draft.get("multi", False)),
            "closed": False,
            "votes": {},
        }
        self.cog.data.setdefault("polls", {})[poll_id] = poll
        view = PollPublicView(self.cog, poll_id)
        embed = build_poll_embed(poll, interaction.guild, is_preview=False)
        sent = await channel.send(embed=embed, view=view)
        poll["message_id"] = str(sent.id)
        self.cog.save_data()
        self.cog.bot.add_view(view)
        self.cog.last_bump[poll_id] = time.time()
        self.cog.msg_counts[poll_id] = 0

        await interaction.edit_original_response(
            content=f"Published poll `{poll_id}` in {channel.mention}!",
            embed=None,
            view=None,
        )

    async def _on_edit(self, interaction: discord.Interaction):
        await interaction.response.send_modal(PollDraftModal(self.cog, self.channel_id, existing_draft=self.draft))

    async def _on_toggle_sticky(self, interaction: discord.Interaction):
        self.draft["sticky"] = not self.draft.get("sticky", False)
        self._build_items()
        embed = build_poll_embed(self.draft, interaction.guild, is_preview=True)
        await interaction.response.edit_message(embed=embed, view=self)

    async def _on_toggle_multi(self, interaction: discord.Interaction):
        self.draft["multi"] = not self.draft.get("multi", False)
        self._build_items()
        embed = build_poll_embed(self.draft, interaction.guild, is_preview=True)
        await interaction.response.edit_message(embed=embed, view=self)

    async def _on_cancel(self, interaction: discord.Interaction):
        await interaction.response.edit_message(content="Poll draft cancelled.", embed=None, view=None)


class PollEditModal(discord.ui.Modal, title="Edit Live Poll"):
    question_input = discord.ui.TextInput(
        label="Poll Question",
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
        label="Details / Note (optional)",
        style=discord.TextStyle.short,
        required=False,
        max_length=240,
    )
    sticky_input = discord.ui.TextInput(
        label="Sticky Bump (messages, 0 = off)",
        style=discord.TextStyle.short,
        required=False,
        max_length=3,
    )

    def __init__(
        self,
        poll: dict,
        on_save_cb,
    ):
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
                "Please enter between **2 and 10 options** (one per line).",
                ephemeral=True,
            )
            return

        note = " ".join((self.note_input.value or "").split()).strip()
        raw_thresh = (self.sticky_input.value or "").strip()
        thresh = int(raw_thresh) if raw_thresh.isdigit() else self.poll.get("sticky_threshold", DEFAULT_STICKY_THRESHOLD)

        self.poll["question"] = question
        self.poll["options"] = raw_opts
        self.poll["note"] = note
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


class PollPublicView(discord.ui.View):
    def __init__(self, cog: "PollsCog", poll_id: str):
        super().__init__(timeout=None)
        self.cog = cog
        self.poll_id = poll_id
        self._build_items()

    def _build_items(self) -> None:
        self.clear_items()
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            return

        options: List[str] = poll.get("options", [])
        closed: bool = bool(poll.get("closed", False))
        sticky: bool = bool(poll.get("sticky", False))

        for idx, opt in enumerate(options[:10]):
            row = 0 if idx < 5 else 1
            btn = discord.ui.Button(
                label=_short_btn_label(idx, opt),
                style=discord.ButtonStyle.secondary if closed else discord.ButtonStyle.primary,
                disabled=closed,
                custom_id=f"nrfc_poll:{self.poll_id}:vote:{idx}",
                row=row,
            )
            btn.callback = self._make_vote_cb(idx)
            self.add_item(btn)

        admin_row = 1 if len(options) <= 5 else 2

        btn_voters = discord.ui.Button(
            label="Voters",
            emoji="👁️",
            style=discord.ButtonStyle.secondary,
            custom_id=f"nrfc_poll:{self.poll_id}:voters",
            row=admin_row,
        )
        btn_voters.callback = self._on_voters
        self.add_item(btn_voters)

        btn_edit = discord.ui.Button(
            label="Edit",
            emoji="✏️",
            style=discord.ButtonStyle.secondary,
            custom_id=f"nrfc_poll:{self.poll_id}:edit",
            row=admin_row,
        )
        btn_edit.callback = self._on_edit
        self.add_item(btn_edit)

        btn_sticky = discord.ui.Button(
            label="Sticky: ON" if sticky else "Sticky: OFF",
            emoji="📌",
            style=discord.ButtonStyle.success if sticky else discord.ButtonStyle.secondary,
            custom_id=f"nrfc_poll:{self.poll_id}:sticky",
            row=admin_row,
        )
        btn_sticky.callback = self._on_sticky
        self.add_item(btn_sticky)

        btn_close = discord.ui.Button(
            label="Reopen" if closed else "End Poll",
            emoji="🔓" if closed else "🔒",
            style=discord.ButtonStyle.success if closed else discord.ButtonStyle.danger,
            custom_id=f"nrfc_poll:{self.poll_id}:close",
            row=admin_row,
        )
        btn_close.callback = self._on_toggle_close
        self.add_item(btn_close)

    def _make_vote_cb(self, idx: int):
        async def _cb(interaction: discord.Interaction):
            poll = self.cog.data.get("polls", {}).get(self.poll_id)
            if not poll:
                await interaction.response.send_message("This poll no longer exists.", ephemeral=True)
                return
            if poll.get("closed"):
                await interaction.response.send_message("This poll has ended.", ephemeral=True)
                return

            uid = str(interaction.user.id)
            votes = poll.setdefault("votes", {})
            current = list(votes.get(uid, []))
            multi = bool(poll.get("multi", False))

            if multi:
                if idx in current:
                    current.remove(idx)
                    action_txt = f"Removed vote for **{poll['options'][idx]}**."
                else:
                    current.append(idx)
                    action_txt = f"Voted for **{poll['options'][idx]}**."
            else:
                if current == [idx]:
                    current = []
                    action_txt = "Removed your vote."
                else:
                    current = [idx]
                    action_txt = f"Voted for **{poll['options'][idx]}**."

            if current:
                votes[uid] = sorted(set(current))
            else:
                votes.pop(uid, None)

            self.cog.save_data()
            embed = build_poll_embed(poll, interaction.guild, is_preview=False)
            await interaction.response.edit_message(embed=embed, view=self)
            await interaction.followup.send(f"🔒 {action_txt} *(Anonymous — visible to admins only)*", ephemeral=True)
        return _cb

    async def _on_voters(self, interaction: discord.Interaction):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("🔒 Voter identities are visible to admins only.", ephemeral=True)
            return
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            await interaction.response.send_message("Poll not found.", ephemeral=True)
            return
        embed = build_voters_embed(poll, interaction.guild)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def _on_edit(self, interaction: discord.Interaction):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Only admins can edit polls.", ephemeral=True)
            return
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            await interaction.response.send_message("Poll not found.", ephemeral=True)
            return

        async def _after_edit(modal_inter: discord.Interaction):
            self.cog.save_data()
            new_view = PollPublicView(self.cog, self.poll_id)
            self.cog.bot.add_view(new_view)
            await self.cog.refresh_poll_message(self.poll_id, new_view)
            await modal_inter.response.send_message("✅ Poll updated live!", ephemeral=True)

        await interaction.response.send_modal(PollEditModal(poll, _after_edit))

    async def _on_sticky(self, interaction: discord.Interaction):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Only admins can toggle sticky mode.", ephemeral=True)
            return
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            await interaction.response.send_message("Poll not found.", ephemeral=True)
            return
        poll["sticky"] = not poll.get("sticky", False)
        self.cog.save_data()
        self.cog.msg_counts[self.poll_id] = 0
        self._build_items()
        embed = build_poll_embed(poll, interaction.guild, is_preview=False)
        await interaction.response.edit_message(embed=embed, view=self)
        state = f"ON (repost silently every {poll.get('sticky_threshold', DEFAULT_STICKY_THRESHOLD)} msgs)" if poll["sticky"] else "OFF"
        await interaction.followup.send(f"📌 Sticky mode is now **{state}**.", ephemeral=True)

    async def _on_toggle_close(self, interaction: discord.Interaction):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Only admins can end or reopen polls.", ephemeral=True)
            return
        poll = self.cog.data.get("polls", {}).get(self.poll_id)
        if not poll:
            await interaction.response.send_message("Poll not found.", ephemeral=True)
            return
        poll["closed"] = not poll.get("closed", False)
        if poll["closed"]:
            poll["sticky"] = False
        self.cog.save_data()
        self._build_items()
        embed = build_poll_embed(poll, interaction.guild, is_preview=False)
        await interaction.response.edit_message(embed=embed, view=self)
        status_txt = "🔒 Poll ended and locked." if poll["closed"] else "🔓 Poll reopened for voting."
        await interaction.followup.send(status_txt, ephemeral=True)


class PollSandboxPreviewView(discord.ui.View):
    def __init__(self, guild: Optional[discord.Guild], tester: discord.abc.User):
        super().__init__(timeout=600)
        self.guild = guild
        self.poll = {
            "question": "Preferred Matchday Warmup Time?",
            "note": "Anonymous poll — only admins can view voter names.",
            "options": ["7:30 PM EST (30m warmup)", "7:45 PM EST (15m warmup)", "8:00 PM EST (Jump straight in)"],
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
        sticky = bool(self.poll["sticky"])

        for idx, opt in enumerate(options[:10]):
            row = 0 if idx < 5 else 1
            btn = discord.ui.Button(
                label=_short_btn_label(idx, opt),
                style=discord.ButtonStyle.secondary if closed else discord.ButtonStyle.primary,
                disabled=closed,
                row=row,
            )
            btn.callback = self._make_vote_cb(idx)
            self.add_item(btn)

        admin_row = 1 if len(options) <= 5 else 2

        btn_voters = discord.ui.Button(label="Voters", emoji="👁️", style=discord.ButtonStyle.secondary, row=admin_row)
        btn_voters.callback = self._on_voters
        self.add_item(btn_voters)

        btn_edit = discord.ui.Button(label="Edit", emoji="✏️", style=discord.ButtonStyle.secondary, row=admin_row)
        btn_edit.callback = self._on_edit
        self.add_item(btn_edit)

        btn_sticky = discord.ui.Button(
            label="Sticky: ON" if sticky else "Sticky: OFF",
            emoji="📌",
            style=discord.ButtonStyle.success if sticky else discord.ButtonStyle.secondary,
            row=admin_row,
        )
        btn_sticky.callback = self._on_sticky
        self.add_item(btn_sticky)

        btn_close = discord.ui.Button(
            label="Reopen" if closed else "End Poll",
            emoji="🔓" if closed else "🔒",
            style=discord.ButtonStyle.success if closed else discord.ButtonStyle.danger,
            row=admin_row,
        )
        btn_close.callback = self._on_toggle_close
        self.add_item(btn_close)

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

    async def _on_voters(self, interaction: discord.Interaction):
        embed = build_voters_embed(self.poll, self.guild)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def _on_edit(self, interaction: discord.Interaction):
        async def _after_edit(modal_inter: discord.Interaction):
            self._build_items()
            embed = build_poll_embed(self.poll, self.guild, is_preview=True)
            await modal_inter.response.edit_message(embed=embed, view=self)

        await interaction.response.send_modal(PollEditModal(self.poll, _after_edit))

    async def _on_sticky(self, interaction: discord.Interaction):
        self.poll["sticky"] = not self.poll["sticky"]
        self._build_items()
        embed = build_poll_embed(self.poll, self.guild, is_preview=True)
        await interaction.response.edit_message(embed=embed, view=self)

    async def _on_toggle_close(self, interaction: discord.Interaction):
        self.poll["closed"] = not self.poll["closed"]
        if self.poll["closed"]:
            self.poll["sticky"] = False
        self._build_items()
        embed = build_poll_embed(self.poll, self.guild, is_preview=True)
        await interaction.response.edit_message(embed=embed, view=self)


class PollsCog(commands.Cog):
    poll_group = app_commands.Group(
        name="poll",
        description="Create, preview, and manage anonymous sticky club polls",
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
        if not poll or not poll.get("message_id"):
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

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return

        cid = str(message.channel.id)
        active_sticky_ids = [
            pid
            for pid, p in self.data.get("polls", {}).items()
            if p.get("channel_id") == cid and p.get("sticky") and not p.get("closed")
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

    @poll_group.command(name="preview", description="Preview a mobile-friendly anonymous sticky poll privately")
    async def poll_preview(self, interaction: discord.Interaction):
        view = PollSandboxPreviewView(interaction.guild, interaction.user)
        embed = build_poll_embed(view.poll, interaction.guild, is_preview=True)
        await interaction.response.send_message(
            content="Private sandbox preview — test voting, **Voters** (Admin), **Edit**, **Sticky**, and **End Poll**:",
            embed=embed,
            view=view,
            ephemeral=True,
        )

    @poll_group.command(name="create", description="Create a new anonymous poll (with private preview before posting)")
    @app_commands.describe(channel="Optional channel to post in (defaults to current channel)")
    async def poll_create(
        self,
        interaction: discord.Interaction,
        channel: Optional[discord.TextChannel] = None,
    ):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Only admins can create polls.", ephemeral=True)
            return
        target_id = channel.id if channel else interaction.channel_id
        await interaction.response.send_modal(PollDraftModal(self, target_id))


async def setup(bot: commands.Bot):
    await bot.add_cog(PollsCog(bot))
