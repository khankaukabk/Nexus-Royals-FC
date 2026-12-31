import asyncio
import discord
from discord.ext import commands, tasks


class ThreadWatcher(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        if not self.sweep_archived_threads.is_running():
            self.sweep_archived_threads.start()

    async def cog_unload(self):
        self.sweep_archived_threads.cancel()

    @commands.Cog.listener()
    async def on_thread_update(self, before: discord.Thread, after: discord.Thread):
        # Immediately reopen any thread that gets archived unless an admin locked it
        if after.archived and not after.locked:
            try:
                await after.edit(
                    archived=False,
                    reason="Thread Watcher: keeping thread open",
                )
            except (discord.Forbidden, discord.HTTPException):
                pass

    @tasks.loop(hours=6)
    async def sweep_archived_threads(self):
        for guild in self.bot.guilds:
            for channel in guild.channels:
                if not isinstance(channel, (discord.TextChannel, discord.ForumChannel)):
                    continue
                perms = channel.permissions_for(guild.me)
                if not (perms.view_channel and perms.manage_threads):
                    continue

                try:
                    async for thread in channel.archived_threads(limit=50):
                        if thread.archived and not thread.locked:
                            try:
                                await thread.edit(
                                    archived=False,
                                    reason="Thread Watcher: periodic reopen",
                                )
                                await asyncio.sleep(1)
                            except (discord.Forbidden, discord.HTTPException):
                                pass
                except (discord.Forbidden, discord.HTTPException):
                    continue

    @sweep_archived_threads.before_loop
    async def before_sweep(self):
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    await bot.add_cog(ThreadWatcher(bot))
