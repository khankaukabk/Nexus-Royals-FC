import asyncio
import io
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote
from zoneinfo import ZoneInfo

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks
from PIL import Image, ImageDraw, ImageFont

GOLD_COLOR = 0xD4AF37
PROCLUBS_DATA_FILE = Path("proclubs_data.json")
EST_TZ = ZoneInfo("America/New_York")
DEFAULT_CLUB_NAME = "Nexus Royals FC"
DEFAULT_PLATFORM = "common-gen5"

EA_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.ea.com/",
    "Origin": "https://www.ea.com",
}


def _load_report_font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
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


def _classify_pos(raw_pos: str) -> str:
    p = (raw_pos or "").strip().lower()
    if p in ("goalkeeper", "gk", "0"):
        return "Goalkeepers"
    if p in ("defender", "def", "cb", "lb", "rb", "lwb", "rwb", "1", "2", "3", "4", "5"):
        return "Defenders"
    if p in ("forward", "att", "st", "cf", "lw", "rw", "lf", "rf", "12", "13", "14"):
        return "Forwards"
    return "Midfielders"


def render_friendly_report_sync(report: dict) -> bytes:
    """Render dark-mode + Royal Gold friendly match player stats table modeled on MP+ / Pro Clubs sheets."""
    groups_order = [
        ("Goalkeepers", ["RAT", "G", "A", "SAV", "CS"]),
        ("Defenders", ["RAT", "G", "A", "T", "TKL%", "P", "PSR%"]),
        ("Midfielders", ["RAT", "G", "A", "P", "PSR%", "T", "S"]),
        ("Forwards", ["RAT", "G", "A", "S", "P", "PSR%", "T"]),
    ]

    grouped: List[Tuple[str, List[str], List[dict]]] = []
    total_rows = 0
    for gname, cols in groups_order:
        plist = [p for p in report["players"] if p["group"] == gname]
        plist.sort(key=lambda x: (x["rating"], x["goals"], x["assists"]), reverse=True)
        if plist:
            grouped.append((gname, cols, plist))
            total_rows += len(plist)

    w = 1120
    header_h = 230
    section_hdr_h = 92
    row_h = 56
    footer_h = 58
    h = header_h + len(grouped) * section_hdr_h + max(total_rows, 1) * row_h + footer_h

    img = Image.new("RGB", (w, h), (11, 14, 20))
    draw = ImageDraw.Draw(img)

    f_comp = _load_report_font(True, 20)
    f_date = _load_report_font(False, 19)
    f_team = _load_report_font(True, 32)
    f_score = _load_report_font(True, 52)
    f_sub = _load_report_font(True, 18)
    f_sec = _load_report_font(True, 28)
    f_col = _load_report_font(True, 20)
    f_row = _load_report_font(True, 22)
    f_val = _load_report_font(False, 22)

    # Top Scoreboard Panel
    draw.rounded_rectangle((24, 20, w - 24, header_h - 14), radius=18, fill=(18, 23, 33), outline=(42, 50, 66), width=2)
    draw.rectangle((24, 20, w - 24, 25), fill=(212, 175, 55))

    comp_txt = "FRIENDLY MATCH"
    cw = draw.textlength(comp_txt, font=f_comp)
    draw.text(((w - cw) / 2, 38), comp_txt, font=f_comp, fill=(212, 175, 55))

    dt_txt = report["date_label"]
    dw = draw.textlength(dt_txt, font=f_date)
    draw.text(((w - dw) / 2, 65), dt_txt, font=f_date, fill=(148, 163, 184))

    score_txt = f"{report['our_goals']}  -  {report['opp_goals']}"
    sw = draw.textlength(score_txt, font=f_score)
    draw.text(((w - sw) / 2, 96), score_txt, font=f_score, fill=(248, 250, 252))

    ft_label = f"FT  ·  {report['result_label']}"
    fw = draw.textlength(ft_label, font=f_sub)
    res_color = (74, 222, 128) if report["our_goals"] > report["opp_goals"] else (
        (212, 175, 55) if report["our_goals"] == report["opp_goals"] else (248, 113, 113)
    )
    draw.text(((w - fw) / 2, 156), ft_label, font=f_sub, fill=res_color)

    # Team names left & right of scoreline
    our_name = report["our_name"][:24]
    opp_name = report["opp_name"][:24]
    ow = draw.textlength(our_name, font=f_team)
    draw.text(((w / 2) - (sw / 2) - 44 - ow, 110), our_name, font=f_team, fill=(212, 175, 55))
    draw.text(((w / 2) + (sw / 2) + 44, 110), opp_name, font=f_team, fill=(226, 232, 240))

    # Summary strip inside scoreboard bottom
    summary_txt = (
        f"Players: {len(report['players'])}    ·    Shots: {report['tot_shots']}    ·    "
        f"Passes: {report['tot_passes']} ({report['tot_psr']}%)    ·    Tackles: {report['tot_tackles']}"
    )
    if report.get("motm_name"):
        summary_txt += f"    ·    MOTM: {report['motm_name']} ({report['motm_rating']:.1f})"
    sum_w = draw.textlength(summary_txt, font=f_sub)
    draw.text(((w - sum_w) / 2, 186), summary_txt, font=f_sub, fill=(148, 163, 184))

    y = header_h + 6
    name_col_right = 330
    rat_x0, rat_x1 = 356, 456

    for gname, cols, plist in grouped:
        # Section title
        draw.text((40, y + 10), gname, font=f_sec, fill=(248, 250, 252))
        y += 50

        # Column headers bar
        draw.rectangle((24, y, w - 24, y + 40), fill=(16, 20, 29))
        draw.rectangle((rat_x0, y, rat_x1, y + 40), fill=(26, 39, 68))

        p_hdr_w = draw.textlength("Player", font=f_col)
        draw.text((name_col_right - p_hdr_w, y + 9), "Player", font=f_col, fill=(203, 213, 225))

        rw = draw.textlength("RAT", font=f_col)
        draw.text(((rat_x0 + rat_x1 - rw) / 2, y + 9), "RAT", font=f_col, fill=(248, 250, 252))

        other_cols = cols[1:]
        span_w = (w - 48 - rat_x1) / max(len(other_cols), 1)
        for idx, cname in enumerate(other_cols):
            cx = rat_x1 + span_w * (idx + 0.5)
            cw_i = draw.textlength(cname, font=f_col)
            draw.text((cx - cw_i / 2, y + 9), cname, font=f_col, fill=(203, 213, 225))

        y += 42

        for r_idx, p in enumerate(plist):
            row_bg = (20, 25, 36) if r_idx % 2 == 0 else (15, 19, 28)
            draw.rectangle((24, y, w - 24, y + row_h - 2), fill=row_bg)

            is_motm = bool(p.get("is_motm"))
            rat_bg = (212, 175, 55) if is_motm else (28, 43, 75)
            rat_fg = (12, 15, 22) if is_motm else (241, 245, 249)
            draw.rectangle((rat_x0, y, rat_x1, y + row_h - 2), fill=rat_bg)

            pname = p["name"]
            if is_motm:
                pname = f"★ {pname}"
            pname = pname[:22]
            pw = draw.textlength(pname, font=f_row)
            draw.text(
                (name_col_right - pw, y + 15),
                pname,
                font=f_row,
                fill=(212, 175, 55) if is_motm else (241, 245, 249),
            )

            rat_str = f"{p['rating']:.1f}"
            rtw = draw.textlength(rat_str, font=f_row)
            draw.text(((rat_x0 + rat_x1 - rtw) / 2, y + 15), rat_str, font=f_row, fill=rat_fg)

            val_map = {
                "G": str(p["goals"]),
                "A": str(p["assists"]),
                "S": str(p["shots"]),
                "P": str(p["passes_made"]),
                "PSR%": f"{p['psr']}%",
                "T": str(p["tackles_made"]),
                "TKL%": f"{p['tkl_pct']}%" if p["tackle_att"] > 0 else "—",
                "SAV": str(p["saves"]),
                "CS": str(p["clean_sheet"]),
            }
            for idx, cname in enumerate(other_cols):
                v_txt = val_map.get(cname, "0")
                cx = rat_x1 + span_w * (idx + 0.5)
                vw = draw.textlength(v_txt, font=f_val)
                draw.text((cx - vw / 2, y + 15), v_txt, font=f_val, fill=(203, 213, 225))

            y += row_h

    # Footer
    foot_txt = f"NEXUS ROYALS FC  ·  EA PRO CLUBS FRIENDLY REPORT  ·  MATCH ID #{report['match_id']}"
    ft_w = draw.textlength(foot_txt, font=f_sub)
    draw.text(((w - ft_w) / 2, h - 36), foot_txt, font=f_sub, fill=(100, 116, 139))

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


class ProClubsCog(commands.Cog):
    ea_group = app_commands.Group(
        name="ea",
        description="Automatic EA Pro Clubs Friendly Match reports posted to #management-team",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.data: dict = self._load_data()
        self.session: Optional[aiohttp.ClientSession] = None
        self.last_poll_note: str = "Initializing..."

    async def cog_load(self) -> None:
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
        self.poll_friendly_matches.start()

    async def cog_unload(self) -> None:
        self.poll_friendly_matches.cancel()
        if self.session and not self.session.closed:
            await self.session.close()

    def _load_data(self) -> dict:
        if PROCLUBS_DATA_FILE.exists():
            try:
                return json.loads(PROCLUBS_DATA_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"guilds": {}}

    def _save_data(self) -> None:
        PROCLUBS_DATA_FILE.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def _guild_cfg(self, guild: discord.Guild) -> dict:
        g = self.data.setdefault("guilds", {}).setdefault(
            str(guild.id),
            {
                "club_name": DEFAULT_CLUB_NAME,
                "club_id": None,
                "platform": DEFAULT_PLATFORM,
                "channel_id": None,
                "proxy_base": "",
                "seen_match_ids": [],
                "seeded": False,
            },
        )
        g.setdefault("club_name", DEFAULT_CLUB_NAME)
        g.setdefault("platform", DEFAULT_PLATFORM)
        g.setdefault("seen_match_ids", [])
        g.setdefault("proxy_base", "")
        return g

    def _resolve_management_channel(self, guild: discord.Guild, cfg: dict) -> Optional[discord.TextChannel]:
        if cfg.get("channel_id"):
            ch = guild.get_channel(int(cfg["channel_id"]))
            if isinstance(ch, discord.TextChannel):
                return ch
        # Always locate existing #management-team — never create a new channel
        for ch in guild.text_channels:
            if "management-team" in ch.name.lower() or "management" in ch.name.lower():
                return ch
        return None

    async def _ea_get_json(self, path_and_query: str, proxy_base: str = "") -> Tuple[Optional[object], str]:
        base = (proxy_base or os.getenv("EA_API_PROXY", "")).strip().rstrip("/")
        if not base:
            base = "https://proclubs.ea.com/api/fc"
        url = f"{base}/{path_and_query.lstrip('/')}"

        # 1. Try aiohttp with browser headers
        if self.session:
            try:
                async with self.session.get(url, headers=EA_HEADERS) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        return data, "OK (aiohttp)"
                    status_note = f"HTTP {resp.status}"
            except Exception as e:
                status_note = f"aiohttp {type(e).__name__}"
        else:
            status_note = "no session"

        # 2. Fallback to system curl (HTTP/2 TLS stack bypasses many Akamai Python blocks)
        try:
            proc = await asyncio.create_subprocess_exec(
                "curl",
                "-sL",
                "--http2",
                "--max-time",
                "14",
                "-H",
                f"User-Agent: {EA_HEADERS['User-Agent']}",
                "-H",
                "Accept: application/json, text/plain, */*",
                "-H",
                "Accept-Language: en-US,en;q=0.9",
                "-H",
                "Referer: https://www.ea.com/",
                "-H",
                "Origin: https://www.ea.com",
                url,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            out, _ = await proc.communicate()
            if proc.returncode == 0 and out:
                txt = out.decode("utf-8", errors="ignore").strip()
                if txt.startswith("{") or txt.startswith("["):
                    return json.loads(txt), "OK (curl-h2)"
                if "Access Denied" in txt:
                    return None, "Akamai 403 Access Denied on Oracle IP (set proxy_url in /ea setup if persistent)"
        except Exception as e:
            status_note = f"{status_note} / curl {e}"

        return None, status_note

    async def resolve_club_id(self, cfg: dict) -> Tuple[Optional[str], str]:
        if cfg.get("club_id"):
            return str(cfg["club_id"]), "cached"

        cname = cfg.get("club_name", DEFAULT_CLUB_NAME).strip()
        plat = cfg.get("platform", DEFAULT_PLATFORM)
        enc = quote(cname)

        for endpoint in (
            f"allTimeLeaderboard/search?platform={plat}&clubName={enc}",
            f"clubs/search?platform={plat}&clubName={enc}",
        ):
            payload, note = await self._ea_get_json(endpoint, cfg.get("proxy_base", ""))
            if isinstance(payload, list) and payload:
                # Exact name match first
                for item in payload:
                    info = item.get("clubInfo") or item
                    nm = str(info.get("name") or item.get("name") or "").strip()
                    cid = item.get("clubId") or info.get("clubId")
                    if cid and nm.lower() == cname.lower():
                        cfg["club_id"] = str(cid)
                        self._save_data()
                        return str(cid), note
                # Fallback first entry
                first = payload[0]
                cid = first.get("clubId") or (first.get("clubInfo") or {}).get("clubId")
                if cid:
                    cfg["club_id"] = str(cid)
                    self._save_data()
                    return str(cid), note

        return None, note

    async def parse_friendly_match(self, raw_match: dict, our_club_id: str, cfg: dict) -> dict:
        match_id = str(raw_match.get("matchId") or "")
        ts = int(raw_match.get("timestamp") or int(time.time()))
        dt_est = datetime.fromtimestamp(ts, tz=EST_TZ)
        date_label = dt_est.strftime("%d %B %Y  ·  %I:%M %p EST").lstrip("0")

        clubs = raw_match.get("clubs") or {}
        our_key = str(our_club_id) if str(our_club_id) in clubs else next(iter(clubs.keys()), "")
        opp_key = next((k for k in clubs.keys() if k != our_key), our_key)

        our_c = clubs.get(our_key) or {}
        opp_c = clubs.get(opp_key) or {}

        our_name = ((our_c.get("details") or {}).get("name")) or cfg.get("club_name", DEFAULT_CLUB_NAME)
        opp_name = ((opp_c.get("details") or {}).get("name")) or ""

        if not opp_name and opp_key and opp_key != our_key:
            plat = cfg.get("platform", DEFAULT_PLATFORM)
            info_json, _ = await self._ea_get_json(f"clubs/info?platform={plat}&clubIds={opp_key}", cfg.get("proxy_base", ""))
            if isinstance(info_json, dict) and opp_key in info_json:
                opp_name = info_json[opp_key].get("name") or f"Club #{opp_key}"
        if not opp_name:
            opp_name = f"Opponent ({opp_key})"

        our_goals = int(our_c.get("goals") or 0)
        opp_goals = int(opp_c.get("goals") if opp_c.get("goals") is not None else (our_c.get("goalsAgainst") or 0))
        dnf_win = str(our_c.get("winnerByDnf", "0")) == "1"

        if our_goals > opp_goals or dnf_win:
            result_label = "DNF WIN" if dnf_win and our_goals <= opp_goals else "VICTORY"
        elif our_goals == opp_goals:
            result_label = "DRAW"
        else:
            result_label = "DEFEAT"

        players_dict = ((raw_match.get("players") or {}).get(our_key)) or {}
        parsed_players: List[dict] = []
        tot_shots = 0
        tot_passes = 0
        tot_pass_att = 0
        tot_tackles = 0

        for pid, p in players_dict.items():
            pname = str(p.get("playername") or p.get("name") or f"Player {pid}")
            rating = float(p.get("rating") or 0.0)
            goals = int(p.get("goals") or 0)
            assists = int(p.get("assists") or 0)
            shots = int(p.get("shots") or 0)
            pm = int(p.get("passesmade") or 0)
            pa = int(p.get("passattempts") or 0)
            psr = round((pm / pa) * 100) if pa > 0 else 0
            tm = int(p.get("tacklesmade") or 0)
            ta = int(p.get("tackleattempts") or 0)
            tkl_pct = round((tm / ta) * 100) if ta > 0 else 0
            saves = int(p.get("saves") or 0)
            cs = 1 if (int(p.get("cleansheetsany") or 0) > 0 or int(p.get("cleansheetsgk") or 0) > 0 or opp_goals == 0) else 0
            is_motm = str(p.get("mom", "0")) == "1"

            tot_shots += shots
            tot_passes += pm
            tot_pass_att += pa
            tot_tackles += tm

            parsed_players.append(
                {
                    "name": pname,
                    "group": _classify_pos(str(p.get("pos") or "")),
                    "rating": rating,
                    "goals": goals,
                    "assists": assists,
                    "shots": shots,
                    "passes_made": pm,
                    "pass_att": pa,
                    "psr": psr,
                    "tackles_made": tm,
                    "tackle_att": ta,
                    "tkl_pct": tkl_pct,
                    "saves": saves,
                    "clean_sheet": cs,
                    "is_motm": is_motm,
                }
            )

        motm_player = None
        if parsed_players:
            explicit = [p for p in parsed_players if p["is_motm"]]
            if explicit:
                motm_player = max(explicit, key=lambda x: x["rating"])
            else:
                motm_player = max(parsed_players, key=lambda x: (x["rating"], x["goals"], x["assists"]))
                motm_player["is_motm"] = True

        return {
            "match_id": match_id,
            "timestamp": ts,
            "date_label": date_label,
            "our_name": our_name,
            "opp_name": opp_name,
            "our_goals": our_goals,
            "opp_goals": opp_goals,
            "result_label": result_label,
            "players": parsed_players,
            "tot_shots": tot_shots,
            "tot_passes": tot_passes,
            "tot_psr": round((tot_passes / tot_pass_att) * 100) if tot_pass_att > 0 else 0,
            "tot_tackles": tot_tackles,
            "motm_name": motm_player["name"] if motm_player else None,
            "motm_rating": motm_player["rating"] if motm_player else 0.0,
        }

    def _extract_club_id_from_input(self, raw: str) -> Optional[str]:
        val = (raw or "").strip()
        if val.isdigit():
            return val
        for pat in (
            r"clubId=(\d+)",
            r"clubIds=(\d+)",
            r"gen[45]-(\d+)",
            r"/club/(\d+)",
            r"/clubs/(\d+)",
            r"(\d{4,10})",
        ):
            m = re.search(pat, val, flags=re.IGNORECASE)
            if m:
                return m.group(1)
        return None

    def _resolve_discord_tag(self, guild: Optional[discord.Guild], cfg: dict, ea_name: str) -> str:
        links = cfg.get("player_links") or {}
        key = ea_name.strip().lower()
        uid = links.get(key)
        if uid:
            return f"<@{uid}>"
        if guild:
            for m in guild.members:
                if m.bot:
                    continue
                if key in (m.display_name.strip().lower(), m.name.strip().lower()):
                    return m.mention
        return f"**{ea_name}**"

    def _build_highlights_line(self, guild: Optional[discord.Guild], cfg: dict, players: List[dict]) -> str:
        items: List[str] = []
        for p in sorted(players, key=lambda x: (x["goals"], x["assists"], x["saves"], x["rating"]), reverse=True):
            parts: List[str] = []
            if p["goals"] > 0:
                parts.append(f"{p['goals']}G")
            if p["assists"] > 0:
                parts.append(f"{p['assists']}A")
            if p["saves"] >= 3 or (p["group"] == "Goalkeepers" and p["saves"] > 0):
                parts.append(f"{p['saves']} Saves")
            if parts:
                tag = self._resolve_discord_tag(guild, cfg, p["name"])
                items.append(f"{tag} {' '.join(parts)}")
        return " · ".join(items)

    def _record_friendly_stats(self, cfg: dict, report: dict) -> None:
        recorded = cfg.setdefault("recorded_stat_matches", [])
        mid = str(report.get("match_id") or "")
        if mid and mid in recorded:
            return
        career = cfg.setdefault("career_stats", {})
        for p in report.get("players", []):
            key = p["name"].strip().lower()
            rec = career.setdefault(
                key,
                {"name": p["name"], "games": 0, "goals": 0, "assists": 0, "saves": 0, "cs": 0, "motm": 0},
            )
            rec["name"] = p["name"]
            rec["games"] += 1
            rec["goals"] += int(p["goals"])
            rec["assists"] += int(p["assists"])
            rec["saves"] += int(p["saves"])
            if p["group"] == "Goalkeepers" and p["clean_sheet"] > 0:
                rec["cs"] += 1
            if p.get("is_motm"):
                rec["motm"] += 1
        if mid:
            recorded.append(mid)
            cfg["recorded_stat_matches"] = recorded[-200:]

    async def post_friendly_report(self, channel: discord.TextChannel, report: dict) -> None:
        cfg = self._guild_cfg(channel.guild)
        self._record_friendly_stats(cfg, report)
        self._save_data()

        png = await asyncio.to_thread(render_friendly_report_sync, report)
        file_obj = discord.File(io.BytesIO(png), filename="friendly_report.png")

        highlights = self._build_highlights_line(channel.guild, cfg, report["players"])
        lines = [f"**Kickoff / Full-Time:** <t:{report['timestamp']}:F> (<t:{report['timestamp']}:R>)"]
        if highlights:
            lines.append(f"**Highlights:** {highlights}")
        if report.get("motm_name"):
            motm_tag = self._resolve_discord_tag(channel.guild, cfg, report["motm_name"])
            lines.append(f"**Man of the Match:** ★ {motm_tag} (`{report['motm_rating']:.1f}`)")

        embed = discord.Embed(
            title=f"Friendly Match  ·  {report['our_name']} {report['our_goals']} – {report['opp_goals']} {report['opp_name']}",
            description="\n".join(lines),
            color=GOLD_COLOR,
            timestamp=datetime.fromtimestamp(report["timestamp"], tz=timezone.utc),
        )
        embed.set_image(url="attachment://friendly_report.png")
        embed.set_footer(text=f"Nexus Royals FC · Friendly Match Stats ({len(report['players'])} Players)")
        await channel.send(
            embed=embed,
            file=file_obj,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @tasks.loop(minutes=3)
    async def poll_friendly_matches(self) -> None:
        for guild in self.bot.guilds:
            cfg = self._guild_cfg(guild)
            mgmt_ch = self._resolve_management_channel(guild, cfg)
            if mgmt_ch is None:
                continue

            club_id, note = await self.resolve_club_id(cfg)
            if not club_id:
                self.last_poll_note = f"Club ID lookup failed ({note})"
                continue

            plat = cfg.get("platform", DEFAULT_PLATFORM)
            endpoint = f"clubs/matches?platform={plat}&clubIds={club_id}&matchType=friendlyMatch&maxResultCount=5"
            matches, m_note = await self._ea_get_json(endpoint, cfg.get("proxy_base", ""))
            self.last_poll_note = f"{m_note} @ {datetime.now(EST_TZ).strftime('%I:%M %p EST')}"

            if not isinstance(matches, list) or not matches:
                continue

            seen: List[str] = cfg.setdefault("seen_match_ids", [])

            # First boot: seed existing match IDs silently so restarts never spam old history
            if not cfg.get("seeded"):
                for m in matches:
                    mid = str(m.get("matchId") or "")
                    if mid and mid not in seen:
                        seen.append(mid)
                cfg["seeded"] = True
                self._save_data()
                continue

            # Post any new friendly matches in chronological order
            new_matches = [m for m in reversed(matches) if str(m.get("matchId") or "") not in seen]
            if not new_matches:
                continue

            for raw_m in new_matches:
                mid = str(raw_m.get("matchId") or "")
                try:
                    report = await self.parse_friendly_match(raw_m, club_id, cfg)
                    await self.post_friendly_report(mgmt_ch, report)
                    if mid:
                        seen.append(mid)
                    await asyncio.sleep(1.5)
                except Exception as e:
                    print(f"[ProClubs] Failed posting friendly match {mid}: {e}", flush=True)

            cfg["seen_match_ids"] = seen[-60:]
            self._save_data()

    @poll_friendly_matches.before_loop
    async def before_poll_friendly(self) -> None:
        await self.bot.wait_until_ready()
        await asyncio.sleep(10)

    @ea_group.command(name="pull", description="Pull the latest EA Pro Clubs Friendly Match report(s) into #management-team now")
    @app_commands.describe(count="How many recent friendly matches to post (1–5, defaults to 1)")
    async def ea_pull(
        self,
        interaction: discord.Interaction,
        count: app_commands.Range[int, 1, 5] = 1,
    ):
        await interaction.response.defer(ephemeral=True)
        cfg = self._guild_cfg(interaction.guild)
        mgmt_ch = self._resolve_management_channel(interaction.guild, cfg)
        if mgmt_ch is None:
            await interaction.followup.send(
                "Could not find `#management-team`. Run `/ea setup` to select your management channel.",
                ephemeral=True,
            )
            return

        club_id, note = await self.resolve_club_id(cfg)
        if not club_id:
            await interaction.followup.send(
                f"Could not resolve EA Club ID for **{cfg['club_name']}** (`{note}`).\n"
                "If EA's search endpoint is rate-limiting Oracle's IP, pass your numeric `club_id` or `proxy_url` via `/ea setup`.",
                ephemeral=True,
            )
            return

        plat = cfg.get("platform", DEFAULT_PLATFORM)
        endpoint = f"clubs/matches?platform={plat}&clubIds={club_id}&matchType=friendlyMatch&maxResultCount=5"
        matches, m_note = await self._ea_get_json(endpoint, cfg.get("proxy_base", ""))
        if not isinstance(matches, list):
            await interaction.followup.send(f"EA API request failed (`{m_note}`).", ephemeral=True)
            return
        if not matches:
            await interaction.followup.send(
                f"Connected to EA (`Club ID {club_id}` · `{m_note}`), but EA currently has **0** recent Friendly Matches cached for **{cfg['club_name']}**.",
                ephemeral=True,
            )
            return

        selected = list(reversed(matches[:count]))
        seen = cfg.setdefault("seen_match_ids", [])
        posted = 0
        for raw_m in selected:
            report = await self.parse_friendly_match(raw_m, club_id, cfg)
            await self.post_friendly_report(mgmt_ch, report)
            mid = str(raw_m.get("matchId") or "")
            if mid and mid not in seen:
                seen.append(mid)
            posted += 1
            await asyncio.sleep(1.0)

        cfg["seeded"] = True
        cfg["seen_match_ids"] = seen[-60:]
        self._save_data()
        await interaction.followup.send(
            f"Posted **{posted}** Friendly Match report(s) for **{cfg['club_name']}** (`Club ID {club_id}`) in {mgmt_ch.mention}.",
            ephemeral=True,
        )

    @ea_group.command(name="status", description="Check EA Pro Clubs Friendly Match auto-pull connection & #management-team target")
    async def ea_status(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        cfg = self._guild_cfg(interaction.guild)
        club_id, note = await self.resolve_club_id(cfg)
        mgmt_ch = self._resolve_management_channel(interaction.guild, cfg)

        embed = discord.Embed(title="EA Pro Clubs · Friendly Match Tracker", color=GOLD_COLOR)
        embed.add_field(name="Club Name", value=cfg.get("club_name", DEFAULT_CLUB_NAME), inline=True)
        embed.add_field(name="EA Club ID", value=f"`{club_id}` ({note})" if club_id else f"Unresolved (`{note}`)", inline=True)
        embed.add_field(name="Match Filter", value="`friendlyMatch` Only", inline=True)
        embed.add_field(name="Platform", value=f"`{cfg.get('platform', DEFAULT_PLATFORM)}`", inline=True)
        embed.add_field(name="Target Channel", value=mgmt_ch.mention if mgmt_ch else "Not Found", inline=True)
        embed.add_field(name="Last Poll", value=self.last_poll_note, inline=True)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @ea_group.command(name="setup", description="Update EA Club Name, Club ID, target management channel, or optional proxy")
    @app_commands.describe(
        club_name="Exact EA Pro Clubs team name (defaults to Nexus Royals FC)",
        club_id="Optional numeric EA Club ID (skips name search)",
        platform="EA platform (common-gen5 for PS5/Xbox Series/PC)",
        channel="Existing management channel to post friendly reports into",
        proxy_url="Optional Cloudflare Worker proxy base URL if Oracle IP hits Akamai 403",
    )
    @app_commands.choices(
        platform=[
            app_commands.Choice(name="PS5 / Xbox Series X|S / PC (common-gen5)", value="common-gen5"),
            app_commands.Choice(name="PS4 / Xbox One (common-gen4)", value="common-gen4"),
        ]
    )
    async def ea_setup(
        self,
        interaction: discord.Interaction,
        club_name: Optional[str] = None,
        club_id: Optional[str] = None,
        platform: Optional[app_commands.Choice[str]] = None,
        channel: Optional[discord.TextChannel] = None,
        proxy_url: Optional[str] = None,
    ):
        cfg = self._guild_cfg(interaction.guild)
        if club_name:
            cfg["club_name"] = club_name.strip()
            if not club_id:
                cfg["club_id"] = None
        if club_id:
            cfg["club_id"] = club_id.strip()
        if platform:
            cfg["platform"] = platform.value
        if channel:
            cfg["channel_id"] = channel.id
        if proxy_url is not None:
            cfg["proxy_base"] = proxy_url.strip()
        self._save_data()

        mgmt_ch = self._resolve_management_channel(interaction.guild, cfg)
        await interaction.response.send_message(
            f"Saved EA Friendly Match config: **{cfg['club_name']}** (`{cfg['platform']}`) → {mgmt_ch.mention if mgmt_ch else 'management channel'}.",
            ephemeral=True,
        )


    @commands.command(name="ea_preview")
    @commands.has_permissions(manage_messages=True)
    async def prefix_ea_preview(self, ctx: commands.Context):
        now_ts = int(time.time())
        sample_report = {
            "match_id": "94827104",
            "timestamp": now_ts,
            "date_label": "30 December 2026  ·  9:30 PM EST",
            "our_name": "Nexus Royals FC",
            "opp_name": "Cowabunga",
            "our_goals": 3,
            "opp_goals": 0,
            "result_label": "VICTORY",
            "tot_shots": 8,
            "tot_passes": 68,
            "tot_psr": 74,
            "tot_tackles": 7,
            "motm_name": "Ez",
            "motm_rating": 8.4,
            "players": [
                {"name": "S. koba4kov", "group": "Goalkeepers", "rating": 7.1, "goals": 0, "assists": 0, "shots": 0, "passes_made": 4, "pass_att": 5, "psr": 80, "tackles_made": 0, "tackle_att": 0, "tkl_pct": 0, "saves": 4, "clean_sheet": 1, "is_motm": False},
                {"name": "sosa", "group": "Defenders", "rating": 7.5, "goals": 0, "assists": 0, "shots": 0, "passes_made": 8, "pass_att": 10, "psr": 80, "tackles_made": 2, "tackle_att": 3, "tkl_pct": 67, "saves": 0, "clean_sheet": 1, "is_motm": False},
                {"name": "Szoboszlai", "group": "Defenders", "rating": 7.3, "goals": 0, "assists": 0, "shots": 0, "passes_made": 7, "pass_att": 9, "psr": 78, "tackles_made": 1, "tackle_att": 1, "tkl_pct": 100, "saves": 0, "clean_sheet": 1, "is_motm": False},
                {"name": "rin itoshi", "group": "Defenders", "rating": 7.3, "goals": 0, "assists": 0, "shots": 0, "passes_made": 6, "pass_att": 8, "psr": 75, "tackles_made": 1, "tackle_att": 2, "tkl_pct": 50, "saves": 0, "clean_sheet": 1, "is_motm": False},
                {"name": "Ez", "group": "Midfielders", "rating": 8.4, "goals": 1, "assists": 1, "shots": 2, "passes_made": 17, "pass_att": 19, "psr": 89, "tackles_made": 2, "tackle_att": 2, "tkl_pct": 100, "saves": 0, "clean_sheet": 1, "is_motm": True},
                {"name": "DIABLO", "group": "Midfielders", "rating": 7.5, "goals": 0, "assists": 1, "shots": 1, "passes_made": 12, "pass_att": 19, "psr": 63, "tackles_made": 1, "tackle_att": 2, "tkl_pct": 50, "saves": 0, "clean_sheet": 1, "is_motm": False},
                {"name": "ZeRo", "group": "Midfielders", "rating": 7.2, "goals": 0, "assists": 0, "shots": 0, "passes_made": 9, "pass_att": 13, "psr": 69, "tackles_made": 0, "tackle_att": 1, "tkl_pct": 0, "saves": 0, "clean_sheet": 1, "is_motm": False},
                {"name": "HAZLAND", "group": "Forwards", "rating": 7.7, "goals": 1, "assists": 0, "shots": 3, "passes_made": 3, "pass_att": 4, "psr": 75, "tackles_made": 0, "tackle_att": 0, "tkl_pct": 0, "saves": 0, "clean_sheet": 1, "is_motm": False},
                {"name": "tortuganinja", "group": "Forwards", "rating": 7.1, "goals": 1, "assists": 0, "shots": 2, "passes_made": 2, "pass_att": 4, "psr": 50, "tackles_made": 0, "tackle_att": 0, "tkl_pct": 0, "saves": 0, "clean_sheet": 1, "is_motm": False},
            ],
        }
        png = await asyncio.to_thread(render_friendly_report_sync, sample_report)
        file_obj = discord.File(io.BytesIO(png), filename="friendly_report_preview.png")
        embed = discord.Embed(
            title="Friendly Match  ·  Nexus Royals FC 3 – 0 Cowabunga (Preview)",
            description=(
                f"**Kickoff / Full-Time:** <t:{now_ts}:F>\n"
                "**Goals:** Ez, HAZLAND, tortuganinja\n"
                "**Assists:** Ez, DIABLO\n"
                "**Man of the Match:** ★ **Ez** (`8.4`)"
            ),
            color=GOLD_COLOR,
        )
        embed.set_image(url="attachment://friendly_report_preview.png")
        embed.set_footer(text="Nexus Royals FC · Friendly Match Stats Preview")
        await ctx.send(embed=embed, file=file_obj)

    @commands.command(name="ea_pull")
    @commands.has_permissions(manage_messages=True)
    async def prefix_ea_pull(self, ctx: commands.Context, count: int = 1):
        count = max(1, min(5, count))
        cfg = self._guild_cfg(ctx.guild)
        mgmt_ch = self._resolve_management_channel(ctx.guild, cfg) or ctx.channel
        club_id, note = await self.resolve_club_id(cfg)
        if not club_id:
            await ctx.send(f"Could not resolve EA Club ID for **{cfg['club_name']}** (`{note}`).")
            return
        plat = cfg.get("platform", DEFAULT_PLATFORM)
        endpoint = f"clubs/matches?platform={plat}&clubIds={club_id}&matchType=friendlyMatch&maxResultCount=5"
        matches, m_note = await self._ea_get_json(endpoint, cfg.get("proxy_base", ""))
        if not isinstance(matches, list):
            await ctx.send(f"EA API request failed (`{m_note}`).")
            return
        if not matches:
            await ctx.send(f"Connected to EA (`Club ID {club_id}` · `{m_note}`), but 0 recent Friendly Matches are cached.")
            return
        selected = list(reversed(matches[:count]))
        seen = cfg.setdefault("seen_match_ids", [])
        for raw_m in selected:
            report = await self.parse_friendly_match(raw_m, club_id, cfg)
            await self.post_friendly_report(mgmt_ch, report)
            mid = str(raw_m.get("matchId") or "")
            if mid and mid not in seen:
                seen.append(mid)
            await asyncio.sleep(1.0)
        cfg["seeded"] = True
        cfg["seen_match_ids"] = seen[-60:]
        self._save_data()
        if mgmt_ch.id != ctx.channel.id:
            await ctx.send(f"Posted **{len(selected)}** Friendly Match report(s) in {mgmt_ch.mention}.")

    @commands.command(name="ea_status")
    @commands.has_permissions(manage_messages=True)
    async def prefix_ea_status(self, ctx: commands.Context):
        cfg = self._guild_cfg(ctx.guild)
        club_id, note = await self.resolve_club_id(cfg)
        mgmt_ch = self._resolve_management_channel(ctx.guild, cfg)
        await ctx.send(
            f"**EA Tracker:** `{cfg.get('club_name')}` (`{cfg.get('platform')}`) · "
            f"**Club ID:** `{club_id}` (`{note}`) · "
            f"**Target:** {mgmt_ch.mention if mgmt_ch else 'Not Found'} · "
            f"**Last Poll:** {self.last_poll_note}"
        )


    @commands.command(name="ea_setup")
    @commands.has_permissions(manage_messages=True)
    async def prefix_ea_setup(self, ctx: commands.Context, club_link_or_id: str, platform: str = "common-gen5"):
        cfg = self._guild_cfg(ctx.guild)
        cid = self._extract_club_id_from_input(club_link_or_id)
        if not cid:
            await ctx.send("Could not find a numeric Club ID in that input. Paste an EA / ProClubsHead URL or numeric Club ID.")
            return
        cfg["club_id"] = cid
        if platform.strip().lower() in ("common-gen5", "common-gen4"):
            cfg["platform"] = platform.strip().lower()
        self._save_data()
        await ctx.send(f"Locked EA Club ID to **`{cid}`** (`{cfg['platform']}`). Run `!ea_pull` to test now.")

    @commands.command(name="ea_link")
    @commands.has_permissions(manage_messages=True)
    async def prefix_ea_link(self, ctx: commands.Context, ea_name: str, member: discord.Member):
        cfg = self._guild_cfg(ctx.guild)
        links = cfg.setdefault("player_links", {})
        links[ea_name.strip().lower()] = member.id
        self._save_data()
        await ctx.send(
            f"Linked EA player **`{ea_name}`** → {member.mention} (will display in match reports without pinging).",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.command(name="ea_leaders")
    @commands.has_permissions(manage_messages=True)
    async def prefix_ea_leaders(self, ctx: commands.Context):
        cfg = self._guild_cfg(ctx.guild)
        career = cfg.get("career_stats") or {}
        if not career:
            await ctx.send("No friendly match stats recorded yet. Stats record automatically whenever a friendly match is pulled.")
            return
        players = list(career.values())
        top_g = sorted([p for p in players if p["goals"] > 0], key=lambda x: x["goals"], reverse=True)[:5]
        top_a = sorted([p for p in players if p["assists"] > 0], key=lambda x: x["assists"], reverse=True)[:5]
        top_s = sorted([p for p in players if p["saves"] > 0], key=lambda x: x["saves"], reverse=True)[:3]

        lines = []
        if top_g:
            lines.append("**Top Scorers:** " + " · ".join(f"{self._resolve_discord_tag(ctx.guild, cfg, p['name'])} {p['goals']}G" for p in top_g))
        if top_a:
            lines.append("**Top Assists:** " + " · ".join(f"{self._resolve_discord_tag(ctx.guild, cfg, p['name'])} {p['assists']}A" for p in top_a))
        if top_s:
            lines.append("**Top Saves:** " + " · ".join(f"{self._resolve_discord_tag(ctx.guild, cfg, p['name'])} {p['saves']} Saves" for p in top_s))

        embed = discord.Embed(
            title="Nexus Royals FC · Friendly Match Leaders",
            description="\n".join(lines) if lines else "No goals, assists, or saves recorded yet.",
            color=GOLD_COLOR,
        )
        await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot):
    await bot.add_cog(ProClubsCog(bot))
    for guild in bot.guilds:
        try:
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            print(f"[NRFC] Synced {len(synced)} slash commands (with /stream & /ea) to {guild.name}", flush=True)
        except Exception as e:
            print(f"[NRFC] Slash sync failed for {guild.name}: {e}", flush=True)
