import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import discord
from discord import app_commands
from discord.ext import commands

from weeklyavailability import format_week_range, get_week_monday
from welcome import (
    build_welcome_embed,
    build_welcome_view,
    check_auto_channels_status,
    format_leave_message,
)

GOLD_COLOR = 0xD4AF37
THREAD_LINKS_FILE = Path("thread_links.json")

# Pre-wired private thread IDs -> role name keywords (matched case-insensitively on startup)
DEFAULT_THREAD_ROLE_MAP: List[Tuple[int, List[str]]] = [
    (1567359976362606694, ["dm", "cdm", "dms", "defensive mid", "defensive midfielder"]),
    (1567358582846918778, ["cam", "cams", "attacking mid", "attacking midfielder"]),
    (1567358004175577178, ["winger", "wingers", "wm", "wide mid", "lm", "rm"]),
    (1565415703182311586, ["st", "sts", "striker", "strikers", "forward", "forwards"]),
    (1560745755201773608, ["cb", "cbs", "center back", "centre back", "center-back", "defender", "defenders"]),
    (1559712500167999498, ["gk", "gks", "goalkeeper", "goalkeepers"]),
    (1579647530386329740, ["comp players 🔥", "comp players", "comp"]),
]


def _is_staff_or_admin(member: discord.Member) -> bool:
    if member.guild_permissions.administrator or member.guild_permissions.manage_threads:
        return True
    rnames = {r.name.strip().lower() for r in member.roles}
    return bool(rnames & {"admin", "management team", "manager", "thread-watcher"})


async def purge_channel_messages(
    interaction: discord.Interaction,
    amount: int,
    target_member: Optional[discord.Member] = None,
    include_pinned: bool = False,
) -> None:
    channel = interaction.channel
    if not isinstance(channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
        await interaction.response.send_message(
            "Message clearing is only supported in server text channels and threads.",
            ephemeral=True,
        )
        return

    me = interaction.guild.me if interaction.guild else None
    if me:
        perms = channel.permissions_for(me)
        if not perms.manage_messages or not perms.read_message_history:
            await interaction.response.send_message(
                "The bot needs **Manage Messages** and **Read Message History** permissions in this channel.",
                ephemeral=True,
            )
            return

    await interaction.response.defer(ephemeral=True)

    scan_limit = min(max(amount * (6 if target_member else 2), 50), 500)
    to_delete: List[discord.Message] = []
    skipped_pins = 0

    try:
        async for msg in channel.history(limit=scan_limit):
            if not include_pinned and msg.pinned:
                skipped_pins += 1
                continue
            if target_member and msg.author.id != target_member.id:
                continue
            to_delete.append(msg)
            if len(to_delete) >= amount:
                break
    except Exception as e:
        await interaction.followup.send(f"Could not read channel history: `{e}`", ephemeral=True)
        return

    if not to_delete:
        note = "No matching messages found to delete"
        if skipped_pins:
            note += f" (skipped **{skipped_pins}** pinned message(s))"
        await interaction.followup.send(note + ".", ephemeral=True)
        return

    cutoff = datetime.now(timezone.utc) - timedelta(days=13, hours=23)
    recent = [m for m in to_delete if m.created_at > cutoff]
    older = [m for m in to_delete if m.created_at <= cutoff]

    deleted_count = 0
    try:
        for i in range(0, len(recent), 100):
            chunk = recent[i : i + 100]
            if len(chunk) == 1:
                await chunk[0].delete()
            else:
                await channel.delete_messages(chunk)
            deleted_count += len(chunk)

        older_cap = older[:20]
        for old_msg in older_cap:
            try:
                await old_msg.delete()
                deleted_count += 1
                await asyncio.sleep(0.35)
            except Exception:
                pass
    except Exception as e:
        await interaction.followup.send(
            f"Deleted **{deleted_count}** message(s) before encountering an error: `{e}`",
            ephemeral=True,
        )
        return

    parts = [f"Deleted **{deleted_count}** message(s) in {channel.mention}."]
    if target_member:
        parts[0] = f"Deleted **{deleted_count}** message(s) from {target_member.mention} in {channel.mention}."
    if skipped_pins:
        parts.append(f"*(Skipped {skipped_pins} pinned message(s))*")
    if len(older) > 20:
        parts.append("*(Stopped at 20 messages older than 14 days due to Discord's bulk-delete age limit — run again if needed.)*")

    await interaction.followup.send(" ".join(parts), ephemeral=True)


class ClearMessagesModal(discord.ui.Modal, title="Clear Recent Messages"):
    amount_input = discord.ui.TextInput(
        label="Number of messages to delete (1–200)",
        placeholder="e.g. 3, 5, 25, or 100",
        min_length=1,
        max_length=3,
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        raw = self.amount_input.value.strip()
        if not raw.isdigit():
            await interaction.response.send_message("Please enter a valid whole number between **1** and **200**.", ephemeral=True)
            return
        amount = int(raw)
        if amount < 1 or amount > 200:
            await interaction.response.send_message("Please choose a number between **1** and **200**.", ephemeral=True)
            return
        await purge_channel_messages(interaction, amount=amount)


class NRFCStaffDashboardView(discord.ui.View):
    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=600)
        self.bot = bot

    # --- Row 0: Lineups (3 buttons) ---
    @discord.ui.button(label="Create Lineup", style=discord.ButtonStyle.success, row=0)
    async def btn_create_lineup(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("LineupsCog")
        if not cog:
            await interaction.response.send_message("Lineups module not loaded.", ephemeral=True)
            return
        await cog.open_details_modal(interaction)

    @discord.ui.button(label="Edit Latest", style=discord.ButtonStyle.primary, row=0)
    async def btn_edit_lineup(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("LineupsCog")
        if not cog:
            await interaction.response.send_message("Lineups module not loaded.", ephemeral=True)
            return
        await cog.open_latest_builder(interaction)

    @discord.ui.button(label="Remind Lineup", style=discord.ButtonStyle.secondary, row=0)
    async def btn_remind_lineup(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("LineupsCog")
        if not cog:
            await interaction.response.send_message("Lineups module not loaded.", ephemeral=True)
            return
        await cog.trigger_latest_reminder(interaction)

    # --- Row 1: Weekly Availability Primary (3 buttons) ---
    @discord.ui.button(label="Quick Glance", style=discord.ButtonStyle.primary, row=1)
    async def btn_quick_glance(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Availability module not loaded.", ephemeral=True)
            return
        await cog.open_quick_glance(interaction, "today")

    @discord.ui.button(label="Post Week", style=discord.ButtonStyle.success, row=1)
    async def btn_post_week(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Availability module not loaded.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        week_start_str = get_week_monday(next_week=False).strftime("%Y-%m-%d")
        cfg = cog.get_guild_cfg(interaction.guild_id)
        target_ch = interaction.guild.get_channel(int(cfg["channel_id"])) if cfg.get("channel_id") else interaction.channel
        if target_ch is None:
            target_ch = interaction.channel
        wk, msg = await cog.post_week_sheet(interaction.guild_id, target_ch, week_start_str)
        dm_report, _, _ = await cog.send_availability_dms(interaction.guild, week_key=wk, mode="initial")
        await interaction.followup.send(
            f"Posted **Weekly Availability ({format_week_range(week_start_str)})** in {target_ch.mention}.\n"
            f"{msg.jump_url}\n\n{dm_report}\n"
            "*(Non-responders will automatically receive a follow-up DM in 2 days.)*",
            ephemeral=True,
        )

    @discord.ui.button(label="DM List", style=discord.ButtonStyle.secondary, row=1)
    async def btn_dm_list(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Availability module not loaded.", ephemeral=True)
            return
        await cog.open_reminder_list_manager(interaction)

    # --- Row 2: Weekly Availability Actions (2 wide buttons) ---
    @discord.ui.button(label="Remind Missing", style=discord.ButtonStyle.secondary, row=2)
    async def btn_remind_missing(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Availability module not loaded.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        report, _, _ = await cog.send_availability_dms(interaction.guild, mode="reminder")
        await interaction.followup.send(report, ephemeral=True)

    @discord.ui.button(label="Preview Card", style=discord.ButtonStyle.secondary, row=2)
    async def btn_preview_cal(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Availability module not loaded.", ephemeral=True)
            return
        await cog.open_test_preview(interaction)

    # --- Row 3: Club Status & Moderation (3 buttons) ---
    @discord.ui.button(label="Club Status", style=discord.ButtonStyle.secondary, row=3)
    async def btn_sched_status(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Availability module not loaded.", ephemeral=True)
            return
        txt = await cog.build_status_text(interaction.guild)
        auto_txt = check_auto_channels_status(interaction.guild)
        await interaction.response.send_message(f"{txt}\n\n**Join & Leave Channels**\n{auto_txt}", ephemeral=True)

    @discord.ui.button(label="Staff Roles", style=discord.ButtonStyle.secondary, row=3)
    async def btn_staff_roles(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("LineupsCog")
        if not cog:
            await interaction.response.send_message("Lineups module not loaded.", ephemeral=True)
            return
        txt = await cog.build_staff_roles_text(interaction.guild)
        await interaction.response.send_message(txt, ephemeral=True)

    @discord.ui.button(label="Clear Messages", style=discord.ButtonStyle.danger, row=3)
    async def btn_clear_messages(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ClearMessagesModal())

    # --- Row 4: Welcome & Leave Previews (2 buttons) ---
    @discord.ui.button(label="Test Welcome", style=discord.ButtonStyle.secondary, row=4)
    async def btn_test_welcome(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.user
        if not isinstance(member, discord.Member):
            await interaction.response.send_message("Run this inside the server.", ephemeral=True)
            return
        status_note = check_auto_channels_status(member.guild)
        await interaction.response.send_message(
            content=f"{status_note}\n\nWelcome to **Nexus Royals FC**, {member.mention}!",
            embed=build_welcome_embed(member),
            view=build_welcome_view(member.guild.id),
            allowed_mentions=discord.AllowedMentions.none(),
            ephemeral=True,
        )

    @discord.ui.button(label="Test Leave", style=discord.ButtonStyle.secondary, row=4)
    async def btn_test_leave(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.user
        if not isinstance(member, discord.Member):
            await interaction.response.send_message("Run this inside the server.", ephemeral=True)
            return
        sample = format_leave_message(member, simulated_delta=-1)
        status_note = check_auto_channels_status(member.guild)
        await interaction.response.send_message(
            content=f"**Leave Alert Preview:**\n{sample}\n\n**Auto-Channel Check:**\n{status_note}",
            allowed_mentions=discord.AllowedMentions.none(),
            ephemeral=True,
        )


class DashboardCog(commands.Cog):
    club_group = app_commands.Group(
        name="club",
        description="Manage Nexus Royals FC staff alerts, channel access, and role-to-thread auto-sync",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.thread_links: dict = self._load_thread_links()

    async def cog_load(self) -> None:
        asyncio.create_task(self._startup_seed_and_reconcile())

    def _load_thread_links(self) -> dict:
        if THREAD_LINKS_FILE.exists():
            try:
                return json.loads(THREAD_LINKS_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    def _save_thread_links(self) -> None:
        THREAD_LINKS_FILE.write_text(json.dumps(self.thread_links, indent=2), encoding="utf-8")

    async def _get_thread(self, guild: discord.Guild, thread_id: int) -> Optional[discord.Thread]:
        th = guild.get_thread(thread_id)
        if th is None:
            try:
                ch = await self.bot.fetch_channel(thread_id)
                if isinstance(ch, discord.Thread):
                    th = ch
            except Exception:
                return None
        return th

    def _match_role(self, guild: discord.Guild, keywords: List[str]) -> Optional[discord.Role]:
        import re
        # 1. Exact case-insensitive match first
        for kw in keywords:
            for role in guild.roles:
                if role.name.strip().lower() == kw:
                    return role
        # 2. Whole-token match (strips emojis/symbols so "ST" doesn't match unrelated words like "First")
        for kw in keywords:
            kw_tokens = [t for t in re.split(r"[^a-z0-9]+", kw.lower()) if t]
            if not kw_tokens:
                continue
            for role in guild.roles:
                r_tokens = [t for t in re.split(r"[^a-z0-9]+", role.name.lower()) if t]
                if all(t in r_tokens for t in kw_tokens):
                    return role
        return None

    async def reconcile_guild_threads(self, guild: discord.Guild) -> List[str]:
        """Ensure every linked thread has all current role holders added and non-holders removed."""
        if self.bot.intents.members and not guild.chunked:
            try:
                await guild.chunk(cache=True)
            except Exception:
                pass

        gkey = str(guild.id)
        links = self.thread_links.setdefault(gkey, [])
        changed = False

        # Ensure the 7 pre-wired threads are linked (updating nacl-fees -> Comp Players if needed)
        nacl_tid = 1579647530386329740
        comp_role = self._match_role(guild, ["comp players 🔥", "comp players", "comp"])
        if comp_role:
            old_nacl = [l for l in links if int(l["thread_id"]) == nacl_tid and int(l["role_id"]) != comp_role.id]
            if old_nacl:
                links[:] = [l for l in links if int(l["thread_id"]) != nacl_tid]
                changed = True

        for thread_id, keywords in DEFAULT_THREAD_ROLE_MAP:
            th = await self._get_thread(guild, thread_id)
            if th is None:
                continue
            role = self._match_role(guild, keywords)
            if role is None:
                continue
            if not any(int(l["thread_id"]) == thread_id and int(l["role_id"]) == role.id for l in links):
                links.append({"role_id": role.id, "thread_id": thread_id})
                changed = True

        if changed:
            self._save_thread_links()

        # Group allowed role IDs per thread
        by_thread: Dict[int, List[discord.Role]] = {}
        for link in links:
            role = guild.get_role(int(link["role_id"]))
            if role:
                by_thread.setdefault(int(link["thread_id"]), []).append(role)

        summary_lines: List[str] = []
        for tid, roles in by_thread.items():
            th = await self._get_thread(guild, tid)
            if th is None:
                summary_lines.append(f"• Thread `{tid}`: Not found / inaccessible")
                continue

            try:
                if th.archived:
                    await th.edit(archived=False)
                if th.is_private() and th.invitable:
                    await th.edit(invitable=False)
            except discord.HTTPException:
                pass

            try:
                await th.join()
                current_tmembers = await th.fetch_members()
                current_ids: Set[int] = {tm.id for tm in current_tmembers}
            except discord.HTTPException:
                current_ids = set()

            allowed_members: Dict[int, discord.Member] = {}
            for r in roles:
                for m in r.members:
                    if not m.bot:
                        allowed_members[m.id] = m

            added_cnt = 0
            removed_cnt = 0

            # Add / re-add missing role holders
            for uid, member in allowed_members.items():
                if uid not in current_ids:
                    try:
                        await th.add_user(member)
                        added_cnt += 1
                        await asyncio.sleep(0.25)
                    except discord.HTTPException:
                        pass

            # Remove non-staff players inside private thread who no longer hold any linked role
            if th.is_private() and current_ids:
                for uid in current_ids:
                    if uid in allowed_members:
                        continue
                    member = guild.get_member(uid)
                    if member is None or member.bot or _is_staff_or_admin(member):
                        continue
                    try:
                        await th.remove_user(member)
                        removed_cnt += 1
                        await asyncio.sleep(0.25)
                    except discord.HTTPException:
                        pass

            role_mentions = ", ".join(r.mention for r in roles)
            summary_lines.append(
                f"• {th.mention} ← {role_mentions} (`{len(allowed_members)}` active · `+{added_cnt}` added · `-{removed_cnt}` removed)"
            )

        return summary_lines

    async def _startup_seed_and_reconcile(self) -> None:
        await self.bot.wait_until_ready()
        await asyncio.sleep(4)
        for guild in self.bot.guilds:
            try:
                report = await self.reconcile_guild_threads(guild)
                print(f"[Threads] Reconciled {len(report)} linked thread(s) in {guild.name}", flush=True)
            except Exception as e:
                print(f"[Threads] Startup reconcile error in {guild.name}: {e}", flush=True)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if after.bot or before.roles == after.roles:
            return
        guild_links = self.thread_links.get(str(after.guild.id), [])
        if not guild_links:
            return

        before_ids = {r.id for r in before.roles}
        after_ids = {r.id for r in after.roles}
        added_ids = after_ids - before_ids
        removed_ids = before_ids - after_ids

        # Auto-add to linked private threads + announce inside thread
        for link in guild_links:
            rid = int(link["role_id"])
            if rid in added_ids:
                th = await self._get_thread(after.guild, int(link["thread_id"]))
                role = after.guild.get_role(rid)
                role_txt = role.mention if role else "the squad"
                if th:
                    try:
                        if th.archived:
                            await th.edit(archived=False)
                        await th.add_user(after)
                        await th.send(
                            f"{after.mention} has been added to {role_txt}.",
                            allowed_mentions=discord.AllowedMentions(users=True, roles=False),
                        )
                    except discord.HTTPException:
                        pass

        # Auto-remove from linked private threads + announce (mentions suppressed so they aren't re-added)
        for link in guild_links:
            rid = int(link["role_id"])
            if rid in removed_ids:
                tid = int(link["thread_id"])
                still_allowed = any(
                    int(l["thread_id"]) == tid and int(l["role_id"]) in after_ids
                    for l in guild_links
                )
                if still_allowed:
                    continue
                th = await self._get_thread(after.guild, tid)
                role = after.guild.get_role(rid)
                role_txt = role.mention if role else "the squad"
                if th:
                    try:
                        if th.archived:
                            await th.edit(archived=False)
                        if not _is_staff_or_admin(after):
                            await th.remove_user(after)
                        await th.send(
                            f"{after.mention} has been removed from {role_txt}.",
                            allowed_mentions=discord.AllowedMentions.none(),
                        )
                    except discord.HTTPException:
                        pass

    @app_commands.command(name="nrfc", description="Open the Nexus Royals FC Master Staff Dashboard")
    @app_commands.default_permissions(manage_messages=True)
    async def nrfc_dashboard(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="Nexus Royals FC · Staff Hub",
            description=(
                "**Lineups** — Create a sheet, edit the latest, or send reminders.\n"
                "**Availability** — Check today's players, post the week (auto-DMs list), edit the DM list, remind missing, or preview.\n"
                "**Club & Mod** — View status, staff roles, clear messages, or preview welcome & leave alerts.\n\n"
                "*Direct commands: `/lineup` · `/availability` · `/club` · `/ticket` · `/clear`*"
            ),
            color=GOLD_COLOR,
        )
        if interaction.guild and interaction.guild.icon:
            embed.set_author(name="NEXUS ROYALS FC", icon_url=interaction.guild.icon.url)
        await interaction.response.send_message(embed=embed, view=NRFCStaffDashboardView(self.bot), ephemeral=True)

    @app_commands.command(name="clear", description="Delete a chosen number of recent messages in this channel")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(
        amount="How many messages to delete (1–200, e.g. 3, 5, 100)",
        member="Optional: Only delete messages sent by this user",
        include_pinned="Optional: Also delete pinned messages (defaults to False)",
    )
    async def clear_messages(
        self,
        interaction: discord.Interaction,
        amount: app_commands.Range[int, 1, 200],
        member: Optional[discord.Member] = None,
        include_pinned: bool = False,
    ):
        await purge_channel_messages(
            interaction,
            amount=amount,
            target_member=member,
            include_pinned=include_pinned,
        )

    @club_group.command(name="staff-add", description="Add an Admin or Management role to receive Sub Out & 1-Hour Warning DMs")
    @app_commands.describe(role="Select the Admin or Management role to alert")
    async def club_staff_add(self, interaction: discord.Interaction, role: discord.Role):
        cog = self.bot.get_cog("LineupsCog")
        if not cog:
            await interaction.response.send_message("Lineups module not loaded.", ephemeral=True)
            return
        gkey = str(interaction.guild_id)
        gcfg = cog.staff_config.setdefault(gkey, {"role_ids": []})
        role_ids: List[int] = [int(r) for r in gcfg.get("role_ids", [])]
        if role.id not in role_ids:
            role_ids.append(role.id)
            gcfg["role_ids"] = role_ids
            cog.save_staff_config()
        if self.bot.intents.members and not interaction.guild.chunked:
            try:
                await interaction.guild.chunk(cache=True)
            except Exception:
                pass
        members = [m for m in role.members if not m.bot]
        m_txt = ", ".join(m.mention for m in members) if members else "No cached members found"
        await interaction.response.send_message(
            f"Added {role.mention} to lineup staff alerts.\n**Members receiving alerts ({len(members)}):** {m_txt}",
            ephemeral=True,
        )

    @club_group.command(name="staff-remove", description="Remove a role from lineup staff alerts")
    @app_commands.describe(role="Select the role to remove")
    async def club_staff_remove(self, interaction: discord.Interaction, role: discord.Role):
        cog = self.bot.get_cog("LineupsCog")
        if not cog:
            await interaction.response.send_message("Lineups module not loaded.", ephemeral=True)
            return
        gkey = str(interaction.guild_id)
        gcfg = cog.staff_config.get(gkey, {"role_ids": []})
        role_ids: List[int] = [int(r) for r in gcfg.get("role_ids", [])]
        if role.id in role_ids:
            role_ids.remove(role.id)
            gcfg["role_ids"] = role_ids
            cog.save_staff_config()
            await interaction.response.send_message(f"Removed {role.mention} from lineup staff alerts.", ephemeral=True)
        else:
            await interaction.response.send_message(f"{role.mention} was not in the lineup staff alert list.", ephemeral=True)

    @club_group.command(name="staff-list", description="View which roles and members currently receive lineup staff alerts")
    async def club_staff_list(self, interaction: discord.Interaction):
        cog = self.bot.get_cog("LineupsCog")
        if not cog:
            await interaction.response.send_message("Lineups module not loaded.", ephemeral=True)
            return
        txt = await cog.build_staff_roles_text(interaction.guild)
        await interaction.response.send_message(txt, ephemeral=True)

    @club_group.command(name="welcome-test", description="Preview the Nexus Royals FC welcome card privately")
    async def club_welcome_test(self, interaction: discord.Interaction):
        member = interaction.user
        if not isinstance(member, discord.Member):
            await interaction.response.send_message("Run this inside the server.", ephemeral=True)
            return
        status_note = check_auto_channels_status(member.guild)
        await interaction.response.send_message(
            content=f"{status_note}\n\nWelcome to **Nexus Royals FC**, {member.mention}!",
            embed=build_welcome_embed(member),
            view=build_welcome_view(member.guild.id),
            allowed_mentions=discord.AllowedMentions.none(),
            ephemeral=True,
        )

    @club_group.command(name="leave-test", description="Preview the management leave alert and check channel permissions")
    async def club_leave_test(self, interaction: discord.Interaction):
        member = interaction.user
        if not isinstance(member, discord.Member):
            await interaction.response.send_message("Run this inside the server.", ephemeral=True)
            return
        sample = format_leave_message(member, simulated_delta=-1)
        status_note = check_auto_channels_status(member.guild)
        await interaction.response.send_message(
            content=f"**Leave Alert Preview:**\n{sample}\n\n**Auto-Channel Check:**\n{status_note}",
            allowed_mentions=discord.AllowedMentions.none(),
            ephemeral=True,
        )

    @club_group.command(name="access", description="Set role access for any channel (Allow, Read-Only, or Deny)")
    @app_commands.describe(
        channel="Channel to update",
        role="Role to update",
        mode="Access level to apply",
    )
    @app_commands.choices(
        mode=[
            app_commands.Choice(name="Allow (View + Chat)", value="allow"),
            app_commands.Choice(name="Read-Only (View Only)", value="readonly"),
            app_commands.Choice(name="Deny (Hide Channel)", value="deny"),
        ]
    )
    async def club_access(
        self,
        interaction: discord.Interaction,
        channel: discord.abc.GuildChannel,
        role: discord.Role,
        mode: app_commands.Choice[str],
    ):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Administrator permission is required to change channel access.", ephemeral=True)
            return
        if mode.value == "allow":
            await channel.set_permissions(role, view_channel=True, send_messages=True)
            await interaction.response.send_message(f"**{role.name}** can now **view & chat** in {channel.mention}.", ephemeral=True)
        elif mode.value == "readonly":
            await channel.set_permissions(role, view_channel=True, send_messages=False)
            await interaction.response.send_message(f"**{role.name}** is now **read-only** in {channel.mention}.", ephemeral=True)
        else:
            await channel.set_permissions(role, view_channel=False, send_messages=False)
            await interaction.response.send_message(f"**{role.name}** can **no longer see** {channel.mention}.", ephemeral=True)

    @club_group.command(name="thread-link", description="Auto-sync a role with a private thread (adds & removes members automatically)")
    @app_commands.describe(
        role="Role to link (e.g. @ST, @CB, @Comp Players)",
        thread="Private thread to link (optional if run inside the thread itself)",
    )
    async def club_thread_link(
        self,
        interaction: discord.Interaction,
        role: discord.Role,
        thread: Optional[discord.Thread] = None,
    ):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Administrator permission is required.", ephemeral=True)
            return
        target_thread = thread or (interaction.channel if isinstance(interaction.channel, discord.Thread) else None)
        if not target_thread:
            await interaction.response.send_message(
                "Pick a thread from the `thread` option, or run this command directly inside the private thread.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        gkey = str(interaction.guild_id)
        links = self.thread_links.setdefault(gkey, [])
        exists = any(int(l["role_id"]) == role.id and int(l["thread_id"]) == target_thread.id for l in links)
        if not exists:
            links.append({"role_id": role.id, "thread_id": target_thread.id})
            self._save_thread_links()

        summary = await self.reconcile_guild_threads(interaction.guild)
        await interaction.followup.send(
            f"Linked {role.mention} to {target_thread.mention}.\n\n" + "\n".join(summary),
            ephemeral=True,
        )

    @club_group.command(name="thread-unlink", description="Stop auto-syncing a role with a private thread")
    @app_commands.describe(
        role="Role to unlink",
        thread="Private thread to unlink (optional if run inside the thread itself)",
    )
    async def club_thread_unlink(
        self,
        interaction: discord.Interaction,
        role: discord.Role,
        thread: Optional[discord.Thread] = None,
    ):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Administrator permission is required.", ephemeral=True)
            return
        target_thread = thread or (interaction.channel if isinstance(interaction.channel, discord.Thread) else None)
        if not target_thread:
            await interaction.response.send_message(
                "Pick a thread from the `thread` option, or run this command directly inside the private thread.",
                ephemeral=True,
            )
            return

        gkey = str(interaction.guild_id)
        links = self.thread_links.get(gkey, [])
        new_links = [l for l in links if not (int(l["role_id"]) == role.id and int(l["thread_id"]) == target_thread.id)]
        if len(new_links) == len(links):
            await interaction.response.send_message(
                f"{role.mention} is not linked to {target_thread.mention}.",
                ephemeral=True,
            )
            return

        self.thread_links[gkey] = new_links
        self._save_thread_links()
        await interaction.response.send_message(
            f"Unlinked {role.mention} from {target_thread.mention}.",
            ephemeral=True,
        )

    @club_group.command(name="thread-sync", description="Re-check all linked private threads, re-add missing role holders & remove non-holders")
    async def club_thread_sync(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Administrator permission is required.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        summary = await self.reconcile_guild_threads(interaction.guild)
        if not summary:
            await interaction.followup.send("No role-to-thread links found to sync.", ephemeral=True)
            return
        embed = discord.Embed(
            title="Private Thread Role Sync Complete",
            description="\n".join(summary),
            color=GOLD_COLOR,
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

    @club_group.command(name="thread-list", description="View all active role-to-thread auto-sync links")
    async def club_thread_list(self, interaction: discord.Interaction):
        links = self.thread_links.get(str(interaction.guild_id), [])
        if not links:
            await interaction.response.send_message(
                "No role-to-thread links configured yet. Run `/club thread-sync` or `/club thread-link`.",
                ephemeral=True,
            )
            return
        lines = [f"• <@&{l['role_id']}> → <#{l['thread_id']}>" for l in links]
        embed = discord.Embed(
            title="Role-to-Thread Auto-Sync Links",
            description="\n".join(lines),
            color=GOLD_COLOR,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(DashboardCog(bot))
    for guild in bot.guilds:
        try:
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            names = [c.name for c in synced]
            print(f"[NRFC] Synced {len(synced)} commands to {guild.name}: {names}", flush=True)
        except Exception as e:
            print(f"[NRFC] Guild sync failed for {guild.name}: {e}", flush=True)
