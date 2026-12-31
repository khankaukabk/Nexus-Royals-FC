import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

EST_TZ = ZoneInfo("America/New_York")
ROSTERS_DATA_FILE = Path("rosters_data.json")

GROUP_ORDER = [
    "Forwards",
    "Wide Midfielders",
    "Midfielders",
    "Defenders",
    "Goalkeepers",
]

LEAGUE_KEYS = ["NACL Pro", "NACL Cas", "PCA", "DPL", "NAPC", "Tourney"]


def _nacl_base_players() -> List[dict]:
    return [
        # Forwards (3)
        {"name": "Alfie", "pos": "ST", "group": "Forwards", "discord_id": 747934348510232649},
        {"name": "Nappy", "pos": "ST", "group": "Forwards", "discord_id": 696800681088254013},
        {"name": "Eltortuganinja23", "pos": "ST", "group": "Forwards", "discord_id": 1489481650013470810},
        # Wide Midfielders (3)
        {"name": "Psephyr", "pos": "LM", "group": "Wide Midfielders", "discord_id": 1097322032812789811},
        {"name": "DiabloDeOro", "pos": "RM", "group": "Wide Midfielders", "discord_id": 1015826330786484305},
        {"name": "ImSpazix", "pos": "RM", "group": "Wide Midfielders", "discord_id": 614819315509755925},
        # Midfielders (5)
        {"name": "Kay", "pos": "CAM", "group": "Midfielders", "discord_id": 1367987144320090296},
        {"name": "Alex", "pos": "DM", "group": "Midfielders", "discord_id": 704051942028083250},
        {"name": "Rosa", "pos": "DM", "group": "Midfielders", "discord_id": 744998424591466516},
        {"name": "Unleash", "pos": "DM", "group": "Midfielders", "discord_id": 519719726872526857},
        {"name": "Zerox", "pos": "DM", "group": "Midfielders", "discord_id": 1172077942831063131},
        # Defenders (6)
        {"name": "Blackman", "pos": "CB", "group": "Defenders", "discord_id": 759187903246499911},
        {"name": "Codes", "pos": "CB", "group": "Defenders", "discord_id": 1189739347583447137},
        {"name": "MAXDINI", "pos": "CB", "group": "Defenders", "discord_id": 1392297802263957524},
        {"name": "Oaks", "pos": "CB", "group": "Defenders", "discord_id": 1294079440455860272},
        {"name": "Solly", "pos": "CB", "group": "Defenders", "discord_id": 1520966061254639617},
        {"name": "Sosa", "pos": "CB", "group": "Defenders", "discord_id": 726292075435261964},
        # Goalkeepers (3)
        {"name": "Chaser", "pos": "GK", "group": "Goalkeepers", "discord_id": 916565438228484136},
        {"name": "Matthew", "pos": "GK", "group": "Goalkeepers", "discord_id": 1508978430962827324},
        {"name": "Stalker", "pos": "GK", "group": "Goalkeepers", "discord_id": 1317839101231239212},
    ]


def _pca_base_players() -> List[dict]:
    return [
        # Forwards (2)
        {"name": "Alfie", "pos": "ST", "group": "Forwards", "discord_id": 747934348510232649},
        {"name": "Nappy", "pos": "ST", "group": "Forwards", "discord_id": 696800681088254013},
        # Wide Midfielders (3)
        {"name": "Psephyr", "pos": "LM", "group": "Wide Midfielders", "discord_id": 1097322032812789811},
        {"name": "DiabloDeOro", "pos": "RM", "group": "Wide Midfielders", "discord_id": 1015826330786484305},
        {"name": "ImSpazix", "pos": "RM", "group": "Wide Midfielders", "discord_id": 614819315509755925},
        # Midfielders (4)
        {"name": "Kay", "pos": "CAM", "group": "Midfielders", "discord_id": 1367987144320090296},
        {"name": "Rosa", "pos": "DM", "group": "Midfielders", "discord_id": 744998424591466516},
        {"name": "Unleash", "pos": "DM", "group": "Midfielders", "discord_id": 519719726872526857},
        {"name": "Zerox", "pos": "DM", "group": "Midfielders", "discord_id": 1172077942831063131},
        # Defenders (5)
        {"name": "Codes", "pos": "CB", "group": "Defenders", "discord_id": 1189739347583447137},
        {"name": "MajorStark_XII", "pos": "CB", "group": "Defenders", "discord_id": None},
        {"name": "Oaks", "pos": "CB", "group": "Defenders", "discord_id": 1294079440455860272},
        {"name": "Solly", "pos": "CB", "group": "Defenders", "discord_id": 1520966061254639617},
        {"name": "Sosa", "pos": "CB", "group": "Defenders", "discord_id": 726292075435261964},
        # Goalkeepers (2)
        {"name": "Chaser", "pos": "GK", "group": "Goalkeepers", "discord_id": 916565438228484136},
        {"name": "Stalker", "pos": "GK", "group": "Goalkeepers", "discord_id": 1317839101231239212},
    ]


def _default_guild_rosters() -> dict:
    return {
        "leagues": {
            "NACL Pro": {
                "title": "🏆 NACL PRO LEAGUE",
                "days_label": "TUE / THU",
                "color": 13938487,  # Royal Gold (#D4AF37)
                "channel_id": 1570418302931439617,
                "message_id": None,
                "max_spots": 20,
                "players": _nacl_base_players(),
            },
            "NACL Cas": {
                "title": "🟧 NACL CASUAL LEAGUE",
                "days_label": "MON / WED / FRI",
                "color": 15105570,  # Orange
                "channel_id": 1585511173888147486,
                "message_id": 1586321580424962079,
                "max_spots": 20,
                "players": _nacl_base_players(),
            },
            "PCA": {
                "title": "🟦 PCA LEAGUE",
                "days_label": "SAT",
                "color": 3447003,  # Blue
                "channel_id": 1565025201471885352,
                "message_id": None,
                "max_spots": 20,
                "players": _pca_base_players(),
            },
            "DPL": {
                "title": "🟦 DPL LA LIGA",
                "days_label": "WED / SUN",
                "color": 2450155,
                "channel_id": 1551431719297617980,
                "message_id": None,
                "max_spots": 20,
                "players": [],
            },
            "NAPC": {
                "title": "🟥 NAPC CHAMPIONS LEAGUE",
                "days_label": "SUN",
                "color": 14427686,
                "channel_id": 1583095159355080776,
                "message_id": None,
                "max_spots": 20,
                "players": [],
            },
            "Tourney": {
                "title": "🟧 TOURNAMENT ROSTER",
                "days_label": "SPECIAL EVENTS",
                "color": 16347926,
                "channel_id": 1584962973183512728,
                "message_id": None,
                "max_spots": 20,
                "players": [],
            },
        }
    }


class RostersCog(commands.Cog):
    roster_group = app_commands.Group(
        name="roster",
        description="Manage and update mobile-friendly league rosters",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.data: dict = self._load_data()

    def _load_data(self) -> dict:
        if ROSTERS_DATA_FILE.exists():
            try:
                return json.loads(ROSTERS_DATA_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"guilds": {}}

    def _save_data(self) -> None:
        ROSTERS_DATA_FILE.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def _guild_cfg(self, guild: discord.Guild) -> dict:
        guilds = self.data.setdefault("guilds", {})
        gid = str(guild.id)
        if gid not in guilds:
            guilds[gid] = _default_guild_rosters()
            self._save_data()
        return guilds[gid]

    def _league_cfg(self, guild: discord.Guild, league_key: str) -> dict:
        cfg = self._guild_cfg(guild)
        leagues = cfg.setdefault("leagues", {})
        if league_key not in leagues:
            defaults = _default_guild_rosters()["leagues"]
            leagues[league_key] = defaults.get(
                league_key,
                {
                    "title": f"🏆 {league_key.upper()}",
                    "days_label": "",
                    "color": 13938487,
                    "channel_id": None,
                    "message_id": None,
                    "max_spots": 20,
                    "players": [],
                },
            )
            self._save_data()
        return leagues[league_key]

    def build_roster_embed(self, lg: dict) -> discord.Embed:
        players: List[dict] = lg.get("players") or []
        max_spots = int(lg.get("max_spots") or 20)
        count = len(players)
        now_str = datetime.now(EST_TZ).strftime("%b %d").replace(" 0", " ")

        meta_parts = []
        if lg.get("days_label"):
            meta_parts.append(lg["days_label"])
        meta_parts.append(f"{count}/{max_spots} Players")
        meta_parts.append(f"Updated {now_str}")

        embed = discord.Embed(
            title=lg.get("title", "OFFICIAL ROSTER"),
            description=f"-# {' • '.join(meta_parts)}\n\u200b",
            color=int(lg.get("color") or 13938487),
        )
        embed.set_author(name="NEXUS ROYALS FC • OFFICIAL ROSTER")

        fields: List[tuple] = []
        for grp in GROUP_ORDER:
            grp_players = [p for p in players if p.get("group") == grp]
            if not grp_players:
                continue
            grp_players.sort(key=lambda x: x["name"].lower())
            lines = []
            for p in grp_players:
                did = p.get("discord_id")
                pos = (p.get("pos") or "").strip().upper()
                pos_badge = f" — `{pos}`" if pos else ""
                if did:
                    lines.append(f"• [**{p['name']}**](https://discord.com/users/{did}){pos_badge}")
                else:
                    lines.append(f"• **{p['name']}**{pos_badge}")
            fields.append((f"▸ {grp.upper()} ({len(grp_players)})", "\n".join(lines)))

        if not fields:
            fields.append(("▸ ROSTER", "-# No players added yet. Use `/roster add` to build this squad."))

        # Clean vertical spacing between groups on Discord mobile
        for idx, (fname, fval) in enumerate(fields):
            if idx < len(fields) - 1:
                val = fval[:1020] + "\n\u200b"
            else:
                val = fval[:1024]
            embed.add_field(name=fname, value=val, inline=False)

        embed.set_footer(text=f"👑 Nexus Royals FC • {count}/{max_spots} Roster Spots Filled")
        return embed

    async def _find_bot_roster_message(
        self, channel: discord.TextChannel, saved_id: Optional[int]
    ) -> Optional[discord.Message]:
        if saved_id:
            try:
                msg = await channel.fetch_message(int(saved_id))
                if self.bot.user and msg.author.id == self.bot.user.id:
                    return msg
            except Exception:
                pass

        if self.bot.user:
            async for m in channel.history(limit=15):
                if m.author.id == self.bot.user.id and m.embeds:
                    return m
        return None

    # ==========================================================================
    # SLASH COMMANDS (/roster ...)
    # ==========================================================================
    @roster_group.command(name="preview", description="Privately preview a league's mobile roster card")
    @app_commands.choices(league=[app_commands.Choice(name=k, value=k) for k in LEAGUE_KEYS])
    async def roster_preview(self, interaction: discord.Interaction, league: app_commands.Choice[str]):
        lg = self._league_cfg(interaction.guild, league.value)
        embed = self.build_roster_embed(lg)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @roster_group.command(name="post", description="Post a fresh roster card to the league's roster channel (no ping)")
    @app_commands.choices(league=[app_commands.Choice(name=k, value=k) for k in LEAGUE_KEYS])
    @app_commands.describe(channel="Optional override channel (defaults to the league's preset roster channel)")
    async def roster_post(
        self,
        interaction: discord.Interaction,
        league: app_commands.Choice[str],
        channel: Optional[discord.TextChannel] = None,
    ):
        lg = self._league_cfg(interaction.guild, league.value)
        cid = channel.id if channel else lg.get("channel_id")
        target = channel or (interaction.guild.get_channel(int(cid)) if cid else None)
        if not isinstance(target, discord.TextChannel):
            await interaction.response.send_message(
                f"No roster channel configured for **{league.value}**. Pass `channel:` explicitly.",
                ephemeral=True,
            )
            return

        embed = self.build_roster_embed(lg)
        sent = await target.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        lg["channel_id"] = target.id
        lg["message_id"] = sent.id
        self._save_data()
        await interaction.response.send_message(
            f"Posted **{league.value}** roster in {target.mention} (Message ID `{sent.id}`). Use `/roster update` anytime to edit it in-place.",
            ephemeral=True,
        )

    @roster_group.command(name="update", description="Edit the live bot-owned roster card in-place (auto-finds latest bot post)")
    @app_commands.choices(league=[app_commands.Choice(name=k, value=k) for k in LEAGUE_KEYS])
    @app_commands.describe(message_id="Optional specific message ID to edit")
    async def roster_update(
        self,
        interaction: discord.Interaction,
        league: app_commands.Choice[str],
        message_id: Optional[str] = None,
    ):
        await interaction.response.defer(ephemeral=True)
        lg = self._league_cfg(interaction.guild, league.value)
        cid = lg.get("channel_id")
        target = interaction.guild.get_channel(int(cid)) if cid else None
        if not isinstance(target, discord.TextChannel):
            await interaction.followup.send(
                f"No roster channel configured for **{league.value}**. Use `/roster config` first.",
                ephemeral=True,
            )
            return

        explicit_mid = int(message_id.strip()) if (message_id and message_id.strip().isdigit()) else lg.get("message_id")
        msg = await self._find_bot_roster_message(target, explicit_mid)
        if not msg:
            await interaction.followup.send(
                f"Could not find an existing bot-authored roster message in {target.mention}. Run `/roster post league:{league.value}` to create one.",
                ephemeral=True,
            )
            return

        embed = self.build_roster_embed(lg)
        await msg.edit(content="", embed=embed)
        lg["message_id"] = msg.id
        self._save_data()
        await interaction.followup.send(
            f"Updated **{league.value}** roster in-place in {target.mention} (Message ID `{msg.id}`).",
            ephemeral=True,
        )

    @roster_group.command(name="add", description="Add or update a player on a league roster")
    @app_commands.choices(
        league=[app_commands.Choice(name=k, value=k) for k in LEAGUE_KEYS],
        group=[app_commands.Choice(name=g, value=g) for g in GROUP_ORDER],
    )
    @app_commands.describe(
        name="Player display name (e.g. Alfie, Solly, MajorStark_XII)",
        position="Short position tag (e.g. ST, CAM, DM, LM, RM, CB, GK)",
        member="Optional Discord member to make their name clickable (no ping)",
    )
    async def roster_add(
        self,
        interaction: discord.Interaction,
        league: app_commands.Choice[str],
        group: app_commands.Choice[str],
        name: str,
        position: str,
        member: Optional[discord.Member] = None,
    ):
        lg = self._league_cfg(interaction.guild, league.value)
        players = lg.setdefault("players", [])
        clean_name = name.strip()
        clean_pos = position.strip().upper()

        existing = next((p for p in players if p["name"].lower() == clean_name.lower()), None)
        if existing:
            existing["name"] = clean_name
            existing["pos"] = clean_pos
            existing["group"] = group.value
            if member:
                existing["discord_id"] = member.id
            action = "Updated"
        else:
            players.append(
                {
                    "name": clean_name,
                    "pos": clean_pos,
                    "group": group.value,
                    "discord_id": member.id if member else None,
                }
            )
            action = "Added"

        self._save_data()
        await interaction.response.send_message(
            f"{action} **{clean_name}** (`{clean_pos}` • {group.value}) on **{league.value}** ({len(players)}/{lg.get('max_spots', 20)}). "
            f"Run `/roster update league:{league.value}` to push live.",
            ephemeral=True,
        )

    @roster_group.command(name="remove", description="Remove a player from a league roster")
    @app_commands.choices(league=[app_commands.Choice(name=k, value=k) for k in LEAGUE_KEYS])
    @app_commands.describe(name="Exact player name on the roster (case-insensitive)")
    async def roster_remove(
        self,
        interaction: discord.Interaction,
        league: app_commands.Choice[str],
        name: str,
    ):
        lg = self._league_cfg(interaction.guild, league.value)
        players = lg.get("players") or []
        before = len(players)
        lg["players"] = [p for p in players if p["name"].lower() != name.strip().lower()]
        removed = before - len(lg["players"])
        self._save_data()

        if removed == 0:
            await interaction.response.send_message(
                f"No player named **`{name}`** found on **{league.value}**.",
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            f"Removed **{name.strip()}** from **{league.value}** ({len(lg['players'])}/{lg.get('max_spots', 20)}). "
            f"Run `/roster update league:{league.value}` to push live.",
            ephemeral=True,
        )

    @roster_group.command(name="link", description="Link a Discord profile to a player name across ALL league rosters")
    @app_commands.describe(name="Player name as listed on the roster (e.g. MajorStark_XII)", member="Discord member")
    async def roster_link(self, interaction: discord.Interaction, name: str, member: discord.Member):
        cfg = self._guild_cfg(interaction.guild)
        updated_leagues = []
        for lkey, lg in cfg.get("leagues", {}).items():
            for p in lg.get("players", []):
                if p["name"].lower() == name.strip().lower():
                    p["discord_id"] = member.id
                    updated_leagues.append(lkey)
        self._save_data()

        if not updated_leagues:
            await interaction.response.send_message(
                f"Could not find **`{name}`** on any league roster.",
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            f"Linked **{name.strip()}** → {member.mention} across: **{', '.join(updated_leagues)}** (no ping). "
            f"Run `/roster update` on those league(s) to refresh live.",
            allowed_mentions=discord.AllowedMentions.none(),
            ephemeral=True,
        )

    @roster_group.command(name="config", description="Update a league roster's channel, max spots, or matchday label")
    @app_commands.choices(league=[app_commands.Choice(name=k, value=k) for k in LEAGUE_KEYS])
    async def roster_config(
        self,
        interaction: discord.Interaction,
        league: app_commands.Choice[str],
        channel: Optional[discord.TextChannel] = None,
        max_spots: Optional[app_commands.Range[int, 1, 50]] = None,
        days_label: Optional[str] = None,
    ):
        lg = self._league_cfg(interaction.guild, league.value)
        if channel:
            lg["channel_id"] = channel.id
            lg["message_id"] = None
        if max_spots is not None:
            lg["max_spots"] = int(max_spots)
        if days_label is not None:
            lg["days_label"] = days_label.strip()
        self._save_data()
        await interaction.response.send_message(
            f"Updated **{league.value}** config (`max_spots={lg['max_spots']}`, `days_label={lg.get('days_label') or 'None'}`).",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(RostersCog(bot))
