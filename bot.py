import os
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

intents = discord.Intents.default()
intents.members = True
intents.presences = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    if not getattr(bot, "_tickets_loaded", False):
        bot._tickets_loaded = True
        await bot.load_extension("tickets")
    if not getattr(bot, "_thread_watcher_loaded", False):
        bot._thread_watcher_loaded = True
        await bot.load_extension("thread_watcher")
    await bot.load_extension("matchschedule")
    await bot.load_extension("polls")
    await bot.load_extension("rules")
    await bot.load_extension("rosters")
    if not getattr(bot, "_lineups_loaded", False):
        bot._lineups_loaded = True
        await bot.load_extension("lineups")
    if not getattr(bot, "_welcome_loaded", False):
        bot._welcome_loaded = True
        await bot.load_extension("welcome")
    if not getattr(bot, "_availability_loaded", False):
        bot._availability_loaded = True
        await bot.load_extension("weeklyavailability")
    if not getattr(bot, "_dashboard_loaded", False):
        bot._dashboard_loaded = True
        await bot.load_extension("dashboard")
        for _ext in ("streams", "proclubs", "watchplayer", "leaguerules"):
            if _ext not in bot.extensions:
                try:
                    await bot.load_extension(_ext)
                    print(f"[NRFC] Loaded extension: {_ext}", flush=True)
                except Exception as _e:
                    import traceback
                    print(f"[NRFC] Failed to load {_ext}: {_e}", flush=True)
                    traceback.print_exc()
        for _g in bot.guilds:
            try:
                bot.tree.copy_global_to(guild=_g)
                _synced = await bot.tree.sync(guild=_g)
                print(f"[NRFC] Final sync {len(_synced)} commands to {_g.name}: {[c.name for c in _synced]}", flush=True)
            except Exception as _se:
                print(f"[NRFC] Final sync failed for {_g.name}: {_se}", flush=True)
    await bot.change_presence(
        activity=discord.Activity(type=discord.ActivityType.watching, name="Nexus Royals FC")
    )
    print(f"Logged in as {bot.user} — Nexus Royals FC Bot is online!")

# 1. BUILD THE FULL SERVER LAYOUT
@bot.command()
@commands.has_permissions(administrator=True)
async def setup_club(ctx):
    guild = ctx.guild
    await ctx.send("⚽ Setting up your FC 27 Club server...")

    # Create Roles
    await guild.create_role(name="Manager", colour=discord.Colour.gold())
    await guild.create_role(name="Captain", colour=discord.Colour.red())
    await guild.create_role(name="First Team", colour=discord.Colour.green())
    await guild.create_role(name="Trialist", colour=discord.Colour.light_grey())

    # Read-only permission setup for @everyone
    read_only = {
        guild.default_role: discord.PermissionOverwrite(view_channel=True, send_messages=False),
        guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True)
    }

    # Category 1: Club HQ (Read-Only for players)
    hq = await guild.create_category("📢 CLUB HQ")
    await guild.create_text_channel("announcements", category=hq, overwrites=read_only)
    await guild.create_text_channel("rules", category=hq, overwrites=read_only)
    await guild.create_text_channel("weekly-schedule", category=hq, overwrites=read_only)

    # Category 2: Squad & Tactics
    squad = await guild.create_category("⚽ SQUAD & TACTICS")
    await guild.create_text_channel("general-chat", category=squad)
    await guild.create_text_channel("availability-check", category=squad)
    await guild.create_text_channel("lineups-and-tactics", category=squad)

    # Category 3: Matchday Voice
    voice = await guild.create_category("🎙️ MATCHDAY VOICE")
    await guild.create_voice_channel("Matchday Comms", category=voice)
    await guild.create_voice_channel("Lobby / Warmup", category=voice)

    await ctx.send("✅ FC 27 Club setup complete! Roles, channels, and voice rooms are ready.")

# 2. POST CLUB RULES
@bot.command()
@commands.has_permissions(administrator=True)
async def post_rules(ctx):
    channel = discord.utils.get(ctx.guild.text_channels, name="rules")
    if not channel:
        return await ctx.send("❌ Could not find `#rules`. Run `!setup_club` first.")

    embed = discord.Embed(
        title="Nexus Royals FC · Club Rules",
        description=(
            "1. **Be on time:** Join voice 10 minutes before kickoff.\n"
            "2. **Confirm availability:** React to the weekly schedule so we can set lineups.\n"
            "3. **Respect teammates:** Constructive feedback only—no toxicity in comms.\n"
            "4. **Follow tactics:** Stick to your assigned position and manager instructions.\n"
            "5. **Notify absences:** Let a Manager or Captain know early if you can't make a match."
        ),
        color=0xD4AF37
    )
    await channel.send(embed=embed)
    await ctx.send("✅ Rules posted in #rules!")

# 3. POST AN ANNOUNCEMENT
@bot.command()
@commands.has_permissions(administrator=True)
async def announce(ctx, *, message: str):
    channel = discord.utils.get(ctx.guild.text_channels, name="announcements")
    if not channel:
        return await ctx.send("❌ Could not find `#announcements`. Run `!setup_club` first.")

    embed = discord.Embed(
        title="Club Announcement",
        description=message,
        color=0xD4AF37
    )
    await channel.send(content="@everyone", embed=embed)
    await ctx.send("✅ Announcement posted in #announcements!")

# 4. POST WEEKLY SCHEDULE
@bot.command()
@commands.has_permissions(administrator=True)
async def schedule(ctx, *, details: str):
    channel = discord.utils.get(ctx.guild.text_channels, name="weekly-schedule")
    if not channel:
        return await ctx.send("❌ Could not find `#weekly-schedule`. Run `!setup_club` first.")

    embed = discord.Embed(
        title="Weekly Match Schedule",
        description=details,
        color=0xD4AF37
    )
    msg = await channel.send(content="@everyone", embed=embed)
    await msg.add_reaction("✅")
    await msg.add_reaction("❌")
    await ctx.send("✅ Schedule posted in #weekly-schedule with ✅/❌ availability reactions!")


# 5. POST A CUSTOM EMBED
@bot.command()
@commands.has_permissions(administrator=True)
async def embed(ctx, *, content: str):
    parts = [x.strip() for x in content.split("|")]
    title = parts[0]
    description = parts[1] if len(parts) > 1 else ""
    image_url = parts[2] if len(parts) > 2 else None

    em = discord.Embed(title=title, description=description, color=0xD4AF37)
    if image_url:
        em.set_image(url=image_url)

    await ctx.send(embed=em)
    try:
        await ctx.message.delete()
    except discord.Forbidden:
        pass


import json

# 6. POST RAW JSON EMBED (e.g. from Discohook)
@bot.command()
@commands.has_permissions(administrator=True)
async def send_json(ctx, *, raw_json: str):
    cleaned = raw_json.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
    if cleaned.endswith("```"):
        cleaned = cleaned.rsplit("```", 1)[0]

    try:
        data = json.loads(cleaned.strip())
    except json.JSONDecodeError as e:
        return await ctx.send(f"❌ Invalid JSON: `{e}`")

    content = data.get("content")
    embeds = [discord.Embed.from_dict(e) for e in data.get("embeds", [])]

    await ctx.send(content=content, embeds=embeds)
    try:
        await ctx.message.delete()
    except discord.Forbidden:
        pass


import io

# 7. AUDIT ALL CHANNELS & WHO CAN SEE THEM
@bot.command()
@commands.has_permissions(administrator=True)
async def audit(ctx):
    guild = ctx.guild
    lines = [f"SERVER AUDIT: {guild.name}\n" + "=" * 40]

    for category, channels in guild.by_category():
        cat_name = category.name if category else "NO CATEGORY"
        lines.append(f"\n📁 {cat_name}")
        for ch in channels:
            everyone_perms = ch.permissions_for(guild.default_role)
            pub = "PUBLIC (everyone can see)" if everyone_perms.view_channel else "PRIVATE (hidden from @everyone)"
            send = "can chat" if everyone_perms.send_messages else "read-only"
            lines.append(f"  • #{ch.name} [{pub} | {send}]")

            # List specific role overwrites
            for target, ow in ch.overwrites.items():
                if isinstance(target, discord.Role) and target != guild.default_role:
                    v = "✅View" if ow.view_channel is True else ("❌Hide" if ow.view_channel is False else "")
                    s = "✅Chat" if ow.send_messages is True else ("❌NoChat" if ow.send_messages is False else "")
                    flags = " ".join(x for x in [v, s] if x)
                    if flags:
                        lines.append(f"      ↳ @{target.name}: {flags}")

    report = "\n".join(lines)
    file = discord.File(io.BytesIO(report.encode()), filename="server_audit.txt")
    await ctx.send("📋 Here is the full channel & permission audit:", file=file)

# 8. FIX CHANNEL VISIBILITY FOR A ROLE
# Modes: allow (view + chat), readonly (view only), deny (hide channel)
@bot.command()
@commands.has_permissions(administrator=True)
async def set_access(ctx, channel: discord.abc.GuildChannel, role: discord.Role, mode: str):
    mode = mode.lower()
    if mode == "allow":
        await channel.set_permissions(role, view_channel=True, send_messages=True)
        await ctx.send(f"✅ **{role.name}** can now **view & chat** in {channel.mention}.")
    elif mode == "readonly":
        await channel.set_permissions(role, view_channel=True, send_messages=False)
        await ctx.send(f"👀 **{role.name}** is now **read-only** in {channel.mention}.")
    elif mode == "deny":
        await channel.set_permissions(role, view_channel=False)
        await ctx.send(f"🔒 **{role.name}** can **no longer see** {channel.mention}.")
    else:
        await ctx.send("❌ Use one of: `allow`, `readonly`, or `deny`.")


# 10. DELETE 3 IFL CHANNELS & LOCK LEAGUES TO VIEW + REACT ONLY
@bot.command()
@commands.has_permissions(administrator=True)
async def apply_league_changes(ctx):
    guild = ctx.guild
    comp = discord.utils.get(guild.roles, name="Comp Players 🔥")
    mgmt = discord.utils.get(guild.roles, name="Management Team")
    admin = discord.utils.get(guild.roles, name="Admin")

    # 1. Delete the 3 unused IFL channels
    to_delete = ["ifl-standings", "ifl-rules", "ifl-prizes"]
    deleted = []
    for ch in list(guild.text_channels):
        if any(name in ch.name.lower() for name in to_delete):
            deleted.append(ch.name)
            await ch.delete(reason="Requested cleanup by admin")

    # 2. Lock all league & tournament channels (except #dpl-appearence)
    league_cats = ["NACL", "DPL", "PCA", "NAPC", "NORTH AMERICAN", "TOURNAMENT", "IFL"]
    updated = []
    for cat in guild.categories:
        if any(k in cat.name.upper() for k in league_cats):
            for ch in cat.text_channels:
                if "dpl-appearence" in ch.name.lower():
                    continue  # Keep as is
                await ch.set_permissions(guild.default_role, view_channel=False, send_messages=False, add_reactions=False)
                for role in [comp, mgmt, admin]:
                    if role:
                        await ch.set_permissions(role, view_channel=True, send_messages=False, add_reactions=True)
                updated.append(ch.name)

    await ctx.send(
        f"✅ **Done!**\n"
        f"• Deleted **{len(deleted)}** IFL channels: `{deleted}`\n"
        f"• Updated **{len(updated)}** league/tournament channels to **View + React Only** (skipped `#dpl-appearence`)."
    )


# 11. DELETE ENTIRE IFL & TOURNAMENT CATEGORIES AND ALL CHANNELS INSIDE THEM
@bot.command()
@commands.has_permissions(administrator=True)
async def delete_ifl_tournament(ctx):
    guild = ctx.guild
    targets = ["IFL", "TOURNAMENT"]
    deleted_cats = []
    deleted_chs = []

    for cat in list(guild.categories):
        if any(t in cat.name.upper() for t in targets):
            for ch in list(cat.channels):
                deleted_chs.append(ch.name)
                await ch.delete(reason="Removed IFL/Tournament category")
            deleted_cats.append(cat.name)
            await cat.delete(reason="Removed IFL/Tournament category")

    await ctx.send(
        f"🗑️ **Deleted {len(deleted_cats)} categories and {len(deleted_chs)} channels:**\n"
        f"• Categories: `{deleted_cats}`\n"
        f"• Channels: `{deleted_chs}`"
    )


# 12. SORT ALL LEAGUE CATEGORIES INTO THE SAME ORDER
@bot.command()
@commands.has_permissions(administrator=True)
async def sort_leagues(ctx):
    guild = ctx.guild
    league_cats = ["NACL", "DPL", "PCA", "NAPC", "NORTH AMERICAN"]
    order = ["rules", "roster", "fixture", "standings", "lineup", "prizes", "leaderboard", "appearence"]

    def get_rank(ch):
        name = ch.name.lower()
        for idx, keyword in enumerate(order):
            if keyword in name:
                return idx
        return len(order)

    sorted_cats = []
    for cat in guild.categories:
        if any(k in cat.name.upper() for k in league_cats):
            channels = sorted(cat.text_channels, key=get_rank)
            for pos, ch in enumerate(channels):
                await ch.edit(position=pos)
            sorted_cats.append(cat.name)

    await ctx.send(f"✅ Sorted **{len(sorted_cats)}** league categories to match the NACL layout (`Rules → Roster → Fixture → Standings → Lineup → Prizes`).")


# 13. HIDE ENTIRE SERVER FROM @everyone (BLANK WITHOUT ROLES)
@bot.command()
@commands.has_permissions(administrator=True)
async def lockdown_everyone(ctx):
    guild = ctx.guild
    role_names = ["Comp Players 🔥", "Division Players", "Trial", "Management Team", "Admin"]
    club_roles = [r for name in role_names if (r := discord.utils.get(guild.roles, name=name))]

    readonly_public = ["help-and-support", "announcement", "welcome", "rules", "hall-of-fame", "achievement"]
    chat_public = ["club-chat", "media-and-streams"]

    # 1. Give club roles explicit access to currently-public channels first
    for ch in guild.text_channels:
        name = ch.name.lower()
        if any(k in name for k in readonly_public):
            for r in club_roles:
                await ch.set_permissions(r, view_channel=True, send_messages=False, add_reactions=True)
        elif any(k in name for k in chat_public):
            for r in club_roles:
                await ch.set_permissions(r, view_channel=True, send_messages=True, add_reactions=True)

    for vc in guild.voice_channels:
        if "nexus royals" in vc.name.lower():
            for r in club_roles:
                await vc.set_permissions(r, view_channel=True, connect=True, speak=True)

    # 2. Hide EVERY category and channel from @everyone
    count = 0
    for cat in guild.categories:
        await cat.set_permissions(guild.default_role, view_channel=False)
    for ch in guild.channels:
        if not isinstance(ch, discord.CategoryChannel):
            await ch.set_permissions(guild.default_role, view_channel=False, send_messages=False)
            count += 1

    await ctx.send(f"🔒 **Lockdown complete!** All **{count}** channels are now completely hidden from `@everyone`. Anyone with no roles will see a blank server.")


# 14. RENAME DPL-APPEARENCE, STANDARDIZE DIVIDERS & SET MENTIONS-ONLY DEFAULT
@bot.command()
@commands.has_permissions(administrator=True)
async def polish_names(ctx):
    guild = ctx.guild
    renamed = []

    for ch in guild.channels:
        new_name = ch.name
        if new_name.lower() == "dpl-appearence":
            new_name = "📋│dpl-appearance"
        elif "｜" in new_name:
            new_name = new_name.replace("｜", "│")

        if new_name != ch.name:
            await ch.edit(name=new_name)
            renamed.append(f"`{ch.name}` → `{new_name}`")

    # Set server-wide default notifications to Only @mentions
    await guild.edit(default_notifications=discord.NotificationLevel.only_mentions)

    msg = "✅ **Server polished!**\n• Default notifications set to **Only @mentions**.\n"
    if renamed:
        msg += "• Renamed channels:\n" + "\n".join(renamed)
    else:
        msg += "• All channel names and dividers were already standardized."
    await ctx.send(msg)


# 18. SET EXACT TRIAL PERMISSIONS & LOCKED STAFF VCs
@bot.command()
@commands.has_permissions(administrator=True)
async def set_trial_only(ctx):
    guild = ctx.guild
    trial = discord.utils.get(guild.roles, name="Trial")
    if not trial:
        return await ctx.send("❌ Could not find the `Trial` role.")

    # Clean up preview channel if it was created
    preview = discord.utils.get(guild.text_channels, name="🔒│comp-squad-preview")
    if preview:
        await preview.delete(reason="Removed trial preview channel")

    # 1. Text channels
    for ch in guild.text_channels:
        name = ch.name.lower()
        is_league = any(lg in name for lg in ["nacl", "dpl", "pca", "napc", "nal", "tournament", "ifl"])

        if "club-chat" in name:
            # View + Chat
            await ch.set_permissions(trial, view_channel=True, send_messages=True, add_reactions=True, read_message_history=True)
        elif "announcement" in name and not is_league:
            # View + React only
            await ch.set_permissions(trial, view_channel=True, send_messages=False, add_reactions=True, read_message_history=True)
        elif any(k in name for k in ["welcome", "rules"]) and not is_league:
            # View only (no chat, no reactions)
            await ch.set_permissions(trial, view_channel=True, send_messages=False, add_reactions=False, read_message_history=True)
        else:
            # Hide all other text channels
            await ch.set_permissions(trial, view_channel=False, send_messages=False)

    # 2. Voice channels
    for vc in guild.voice_channels:
        if "nexus royals" in vc.name.lower():
            # View + Connect + Speak
            await vc.set_permissions(trial, view_channel=True, connect=True, speak=True)
        else:
            # Show Admin Team & management team VCs with a padlock
            await vc.set_permissions(trial, view_channel=True, connect=False, speak=False)

    await ctx.send(
        "✅ **@Trial permissions updated!**\n"
        "• `#📡│announcement` — View + React only\n"
        "• `#👋│welcome` & `#📜│rules` — View only\n"
        "• `#💬│club-chat` — View + Chat\n"
        "• `Nexus Royals FC` VC — View + Connect + Speak\n"
        "• `Admin Team` & `management team` VCs — Visible with 🔒 padlock (cannot join)"
    )


# 19. CONVERT CLUB-CHAT THREADS TO PRIVATE THREADS (MENTION-ONLY ACCESS)
@bot.command()
@commands.has_permissions(administrator=True)
async def make_threads_private(ctx, delete_old: str = "archive"):
    guild = ctx.guild
    chat_ch = next((ch for ch in guild.text_channels if "club-chat" in ch.name.lower()), None)
    if not chat_ch:
        return await ctx.send("❌ Could not find `#💬│club-chat`.")

    # 1. Prevent players/trialists from creating public threads, allow talking in private threads once invited
    player_roles = ["Trial", "Comp Players 🔥", "Division Players", "Team Sheet"]
    for r_name in player_roles:
        role = discord.utils.get(guild.roles, name=r_name)
        if role:
            ow = chat_ch.overwrites_for(role)
            ow.create_public_threads = False
            ow.create_private_threads = False
            ow.send_messages_in_threads = True
            await chat_ch.set_permissions(role, overwrite=ow)

    # 2. Gather existing public threads in #club-chat
    public_threads = [t for t in chat_ch.threads if not t.is_private()]
    async for t in chat_ch.archived_threads(limit=50):
        if not t.is_private() and t not in public_threads:
            public_threads.append(t)

    if not public_threads:
        return await ctx.send("ℹ️ No public threads found in `#💬│club-chat` (permissions updated to block future public threads).")

    recreated = []
    for old_t in public_threads:
        t_name = old_t.name
        # Create new Private Thread (invitable=False means only Mods/Admins can @mention people in)
        new_t = await chat_ch.create_thread(
            name=t_name,
            type=discord.ChannelType.private_thread,
            invitable=False,
            reason="Replaced public thread with private mention-only thread"
        )
        await new_t.send(f"🔒 **{t_name}** — Private thread initialized. Only `@mentioned` members and staff can see this thread.")
        recreated.append(t_name)

        # Delete or lock+archive the old public thread so unauthorized users cannot view it
        if delete_old.lower() == "delete":
            await old_t.delete()
        else:
            await old_t.edit(locked=True, archived=True)

    action_word = "Deleted" if delete_old.lower() == "delete" else "Locked & archived"
    await ctx.send(
        f"✅ **Private threads ready in {chat_ch.mention}!**\n"
        f"• Created **{len(recreated)}** private threads: `{recreated}`\n"
        f"• {action_word} the old public threads.\n"
        f"• **How to grant access:** Open any private thread and `@mention` a player (or `@Comp Players 🔥`) to pull them in."
    )



# 20. INSPECT & CLEAN MEMBERS INSIDE EXISTING PRIVATE THREADS
@bot.command()
@commands.has_permissions(administrator=True)
async def fix_private_threads(ctx, kick_trials: str = "yes"):
    guild = ctx.guild
    chat_ch = next((ch for ch in guild.text_channels if "club-chat" in ch.name.lower()), None)
    if not chat_ch:
        return await ctx.send("❌ Could not find `#💬│club-chat`.")

    # 1. Grant the bot itself full access + Manage Threads on #club-chat so Discord allows fetch_members()
    try:
        await chat_ch.set_permissions(
            guild.me,
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            manage_threads=True,
            create_private_threads=True,
            send_messages_in_threads=True
        )
    except discord.Forbidden:
        return await ctx.send(
            "❌ **Bot lacks permissions on `#💬│club-chat`!**\n"
            "Go to **Server Settings → Roles → Nexus Royals FC** and toggle **Administrator** ON (or give it `View Channel` + `Manage Threads` in `#💬│club-chat`)."
        )

    # 2. Also ensure Thread-Watcher has Manage Threads
    tw_role = discord.utils.get(guild.roles, name="Thread-Watcher")
    if tw_role:
        await chat_ch.set_permissions(
            tw_role, view_channel=True, send_messages=True,
            send_messages_in_threads=True, manage_threads=True, read_message_history=True
        )

    # 3. Fetch active threads directly from Discord API
    active_threads = await guild.active_threads()
    club_threads = [th for th in active_threads if th.parent_id == chat_ch.id]

    if not club_threads:
        return await ctx.send("❌ Discord returned 0 active threads under `#💬│club-chat`.")

    report = []
    for th in club_threads:
        t_type = "🔒 Private" if th.is_private() else "🌐 Public"

        # Join thread first so the bot has full read/member access
        try:
            await th.join()
            members = await th.fetch_members()
        except discord.Forbidden:
            report.append(f"• **{th.name}** [{t_type}] — ❌ Bot still blocked (`Missing Access`). Enable **Administrator** on the bot role!")
            continue

        removed_count = 0
        if th.is_private() and th.invitable:
            await th.edit(invitable=False)

        if kick_trials.lower() == "yes" and th.is_private():
            for tm in members:
                m = guild.get_member(tm.id)
                if not m or m.bot:
                    continue
                role_names = [r.name for r in m.roles]
                is_staff = m.guild_permissions.administrator or "Management Team" in role_names or "Admin" in role_names
                is_comp = "Comp Players 🔥" in role_names
                if not is_staff and not is_comp:
                    await th.remove_user(m)
                    removed_count += 1

        if not th.is_private():
            report.append(f"• **{th.name}** [🌐 PUBLIC!] — Visible to everyone in `#club-chat` (`{len(members)}` joined)")
        else:
            report.append(f"• **{th.name}** [🔒 Private] — `{len(members) - removed_count}` members inside (removed `{removed_count}` Trial/unverified)")

    await ctx.send(
        f"✅ **Checked {len(club_threads)} active threads in {chat_ch.mention}:**\n"
        + "\n".join(report)
    )


# 21. BEAUTIFY & SORT ALL CATEGORIES, TEXT CHANNELS & VOICE CHANNELS
@bot.command()
@commands.has_permissions(administrator=True)
async def beautify_server(ctx):
    guild = ctx.guild

    # 1. Standardize Category Names (Clean "EMOJI | NAME" format across the board)
    cat_renames = {
        "NEXUS ROYALS": "👑 | NEXUS ROYALS FC",
        "SQUAD AVAILABILITY": "🟩 | SQUAD HUB",
        "VC & CHAT": "━━━ 💬 CLUB & VOICE ━━━",
        "SOCIAL": "⬜ | CLUB SOCIAL",
        "MATCHDAY VC": "🎙️ | MATCHDAY VOICE",
        "HELP & SUPPORT": "🟥 | HELP & SUPPORT",
        "LEAGUE GAMES": "━━━ 🏆 COMP LEAGUES ━━━",
        "NACL": "🟨 | NACL PRO LEAGUE (TUE/THU)",
        "DPL": "🟦 | DPL LA LIGA (WED/SUN)",
        "PCA": "🔳 | PCA CHAMPIONS LEAGUE (SAT)",
        "NAPC": "🔳 | NAPC CHAMPIONS LEAGUE (SUN)",
        "NORTH AMERICAN": "🟩 | NORTH AMERICAN LEAGUE"
    }

    for cat in guild.categories:
        upper = cat.name.upper()
        for key, clean_name in cat_renames.items():
            if key in upper and cat.name != clean_name:
                await cat.edit(name=clean_name)
                break

    # 2. Sort Categories Top-to-Bottom in Logical Club Priority
    cat_order = [
        "NEXUS ROYALS",
        "SQUAD HUB",
        "CLUB & VOICE",
        "CLUB SOCIAL",
        "MATCHDAY VOICE",
        "HELP & SUPPORT",
        "COMP LEAGUES",
        "NACL",
        "DPL",
        "PCA",
        "NAPC",
        "NORTH AMERICAN"
    ]

    def get_cat_rank(c):
        u = c.name.upper()
        for idx, k in enumerate(cat_order):
            if k in u:
                return idx
        return len(cat_order)

    for pos, cat in enumerate(sorted(guild.categories, key=get_cat_rank)):
        await cat.edit(position=pos)

    # 3. Sort Channels Inside Top Categories
    def sort_by_keywords(channels, keywords):
        def rank(ch):
            n = ch.name.lower()
            for i, kw in enumerate(keywords):
                if kw in n:
                    return i
            return len(keywords)
        return sorted(channels, key=rank)

    for cat in guild.categories:
        u = cat.name.upper()
        if "NEXUS ROYALS" in u:
            ordered = sort_by_keywords(cat.text_channels, ["welcome", "rules", "announcement"])
            for i, ch in enumerate(ordered):
                await ch.edit(position=i)
        elif "SQUAD HUB" in u:
            ordered = sort_by_keywords(cat.text_channels, ["weekly-schedule", "teamsheet-rsvp", "starting-lineup", "gameupdate", "achievement", "hall-of-fame"])
            for i, ch in enumerate(ordered):
                await ch.edit(position=i)
        elif "CLUB SOCIAL" in u:
            ordered = sort_by_keywords(cat.text_channels, ["club-chat", "clips", "media-and-streams", "management-team", "admin"])
            for i, ch in enumerate(ordered):
                await ch.edit(position=i)

        await ctx.send("✨ **Server layout polished!** Categories, channels, dividers, and voice rooms are now aligned and sorted top-to-bottom.")


# 22. SYNC ALL COMP LEAGUE CHANNEL EMOJIS & DIVIDERS (LEAVES VCs UNTOUCHED)
@bot.command()
@commands.has_permissions(administrator=True)
async def sync_league_emojis(ctx):
    guild = ctx.guild
    league_cats = ["NACL", "DPL", "PCA", "NAPC", "NORTH AMERICAN"]

    emoji_map = [
        ("rules", "📜"),
        ("roster", "🪪"),
        ("fixture", "🗓️"),
        ("standings", "📊"),
        ("lineup", "👥"),
        ("prizes", "💰"),
        ("leaderboard", "🏅"),
        ("appearance", "📋"),
        ("appearence", "📋"),
    ]

    order = ["rules", "roster", "fixture", "standings", "lineup", "prizes", "leaderboard", "appearance"]
    updated = []

    def get_rank(ch):
        n = ch.name.lower()
        for idx, kw in enumerate(order):
            if kw in n:
                return idx
        return len(order)

    for cat in guild.categories:
        if any(k in cat.name.upper() for k in league_cats):
            for ch in cat.text_channels:
                # Extract clean slug after any existing divider (│, ｜, or |)
                slug = ch.name
                for sep in ["│", "｜", "|"]:
                    if sep in slug:
                        slug = slug.split(sep, 1)[1]
                slug = slug.strip().lower().replace("appearence", "appearance")

                # Match channel type to its standard emoji
                matched_emoji = None
                for keyword, em in emoji_map:
                    if keyword in slug:
                        matched_emoji = em
                        break

                if matched_emoji:
                    new_name = f"{matched_emoji}│{slug}"
                    if ch.name != new_name:
                        old_name = ch.name
                        await ch.edit(name=new_name)
                        updated.append(f"`{old_name}` → `{new_name}`")

            # Keep channel order identical across all leagues
            for pos, ch in enumerate(sorted(cat.text_channels, key=get_rank)):
                if ch.position != pos:
                    await ch.edit(position=pos)

    if updated:
        await ctx.send("✅ **Synced league emojis & dividers:**\n" + "\n".join(updated))
    else:
        await ctx.send("✅ **All league channels already have matching emojis, dividers (`│`), and sorting!** (Voice channels untouched.)")


# 23. GIVE DIVISION PLAYERS THE EXACT SAME ACCESS AS TRIAL
@bot.command()
@commands.has_permissions(administrator=True)
async def sync_division_with_trial(ctx):
    guild = ctx.guild
    div_role = discord.utils.get(guild.roles, name="Division Players")
    if not div_role:
        return await ctx.send("❌ Could not find the `Division Players` role.")

    # 1. Text channels: match Trial access
    for ch in guild.text_channels:
        name = ch.name.lower()
        is_league = any(lg in name for lg in ["nacl", "dpl", "pca", "napc", "nal", "tournament", "ifl"])

        if "club-chat" in name:
            # View + Chat (plus allow talking in private threads once @mentioned)
            await ch.set_permissions(
                div_role,
                view_channel=True,
                send_messages=True,
                send_messages_in_threads=True,
                create_public_threads=False,
                create_private_threads=False,
                add_reactions=True,
                read_message_history=True
            )
        elif "announcement" in name and not is_league:
            # View + React only
            await ch.set_permissions(
                div_role,
                view_channel=True,
                send_messages=False,
                add_reactions=True,
                read_message_history=True
            )
        elif any(k in name for k in ["welcome", "rules"]) and not is_league:
            # View only
            await ch.set_permissions(
                div_role,
                view_channel=True,
                send_messages=False,
                add_reactions=False,
                read_message_history=True
            )
        else:
            # Hide all other text channels
            await ch.set_permissions(
                div_role,
                view_channel=False,
                send_messages=False
            )

    # 2. Voice channels: match Trial access
    for vc in guild.voice_channels:
        if "nexus royals" in vc.name.lower():
            await vc.set_permissions(div_role, view_channel=True, connect=True, speak=True)
        else:
            await vc.set_permissions(div_role, view_channel=True, connect=False, speak=False)

    await ctx.send(
        "✅ **@Division Players now matches @Trial:**\n"
        "• `#💬│club-chat` — View + Chat\n"
        "• `#📡│announcement` — View + React only\n"
        "• `#👋│welcome` & `#📜│rules` — View only\n"
        "• `Nexus Royals FC` VC — View + Connect + Speak\n"
        "• Other VCs — Visible with 🔒 padlock (cannot join)\n"
        "• All other text channels — Hidden"
    )


# 26. HELP & SUPPORT TICKET-ONLY VIEW + NO REGULAR TYPING FOR ROLELESS/PLAYERS
@bot.command()
@commands.has_permissions(administrator=True)
async def lock_support_ticket_only(ctx):
    guild = ctx.guild
    support_ch = next((c for c in guild.text_channels if "help-and-support" in c.name.lower() or "support" in c.name.lower()), None)
    if not support_ch:
        return await ctx.send("❌ Could not find `#📮│help-and-support`.")

    # 1. Hide all other channels from @everyone (except support channel)
    for ch in guild.channels:
        if ch.id == support_ch.id:
            continue
        if support_ch.category and ch.id == support_ch.category.id:
            continue
        await ch.set_permissions(guild.default_role, view_channel=False)

    # 2. If support channel is inside a category, allow @everyone to view the category
    if support_ch.category:
        cat_ow = support_ch.category.overwrites_for(guild.default_role)
        cat_ow.view_channel = True
        cat_ow.send_messages = False
        await support_ch.category.set_permissions(guild.default_role, overwrite=cat_ow)

    # 3. Allow viewing & reading #help-and-support, block typing, allow buttons/slash ticket triggers
    no_type_overwrite = discord.PermissionOverwrite(
        view_channel=True,
        read_message_history=True,
        send_messages=False,
        send_messages_in_threads=False,
        create_public_threads=False,
        create_private_threads=False,
        add_reactions=False,
        use_application_commands=True
    )
    await support_ch.set_permissions(guild.default_role, overwrite=no_type_overwrite)

    # Apply the same no-typing rule to player/trial/division roles in #help-and-support
    for r_name in ["Trial", "Division Players", "Comp Players 🔥", "NACL"]:
        role = discord.utils.get(guild.roles, name=r_name)
        if role:
            await support_ch.set_permissions(role, overwrite=no_type_overwrite)

    # Keep bot & administrators able to post/manage the ticket panel
    await support_ch.set_permissions(
        guild.me,
        view_channel=True,
        send_messages=True,
        embed_links=True,
        read_message_history=True,
        manage_messages=True,
        manage_threads=True
    )

    await ctx.send(
        f"✅ **{support_ch.mention} locked to ticket-only view!**\n"
        "• When a member has no active roles (`@everyone`), they see **only** this channel and **cannot type** in it.\n"
        "• Buttons and `/ticket` commands still work; once your ticket bot opens a private ticket/thread, that is where they type."
    )


# 27. REMOVE ANNOUNCEMENT CHANNEL ACCESS FROM TRIAL & DIVISION PLAYERS
@bot.command()
@commands.has_permissions(administrator=True)
async def hide_announcements(ctx):
    guild = ctx.guild
    ann_ch = next(
        (c for c in guild.text_channels if "announcement" in c.name.lower() and not any(lg in c.name.lower() for lg in ["nacl", "dpl", "pca", "napc", "nal"])),
        None
    )
    if not ann_ch:
        return await ctx.send("❌ Could not find `#📡│announcement`.")

    updated = []
    for r_name in ["Trial", "Division Players"]:
        role = discord.utils.get(guild.roles, name=r_name)
        if role:
            await ann_ch.set_permissions(role, view_channel=False, send_messages=False)
            updated.append(role.name)

    await ctx.send(f"✅ Hidden {ann_ch.mention} from: **{", ".join(updated)}**.")


# 29. ALL-AGES SAFETY, ANTI-BULLYING & PROFANITY AUTOMOD (NO ACCOUNT VERIFICATION GATE)
@bot.command()
@commands.has_permissions(administrator=True)
async def setup_all_ages_safety(ctx):
    import datetime
    guild = ctx.guild
    admin_ch = next((c for c in guild.text_channels if "admin" in c.name.lower()), ctx.channel)

    existing_rules = await guild.fetch_automod_rules()
    by_name = {r.name: r for r in existing_rules}
    results = []

    # 1. Keep Server Verification at None so new players join with zero friction
    if guild.verification_level != discord.VerificationLevel.none:
        await guild.edit(verification_level=discord.VerificationLevel.none)
        results.append("✅ Account Verification set to **None** (easy instant entry)")
    else:
        results.append("✅ Account Verification already **None** (easy instant entry)")

    # 2. Built-in Discord Preset Filter (Profanity + Sexual Content + Slurs)
    preset_name = "NRFC - Profanity & Sexual Content Shield"
    preset_trigger = discord.AutoModTrigger(
        presets=discord.AutoModPresets(
            profanity=True,
            sexual_content=True,
            slurs=True
        )
    )
    preset_actions = [
        discord.AutoModRuleAction(
            type=discord.AutoModRuleActionType.block_message,
            custom_message="Keep Nexus Royals FC respectful and clean for all ages. Profanity and slurs are blocked."
        ),
        discord.AutoModRuleAction(
            type=discord.AutoModRuleActionType.send_alert_message,
            channel_id=admin_ch.id
        )
    ]
    try:
        if preset_name in by_name:
            await by_name[preset_name].edit(trigger=preset_trigger, actions=preset_actions, enabled=True)
        else:
            await guild.create_automod_rule(
                name=preset_name,
                event_type=discord.AutoModRuleEventType.message_send,
                trigger=preset_trigger,
                actions=preset_actions,
                enabled=True,
                reason="All-ages profanity, sexual content, and slurs protection"
            )
        results.append("✅ Built-in Profanity, Sexual Content & Slurs Shield")
    except discord.HTTPException as e:
        results.append(f"⚠️ Preset filter issue ({e.text})")

    # 3. Custom Anti-Bullying, Abuse & Profanity Bypass Filter (with 10-min timeout + admin alert)
    strict_name = "NRFC - Anti-Bullying & Abuse Filter"
    strict_keywords = [
        # Profanity & spelling bypasses
        "*fuck*", "*fuk*", "*fck*", "*pussy*", "*bitch*", "*shit*",
        "*cunt*", "*dick*", "*cock*", "*whore*", "*slut*", "*bastard*",
        "*asshole*", "*motherfuck*", "*stfu*", "*porn*", "*nsfw*", "*onlyfans*",
        # Slurs & hate speech
        "*nigg*", "*faggot*", "*retard*", "*tranny*",
        # Bullying, harassment & self-harm encouragement
        "*kill yourself*", "*kill urself*", "*kys*", "*neck yourself*",
        "*hang yourself*", "*off yourself*", "*go die*", "*hope you die*",
        "*piece of shit*", "*worthless*", "*pathetic loser*",
        "*nobody likes you*", "*nobody wants you*", "*eat shit*", "*suck my*"
    ]
    strict_trigger = discord.AutoModTrigger(keyword_filter=strict_keywords)
    strict_actions = [
        discord.AutoModRuleAction(
            type=discord.AutoModRuleActionType.block_message,
            custom_message="Blocked: Bullying, personal abuse, and profanity are strictly prohibited in Nexus Royals FC."
        ),
        discord.AutoModRuleAction(
            type=discord.AutoModRuleActionType.send_alert_message,
            channel_id=admin_ch.id
        ),
        discord.AutoModRuleAction(
            type=discord.AutoModRuleActionType.timeout,
            duration=datetime.timedelta(minutes=10)
        )
    ]
    try:
        if strict_name in by_name:
            await by_name[strict_name].edit(trigger=strict_trigger, actions=strict_actions, enabled=True)
        else:
            await guild.create_automod_rule(
                name=strict_name,
                event_type=discord.AutoModRuleEventType.message_send,
                trigger=strict_trigger,
                actions=strict_actions,
                enabled=True,
                reason="Block bullying, harassment, and profanity bypasses with 10m timeout"
            )
        results.append("✅ Anti-Bullying, Abuse & Bypass Filter (auto-blocks + 10-min timeout)")
    except discord.HTTPException as e:
        results.append(f"⚠️ Anti-bullying filter issue ({e.text})")

    # 4. Anti-Spam & Mention Raid Protection
    spam_name = "NRFC - Anti-Spam Shield"
    if spam_name not in by_name:
        try:
            await guild.create_automod_rule(
                name=spam_name,
                event_type=discord.AutoModRuleEventType.message_send,
                trigger=discord.AutoModTrigger(type=discord.AutoModRuleTriggerType.spam),
                actions=[
                    discord.AutoModRuleAction(
                        type=discord.AutoModRuleActionType.block_message,
                        custom_message="Message blocked by Nexus Royals FC spam protection."
                    ),
                    discord.AutoModRuleAction(
                        type=discord.AutoModRuleActionType.send_alert_message,
                        channel_id=admin_ch.id
                    )
                ],
                enabled=True,
                reason="Prevent spam messages"
            )
            results.append("✅ Anti-Spam Shield")
        except discord.HTTPException as e:
            results.append(f"⚠️ Anti-spam issue ({e.text})")

    mention_name = "NRFC - Mention Spam Shield"
    if mention_name not in by_name:
        try:
            await guild.create_automod_rule(
                name=mention_name,
                event_type=discord.AutoModRuleEventType.message_send,
                trigger=discord.AutoModTrigger(mention_limit=5),
                actions=[
                    discord.AutoModRuleAction(
                        type=discord.AutoModRuleActionType.block_message,
                        custom_message="Too many mentions in one message (max 5)."
                    ),
                    discord.AutoModRuleAction(
                        type=discord.AutoModRuleActionType.send_alert_message,
                        channel_id=admin_ch.id
                    )
                ],
                enabled=True,
                reason="Prevent mass-mention harassment"
            )
            results.append("✅ Mention Harassment Shield (max 5 mentions)")
        except discord.HTTPException as e:
            results.append(f"⚠️ Mention shield issue ({e.text})")

    await ctx.send(
        "🛡️ **Nexus Royals FC Safety & Anti-Bullying Report:**\n"
        + "\n".join(results)
        + f"\n• 📋 Any blocked profanity or bullying attempt immediately logs in {admin_ch.mention} so staff can step in."
    )


# 28. ENABLE FUN MEDIA/LINKS/ATTACHMENTS/POLLS IN #CLUB-CHAT WITHOUT DESTRUCTIVE PERMS
@bot.command()
@commands.has_permissions(administrator=True)
async def set_fun_chat_perms(ctx):
    guild = ctx.guild
    chat_ch = next((c for c in guild.text_channels if "club-chat" in c.name.lower()), None)
    if not chat_ch:
        return await ctx.send("❌ Could not find `#💬│club-chat`.")

    fun_overwrite = discord.PermissionOverwrite()

    allow_flags = [
        "view_channel",
        "read_message_history",
        "send_messages",
        "embed_links",
        "attach_files",
        "add_reactions",
        "use_external_emojis",
        "use_external_stickers",
        "use_soundboard",
        "use_external_sounds",
        "send_voice_messages",
        "send_polls",
        "send_messages_in_threads"
    ]
    deny_flags = [
        "manage_channels",
        "manage_permissions",
        "manage_webhooks",
        "manage_messages",
        "manage_threads",
        "create_public_threads",
        "create_private_threads",
        "mention_everyone",
        "send_tts_messages"
    ]

    for flag in allow_flags:
        if flag in discord.PermissionOverwrite.VALID_NAMES:
            setattr(fun_overwrite, flag, True)

    for flag in deny_flags:
        if flag in discord.PermissionOverwrite.VALID_NAMES:
            setattr(fun_overwrite, flag, False)

    updated = []
    for r_name in ["Trial", "Division Players", "Comp Players 🔥"]:
        role = discord.utils.get(guild.roles, name=r_name)
        if role:
            await chat_ch.set_permissions(role, overwrite=fun_overwrite)
            updated.append(role.name)

    names = ", ".join(updated)
    await ctx.send(
        f"✅ **Fun chat permissions enabled in {chat_ch.mention} for:** **{names}**\n"
        "• **Allowed:** GIFs, link previews, attachments/clips, reactions, external emojis & stickers, polls, voice messages, soundboard, and replying in invited threads.\n"
        "• **Blocked:** Channel/role/webhook edits, deleting others' messages, creating new threads, `@everyone`/`@here` pings, and TTS."
    )


# 30. ACTIVATE COMMUNITY MODE ONLY (KEEP JOIN ROLES AS-IS)
@bot.command()
@commands.has_permissions(administrator=True)
async def activate_community(ctx):
    guild = ctx.guild
    rules_ch = next((c for c in guild.text_channels if "rules" in c.name.lower() and not any(lg in c.name.lower() for lg in ["nacl", "dpl", "pca", "napc", "nal"])), None)
    admin_ch = next((c for c in guild.text_channels if "admin" in c.name.lower()), ctx.channel)
    welcome_ch = next((c for c in guild.text_channels if "welcome" in c.name.lower()), None)
    support_ch = next((c for c in guild.text_channels if "help-and-support" in c.name.lower()), None)

    if not rules_ch:
        return await ctx.send("❌ Could not find `#📜│rules`.")

    report = []

    # 1. Enable Community Mode without touching member roles or permissions
    try:
        await guild.edit(
            community=True,
            rules_channel=rules_ch,
            public_updates_channel=admin_ch,
            verification_level=discord.VerificationLevel.low,
            explicit_content_filter=discord.ContentFilter.all_members,
            default_notifications=discord.NotificationLevel.only_mentions,
            reason="Activated Community Mode for Nexus Royals FC"
        )
        report.append("✅ **Community Mode activated!** (No auto-roles assigned on join)")
        report.append(f"• Rules Channel: {rules_ch.mention}")
        report.append(f"• Community Updates Channel: {admin_ch.mention} (private to staff)")
        report.append("• Verification Level: **Low** (verified email only — lowest allowed for Community)")
    except discord.HTTPException as e:
        report.append(f"⚠️ Discord requires a 1-click UI confirmation first (`{e.text}`):")
        report.append(f"  Open **Server Settings → Enable Community → Get Started**, select {rules_ch.mention} for Rules and {admin_ch.mention} for Community Updates, and click **Finish Setup**.")

    # 2. Create a permanent, never-expiring invite link
    target_ch = welcome_ch or support_ch or rules_ch
    try:
        invite = await target_ch.create_invite(
            max_age=0,
            max_uses=0,
            unique=False,
            reason="Permanent invite link for Nexus Royals FC"
        )
        report.append(f"✅ **Permanent Invite Link:** {invite.url}")
    except discord.HTTPException:
        report.append("⚠️ Could not generate invite link (check Create Instant Invite permission).")

    await ctx.send("\n".join(report))


# 31. THREADS MAX 1 WEEK + NEVER INACTIVE LOOP & MEDIA VIEW/REACT ONLY
from discord.ext import tasks

@tasks.loop(hours=6)
async def nrfc_keep_threads_alive():
    for guild in bot.guilds:
        for ch in guild.text_channels:
            for th in list(ch.threads):
                try:
                    if th.archived or th.auto_archive_duration != 10080:
                        await th.edit(archived=False, auto_archive_duration=10080)
                except discord.HTTPException:
                    pass
            try:
                async for th in ch.archived_threads(limit=50):
                    if not th.locked:
                        await th.edit(archived=False, auto_archive_duration=10080)
            except discord.HTTPException:
                pass

@bot.listen("on_ready")
async def start_nrfc_thread_keeper():
    if not nrfc_keep_threads_alive.is_running():
        nrfc_keep_threads_alive.start()

@bot.command()
@commands.has_permissions(administrator=True)
async def keep_threads_and_media(ctx):
    guild = ctx.guild
    updated_channels = 0
    updated_threads = 0

    for ch in guild.channels:
        if isinstance(ch, (discord.TextChannel, discord.ForumChannel)):
            try:
                if ch.default_auto_archive_duration != 10080:
                    await ch.edit(default_auto_archive_duration=10080)
                    updated_channels += 1
            except discord.HTTPException:
                pass

        if isinstance(ch, discord.TextChannel):
            for th in list(ch.threads):
                try:
                    await th.edit(archived=False, auto_archive_duration=10080)
                    updated_threads += 1
                except discord.HTTPException:
                    pass
            try:
                async for th in ch.archived_threads(limit=50):
                    if not th.locked:
                        await th.edit(archived=False, auto_archive_duration=10080)
                        updated_threads += 1
            except discord.HTTPException:
                pass

    media_ch = next(
        (c for c in guild.text_channels if any(k in c.name.lower() for k in ["media", "stream"])),
        None
    )

    media_msg = "⚠️ Could not find a channel with `media` or `stream` in its name."
    if media_ch:
        stream_view_only = discord.PermissionOverwrite(
            view_channel=True,
            read_message_history=True,
            add_reactions=True,
            send_messages=False,
            send_messages_in_threads=False,
            create_public_threads=False,
            create_private_threads=False,
            attach_files=False,
            embed_links=False,
            use_application_commands=False,
            send_voice_messages=False,
            send_polls=False,
            mention_everyone=False
        )

        roles_updated = []
        for r_name in ["Trial", "Division Players"]:
            role = discord.utils.get(guild.roles, name=r_name)
            if role:
                if media_ch.category:
                    cat_ow = media_ch.category.overwrites_for(role)
                    if cat_ow.view_channel is False:
                        cat_ow.view_channel = None
                        await media_ch.category.set_permissions(role, overwrite=cat_ow)
                await media_ch.set_permissions(role, overwrite=stream_view_only)
                roles_updated.append(role.name)

        joined_roles = ", ".join(roles_updated)
        media_msg = (
            f"✅ **{media_ch.mention} updated for:** **{joined_roles}**\n"
            "• **Allowed:** View channel, watch stream links, and add reactions.\n"
            "• **Blocked:** Typing messages, creating/replying in threads, attachments, polls, voice messages, and slash commands."
        )

    await ctx.send(
        f"✅ **Thread Inactivity & Keep-Alive Updated:**\n"
        f"• Set **{updated_channels}** channels and **{updated_threads}** threads to **1 Week** max inactivity.\n"
        f"• **Auto Keep-Alive Active:** `bot.py` now checks every 6 hours and keeps threads permanently open.\n\n"
        f"{media_msg}"
    )


# 32. BATCH SCHEDULED LEAGUE EVENTS — EST/EDT (!create_league_events)
@bot.command()
@commands.has_permissions(administrator=True)
async def create_league_events(ctx, *, raw_events: str):
    import datetime
    from zoneinfo import ZoneInfo

    est = ZoneInfo("America/New_York")
    entries = [line.strip() for line in raw_events.splitlines() if line.strip()]
    if not entries:
        return await ctx.send(
            "❌ Provide at least one event line.\n"
            "Format per line (EST): `League | Match Title | DaysFromNow | Hour24 | Minute`"
        )

    default_vc = next(
        (vc for vc in ctx.guild.voice_channels if any(k in vc.name.lower() for k in ["match", "comms", "club", "voice", "vc"])),
        ctx.guild.voice_channels[0] if ctx.guild.voice_channels else None
    )

    now = datetime.datetime.now(est)
    created = []
    failed = []

    for entry in entries:
        parts = [x.strip() for x in entry.split("|")]
        if len(parts) < 4:
            failed.append(f"`{entry}` (needs `League | Title | Days | Hour24 | Minute`)")
            continue

        league = parts[0].upper()
        title = parts[1]
        try:
            days_ahead = int(parts[2])
            hour_24 = int(parts[3])
            minute = int(parts[4]) if len(parts) >= 5 else 0
        except ValueError:
            failed.append(f"`{entry}` (days, hour, and minute must be numbers)")
            continue

        start_dt = (now + datetime.timedelta(days=days_ahead)).replace(
            hour=hour_24, minute=minute, second=0, microsecond=0
        )
        if start_dt <= now + datetime.timedelta(minutes=2):
            start_dt += datetime.timedelta(days=7)

        event_name = f"[{league}] {title}"
        description = f"Nexus Royals FC — {league} League Night fixture: {title}. Tap Interested for kickoff reminders."

        try:
            if default_vc:
                ev = await ctx.guild.create_scheduled_event(
                    name=event_name[:100],
                    description=description[:1000],
                    start_time=start_dt,
                    entity_type=discord.EntityType.voice,
                    channel=default_vc,
                    privacy_level=discord.PrivacyLevel.guild_only,
                    reason=f"Batch {league} event created via bot (EST)"
                )
            else:
                end_dt = start_dt + datetime.timedelta(hours=1, minutes=30)
                ev = await ctx.guild.create_scheduled_event(
                    name=event_name[:100],
                    description=description[:1000],
                    start_time=start_dt,
                    end_time=end_dt,
                    location="Nexus Royals FC Matchday",
                    entity_type=discord.EntityType.external,
                    privacy_level=discord.PrivacyLevel.guild_only,
                    reason=f"Batch {league} event created via bot (EST)"
                )
            created.append(f"• **{ev.name}** — <t:{int(start_dt.timestamp())}:F>")
        except discord.HTTPException as e:
            failed.append(f"`{event_name}` ({e.text})")

    msg = []
    if created:
        msg.append(f"✅ **Created {len(created)} League Event(s) (EST):**\n" + "\n".join(created))
    if failed:
        msg.append("⚠️ **Skipped / Failed:**\n" + "\n".join(failed))

    await ctx.send("\n\n".join(msg))


# 34. REORDER & COLOR LEAGUE CATEGORIES + ADD NAPC ROSTER (!fix_league_order)
@bot.command()
@commands.has_permissions(administrator=True)
async def fix_league_order(ctx):
    guild = ctx.guild
    nacl = next((c for c in guild.categories if "nacl" in c.name.lower()), None)
    dpl  = next((c for c in guild.categories if "dpl" in c.name.lower()), None)
    nal  = next((c for c in guild.categories if "north american" in c.name.lower()), None)
    pca  = next((c for c in guild.categories if "pca" in c.name.lower()), None)
    napc = next((c for c in guild.categories if "napc" in c.name.lower()), None)

    ordered = [
        (nacl, "🟨│NACL PRO LEAGUE (TUE/THU)"),
        (dpl,  "🟦│DPL LA LIGA (WED/SUN)"),
        (nal,  "🟩│NORTH AMERICAN LEAGUE (MON/FRI)"),
        (pca,  "🟪│PCA CHAMPIONS LEAGUE (SAT)"),
        (napc, "🟥│NAPC CHAMPIONS LEAGUE (SUN)"),
    ]

    found = [cat for cat, _ in ordered if cat is not None]
    if not found:
        return await ctx.send("❌ Could not find the league categories.")

    start_pos = min(cat.position for cat in found)
    updated = []
    for idx, (cat, new_name) in enumerate((c, n) for c, n in ordered if c is not None):
        await cat.edit(name=new_name, position=start_pos + idx)
        updated.append(f"{idx + 1}. `{new_name}`")

    # Create 🪪│napc-roster right under napc-rules if missing
    roster_note = ""
    if napc:
        existing_roster = next((c for c in napc.text_channels if "roster" in c.name.lower()), None)
        if not existing_roster:
            rules_ch = next((c for c in napc.text_channels if "rules" in c.name.lower()), None)
            overwrites = rules_ch.overwrites if rules_ch else napc.overwrites
            pos = (rules_ch.position + 1) if rules_ch else 0
            new_ch = await guild.create_text_channel(
                name="🪪│napc-roster",
                category=napc,
                overwrites=overwrites,
                position=pos,
                reason="Added missing NAPC roster channel to match other leagues"
            )
            roster_note = f"\n✅ **Created:** {new_ch.mention} (placed right under `napc-rules` with matching permissions)"
        else:
            roster_note = f"\n✅ **NAPC Roster already exists:** {existing_roster.mention}"

    await ctx.send(
        "✅ **All 5 league categories ordered & color-coded:**\n"
        + "\n".join(updated)
        + roster_note
    )




# 35. EXPORT COMP PLAYERS LIST (!comp_players)
@bot.command()
@commands.has_permissions(administrator=True)
async def comp_players(ctx):
    import io, csv

    guild = ctx.guild
    role = next((r for r in guild.roles if "comp" in r.name.lower()), None)
    if not role:
        return await ctx.send("❌ Could not find a role with `Comp` in its name.")

    members = []
    async for m in guild.fetch_members(limit=None):
        if role in m.roles:
            members.append(m)

    members.sort(key=lambda m: m.display_name.lower())
    if not members:
        return await ctx.send(f"⚠️ Found role **{role.name}**, but 0 members currently have this role.")

    lines = [f"**{role.name} ({len(members)} players):**"]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Display Name", "Discord Profile Link"])

    for i, m in enumerate(members, 1):
        link = f"https://discord.com/users/{m.id}"
        lines.append(f"{i}. **{m.display_name}** — <{link}>")
        writer.writerow([m.display_name, link])

    buf.seek(0)
    csv_file = discord.File(io.BytesIO(buf.getvalue().encode("utf-8")), filename="comp_players.csv")

    chunk = ""
    for line in lines:
        if len(chunk) + len(line) + 1 > 1900:
            await ctx.send(chunk)
            chunk = line
        else:
            chunk = f"{chunk}\n{line}" if chunk else line
    if chunk:
        await ctx.send(chunk, file=csv_file)


# 36. EXPORT ALL CHANNELS & LINKS (!all_channels)
@bot.command()
@commands.has_permissions(administrator=True)
async def all_channels(ctx):
    import io, csv

    guild = ctx.guild
    lines = [f"**{guild.name} — All Channels & Links:**"]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Category", "Channel Name", "Type", "Channel Link"])

    for category, channels in guild.by_category():
        cat_name = category.name if category else "No Category"
        if not channels:
            continue
        lines.append(f"\n**{cat_name}**")
        for ch in channels:
            link = f"https://discord.com/channels/{guild.id}/{ch.id}"
            ch_type = str(ch.type).replace("_", " ").title()
            lines.append(f"• **{ch.name}** — <{link}>")
            writer.writerow([cat_name, ch.name, ch_type, link])

    buf.seek(0)
    csv_file = discord.File(io.BytesIO(buf.getvalue().encode("utf-8")), filename="server_channels.csv")

    chunk = ""
    for line in lines:
        if len(chunk) + len(line) + 1 > 1900:
            await ctx.send(chunk)
            chunk = line
        else:
            chunk = f"{chunk}\n{line}" if chunk else line
    if chunk:
        await ctx.send(chunk, file=csv_file)


# 37. LOCK NICKNAMES (!lock_nicknames)
@bot.command()
@commands.has_permissions(administrator=True)
async def lock_nicknames(ctx):
    guild = ctx.guild
    updated = []
    skipped = []

    for role in guild.roles:
        # Leave Admin roles and bot-managed integration roles untouched
        if role.permissions.administrator or role.managed:
            continue

        if role.permissions.change_nickname or role.permissions.manage_nicknames:
            perms = role.permissions
            perms.update(change_nickname=False, manage_nicknames=False)
            try:
                await role.edit(permissions=perms, reason="Lock nicknames to Admins only")
                updated.append(role.name)
            except discord.Forbidden:
                skipped.append(role.name)

    msg = [f"✅ **Nicknames locked to Admins only.**"]
    if updated:
        msg.append(f"• **Updated ({len(updated)}):** " + ", ".join(f"`{r}`" for r in updated))
    else:
        msg.append("• All non-admin roles already had nickname changes disabled.")
    if skipped:
        msg.append(f"⚠️ **Skipped (above bot role):** " + ", ".join(f"`{r}`" for r in skipped))

    await ctx.send("\n".join(msg))



# 38. POST RAW JSON EMBED (!post_embed — supports pasted JSON or auto-attached .txt/.json)
@bot.command()
@commands.has_permissions(administrator=True)
async def post_embed(ctx, *, raw_json: str = None):
    import json

    if not raw_json and ctx.message.attachments:
        raw_bytes = await ctx.message.attachments[0].read()
        raw_json = raw_bytes.decode("utf-8", errors="ignore")

    if not raw_json:
        return await ctx.send("❌ Paste your JSON or attach a `.txt`/`.json` file with `!post_embed`.")

    cleaned = raw_json.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        return await ctx.send(f"❌ Invalid JSON: `{e}`")

    embeds = [discord.Embed.from_dict(e) for e in data.get("embeds", [])]
    content = data.get("content") or None

    if not embeds and not content:
        return await ctx.send("❌ No `embeds` or `content` found in JSON.")

    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass

    await ctx.send(content=content, embeds=embeds)













# 39. POST WEEKLY LINEUP EMBED (!post_lineup)
@bot.command()
@commands.has_permissions(administrator=True)
async def post_lineup(ctx):
    embed_dict = {
        "author": {
            "name": "NEXUS ROYALS FC • COMPETITIVE OPS"
        },
        "title": "3-5-2 REGULAR MATCHDAY SCHEDULE",
        "description": "`2ST • 1CAM • 2DM • 2WM • 3CB • 1GK`\n*Ongoing matchday rotation — 11 starters daily, zero overlap.*\n\n### DAILY LINEUPS\n\n**MON** — `NACL CAS & DPL`\n> **ST:** Nappy, Tortuga • **CAM:** Kay\n> **DM:** Zerox, Unleash\n> **WM:** Psephyr, Diablo\n> **CB:** Blackman, Codes, Max • **GK:** Chaser\n\n**TUE** — `NACL Pro & PCA Pro`\n> **ST:** Alfie, Nappy • **CAM:** Kay\n> **DM:** Zerox, Unleash\n> **WM:** Psephyr, Diablo\n> **CB:** Codes, Max, Solly • **GK:** Chaser\n\n**WED** — `NACL CAS & DPL`\n> **ST:** Nappy, Psephyr • **CAM:** Rosa\n> **DM:** Zerox, Alex\n> **WM:** Kay, Diablo\n> **CB:** Blackman, Codes, Max • **GK:** Matthew\n\n**THU** — `NACL Pro & PCA Pro`\n> **ST:** Alfie, Nappy • **CAM:** Kay\n> **DM:** Zerox, Unleash\n> **WM:** Psephyr, Diablo\n> **CB:** Codes, Max, Solly • **GK:** Chaser\n\n**FRI** — `NACL CAS & DPL`\n> **ST:** Alfie, Nappy • **CAM:** Kay\n> **DM:** Zerox, Alex\n> **WM:** Psephyr, Diablo\n> **CB:** Sosa, Codes, Solly • **GK:** Matthew\n\n**SAT** — `PCA`\n> **ST:** Alfie, Nappy • **CAM:** Kay\n> **DM:** Zerox, Rosa\n> **WM:** Psephyr, Diablo\n> **CB:** Sosa, Codes, Oaks • **GK:** Matthew\n\n**SUN** — `NAPC`\n> **ST:** Nappy, Tortuga • **CAM:** Kay\n> **DM:** Rosa, Alex\n> **WM:** Psephyr, Diablo\n> **CB:** Sosa, Oaks, Solly • **GK:** Matthew\n\u200b",
        "color": 0xD4AF37,
        "fields": [
            {
                "name": "FORWARDS & WIDE MIDFIELD",
                "value": "**Strikers (ST)**\n• [**Nappy**](https://discord.com/users/696800681088254013) — 7 days *(Mon–Sun)*\n• [**Alfie**](https://discord.com/users/747934348510232649) — 4 days *(Tue, Thu–Sat)*\n• [**Tortuga**](https://discord.com/users/1489481650013470810) — 2 days *(Mon, Sun)*\n• [**Psephyr**](https://discord.com/users/1097322032812789811) — 1 day *(Wed)* + 6 days LM\n\n**Wide Midfielders (WM)**\n• [**Diablo**](https://discord.com/users/1015826330786484305) — 7 days *(Mon–Sun)*\n• [**Psephyr**](https://discord.com/users/1097322032812789811) — 6 days *(Mon, Tue, Thu–Sun)* + Wed ST\n• [**Kay**](https://discord.com/users/1367987144320090296) — 1 day *(Wed LM)* + 6 days CAM\n\u200b",
                "inline": False
            },
            {
                "name": "CENTRAL MIDFIELD",
                "value": "**Attacking Mid (CAM)**\n• [**Kay**](https://discord.com/users/1367987144320090296) — 6 days *(Mon, Tue, Thu–Sun)* + Wed LM\n• [**Rosa**](https://discord.com/users/744998424591466516) — 1 day *(Wed)* + 2 days DM\n\n**Defensive Mid (DM)**\n• [**Zerox**](https://discord.com/users/1172077942831063131) — 6 days *(Mon–Sat)*\n• [**Unleash**](https://discord.com/users/519719726872526857) — 3 days *(Mon, Tue, Thu)*\n• [**Alex**](https://discord.com/users/704051942028083250) — 3 days *(Wed, Fri, Sun)*\n• [**Rosa**](https://discord.com/users/744998424591466516) — 2 days *(Sat, Sun)* + Wed CAM\n\u200b",
                "inline": False
            },
            {
                "name": "DEFENSE & GOALKEEPERS",
                "value": "**Center Backs (CB)**\n• [**Codes**](https://discord.com/users/1189739347583447137) — 6 days *(Mon–Sat)*\n• [**Max**](https://discord.com/users/1392297802263957524) — 4 days *(Mon–Thu)*\n• [**Solly**](https://discord.com/users/1520966061254639617) — 4 days *(Tue, Thu, Fri, Sun)*\n• [**Sosa**](https://discord.com/users/726292075435261964) — 3 days *(Fri–Sun)*\n• [**Blackman**](https://discord.com/users/759187903246499911) — 2 days *(Mon, Wed)*\n• [**Oaks**](https://discord.com/users/1294079440455860272) — 2 days *(Sat, Sun)*\n\n**Goalkeepers (GK)**\n• [**Matthew**](https://discord.com/users/1508978430962827324) — 4 days *(Wed, Fri–Sun)*\n• [**Chaser**](https://discord.com/users/916565438228484136) — 3 days *(Mon, Tue, Thu)*\n\u200b",
                "inline": False
            },
            {
                "name": "ATTENDANCE & RSVP POLICY",
                "value": "• **Regular Schedule:** This is our standard ongoing schedule across all competitions, not a one-week lineup. Players are expected to show up consistently on their assigned days.\n\n• **Mandatory Weekly RSVP & Coverage:** All players must complete the weekly RSVP in <#1542646321817587852> with their availability and notify management in advance if unable to make a scheduled matchday, so another starter can step in to cover.\n\n• **Club Standards & Reliability:** To respect your teammates' time and keep matchdays running smoothly, please take a moment to review <#1393200807536627803> regarding missed scheduled days or last-minute pullouts.\n\n• **Schedule Inquiries:** Built around player-shared availability to keep rotations fair and coverage reliable. Contact [**Zerox**](https://discord.com/users/1172077942831063131) or [**Psephyr**](https://discord.com/users/1097322032812789811) for changes or questions.",
                "inline": False
            }
        ],
        "footer": {
            "text": "Nexus Royals FC • 3-5-2 Regular Schedule"
        }
    }
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    await ctx.send(embed=discord.Embed.from_dict(embed_dict))








# 40. SETUP PLAYER PHOTOS, MATCH CLIPS & LIVE STREAMS
CLIPS_CHANNEL_ID = 1534334754789265691
STREAMS_CHANNEL_ID = 1551677112208068659
RSVP_CHANNEL_ID = 1542646321817587852

@bot.listen("on_message")
async def enforce_media_channels_only(message):
    if message.author.bot or not message.guild:
        return

    ch_name = getattr(message.channel, "name", "").lower()
    is_clips = (message.channel.id == CLIPS_CHANNEL_ID)
    is_photos = ("player-photos" in ch_name)
    if not (is_photos or is_clips):
        return

    raw_text = (message.content or "").strip()
    if raw_text.startswith("!") and message.author.guild_permissions.administrator:
        return

    if is_photos:
        image_exts = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic")
        has_valid_media = any(
            (a.content_type and a.content_type.startswith("image/"))
            or a.filename.lower().endswith(image_exts)
            for a in message.attachments
        )
        reminder = (
            f"{message.author.mention} **Image required** — attach a player photo with your post "
            f"(names, captions, and `@mentions` are fine alongside an image)."
        )
    else:
        media_exts = (
            ".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v",
            ".gif", ".png", ".jpg", ".jpeg", ".webp", ".heic"
        )
        has_file = len(message.attachments) > 0
        lower_text = raw_text.lower()
        has_clip_link = "http://" in lower_text or "https://" in lower_text
        has_forwarded = bool(getattr(message, "message_snapshots", None))
        has_valid_media = has_file or has_clip_link or has_forwarded
        reminder = (
            f"{message.author.mention} **Clip required** — attach a video or clip link with your post "
            f"(titles and `@mentions` on your clip are fine, just no text-only chat)."
        )

    if not has_valid_media:
        try:
            await message.delete()
        except discord.HTTPException:
            return
        try:
            await message.channel.send(reminder, delete_after=6)
        except discord.HTTPException:
            pass


async def _apply_upload_permissions(channel, guild, role=None):
    comp_role = role or next((r for r in guild.roles if "comp" in r.name.lower()), None)

    # Hide from @everyone
    await channel.set_permissions(
        guild.default_role,
        view_channel=False,
        send_messages=False,
        create_public_threads=False,
        create_private_threads=False,
        send_messages_in_threads=False,
    )

    # Explicitly hide these 3 media channels from Trial & Division Players
    for restricted_name in ("Trial", "Division Players"):
        r_obj = discord.utils.get(guild.roles, name=restricted_name)
        if r_obj:
            await channel.set_permissions(r_obj, view_channel=False, send_messages=False)

    # Allow Comp Players to view, react, attach files, and type captions freely (no threads)
    if comp_role:
        await channel.set_permissions(
            comp_role,
            view_channel=True,
            send_messages=True,
            attach_files=True,
            embed_links=True,
            add_reactions=True,
            read_message_history=True,
            create_public_threads=False,
            create_private_threads=False,
            send_messages_in_threads=False,
        )

    # Keep bot permissions intact
    await channel.set_permissions(
        guild.me,
        view_channel=True,
        send_messages=True,
        attach_files=True,
        embed_links=True,
        add_reactions=True,
        read_message_history=True,
        manage_messages=True,
        manage_channels=True,
    )


@bot.command()
@commands.has_permissions(administrator=True)
async def rename_media(ctx):
    updated = []

    photos_ch = discord.utils.find(lambda c: "player-photos" in c.name.lower(), ctx.guild.text_channels)
    if photos_ch:
        new_name = "📸│player-photos"
        new_topic = "In-game Pro Clubs player screenshots for lineup cards & club graphics (attach an image)."
        if photos_ch.name != new_name or photos_ch.topic != new_topic:
            await photos_ch.edit(name=new_name, topic=new_topic)
        updated.append(photos_ch.mention)

    clips_ch = ctx.guild.get_channel(CLIPS_CHANNEL_ID)
    if clips_ch:
        new_name = "🎬│match-clips"
        new_topic = "Match highlights, goals, saves & Pro Clubs moments (attach a video or clip link)."
        if clips_ch.name != new_name or clips_ch.topic != new_topic:
            await clips_ch.edit(name=new_name, topic=new_topic)
        updated.append(clips_ch.mention)

    streams_ch = ctx.guild.get_channel(STREAMS_CHANNEL_ID)
    if streams_ch:
        new_name = "🔴│live-streams"
        new_topic = "Going live? Automatic broadcast alerts & matchday stream links (Twitch, TikTok Live, YouTube, Kick)."
        if streams_ch.name != new_name or streams_ch.topic != new_topic:
            await streams_ch.edit(name=new_name, topic=new_topic)
        updated.append(streams_ch.mention)

    summary = ", ".join(updated) if updated else "no matching channels found"
    await ctx.send(f"Renamed & updated topics: {summary}", delete_after=8)
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass


@bot.command()
@commands.has_permissions(administrator=True)
async def setup_clips(ctx, role: discord.Role = None):
    channel = ctx.guild.get_channel(CLIPS_CHANNEL_ID)
    if channel is None:
        await ctx.send("Could not find the clips channel (`1534334754789265691`).", delete_after=8)
        return

    await _apply_upload_permissions(channel, ctx.guild, role=role)

    removed_text = 0
    async for old_msg in channel.history(limit=500):
        if old_msg.id == ctx.message.id:
            continue
        if old_msg.type not in (discord.MessageType.default, discord.MessageType.reply):
            continue

        raw = (old_msg.content or "").strip()
        lower = raw.lower()
        has_clip_or_media = (
            len(old_msg.attachments) > 0
            or "http://" in lower
            or "https://" in lower
            or bool(getattr(old_msg, "message_snapshots", None))
            or (len(old_msg.embeds) > 0 and old_msg.author != ctx.guild.me)
        )

        if not has_clip_or_media:
            try:
                await old_msg.delete()
                removed_text += 1
            except discord.HTTPException:
                pass

    await ctx.send(
        f"Updated {channel.mention} — kept videos and clip titles; removed {removed_text} text-only message(s).",
        delete_after=8
    )
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass


@bot.command()
@commands.has_permissions(administrator=True)
async def setup_photos(ctx, role: discord.Role = None):
    rsvp_ch = ctx.guild.get_channel(RSVP_CHANNEL_ID)
    target_category = rsvp_ch.category if rsvp_ch else (
        ctx.channel.parent.category if isinstance(ctx.channel, discord.Thread) else ctx.channel.category
    )

    channel = discord.utils.find(lambda c: "player-photos" in c.name.lower(), ctx.guild.text_channels)
    if channel is None:
        channel = await ctx.guild.create_text_channel(
            name="📸│player-photos",
            category=target_category,
            topic="In-game Pro Clubs player screenshots for lineup cards & club graphics (attach an image)."
        )

    await _apply_upload_permissions(channel, ctx.guild, role=role)

    if rsvp_ch and channel.category_id and rsvp_ch.category_id == channel.category_id and channel.id != rsvp_ch.id:
        try:
            await channel.move(after=rsvp_ch, category=channel.category)
        except discord.HTTPException:
            pass

    async for old_msg in channel.history(limit=50):
        if old_msg.author == ctx.guild.me and (old_msg.embeds or old_msg.type == discord.MessageType.pins_add):
            try:
                await old_msg.delete()
            except discord.HTTPException:
                pass

    await ctx.send(f"Ready (no embed): {channel.mention}", delete_after=6)
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass


# 41. STARTUP AUTO-AUDIT (runs once per bot launch)
import asyncio as _asyncio

STREAMS_CHANNEL_ID = globals().get("STREAMS_CHANNEL_ID", 1551677112208068659)
CLIPS_CHANNEL_ID = globals().get("CLIPS_CHANNEL_ID", 1534334754789265691)
_startup_audit_done = False

def _is_image_msg(msg):
    exts = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic")
    return any(
        (a.content_type and a.content_type.startswith("image/"))
        or a.filename.lower().endswith(exts)
        for a in msg.attachments
    )

def _is_clip_msg(msg):
    exts = (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".gif", ".png", ".jpg", ".jpeg", ".webp", ".heic")
    raw = (msg.content or "").strip().lower()
    has_file = len(msg.attachments) > 0
    has_link = "http://" in raw or "https://" in raw
    has_fwd = bool(getattr(msg, "message_snapshots", None))
    has_user_embed = any(e.type == "rich" or e.type == "video" or e.type == "link" for e in msg.embeds) if msg.author != msg.guild.me else False
    return has_file or has_link or has_fwd or has_user_embed

def _is_stream_msg(msg):
    if msg.author.bot or getattr(msg, "webhook_id", None) is not None:
        return True
    raw = (msg.content or "").strip().lower()
    stream_domains = (
        "http://", "https://", "www.",
        "twitch.tv/", "tiktok.com/", "vm.tiktok.com/",
        "youtube.com/", "youtu.be/", "kick.com/",
    )
    has_url = any(d in raw for d in stream_domains)
    has_embed = len(msg.embeds) > 0
    return has_url or has_embed or len(msg.attachments) > 0 or bool(getattr(msg, "message_snapshots", None))

@bot.listen("on_message")
async def enforce_streams_channel_only(message):
    if message.author.bot or not message.guild:
        return
    if message.channel.id != STREAMS_CHANNEL_ID:
        return
    raw = (message.content or "").strip()
    if raw.startswith("!") and message.author.guild_permissions.administrator:
        return
    if not _is_stream_msg(message):
        try:
            await message.delete()
        except discord.HTTPException:
            return
        try:
            await message.channel.send(
                f"{message.author.mention} **Stream link required** — post your Twitch, TikTok Live, YouTube, or Kick link here (no text-only chat).",
                delete_after=6
            )
        except discord.HTTPException:
            pass

@bot.listen("on_ready")
async def startup_auto_audit():
    global _startup_audit_done
    if _startup_audit_done:
        return
    _startup_audit_done = True

    for guild in bot.guilds:
        photos_ch = discord.utils.find(lambda c: "player-photos" in c.name.lower(), guild.text_channels)
        clips_ch = guild.get_channel(CLIPS_CHANNEL_ID)
        streams_ch = guild.get_channel(STREAMS_CHANNEL_ID)

        targets = [
            (photos_ch, "photos"),
            (clips_ch, "clips"),
            (streams_ch, "streams"),
        ]

        for ch, mode in targets:
            if not ch:
                continue

            # 1. Re-apply mobile upload permissions & block threads
            try:
                if "_apply_upload_permissions" in globals():
                    await _apply_upload_permissions(ch, guild, role=None)
            except discord.HTTPException:
                pass

            # 2. Clean stray bot embeds/pins & rule-breaking posts
            async for msg in ch.history(limit=200):
                if msg.author == guild.me:
                    if mode in ("photos", "clips") and (msg.embeds or msg.type == discord.MessageType.pins_add):
                        try:
                            await msg.delete()
                            await _asyncio.sleep(0.35)
                        except discord.HTTPException:
                            pass
                    continue

                if msg.type not in (discord.MessageType.default, discord.MessageType.reply):
                    continue

                raw = (msg.content or "").strip()
                if raw.startswith("!") and getattr(msg.author, "guild_permissions", None) and msg.author.guild_permissions.administrator:
                    continue

                rule_ok = True
                if mode == "photos":
                    rule_ok = _is_image_msg(msg)
                elif mode == "clips":
                    rule_ok = _is_clip_msg(msg)
                elif mode == "streams":
                    rule_ok = True

                if not rule_ok:
                    try:
                        await msg.delete()
                        await _asyncio.sleep(0.35)
                    except discord.HTTPException:
                        pass

bot.run(TOKEN)
