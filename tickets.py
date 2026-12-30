import asyncio
from datetime import datetime, timezone
import html
import io
import json
from pathlib import Path
import discord
from discord import app_commands
from discord.ext import commands, tasks

DATA_PATH = Path(__file__).parent / "tickets_data.json"
START_NUMBER = 350
INACTIVITY_PING_HOURS = 5
AUTO_CLOSE_HOURS = 24
ROYAL_GOLD = 0xD4AF37
COLOR_CLOSED = 0xE67E22


def load_data() -> dict:
    if DATA_PATH.exists():
        try:
            return json.loads(DATA_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"guilds": {}, "tickets": {}}


def save_data(data: dict) -> None:
    DATA_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def parse_iso_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def get_guild_cfg(guild_id: int) -> dict:
    data = load_data()
    return data["guilds"].get(str(guild_id), {})


def update_guild_cfg(guild_id: int, **kwargs) -> None:
    data = load_data()
    gcfg = data["guilds"].setdefault(str(guild_id), {})
    gcfg.update(kwargs)
    save_data(data)


def next_ticket_number(guild_id: int) -> int:
    data = load_data()
    gcfg = data["guilds"].setdefault(str(guild_id), {})
    default_base = START_NUMBER - 1
    current = int(gcfg.get("counter", default_base))
    if current < default_base:
        current = default_base
    num = current + 1
    gcfg["counter"] = num
    save_data(data)
    return num


def format_discord_name(username: str) -> str:
    cleaned = [c if c.isalnum() else "-" for c in username.lower()]
    slug = "-".join(part for part in "".join(cleaned).split("-") if part)
    return slug[:22] or "member"


def get_ticket_meta(channel_id: int) -> dict | None:
    return load_data()["tickets"].get(str(channel_id))


def set_ticket_meta(channel_id: int, meta: dict) -> None:
    data = load_data()
    data["tickets"][str(channel_id)] = meta
    save_data(data)


def delete_ticket_meta(channel_id: int) -> None:
    data = load_data()
    if str(channel_id) in data["tickets"]:
        del data["tickets"][str(channel_id)]
        save_data(data)


def is_staff_member(member: discord.Member, guild_cfg: dict) -> bool:
    if member.guild_permissions.administrator or member.guild_permissions.manage_channels:
        return True
    staff_role_id = guild_cfg.get("staff_role_id")
    return bool(staff_role_id and any(r.id == staff_role_id for r in member.roles))


async def resolve_member(guild: discord.Guild, user_id: int) -> discord.Member | None:
    member = guild.get_member(user_id)
    if member is not None:
        return member
    try:
        return await guild.fetch_member(user_id)
    except (discord.NotFound, discord.HTTPException):
        return None


async def build_html_transcript(
    channel: discord.TextChannel, meta: dict
) -> tuple[discord.File, int]:
    messages = [m async for m in channel.history(limit=500, oldest_first=True)]
    rows = []
    for m in messages:
        ts = m.created_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        author = html.escape(f"{m.author.display_name} ({m.author})")
        avatar = html.escape(m.author.display_avatar.url)
        body = html.escape(m.content or "").replace("\n", "<br>")

        extras = []
        for emb in m.embeds:
            e_title = f"<div class='emb-title'>{html.escape(emb.title)}</div>" if emb.title else ""
            e_desc = (
                f"<div class='emb-desc'>{html.escape(emb.description).replace(chr(10), '<br>')}</div>"
                if emb.description
                else ""
            )
            fields_html = "".join(
                f"<div class='emb-field'><strong>{html.escape(f.name)}:</strong> "
                f"{html.escape(f.value).replace(chr(10), '<br>')}</div>"
                for f in emb.fields
            )
            extras.append(f"<div class='embed'>{e_title}{e_desc}{fields_html}</div>")

        for att in m.attachments:
            url = html.escape(att.url)
            fname = html.escape(att.filename)
            extras.append(
                f"<div class='att'>Attachment: <a href='{url}' target='_blank'>{fname}</a></div>"
            )

        rows.append(
            f"""
            <div class="msg">
                <img class="avatar" src="{avatar}" alt="">
                <div class="content">
                    <div class="meta"><span class="author">{author}</span><span class="ts">{ts}</span></div>
                    <div class="text">{body}</div>
                    {''.join(extras)}
                </div>
            </div>
            """
        )

    title = html.escape(f"#{channel.name} - Nexus Royals FC Transcript")
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
  body {{ background:#1e1f22; color:#dbdee1; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; margin:0; padding:24px; }}
  .header {{ border-bottom:1px solid #3f4147; padding-bottom:16px; margin-bottom:20px; }}
  .header h1 {{ color:#d4af37; margin:0 0 6px 0; font-size:20px; }}
  .header .sub {{ color:#949ba4; font-size:13px; }}
  .msg {{ display:flex; gap:12px; padding:8px 0; border-bottom:1px solid #2b2d31; }}
  .avatar {{ width:38px; height:38px; border-radius:50%; flex-shrink:0; }}
  .meta {{ margin-bottom:4px; }}
  .author {{ font-weight:600; color:#f2f3f5; margin-right:8px; }}
  .ts {{ color:#949ba4; font-size:12px; }}
  .text {{ line-height:1.45; font-size:14px; word-break:break-word; }}
  .embed {{ background:#2b2d31; border-left:4px solid #d4af37; padding:10px 12px; border-radius:4px; margin-top:6px; max-width:560px; }}
  .emb-title {{ font-weight:700; color:#fff; margin-bottom:4px; }}
  .emb-desc {{ font-size:13px; margin-bottom:6px; }}
  .emb-field {{ font-size:13px; margin-top:4px; }}
  .att {{ margin-top:6px; font-size:13px; }}
  a {{ color:#00a8fc; text-decoration:none; }}
</style>
</head>
<body>
  <div class="header">
    <h1>{title}</h1>
    <div class="sub">Ticket #{meta.get('number', '?')} | Section: {html.escape(meta.get('label', 'Ticket'))} | Messages: {len(messages)}</div>
  </div>
  {''.join(rows)}
</body>
</html>"""

    buf = io.BytesIO(doc.encode("utf-8"))
    return discord.File(buf, filename=f"transcript-{channel.name}.html"), len(messages)


async def send_transcript_to_logs(
    guild: discord.Guild,
    channel: discord.TextChannel,
    meta: dict,
    actor: discord.abc.User,
    action_label: str,
    dm_owner: bool = False,
) -> discord.TextChannel | None:
    cfg = get_guild_cfg(guild.id)
    log_ch = guild.get_channel(cfg["log_channel_id"]) if cfg.get("log_channel_id") else None

    summary = discord.Embed(
        title=f"Ticket #{meta.get('number', 0)} - {action_label}",
        color=ROYAL_GOLD,
        timestamp=datetime.now(timezone.utc),
    )
    summary.add_field(name="Channel", value=f"`#{channel.name}`", inline=True)
    summary.add_field(name="Section", value=meta.get("label", "Ticket"), inline=True)
    summary.add_field(name="Opened By", value=f"<@{meta['owner_id']}>", inline=True)
    claimed = f"<@{meta['claimed_by']}>" if meta.get("claimed_by") else "Unclaimed"
    summary.add_field(name="Claimed By", value=claimed, inline=True)
    summary.add_field(name="Action By", value=actor.mention, inline=True)
    if meta.get("close_reason"):
        summary.add_field(name="Close Reason", value=meta["close_reason"], inline=False)

    if log_ch:
        t_file, msg_count = await build_html_transcript(channel, meta)
        summary.set_footer(text=f"Nexus Royals FC | {msg_count} messages archived")
        await log_ch.send(embed=summary, file=t_file)

    if dm_owner:
        owner = await resolve_member(guild, meta["owner_id"])
        if owner:
            try:
                dm_file, _ = await build_html_transcript(channel, meta)
                await owner.send(
                    content=f"Your Nexus Royals FC ticket (`#{channel.name}`) has been closed. Your transcript is attached.",
                    embed=summary,
                    file=dm_file,
                )
            except discord.HTTPException:
                pass

    return log_ch


async def open_new_ticket(
    interaction: discord.Interaction,
    ticket_type: str,
    section_label: str,
    prompt_text: str,
) -> None:
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    user = interaction.user
    data = load_data()

    stale_ids = []
    for cid, meta in data["tickets"].items():
        if meta.get("guild_id") != guild.id:
            continue
        existing_ch = guild.get_channel(int(cid))
        if existing_ch is None:
            stale_ids.append(cid)
            continue
        if (
            meta.get("owner_id") == user.id
            and meta.get("type") == ticket_type
            and meta.get("status") == "open"
        ):
            await interaction.followup.send(
                f"You already have an open {section_label} ticket: {existing_ch.mention}",
                ephemeral=True,
            )
            return

    if stale_ids:
        for cid in stale_ids:
            del data["tickets"][cid]
        save_data(data)

    num = next_ticket_number(guild.id)
    cfg = get_guild_cfg(guild.id)
    staff_role = guild.get_role(cfg["staff_role_id"]) if cfg.get("staff_role_id") else None

    category = discord.utils.get(guild.categories, name="Tickets")
    if category is None:
        overwrites_cat = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, manage_channels=True, send_messages=True
            ),
        }
        if staff_role:
            overwrites_cat[staff_role] = discord.PermissionOverwrite(view_channel=True)
        category = await guild.create_category("Tickets", overwrites=overwrites_cat)

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        user: discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            attach_files=True,
            embed_links=True,
        ),
        guild.me: discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            manage_channels=True,
            manage_messages=True,
            attach_files=True,
            embed_links=True,
        ),
    }
    if staff_role:
        overwrites[staff_role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            manage_messages=True,
            attach_files=True,
            embed_links=True,
        )

    channel_name = f"{format_discord_name(user.name)}-{num}"
    ticket_ch = await guild.create_text_channel(
        name=channel_name,
        category=category,
        overwrites=overwrites,
        topic=f"Nexus Royals FC Ticket #{num} | Section: {section_label} | Opened by {user} ({user.id})",
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    welcome_embed = discord.Embed(
        title=f"{section_label} - Ticket #{num}",
        description=f"Welcome {user.mention}.\n\n{prompt_text}",
        color=ROYAL_GOLD,
        timestamp=datetime.now(timezone.utc),
    )
    welcome_embed.set_thumbnail(url=user.display_avatar.url)
    welcome_embed.add_field(name="Opened By", value=user.mention, inline=True)
    welcome_embed.add_field(name="Section", value=section_label, inline=True)
    welcome_embed.add_field(name="Status", value="Open", inline=True)
    welcome_embed.add_field(name="Claimed By", value="Unclaimed", inline=True)
    welcome_embed.set_footer(
        text=f"Ticket #{num} | Inactive tickets ping every {INACTIVITY_PING_HOURS}h and close after {AUTO_CLOSE_HOURS}h"
    )

    mentions = f"{user.mention}" + (f" {staff_role.mention}" if staff_role else "")
    starter_msg = await ticket_ch.send(
        content=mentions,
        embed=welcome_embed,
        view=TicketActiveView(),
    )

    set_ticket_meta(
        ticket_ch.id,
        {
            "guild_id": guild.id,
            "number": num,
            "owner_id": user.id,
            "added_users": [],
            "type": ticket_type,
            "label": section_label,
            "status": "open",
            "claimed_by": None,
            "close_reason": None,
            "starter_message_id": starter_msg.id,
            "opened_at": now_iso,
            "last_owner_activity": now_iso,
            "last_ping_at": None,
            "ping_count": 0,
            "auto_close_paused": False,
        },
    )

    await interaction.followup.send(
        f"Ticket created: {ticket_ch.mention}", ephemeral=True
    )


async def execute_close_ticket(
    channel: discord.TextChannel,
    actor: discord.abc.User,
    reason: str | None = None,
) -> None:
    meta = get_ticket_meta(channel.id)
    if not meta or meta.get("status") == "closed":
        return

    guild = channel.guild
    meta["status"] = "closed"
    meta["close_reason"] = reason
    set_ticket_meta(channel.id, meta)

    user_ids = [meta["owner_id"]] + meta.get("added_users", [])
    for uid in user_ids:
        member = await resolve_member(guild, uid)
        if member and not is_staff_member(member, get_guild_cfg(guild.id)):
            await channel.set_permissions(member, view_channel=False, send_messages=False)

    if meta.get("starter_message_id"):
        try:
            starter = await channel.fetch_message(meta["starter_message_id"])
            if starter.embeds:
                emb = starter.embeds[0]
                for idx, field in enumerate(emb.fields):
                    if field.name == "Status":
                        emb.set_field_at(idx, name="Status", value="Closed", inline=True)
                await starter.edit(embed=emb)
        except discord.HTTPException:
            pass

    desc = f"Ticket closed by {actor.mention}."
    if reason:
        desc += f"\n**Reason:** {reason}"
    desc += "\n\nThe ticket opener no longer has view access. Staff can reopen, save a transcript, or delete this channel below."

    closed_embed = discord.Embed(
        title="Ticket Closed - Support Team Controls",
        description=desc,
        color=COLOR_CLOSED,
        timestamp=datetime.now(timezone.utc),
    )
    await channel.send(embed=closed_embed, view=TicketClosedStaffView())


class TicketLauncherView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Tryout",
        style=discord.ButtonStyle.success,
        custom_id="nrfc:launch:tryout",
    )
    async def launch_tryout(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        await open_new_ticket(
            interaction,
            "tryout",
            "Tryout",
            "Please share your EA ID / Gamertag, primary and secondary positions, platform, and timezone. A manager will respond shortly.",
        )

    @discord.ui.button(
        label="General Support",
        style=discord.ButtonStyle.primary,
        custom_id="nrfc:launch:support",
    )
    async def launch_support(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        await open_new_ticket(
            interaction,
            "support",
            "General Support",
            "Please describe how our staff team can help you, and someone will be with you shortly.",
        )

    @discord.ui.button(
        label="Complain",
        style=discord.ButtonStyle.danger,
        custom_id="nrfc:launch:complain",
    )
    async def launch_complain(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        await open_new_ticket(
            interaction,
            "complain",
            "Complain",
            "Please share the full details of your complaint (including any screenshots or names involved). Management will review it privately.",
        )


class TicketConfirmCloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Confirm Close",
        style=discord.ButtonStyle.danger,
        custom_id="nrfc:confirm:close",
    )
    async def confirm_close(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        meta = get_ticket_meta(interaction.channel.id)
        if not meta or meta.get("status") == "closed":
            await interaction.response.send_message(
                "This ticket is already closed.", ephemeral=True
            )
            return
        await interaction.response.defer()
        try:
            await interaction.message.delete()
        except discord.HTTPException:
            pass
        await execute_close_ticket(interaction.channel, interaction.user)

    @discord.ui.button(
        label="Cancel",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc:confirm:cancel",
    )
    async def cancel_close(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        try:
            await interaction.message.delete()
        except discord.HTTPException:
            await interaction.response.send_message("Close cancelled.", ephemeral=True)


class TicketActiveView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    def _can_close(self, interaction: discord.Interaction, meta: dict) -> bool:
        return (
            interaction.user.id == meta.get("owner_id")
            or is_staff_member(interaction.user, get_guild_cfg(interaction.guild.id))
        )

    @discord.ui.button(
        label="Close",
        style=discord.ButtonStyle.danger,
        custom_id="nrfc:act:close",
    )
    async def close_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        meta = get_ticket_meta(interaction.channel.id)
        if not meta:
            await interaction.response.send_message("Ticket record not found.", ephemeral=True)
            return
        if meta.get("status") == "closed":
            await interaction.response.send_message("This ticket is already closed.", ephemeral=True)
            return
        if not self._can_close(interaction, meta):
            await interaction.response.send_message(
                "Only the ticket creator or club staff can close this ticket.", ephemeral=True
            )
            return

        await interaction.response.send_message(
            "Are you sure you would like to close this ticket?",
            view=TicketConfirmCloseView(),
        )

    @discord.ui.button(
        label="Claim",
        style=discord.ButtonStyle.success,
        custom_id="nrfc:act:claim",
    )
    async def claim_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        cfg = get_guild_cfg(interaction.guild.id)
        if not is_staff_member(interaction.user, cfg):
            await interaction.response.send_message(
                "Only club staff can claim tickets.", ephemeral=True
            )
            return

        meta = get_ticket_meta(interaction.channel.id)
        if not meta:
            await interaction.response.send_message("Ticket record not found.", ephemeral=True)
            return

        current_claimer = meta.get("claimed_by")
        if current_claimer == interaction.user.id:
            meta["claimed_by"] = None
            claim_display = "Unclaimed"
            notice = f"{interaction.user.mention} unclaimed this ticket."
        elif current_claimer and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                f"This ticket is already claimed by <@{current_claimer}>.", ephemeral=True
            )
            return
        else:
            meta["claimed_by"] = interaction.user.id
            claim_display = interaction.user.mention
            notice = f"{interaction.user.mention} is now handling this ticket."

        set_ticket_meta(interaction.channel.id, meta)

        if interaction.message and interaction.message.embeds:
            emb = interaction.message.embeds[0]
            for idx, field in enumerate(emb.fields):
                if field.name == "Claimed By":
                    emb.set_field_at(idx, name="Claimed By", value=claim_display, inline=True)
            await interaction.response.edit_message(embed=emb, view=self)
            await interaction.followup.send(notice)
        else:
            await interaction.response.send_message(notice)

    @discord.ui.button(
        label="Transcript",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc:act:transcript",
    )
    async def transcript_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        cfg = get_guild_cfg(interaction.guild.id)
        if not is_staff_member(interaction.user, cfg):
            await interaction.response.send_message(
                "Only club staff can export transcripts.", ephemeral=True
            )
            return

        meta = get_ticket_meta(interaction.channel.id) or {
            "number": 0,
            "owner_id": interaction.user.id,
            "label": "Ticket",
        }
        await interaction.response.defer(ephemeral=True)
        log_ch = await send_transcript_to_logs(
            interaction.guild, interaction.channel, meta, interaction.user, "Transcript Saved"
        )
        if log_ch:
            await interaction.followup.send(f"Transcript saved to {log_ch.mention}.", ephemeral=True)
        else:
            t_file, _ = await build_html_transcript(interaction.channel, meta)
            await interaction.followup.send(
                "No ticket log channel configured yet (`!ticketlogs #channel`). Here is the transcript file:",
                file=t_file,
                ephemeral=True,
            )


class TicketClosedStaffView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Reopen",
        style=discord.ButtonStyle.success,
        custom_id="nrfc:closed:reopen",
    )
    async def reopen_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        cfg = get_guild_cfg(interaction.guild.id)
        if not is_staff_member(interaction.user, cfg):
            await interaction.response.send_message("Only club staff can reopen tickets.", ephemeral=True)
            return

        meta = get_ticket_meta(interaction.channel.id)
        if not meta:
            await interaction.response.send_message("Ticket record not found.", ephemeral=True)
            return

        await interaction.response.defer()
        now_iso = datetime.now(timezone.utc).isoformat()
        meta["status"] = "open"
        meta["close_reason"] = None
        meta["last_owner_activity"] = now_iso
        meta["last_ping_at"] = None
        meta["ping_count"] = 0
        set_ticket_meta(interaction.channel.id, meta)

        user_ids = [meta["owner_id"]] + meta.get("added_users", [])
        for uid in user_ids:
            member = await resolve_member(interaction.guild, uid)
            if member:
                await interaction.channel.set_permissions(
                    member,
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                    attach_files=True,
                    embed_links=True,
                )

        if meta.get("starter_message_id"):
            try:
                starter = await interaction.channel.fetch_message(meta["starter_message_id"])
                if starter.embeds:
                    emb = starter.embeds[0]
                    for idx, field in enumerate(emb.fields):
                        if field.name == "Status":
                            emb.set_field_at(idx, name="Status", value="Open", inline=True)
                    await starter.edit(embed=emb)
            except discord.HTTPException:
                pass

        try:
            await interaction.message.delete()
        except discord.HTTPException:
            pass

        await interaction.channel.send(
            f"Ticket reopened by {interaction.user.mention}. Welcome back <@{meta['owner_id']}>."
        )

    @discord.ui.button(
        label="Save Transcript",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc:closed:transcript",
    )
    async def closed_transcript_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        cfg = get_guild_cfg(interaction.guild.id)
        if not is_staff_member(interaction.user, cfg):
            await interaction.response.send_message("Only club staff can save transcripts.", ephemeral=True)
            return

        meta = get_ticket_meta(interaction.channel.id) or {
            "number": 0,
            "owner_id": interaction.user.id,
            "label": "Ticket",
        }
        await interaction.response.defer(ephemeral=True)
        log_ch = await send_transcript_to_logs(
            interaction.guild, interaction.channel, meta, interaction.user, "Transcript Saved"
        )
        if log_ch:
            await interaction.followup.send(f"Transcript archived in {log_ch.mention}.", ephemeral=True)
        else:
            t_file, _ = await build_html_transcript(interaction.channel, meta)
            await interaction.followup.send("Transcript generated:", file=t_file, ephemeral=True)

    @discord.ui.button(
        label="Delete",
        style=discord.ButtonStyle.danger,
        custom_id="nrfc:closed:delete",
    )
    async def delete_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        cfg = get_guild_cfg(interaction.guild.id)
        if not is_staff_member(interaction.user, cfg):
            await interaction.response.send_message("Only club staff can delete tickets.", ephemeral=True)
            return

        meta = get_ticket_meta(interaction.channel.id)
        await interaction.response.send_message(
            "Archiving transcript and deleting ticket in 5 seconds..."
        )
        if meta:
            await send_transcript_to_logs(
                interaction.guild,
                interaction.channel,
                meta,
                interaction.user,
                "Deleted",
                dm_owner=True,
            )
            delete_ticket_meta(interaction.channel.id)

        await asyncio.sleep(5)
        await interaction.channel.delete(reason=f"Ticket deleted by {interaction.user}")


class TicketSystem(commands.Cog):
    ticket_group = app_commands.Group(
        name="ticket",
        description="Manage active Nexus Royals FC support and tryout tickets",
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(TicketLauncherView())
        self.bot.add_view(TicketActiveView())
        self.bot.add_view(TicketConfirmCloseView())
        self.bot.add_view(TicketClosedStaffView())
        if not self.check_inactive_tickets.is_running():
            self.check_inactive_tickets.start()

    async def cog_unload(self):
        self.check_inactive_tickets.cancel()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        meta = get_ticket_meta(message.channel.id)
        if not meta or meta.get("status") != "open":
            return
        if message.author.id == meta.get("owner_id"):
            meta["last_owner_activity"] = datetime.now(timezone.utc).isoformat()
            meta["last_ping_at"] = None
            meta["ping_count"] = 0
            set_ticket_meta(message.channel.id, meta)

    @tasks.loop(minutes=5)
    async def check_inactive_tickets(self):
        now = datetime.now(timezone.utc)
        data = load_data()
        tickets = list(data.get("tickets", {}).items())

        for cid, meta in tickets:
            if meta.get("status") != "open" or meta.get("auto_close_paused"):
                continue

            guild = self.bot.get_guild(meta.get("guild_id"))
            if guild is None:
                continue
            channel = guild.get_channel(int(cid))
            if channel is None:
                delete_ticket_meta(int(cid))
                continue

            last_activity = parse_iso_utc(meta.get("last_owner_activity")) or parse_iso_utc(
                meta.get("opened_at")
            )
            if last_activity is None:
                meta["last_owner_activity"] = now.isoformat()
                set_ticket_meta(channel.id, meta)
                continue

            inactive_seconds = (now - last_activity).total_seconds()
            try:
                if inactive_seconds >= AUTO_CLOSE_HOURS * 3600:
                    await execute_close_ticket(
                        channel,
                        guild.me,
                        reason=f"Auto-closed after {AUTO_CLOSE_HOURS} hours of inactivity.",
                    )
                elif inactive_seconds >= INACTIVITY_PING_HOURS * 3600:
                    last_ping = parse_iso_utc(meta.get("last_ping_at"))
                    if (
                        last_ping is None
                        or (now - last_ping).total_seconds() >= INACTIVITY_PING_HOURS * 3600
                    ):
                        hours_left = max(
                            1,
                            round((AUTO_CLOSE_HOURS * 3600 - inactive_seconds) / 3600),
                        )
                        await channel.send(
                            f"<@{meta['owner_id']}> Reminder: you have not replied in this ticket. "
                            f"Please respond if you still need assistance, or this ticket will automatically close in about {hours_left} hour(s)."
                        )
                        meta["last_ping_at"] = now.isoformat()
                        meta["ping_count"] = int(meta.get("ping_count", 0)) + 1
                        set_ticket_meta(channel.id, meta)
            except discord.HTTPException:
                continue

    @check_inactive_tickets.before_loop
    async def before_check_inactive_tickets(self):
        await self.bot.wait_until_ready()

    @commands.command(name="ticketstaff")
    @commands.has_permissions(administrator=True)
    async def set_ticket_staff(self, ctx: commands.Context, role: discord.Role):
        """Set the manager/staff role for tickets. Usage: !ticketstaff @Managers"""
        update_guild_cfg(ctx.guild.id, staff_role_id=role.id)
        await ctx.send(f"Ticket staff role set to {role.mention}.")

    @commands.command(name="ticketlogs")
    @commands.has_permissions(administrator=True)
    async def set_ticket_logs(self, ctx: commands.Context, channel: discord.TextChannel):
        """Set the transcript log channel. Usage: !ticketlogs #ticket-logs"""
        update_guild_cfg(ctx.guild.id, log_channel_id=channel.id)
        await ctx.send(f"Ticket transcripts and summaries will be archived in {channel.mention}.")

    @commands.command(name="ticketcounter")
    @commands.has_permissions(administrator=True)
    async def set_ticket_counter(self, ctx: commands.Context, next_num: int):
        """Set the next ticket number manually. Usage: !ticketcounter 350"""
        update_guild_cfg(ctx.guild.id, counter=max(0, next_num - 1))
        await ctx.send(f"Next ticket created will be numbered {next_num}.")

    @commands.command(name="ticketpanel")
    @commands.has_permissions(administrator=True)
    async def post_ticket_panel(self, ctx: commands.Context):
        """Post the persistent Nexus Royals FC ticket hub in the current channel."""
        embed = discord.Embed(
            title="Nexus Royals FC - Support & Tickets",
            description=(
                "Select one of the sections below to open a private ticket with club management:\n\n"
                "**Tryout**\n"
                "Open a ticket to apply for a trial with the Nexus Royals FC squad.\n\n"
                "**General Support**\n"
                "Open a ticket for general questions, role requests, or club assistance.\n\n"
                "**Complain**\n"
                "Open a private ticket with management to report an issue or submit a complaint."
            ),
            color=ROYAL_GOLD,
        )
        if ctx.guild.icon:
            embed.set_thumbnail(url=ctx.guild.icon.url)
        embed.set_footer(text="Nexus Royals FC | Select a section below to open a ticket")

        await ctx.send(embed=embed, view=TicketLauncherView())
        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass

    @commands.command(name="tpause")
    async def ticket_pause_autoclose(self, ctx: commands.Context):
        """Pause or resume 5-hour reminders and auto-close for this ticket."""
        meta = get_ticket_meta(ctx.channel.id)
        if not meta or meta.get("status") != "open":
            await ctx.send("Run this command inside an open ticket channel.")
            return
        if not is_staff_member(ctx.author, get_guild_cfg(ctx.guild.id)):
            await ctx.send("Only club staff can pause or resume auto-close.")
            return

        paused = not bool(meta.get("auto_close_paused", False))
        meta["auto_close_paused"] = paused
        if not paused:
            meta["last_owner_activity"] = datetime.now(timezone.utc).isoformat()
            meta["last_ping_at"] = None
        set_ticket_meta(ctx.channel.id, meta)

        if paused:
            await ctx.send("Auto-close and 5-hour reminders are now paused for this ticket.")
        else:
            await ctx.send("Auto-close and 5-hour reminders have been resumed for this ticket.")

    @commands.command(name="tadd")
    async def ticket_add_user(self, ctx: commands.Context, member: discord.Member):
        """Add another user to the current ticket. Usage: !tadd @Player"""
        meta = get_ticket_meta(ctx.channel.id)
        if not meta:
            await ctx.send("Run this command inside an active ticket channel.")
            return
        if not is_staff_member(ctx.author, get_guild_cfg(ctx.guild.id)):
            await ctx.send("Only club staff can add members to a ticket.")
            return

        await ctx.channel.set_permissions(
            member,
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            attach_files=True,
            embed_links=True,
        )
        if member.id not in meta.get("added_users", []):
            meta.setdefault("added_users", []).append(member.id)
            set_ticket_meta(ctx.channel.id, meta)
        await ctx.send(f"Added {member.mention} to this ticket.")

    @commands.command(name="tremove")
    async def ticket_remove_user(self, ctx: commands.Context, member: discord.Member):
        """Remove an added user from the current ticket. Usage: !tremove @Player"""
        meta = get_ticket_meta(ctx.channel.id)
        if not meta:
            await ctx.send("Run this command inside an active ticket channel.")
            return
        if not is_staff_member(ctx.author, get_guild_cfg(ctx.guild.id)):
            await ctx.send("Only club staff can remove members from a ticket.")
            return
        if member.id == meta.get("owner_id"):
            await ctx.send("Use the Close button to lock the ticket creator out.")
            return

        await ctx.channel.set_permissions(member, overwrite=None)
        if member.id in meta.get("added_users", []):
            meta["added_users"].remove(member.id)
            set_ticket_meta(ctx.channel.id, meta)
        await ctx.send(f"Removed {member.mention} from this ticket.")

    @commands.command(name="trename")
    async def ticket_rename(self, ctx: commands.Context, *, new_name: str):
        """Rename the current ticket channel. Usage: !trename player-350"""
        meta = get_ticket_meta(ctx.channel.id)
        if not meta:
            await ctx.send("Run this command inside a ticket channel.")
            return
        if not is_staff_member(ctx.author, get_guild_cfg(ctx.guild.id)):
            await ctx.send("Only club staff can rename tickets.")
            return

        clean = "-".join(new_name.lower().split())[:90]
        await ctx.channel.edit(name=clean)
        await ctx.send(f"Renamed ticket to `#{clean}`.")

    @commands.command(name="tclose")
    async def ticket_close_cmd(self, ctx: commands.Context, *, reason: str | None = None):
        """Close the current ticket via command. Usage: !tclose Issue resolved"""
        meta = get_ticket_meta(ctx.channel.id)
        if not meta or meta.get("status") == "closed":
            await ctx.send("This is not an open ticket.")
            return
        cfg = get_guild_cfg(ctx.guild.id)
        if ctx.author.id != meta.get("owner_id") and not is_staff_member(ctx.author, cfg):
            await ctx.send("Only the ticket creator or club staff can close this ticket.")
            return
        await execute_close_ticket(ctx.channel, ctx.author, reason)


    @ticket_group.command(name="add", description="Add a member to the current ticket")
    @app_commands.describe(member="Player or staff member to add")
    async def slash_ticket_add(self, interaction: discord.Interaction, member: discord.Member):
        meta = get_ticket_meta(interaction.channel_id)
        if not meta:
            await interaction.response.send_message("Run this command inside an active ticket channel.", ephemeral=True)
            return
        if not is_staff_member(interaction.user, get_guild_cfg(interaction.guild_id)):
            await interaction.response.send_message("Only club staff can add members to a ticket.", ephemeral=True)
            return
        await interaction.channel.set_permissions(
            member,
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            attach_files=True,
            embed_links=True,
        )
        if member.id not in meta.get("added_users", []):
            meta.setdefault("added_users", []).append(member.id)
            set_ticket_meta(interaction.channel_id, meta)
        await interaction.response.send_message(f"Added {member.mention} to this ticket.")

    @ticket_group.command(name="remove", description="Remove an added member from the current ticket")
    @app_commands.describe(member="Member to remove from this ticket")
    async def slash_ticket_remove(self, interaction: discord.Interaction, member: discord.Member):
        meta = get_ticket_meta(interaction.channel_id)
        if not meta:
            await interaction.response.send_message("Run this command inside an active ticket channel.", ephemeral=True)
            return
        if not is_staff_member(interaction.user, get_guild_cfg(interaction.guild_id)):
            await interaction.response.send_message("Only club staff can remove members from a ticket.", ephemeral=True)
            return
        if member.id == meta.get("owner_id"):
            await interaction.response.send_message("Use Close to lock the ticket creator out.", ephemeral=True)
            return
        await interaction.channel.set_permissions(member, overwrite=None)
        if member.id in meta.get("added_users", []):
            meta["added_users"].remove(member.id)
            set_ticket_meta(interaction.channel_id, meta)
        await interaction.response.send_message(f"Removed {member.mention} from this ticket.")

    @ticket_group.command(name="pause", description="Pause or resume inactivity reminders and auto-close for this ticket")
    async def slash_ticket_pause(self, interaction: discord.Interaction):
        meta = get_ticket_meta(interaction.channel_id)
        if not meta or meta.get("status") != "open":
            await interaction.response.send_message("Run this command inside an open ticket channel.", ephemeral=True)
            return
        if not is_staff_member(interaction.user, get_guild_cfg(interaction.guild_id)):
            await interaction.response.send_message("Only club staff can pause or resume auto-close.", ephemeral=True)
            return
        paused = not bool(meta.get("auto_close_paused", False))
        meta["auto_close_paused"] = paused
        if not paused:
            meta["last_owner_activity"] = datetime.now(timezone.utc).isoformat()
            meta["last_ping_at"] = None
        set_ticket_meta(interaction.channel_id, meta)
        msg = "Auto-close and inactivity reminders are now paused." if paused else "Auto-close and inactivity reminders have been resumed."
        await interaction.response.send_message(msg, ephemeral=True)

    @ticket_group.command(name="rename", description="Rename the current ticket channel")
    @app_commands.describe(new_name="New channel name (e.g. player-350)")
    async def slash_ticket_rename(self, interaction: discord.Interaction, new_name: str):
        meta = get_ticket_meta(interaction.channel_id)
        if not meta:
            await interaction.response.send_message("Run this command inside a ticket channel.", ephemeral=True)
            return
        if not is_staff_member(interaction.user, get_guild_cfg(interaction.guild_id)):
            await interaction.response.send_message("Only club staff can rename tickets.", ephemeral=True)
            return
        clean = "-".join(new_name.lower().split())[:90]
        await interaction.channel.edit(name=clean)
        await interaction.response.send_message(f"Renamed ticket to `#{clean}`.", ephemeral=True)

    @ticket_group.command(name="close", description="Close the current ticket")
    @app_commands.describe(reason="Optional reason for closing")
    async def slash_ticket_close(self, interaction: discord.Interaction, reason: str | None = None):
        meta = get_ticket_meta(interaction.channel_id)
        if not meta or meta.get("status") == "closed":
            await interaction.response.send_message("This is not an open ticket.", ephemeral=True)
            return
        cfg = get_guild_cfg(interaction.guild_id)
        if interaction.user.id != meta.get("owner_id") and not is_staff_member(interaction.user, cfg):
            await interaction.response.send_message("Only the ticket creator or club staff can close this ticket.", ephemeral=True)
            return
        await interaction.response.send_message("Closing ticket...", ephemeral=True)
        await execute_close_ticket(interaction.channel, interaction.user, reason)


async def setup(bot: commands.Bot):
    await bot.add_cog(TicketSystem(bot))
