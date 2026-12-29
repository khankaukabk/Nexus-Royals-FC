from typing import List

import discord
from discord import app_commands
from discord.ext import commands

from availability import format_week_range, get_week_monday
from welcome import build_welcome_embed, build_welcome_view

GOLD_COLOR = 0xD4AF37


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

    # --- Row 1: Weekly Schedule Primary (2 wide buttons for mobile) ---
    @discord.ui.button(label="Quick Glance", style=discord.ButtonStyle.primary, row=1)
    async def btn_quick_glance(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Schedule module not loaded.", ephemeral=True)
            return
        await cog.open_quick_glance(interaction, "today")

    @discord.ui.button(label="Post This Week", style=discord.ButtonStyle.success, row=1)
    async def btn_post_week(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Schedule module not loaded.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        week_start_str = get_week_monday(next_week=False).strftime("%Y-%m-%d")
        cfg = cog.get_guild_cfg(interaction.guild_id)
        target_ch = interaction.guild.get_channel(int(cfg["channel_id"])) if cfg.get("channel_id") else interaction.channel
        if target_ch is None:
            target_ch = interaction.channel
        _, msg = await cog.post_week_sheet(interaction.guild_id, target_ch, week_start_str)
        await interaction.followup.send(
            f"Posted **Weekly Availability ({format_week_range(week_start_str)})** in {target_ch.mention}.\n{msg.jump_url}",
            ephemeral=True,
        )

    # --- Row 2: Weekly Schedule Actions (2 wide buttons for mobile) ---
    @discord.ui.button(label="Remind Missing", style=discord.ButtonStyle.secondary, row=2)
    async def btn_remind_missing(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Schedule module not loaded.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        report, _, _ = await cog.send_non_responder_dms(interaction.guild)
        await interaction.followup.send(report, ephemeral=True)

    @discord.ui.button(label="Preview Card", style=discord.ButtonStyle.secondary, row=2)
    async def btn_preview_cal(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Schedule module not loaded.", ephemeral=True)
            return
        await cog.open_test_preview(interaction)

    # --- Row 3: Club Settings (3 buttons) ---
    @discord.ui.button(label="Schedule Status", style=discord.ButtonStyle.secondary, row=3)
    async def btn_sched_status(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("AvailabilityCog")
        if not cog:
            await interaction.response.send_message("Schedule module not loaded.", ephemeral=True)
            return
        txt = await cog.build_status_text(interaction.guild)
        await interaction.response.send_message(txt, ephemeral=True)

    @discord.ui.button(label="Staff Roles", style=discord.ButtonStyle.secondary, row=3)
    async def btn_staff_roles(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog("LineupsCog")
        if not cog:
            await interaction.response.send_message("Lineups module not loaded.", ephemeral=True)
            return
        txt = await cog.build_staff_roles_text(interaction.guild)
        await interaction.response.send_message(txt, ephemeral=True)

    @discord.ui.button(label="Test Welcome", style=discord.ButtonStyle.secondary, row=3)
    async def btn_test_welcome(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.user
        if not isinstance(member, discord.Member):
            await interaction.response.send_message("Run this inside the server.", ephemeral=True)
            return
        await interaction.response.send_message(
            content=f"Welcome to **Nexus Royals FC**, {member.mention}!",
            embed=build_welcome_embed(member),
            view=build_welcome_view(member.guild.id),
            ephemeral=True,
        )


class DashboardCog(commands.Cog):
    club_group = app_commands.Group(
        name="club",
        description="Manage Nexus Royals FC staff alert roles and welcome preview",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="nrfc", description="Open the Nexus Royals FC Master Staff Dashboard")
    @app_commands.default_permissions(manage_messages=True)
    async def nrfc_dashboard(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="Nexus Royals FC · Staff Hub",
            description=(
                "**Lineups** — Create a sheet, edit the latest, or send reminders.\n"
                "**Schedule** — Check today's availability, post the week, DM non-responders, or preview.\n"
                "**Club** — View automation status, staff alert roles, or preview welcome.\n\n"
                "*Direct commands: `/lineup` · `/schedule` · `/club`*"
            ),
            color=GOLD_COLOR,
        )
        if interaction.guild and interaction.guild.icon:
            embed.set_author(name="NEXUS ROYALS FC", icon_url=interaction.guild.icon.url)
        await interaction.response.send_message(embed=embed, view=NRFCStaffDashboardView(self.bot), ephemeral=True)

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
        await interaction.response.send_message(
            content=f"Welcome to **Nexus Royals FC**, {member.mention}!",
            embed=build_welcome_embed(member),
            view=build_welcome_view(member.guild.id),
            ephemeral=True,
        )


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
