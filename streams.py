import asyncio
import io
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks
from PIL import Image, ImageDraw, ImageFont

GOLD_COLOR = 0xD4AF37
DEFAULT_STREAMS_CHANNEL_ID = 1551677112208068659
STREAMS_DATA_FILE = Path("streams_data.json")
TWITCH_PUBLIC_GQL_CLIENT_ID = "kimne78kx3ncx6brgo4mv6wki5h1ko"

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

PLATFORM_LABELS = {
    "twitch": "Twitch",
    "tiktok": "TikTok Live",
    "youtube": "YouTube",
    "kick": "Kick",
}


def _load_stream_font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            "fonts/Inter-Bold.ttf",
            ".fonts/Inter-Bold.ttf",
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ]
        if bold
        else [
            "fonts/Inter-Regular.ttf",
            ".fonts/Inter-Regular.ttf",
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
        ]
    )
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def clean_stream_handle(platform: str, raw: str) -> str:
    val = raw.strip()
    val = re.sub(r"^https?://(www\.|m\.)?", "", val, flags=re.IGNORECASE)
    for prefix in ("twitch.tv/", "tiktok.com/", "youtube.com/", "kick.com/"):
        if val.lower().startswith(prefix):
            val = val[len(prefix) :]
    val = val.split("?")[0].strip("/")
    if val.lower().endswith("/live"):
        val = val[:-5].strip("/")
    if platform in ("twitch", "tiktok", "kick"):
        val = val.lstrip("@").split("/")[0]
    elif platform == "youtube":
        val = val.lstrip("@").split("/")[0]
    return val.strip()


def build_stream_url(platform: str, handle: str) -> str:
    if platform == "twitch":
        return f"https://www.twitch.tv/{handle}"
    if platform == "tiktok":
        return f"https://www.tiktok.com/@{handle}/live"
    if platform == "youtube":
        return f"https://www.youtube.com/@{handle}/live"
    if platform == "kick":
        return f"https://kick.com/{handle}"
    return handle


def render_broadcast_banner_sync(
    display_name: str,
    platform_label: str,
    title: str,
    game: str,
    avatar_bytes: Optional[bytes] = None,
) -> bytes:
    w, h = 1280, 640
    img = Image.new("RGB", (w, h), (11, 14, 20))
    draw = ImageDraw.Draw(img)

    # Layered slate card & Royal Gold accent frame
    draw.rounded_rectangle((36, 36, w - 36, h - 36), radius=24, fill=(18, 23, 33), outline=(212, 175, 55), width=3)
    draw.rectangle((36, 36, 50, h - 36), fill=(212, 175, 55))

    f_tag = _load_stream_font(True, 22)
    f_club = _load_stream_font(True, 24)
    f_name = _load_stream_font(True, 60)
    f_title = _load_stream_font(False, 32)
    f_meta = _load_stream_font(True, 25)

    # Auto-sized LIVE NOW red badge pill (no overflow)
    live_txt = "LIVE NOW"
    live_w = draw.textlength(live_txt, font=f_tag)
    pill_x0, pill_y0, pill_y1 = 96, 84, 134
    pill_x1 = int(pill_x0 + 20 + 16 + 12 + live_w + 24)
    draw.rounded_rectangle((pill_x0, pill_y0, pill_x1, pill_y1), radius=12, fill=(210, 38, 48))
    draw.ellipse((pill_x0 + 18, pill_y0 + 17, pill_x0 + 34, pill_y0 + 33), fill=(255, 255, 255))
    draw.text((pill_x0 + 46, pill_y0 + 12), live_txt, font=f_tag, fill=(255, 255, 255))

    club_txt = f"NEXUS ROYALS FC  ·  {platform_label.upper()}"
    draw.text((pill_x1 + 26, pill_y0 + 11), club_txt, font=f_club, fill=(212, 175, 55))

    text_x = 96
    if avatar_bytes:
        try:
            av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((180, 180), Image.LANCZOS)
            mask = Image.new("L", (180, 180), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, 180, 180), fill=255)
            ring = Image.new("RGBA", (192, 192), (0, 0, 0, 0))
            ImageDraw.Draw(ring).ellipse((0, 0, 191, 191), outline=(212, 175, 55, 255), width=5)
            img.paste(ring, (96, 200), ring)
            img.paste(av, (102, 206), mask)
            text_x = 320
        except Exception:
            pass

    max_text_w = (w - 96) - text_x
    clean_name = display_name.strip()
    while len(clean_name) > 3 and draw.textlength(clean_name, font=f_name) > max_text_w:
        clean_name = clean_name[:-1]

    clean_title = (title or "Matchday Live Broadcast").strip()
    while len(clean_title) > 6 and draw.textlength(clean_title, font=f_title) > max_text_w:
        clean_title = clean_title[:-4].rstrip() + "..."

    draw.text((text_x, 214), clean_name, font=f_name, fill=(248, 250, 252))
    draw.text((text_x, 300), clean_title, font=f_title, fill=(203, 213, 225))

    # Bottom bar with exact right-aligned label inside inner margin
    draw.line((96, 474, w - 96, 474), fill=(38, 46, 62), width=2)
    left_meta = f"PLAYING:  {(game or 'EA Sports FC 27').upper()}"
    right_meta = "WATCH LIVE BROADCAST"
    right_w = draw.textlength(right_meta, font=f_meta)
    draw.text((96, 510), left_meta, font=f_meta, fill=(212, 175, 55))
    draw.text((w - 96 - right_w, 510), right_meta, font=f_meta, fill=(148, 163, 184))

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


class WatchStreamView(discord.ui.View):
    def __init__(self, url: str, platform_label: str):
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Button(
                label=f"Watch on {platform_label}",
                style=discord.ButtonStyle.link,
                url=url,
            )
        )


class StreamsCog(commands.Cog):
    stream_group = app_commands.Group(
        name="stream",
        description="Manage automatic Twitch, TikTok Live, YouTube & Kick broadcast cards",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.data: dict = self._load_data()
        self.session: Optional[aiohttp.ClientSession] = None

    async def cog_load(self) -> None:
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=14))
        self.poll_streams_loop.start()

    async def cog_unload(self) -> None:
        self.poll_streams_loop.cancel()
        if self.session and not self.session.closed:
            await self.session.close()

    def _load_data(self) -> dict:
        if STREAMS_DATA_FILE.exists():
            try:
                return json.loads(STREAMS_DATA_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"guilds": {}}

    def _save_data(self) -> None:
        STREAMS_DATA_FILE.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def _guild_cfg(self, guild_id: int) -> dict:
        g = self.data.setdefault("guilds", {}).setdefault(
            str(guild_id),
            {"channel_id": DEFAULT_STREAMS_CHANNEL_ID, "streamers": []},
        )
        g.setdefault("channel_id", DEFAULT_STREAMS_CHANNEL_ID)
        g.setdefault("streamers", [])
        return g

    async def _fetch_bytes(self, url: str) -> Optional[bytes]:
        if not url or not self.session:
            return None
        try:
            async with self.session.get(url, headers=BROWSER_HEADERS) as resp:
                if resp.status == 200:
                    return await resp.read()
        except Exception:
            pass
        return None

    async def _curl_text(self, url: str) -> Optional[str]:
        try:
            proc = await asyncio.create_subprocess_exec(
                "curl",
                "-sL",
                "--max-time",
                "12",
                "-A",
                BROWSER_HEADERS["User-Agent"],
                url,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            out, _ = await proc.communicate()
            if proc.returncode == 0 and out:
                return out.decode("utf-8", errors="ignore")
        except Exception:
            pass
        return None

    async def check_twitch(self, handle: str) -> dict:
        if not self.session:
            return {"is_live": False}
        query = (
            "query($login: String!) { "
            "user(login: $login) { displayName profileImageURL(width: 300) "
            "stream { id title viewersCount type game { displayName } } } }"
        )
        headers = {
            **BROWSER_HEADERS,
            "Client-ID": TWITCH_PUBLIC_GQL_CLIENT_ID,
            "Content-Type": "application/json",
        }
        try:
            async with self.session.post(
                "https://gql.twitch.tv/gql",
                json={"query": query, "variables": {"login": handle.lower()}},
                headers=headers,
            ) as resp:
                if resp.status == 200:
                    payload = await resp.json()
                    user = ((payload.get("data") or {}).get("user")) or {}
                    stream = user.get("stream")
                    if stream and stream.get("type") == "live":
                        game_name = ((stream.get("game") or {}).get("displayName")) or "EA Sports FC 27"
                        ts = int(time.time())
                        thumb = f"https://static-cdn.jtvnw.net/previews-ttv/live_user_{handle.lower()}-1280x720.jpg?t={ts}"
                        return {
                            "is_live": True,
                            "stream_id": str(stream.get("id") or ""),
                            "display_name": user.get("displayName") or handle,
                            "title": stream.get("title") or "Nexus Royals FC Live",
                            "game": game_name,
                            "viewers": int(stream.get("viewersCount") or 0),
                            "avatar_url": user.get("profileImageURL"),
                            "thumbnail_url": thumb,
                            "url": build_stream_url("twitch", handle),
                        }
        except Exception:
            pass
        return {"is_live": False}

    async def check_tiktok(self, handle: str) -> dict:
        clean = handle.lstrip("@")
        api_url = f"https://www.tiktok.com/api-live/user/room/?aid=1988&sourceType=54&uniqueId={clean}"
        headers = {
            **BROWSER_HEADERS,
            "Referer": f"https://www.tiktok.com/@{clean}/live",
        }
        cookie = os.getenv("TIKTOK_SESSIONID", "").strip()
        if cookie:
            headers["Cookie"] = f"sessionid={cookie}"

        raw_json = None
        if self.session:
            try:
                async with self.session.get(api_url, headers=headers) as resp:
                    if resp.status == 200:
                        raw_json = await resp.json(content_type=None)
            except Exception:
                raw_json = None

        if not isinstance(raw_json, dict):
            txt = await self._curl_text(api_url)
            if txt and txt.strip().startswith("{"):
                try:
                    raw_json = json.loads(txt)
                except Exception:
                    raw_json = None

        if isinstance(raw_json, dict):
            data = raw_json.get("data") or {}
            user = data.get("user") or {}
            room = data.get("liveRoom") or {}
            status = room.get("status") if room.get("status") is not None else user.get("status")
            if int(status or 0) == 2:
                stats = room.get("liveRoomStats") or {}
                game_tag = "EA Sports FC 27"
                return {
                    "is_live": True,
                    "stream_id": str(user.get("roomId") or room.get("streamId") or int(time.time() // 1800)),
                    "display_name": user.get("nickname") or f"@{clean}",
                    "title": room.get("title") or "TikTok Live · Nexus Royals FC",
                    "game": game_tag,
                    "viewers": int(stats.get("userCount") or 0),
                    "avatar_url": user.get("avatarLarger") or user.get("avatarMedium"),
                    "thumbnail_url": room.get("coverUrl") or None,
                    "url": build_stream_url("tiktok", clean),
                }

        # Fallback: scrape /@handle/live HTML state
        live_url = build_stream_url("tiktok", clean)
        html = await self._curl_text(live_url)
        if html and ('"status":2' in html and '"liveRoom"' in html):
            title_m = re.search(r'"liveRoom"\s*:\s*\{[^}]*"title"\s*:\s*"([^"]*)"', html)
            room_m = re.search(r'"roomId"\s*:\s*"(\d+)"', html)
            return {
                "is_live": True,
                "stream_id": room_m.group(1) if room_m else str(int(time.time() // 1800)),
                "display_name": f"@{clean}",
                "title": title_m.group(1) if title_m else "TikTok Live · Nexus Royals FC",
                "game": "EA Sports FC 27",
                "viewers": 0,
                "avatar_url": None,
                "thumbnail_url": None,
                "url": live_url,
            }

        return {"is_live": False}

    async def check_kick(self, handle: str) -> dict:
        url = f"https://kick.com/api/v2/channels/{handle.lower()}"
        txt = await self._curl_text(url)
        if txt and txt.strip().startswith("{"):
            try:
                payload = json.loads(txt)
                ls = payload.get("livestream")
                if ls and ls.get("is_live"):
                    cats = ls.get("categories") or []
                    game = cats[0].get("name") if cats else "EA Sports FC 27"
                    thumb = (ls.get("thumbnail") or {}).get("url")
                    av = ((payload.get("user") or {}).get("profile_pic")) or None
                    return {
                        "is_live": True,
                        "stream_id": str(ls.get("id") or ""),
                        "display_name": payload.get("user", {}).get("username") or handle,
                        "title": ls.get("session_title") or "Nexus Royals FC Live",
                        "game": game,
                        "viewers": int(ls.get("viewer_count") or 0),
                        "avatar_url": av,
                        "thumbnail_url": thumb,
                        "url": build_stream_url("kick", handle),
                    }
            except Exception:
                pass
        return {"is_live": False}

    async def check_youtube(self, handle: str) -> dict:
        live_url = build_stream_url("youtube", handle)
        html = None
        if self.session:
            try:
                async with self.session.get(live_url, headers=BROWSER_HEADERS) as resp:
                    if resp.status == 200:
                        html = await resp.text()
            except Exception:
                html = None
        if not html:
            html = await self._curl_text(live_url)

        if html and '"isLiveNow":true' in html:
            vid_m = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', html)
            title_m = re.search(r'"title":\{"runs":\[\{"text":"([^"]+)"\}\]', html)
            vid = vid_m.group(1) if vid_m else ""
            watch_url = f"https://www.youtube.com/watch?v={vid}" if vid else live_url
            thumb = f"https://i.ytimg.com/vi/{vid}/maxresdefault_live.jpg?t={int(time.time())}" if vid else None
            return {
                "is_live": True,
                "stream_id": vid or str(int(time.time() // 1800)),
                "display_name": handle,
                "title": title_m.group(1) if title_m else "YouTube Live · Nexus Royals FC",
                "game": "EA Sports FC 27",
                "viewers": 0,
                "avatar_url": None,
                "thumbnail_url": thumb,
                "url": watch_url,
            }
        return {"is_live": False}

    async def check_platform_live(self, platform: str, handle: str) -> dict:
        if platform == "twitch":
            return await self.check_twitch(handle)
        if platform == "tiktok":
            return await self.check_tiktok(handle)
        if platform == "kick":
            return await self.check_kick(handle)
        if platform == "youtube":
            return await self.check_youtube(handle)
        return {"is_live": False}

    async def build_stream_card(
        self,
        guild: discord.Guild,
        platform: str,
        handle: str,
        info: dict,
        member_id: Optional[int] = None,
    ) -> Tuple[str, discord.Embed, Optional[discord.File], discord.ui.View]:
        platform_label = PLATFORM_LABELS.get(platform, platform.title())
        member = guild.get_member(int(member_id)) if member_id else None
        display_name = info.get("display_name") or (member.display_name if member else handle)
        stream_url = info.get("url") or build_stream_url(platform, handle)
        title = info.get("title") or "Nexus Royals FC · Live Broadcast"
        game = info.get("game") or "EA Sports FC 27"
        viewers = int(info.get("viewers") or 0)

        avatar_url = info.get("avatar_url") or (member.display_avatar.url if member else None)

        who_txt = f"{member.mention} (`{handle}`)" if member else f"**{display_name}**"
        content = f"🔴 {who_txt} is now **LIVE** on **{platform_label}**!"

        embed = discord.Embed(
            title=title[:250],
            url=stream_url,
            color=GOLD_COLOR,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_author(
            name=f"{display_name} is live on {platform_label}!",
            url=stream_url,
            icon_url=avatar_url or (guild.icon.url if guild.icon else None),
        )
        embed.add_field(name="Game", value=game, inline=True)
        embed.add_field(name="Platform", value=platform_label, inline=True)
        embed.add_field(
            name="Status",
            value=f"{viewers:,} Watching" if viewers > 0 else "Live Now",
            inline=True,
        )
        if avatar_url:
            embed.set_thumbnail(url=avatar_url)

        file_obj: Optional[discord.File] = None
        thumb_url = info.get("thumbnail_url")
        if thumb_url and platform == "twitch":
            embed.set_image(url=thumb_url)
        else:
            # Render crisp HD Royal Gold broadcast banner so there is never a grey broken camera box
            av_bytes = await self._fetch_bytes(avatar_url) if avatar_url else None
            png = await asyncio.to_thread(
                render_broadcast_banner_sync,
                display_name,
                platform_label,
                title,
                game,
                av_bytes,
            )
            file_obj = discord.File(io.BytesIO(png), filename="live_broadcast.png")
            embed.set_image(url="attachment://live_broadcast.png")

        embed.set_footer(
            text="Nexus Royals FC · Live Broadcast",
            icon_url=guild.icon.url if guild.icon else None,
        )
        view = WatchStreamView(stream_url, platform_label)
        return content, embed, file_obj, view

    @tasks.loop(seconds=90)
    async def poll_streams_loop(self) -> None:
        changed = False
        now_ts = int(time.time())

        for guild in self.bot.guilds:
            gcfg = self._guild_cfg(guild.id)
            streamers: List[dict] = gcfg.get("streamers", [])
            if not streamers:
                continue

            ch = guild.get_channel(int(gcfg.get("channel_id", DEFAULT_STREAMS_CHANNEL_ID)))
            if ch is None:
                continue

            for entry in streamers:
                platform = entry["platform"]
                handle = entry["handle"]
                info = await self.check_platform_live(platform, handle)
                await asyncio.sleep(1.5)

                if info.get("is_live"):
                    entry["offline_strikes"] = 0
                    stream_id = str(info.get("stream_id") or "")
                    already_live = bool(entry.get("is_live"))
                    last_sid = str(entry.get("last_stream_id") or "")
                    last_post = int(entry.get("last_posted_ts") or 0)

                    should_post = (not already_live) and (
                        (stream_id and stream_id != last_sid) or (now_ts - last_post > 1200)
                    )
                    entry["is_live"] = True
                    changed = True

                    if should_post:
                        try:
                            content, embed, file_obj, view = await self.build_stream_card(
                                guild,
                                platform,
                                handle,
                                info,
                                member_id=entry.get("member_id"),
                            )
                            kwargs = {
                                "content": content,
                                "embed": embed,
                                "view": view,
                                "allowed_mentions": discord.AllowedMentions(users=True, roles=False),
                            }
                            if file_obj:
                                kwargs["file"] = file_obj
                            await ch.send(**kwargs)
                            entry["last_stream_id"] = stream_id
                            entry["last_posted_ts"] = now_ts
                        except Exception as e:
                            print(f"[Streams] Error posting alert for {platform}/{handle}: {e}", flush=True)
                else:
                    if entry.get("is_live"):
                        strikes = int(entry.get("offline_strikes") or 0) + 1
                        entry["offline_strikes"] = strikes
                        if strikes >= 2:
                            entry["is_live"] = False
                            entry["offline_strikes"] = 0
                        changed = True

        if changed:
            self._save_data()

    @poll_streams_loop.before_loop
    async def before_poll_streams(self) -> None:
        await self.bot.wait_until_ready()
        await asyncio.sleep(8)

    @stream_group.command(name="add", description="Track a player's Twitch, TikTok Live, YouTube, or Kick stream automatically")
    @app_commands.describe(
        platform="Streaming platform (Twitch, TikTok Live, YouTube, or Kick)",
        handle="Username or stream URL (e.g. alfie_robbo69 or @handle)",
        member="Optional Discord member to link to this stream card",
    )
    @app_commands.choices(
        platform=[
            app_commands.Choice(name="Twitch", value="twitch"),
            app_commands.Choice(name="TikTok Live", value="tiktok"),
            app_commands.Choice(name="YouTube", value="youtube"),
            app_commands.Choice(name="Kick", value="kick"),
        ]
    )
    async def stream_add(
        self,
        interaction: discord.Interaction,
        platform: app_commands.Choice[str],
        handle: str,
        member: Optional[discord.Member] = None,
    ):
        clean = clean_stream_handle(platform.value, handle)
        if not clean:
            await interaction.response.send_message("Please provide a valid username or channel link.", ephemeral=True)
            return

        gcfg = self._guild_cfg(interaction.guild_id)
        streamers: List[dict] = gcfg["streamers"]
        existing = next(
            (s for s in streamers if s["platform"] == platform.value and s["handle"].lower() == clean.lower()),
            None,
        )
        if existing:
            if member:
                existing["member_id"] = member.id
                self._save_data()
            await interaction.response.send_message(
                f"**{clean}** ({platform.name}) is already on the auto-live list.",
                ephemeral=True,
            )
            return

        streamers.append(
            {
                "platform": platform.value,
                "handle": clean,
                "member_id": member.id if member else None,
                "is_live": False,
                "offline_strikes": 0,
                "last_stream_id": "",
                "last_posted_ts": 0,
            }
        )
        self._save_data()
        ch = interaction.guild.get_channel(int(gcfg["channel_id"]))
        ch_txt = ch.mention if ch else f"`{gcfg['channel_id']}`"
        m_txt = f" (linked to {member.mention})" if member else ""
        await interaction.response.send_message(
            f"Added **{clean}** on **{platform.name}**{m_txt}. Live broadcast cards will post automatically in {ch_txt}.",
            ephemeral=True,
        )

    @stream_group.command(name="remove", description="Stop auto-tracking a streamer")
    @app_commands.choices(
        platform=[
            app_commands.Choice(name="Twitch", value="twitch"),
            app_commands.Choice(name="TikTok Live", value="tiktok"),
            app_commands.Choice(name="YouTube", value="youtube"),
            app_commands.Choice(name="Kick", value="kick"),
        ]
    )
    async def stream_remove(
        self,
        interaction: discord.Interaction,
        platform: app_commands.Choice[str],
        handle: str,
    ):
        clean = clean_stream_handle(platform.value, handle)
        gcfg = self._guild_cfg(interaction.guild_id)
        before = len(gcfg["streamers"])
        gcfg["streamers"] = [
            s
            for s in gcfg["streamers"]
            if not (s["platform"] == platform.value and s["handle"].lower() == clean.lower())
        ]
        if len(gcfg["streamers"]) == before:
            await interaction.response.send_message(f"Could not find **{clean}** on **{platform.name}**.", ephemeral=True)
            return
        self._save_data()
        await interaction.response.send_message(f"Removed **{clean}** ({platform.name}) from auto-live tracking.", ephemeral=True)

    @stream_group.command(name="list", description="View all tracked Twitch, TikTok Live, YouTube & Kick streamers")
    async def stream_list(self, interaction: discord.Interaction):
        gcfg = self._guild_cfg(interaction.guild_id)
        streamers = gcfg.get("streamers", [])
        if not streamers:
            await interaction.response.send_message(
                "No streamers added yet. Use `/stream add` to add Twitch, TikTok Live, YouTube, or Kick channels.",
                ephemeral=True,
            )
            return
        lines = []
        for s in streamers:
            plat = PLATFORM_LABELS.get(s["platform"], s["platform"].title())
            state = "🔴 **LIVE**" if s.get("is_live") else "⚫ Offline"
            mem = f" (<@{s['member_id']}>)" if s.get("member_id") else ""
            url = build_stream_url(s["platform"], s["handle"])
            lines.append(f"• {state} · **{plat}** — [{s['handle']}]({url}){mem}")

        embed = discord.Embed(
            title="Nexus Royals FC · Tracked Live Streamers",
            description="\n".join(lines),
            color=GOLD_COLOR,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @stream_group.command(name="check", description="Force-check a Twitch, TikTok Live, YouTube, or Kick handle right now")
    @app_commands.choices(
        platform=[
            app_commands.Choice(name="Twitch", value="twitch"),
            app_commands.Choice(name="TikTok Live", value="tiktok"),
            app_commands.Choice(name="YouTube", value="youtube"),
            app_commands.Choice(name="Kick", value="kick"),
        ]
    )
    async def stream_check(
        self,
        interaction: discord.Interaction,
        platform: app_commands.Choice[str],
        handle: str,
        post_if_live: bool = False,
    ):
        await interaction.response.defer(ephemeral=True)
        clean = clean_stream_handle(platform.value, handle)
        info = await self.check_platform_live(platform.value, clean)
        if not info.get("is_live"):
            await interaction.followup.send(
                f"**{clean}** is currently **offline** on **{platform.name}**.",
                ephemeral=True,
            )
            return

        content, embed, file_obj, view = await self.build_stream_card(
            interaction.guild,
            platform.value,
            clean,
            info,
        )
        if post_if_live:
            gcfg = self._guild_cfg(interaction.guild_id)
            ch = interaction.guild.get_channel(int(gcfg["channel_id"])) or interaction.channel
            kwargs = {"content": content, "embed": embed, "view": view}
            if file_obj:
                kwargs["file"] = file_obj
            await ch.send(**kwargs)
            await interaction.followup.send(f"Posted live broadcast card in {ch.mention}!", ephemeral=True)
        else:
            kwargs = {"content": f"*(Preview)* {content}", "embed": embed, "view": view, "ephemeral": True}
            if file_obj:
                kwargs["file"] = file_obj
            await interaction.followup.send(**kwargs)

    @stream_group.command(name="preview", description="Preview the Royal Gold Nexus Royals FC live stream card design")
    async def stream_preview(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        sample_info = {
            "is_live": True,
            "display_name": interaction.user.display_name,
            "title": "NEXUS ROYALS FC · Matchday Scrims & NACL Prep",
            "game": "EA Sports FC 27",
            "viewers": 24,
            "avatar_url": interaction.user.display_avatar.url,
            "thumbnail_url": None,
            "url": "https://www.twitch.tv/",
        }
        content, embed, file_obj, view = await self.build_stream_card(
            interaction.guild,
            "tiktok",
            interaction.user.name,
            sample_info,
            member_id=interaction.user.id,
        )
        kwargs = {"content": content, "embed": embed, "view": view, "ephemeral": True}
        if file_obj:
            kwargs["file"] = file_obj
        await interaction.followup.send(**kwargs)


    @commands.command(name="stream_preview")
    @commands.has_permissions(manage_messages=True)
    async def prefix_stream_preview(self, ctx: commands.Context):
        sample_info = {
            "is_live": True,
            "display_name": ctx.author.display_name,
            "title": "NEXUS ROYALS FC · Matchday Scrims & NACL Prep",
            "game": "EA Sports FC 27",
            "viewers": 24,
            "avatar_url": ctx.author.display_avatar.url,
            "thumbnail_url": None,
            "url": "https://www.twitch.tv/",
        }
        content, embed, file_obj, view = await self.build_stream_card(
            ctx.guild, "tiktok", ctx.author.name, sample_info, member_id=ctx.author.id
        )
        kwargs = {"content": content, "embed": embed, "view": view}
        if file_obj:
            kwargs["file"] = file_obj
        await ctx.send(**kwargs)

    @commands.command(name="stream_add")
    @commands.has_permissions(manage_messages=True)
    async def prefix_stream_add(self, ctx: commands.Context, platform: str, handle: str, member: Optional[discord.Member] = None):
        plat = platform.strip().lower()
        if plat not in PLATFORM_LABELS:
            await ctx.send("Platform must be one of: `twitch`, `tiktok`, `youtube`, `kick`.")
            return
        clean = clean_stream_handle(plat, handle)
        gcfg = self._guild_cfg(ctx.guild.id)
        if any(s["platform"] == plat and s["handle"].lower() == clean.lower() for s in gcfg["streamers"]):
            await ctx.send(f"**{clean}** ({PLATFORM_LABELS[plat]}) is already tracked.")
            return
        gcfg["streamers"].append({
            "platform": plat,
            "handle": clean,
            "member_id": member.id if member else None,
            "is_live": False,
            "offline_strikes": 0,
            "last_stream_id": "",
            "last_posted_ts": 0,
        })
        self._save_data()
        await ctx.send(f"Added **{clean}** on **{PLATFORM_LABELS[plat]}** to auto-live tracking.")

    @commands.command(name="stream_check")
    @commands.has_permissions(manage_messages=True)
    async def prefix_stream_check(self, ctx: commands.Context, platform: str, handle: str):
        plat = platform.strip().lower()
        if plat not in PLATFORM_LABELS:
            await ctx.send("Platform must be one of: `twitch`, `tiktok`, `youtube`, `kick`.")
            return
        clean = clean_stream_handle(plat, handle)
        info = await self.check_platform_live(plat, clean)
        if not info.get("is_live"):
            await ctx.send(f"**{clean}** is currently **offline** on **{PLATFORM_LABELS[plat]}**.")
            return
        content, embed, file_obj, view = await self.build_stream_card(ctx.guild, plat, clean, info)
        kwargs = {"content": content, "embed": embed, "view": view}
        if file_obj:
            kwargs["file"] = file_obj
        await ctx.send(**kwargs)

    @commands.command(name="stream_list")
    @commands.has_permissions(manage_messages=True)
    async def prefix_stream_list(self, ctx: commands.Context):
        streamers = self._guild_cfg(ctx.guild.id).get("streamers", [])
        if not streamers:
            await ctx.send("No streamers tracked yet. Example: `!stream_add tiktok @username`")
            return
        lines = [
            f"• {'🔴 LIVE' if s.get('is_live') else '⚫ Offline'} · **{PLATFORM_LABELS.get(s['platform'], s['platform'])}** — {s['handle']}"
            for s in streamers
        ]
        await ctx.send("\n".join(lines))


    def _resolve_live_channel(self, guild: discord.Guild) -> Optional[discord.TextChannel]:
        gcfg = self._guild_cfg(guild.id)
        cid = gcfg.get("channel_id")
        if cid:
            ch = guild.get_channel(int(cid))
            if isinstance(ch, discord.TextChannel):
                return ch
        ch = guild.get_channel(1551677112208068659)  # 🔴│live-streams
        if isinstance(ch, discord.TextChannel):
            return ch
        for c in guild.text_channels:
            nm = c.name.lower()
            if "live-streams" in nm or "media-and-streams" in nm:
                return c
        return None

    def _discord_live_cooldown_ok(self, key: str, seconds: int) -> bool:
        cache = getattr(self, "_discord_live_cache", None)
        if cache is None:
            cache = {}
            self._discord_live_cache = cache
        now = time.time()
        last = float(cache.get(key, 0.0))
        if now - last < seconds:
            return False
        cache[key] = now
        return True

    @commands.Cog.listener("on_presence_update")
    async def on_discord_streaming_presence(self, before: discord.Member, after: discord.Member) -> None:
        if after.bot or not after.guild:
            return

        def _get_streaming(acts):
            for a in (acts or ()):
                if isinstance(a, discord.Streaming) or getattr(a, "type", None) == discord.ActivityType.streaming:
                    url = getattr(a, "url", None)
                    if url:
                        return a
            return None

        after_stream = _get_streaming(after.activities)
        if not after_stream:
            return

        before_stream = _get_streaming(before.activities)
        after_url = str(after_stream.url).strip()
        if before_stream and str(getattr(before_stream, "url", "")).strip().lower() == after_url.lower():
            return

        if not self._discord_live_cooldown_ok(f"pres:{after.guild.id}:{after.id}:{after_url.lower()}", 1800):
            return

        ch = self._resolve_live_channel(after.guild)
        if not ch:
            return

        low_url = after_url.lower()
        if "youtube.com" in low_url or "youtu.be" in low_url:
            plat = "youtube"
        elif "kick.com" in low_url:
            plat = "kick"
        elif "tiktok.com" in low_url:
            plat = "tiktok"
        else:
            plat = "twitch"

        handle = after_url.rstrip("/").split("/")[-1].lstrip("@") or after.name
        title = getattr(after_stream, "name", None) or f"{after.display_name} is Live!"
        game = getattr(after_stream, "game", None) or "EA Sports FC 27"

        info = {
            "is_live": True,
            "display_name": after.display_name,
            "title": str(title),
            "game": str(game),
            "viewers": None,
            "avatar_url": after.display_avatar.url,
            "thumbnail_url": None,
            "url": after_url,
        }
        try:
            content, embed, file_obj, view = await self.build_stream_card(
                after.guild, plat, handle, info, member_id=after.id
            )
            kwargs = {"content": content, "embed": embed, "view": view}
            if file_obj:
                kwargs["file"] = file_obj
            await ch.send(**kwargs)
        except Exception as e:
            print(f"[Streams] Presence live alert failed for {after.display_name}: {e}", flush=True)

    @commands.Cog.listener("on_voice_state_update")
    async def on_voice_go_live(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        if member.bot or not member.guild:
            return
        if before.self_stream or not after.self_stream or after.channel is None:
            return

        # Skip private staff voice channels
        excluded_ids = {1555258686166011904, 1542906148460564490}
        vc_name_low = after.channel.name.lower()
        if after.channel.id in excluded_ids or "admin" in vc_name_low or "management" in vc_name_low:
            return

        if not self._discord_live_cooldown_ok(f"vc:{member.guild.id}:{member.id}:{after.channel.id}", 900):
            return

        ch = self._resolve_live_channel(member.guild)
        if not ch:
            return

        game_name = "EA Sports FC 27"
        for a in (member.activities or ()):
            if getattr(a, "type", None) == discord.ActivityType.playing and getattr(a, "name", None):
                game_name = str(a.name)
                break

        avatar_bytes = None
        try:
            avatar_bytes = await member.display_avatar.read()
        except Exception:
            pass

        try:
            banner_png = await asyncio.to_thread(
                render_broadcast_banner_sync,
                member.display_name,
                "Discord Live",
                f"Screen Sharing in {after.channel.name}",
                game_name,
                avatar_bytes,
            )
            file_obj = discord.File(io.BytesIO(banner_png), filename="discord_live.png")
            vc_url = f"https://discord.com/channels/{member.guild.id}/{after.channel.id}"

            embed = discord.Embed(
                title=f"Live in {after.channel.name}",
                description=f"{member.mention} just started streaming in {after.channel.mention}!",
                color=0xD4AF37,
                url=vc_url,
            )
            embed.set_author(name=f"{member.display_name} is live on Discord!", icon_url=member.display_avatar.url)
            embed.add_field(name="Game", value=game_name, inline=True)
            embed.add_field(name="Voice Channel", value=after.channel.mention, inline=True)
            embed.set_image(url="attachment://discord_live.png")
            embed.set_footer(text="Nexus Royals FC · Discord Voice Live")

            view = discord.ui.View()
            view.add_item(
                discord.ui.Button(
                    label="Join Voice & Watch",
                    style=discord.ButtonStyle.link,
                    url=vc_url,
                )
            )
            await ch.send(
                content=f"🔴 {member.mention} is now **LIVE** in {after.channel.mention}!",
                embed=embed,
                file=file_obj,
                view=view,
            )
        except Exception as e:
            print(f"[Streams] Voice Go Live alert failed for {member.display_name}: {e}", flush=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(StreamsCog(bot))
