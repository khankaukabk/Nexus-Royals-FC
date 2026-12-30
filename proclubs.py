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
try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

import discord
from discord import app_commands
from discord.ext import commands, tasks
from PIL import Image, ImageDraw, ImageFont

GOLD_COLOR = 0xD4AF37
PROCLUBS_DATA_FILE = Path("proclubs_data.json")
EST_TZ = ZoneInfo("America/New_York")
DEFAULT_CLUB_NAME = "Nexus Royals FC"
DEFAULT_CLUB_ID = "59014"
DEFAULT_PLATFORM = "common-gen5"
DEFAULT_MANAGEMENT_CHANNEL_ID = 1393216043551297566

DEFAULT_LEAGUES = ["NACL Pro", "NACL Cas", "DPL", "NAL", "PCA", "NAPC", "Tourney", "Scrim"]

DEFAULT_LEAGUE_ROUTES: Dict[str, Optional[int]] = {
    "NACL Pro": 1576864285903163392,  # 🏟️│nacl-scoreboard
    "NACL Cas": 1585511183413415966,  # 🏟️│nacl-cas-scoreboard
    "DPL": 1576863205706305546,       # 🏟️│dpl-scoreboard
    "NAL": 1580817753332523048,       # 🏟️│nal-scoreboard
    "PCA": 1576866565800988794,       # 🏟️│pca-scoreboard
    "NAPC": 1579365419872161873,      # 🏟️│napc-scoreboard
    "Tourney": 1584962980481601556,   # 🏟️│tourney-scoreboard
    "Scrim": None,                    # management-team only
}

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


def _fit_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: float) -> str:
    txt = str(text or "").strip()
    if draw.textlength(txt, font=font) <= max_w:
        return txt
    while len(txt) > 2 and draw.textlength(txt + "…", font=font) > max_w:
        txt = txt[:-1]
    return txt + "…"


def render_friendly_report_sync(report: dict, header_label: str = "FRIENDLY MATCH") -> bytes:
    """Render mobile-first 760px dark-mode + Royal Gold match stats sheet (crisp without zooming)."""
    groups_order = [
        ("Goalkeepers", ["RAT", "G", "A", "SAV", "CS"]),
        ("Defenders", ["RAT", "G", "A", "T", "TKL%", "PSR%"]),
        ("Midfielders", ["RAT", "G", "A", "P", "PSR%", "T"]),
        ("Forwards", ["RAT", "G", "A", "S", "PSR%", "T"]),
    ]

    grouped: List[Tuple[str, List[str], List[dict]]] = []
    total_rows = 0
    for gname, cols in groups_order:
        plist = [p for p in report["players"] if p["group"] == gname]
        plist.sort(key=lambda x: (x["rating"], x["goals"], x["assists"]), reverse=True)
        if plist:
            grouped.append((gname, cols, plist))
            total_rows += len(plist)

    w = 760
    header_h = 224
    section_hdr_h = 92
    row_h = 56
    footer_h = 54
    h = header_h + len(grouped) * section_hdr_h + max(total_rows, 1) * row_h + footer_h

    img = Image.new("RGB", (w, h), (11, 14, 20))
    draw = ImageDraw.Draw(img)

    f_comp = _load_report_font(True, 20)
    f_date = _load_report_font(False, 18)
    f_team = _load_report_font(True, 25)
    f_score = _load_report_font(True, 48)
    f_sub = _load_report_font(True, 17)
    f_sec = _load_report_font(True, 28)
    f_col = _load_report_font(True, 20)
    f_row = _load_report_font(True, 23)
    f_val = _load_report_font(False, 23)

    # Top Scoreboard Card
    draw.rounded_rectangle((16, 16, w - 16, header_h - 12), radius=16, fill=(18, 23, 33), outline=(42, 50, 66), width=2)
    draw.rectangle((16, 16, w - 16, 21), fill=(212, 175, 55))

    comp_txt = (header_label or "FRIENDLY MATCH").upper()
    cw = draw.textlength(comp_txt, font=f_comp)
    draw.text(((w - cw) / 2, 32), comp_txt, font=f_comp, fill=(212, 175, 55))

    dt_txt = report["date_label"]
    dw = draw.textlength(dt_txt, font=f_date)
    draw.text(((w - dw) / 2, 58), dt_txt, font=f_date, fill=(148, 163, 184))

    score_txt = f"{report['our_goals']} - {report['opp_goals']}"
    sw = draw.textlength(score_txt, font=f_score)
    draw.text(((w - sw) / 2, 86), score_txt, font=f_score, fill=(248, 250, 252))

    ft_label = f"FT  ·  {report['result_label']}"
    fw = draw.textlength(ft_label, font=f_sub)
    res_color = (74, 222, 128) if report["our_goals"] > report["opp_goals"] else (
        (212, 175, 55) if report["our_goals"] == report["opp_goals"] else (248, 113, 113)
    )
    draw.text(((w - fw) / 2, 145), ft_label, font=f_sub, fill=res_color)

    # Team names safely fitted left & right of scoreline
    side_max_w = (w / 2) - (sw / 2) - 44
    our_name = _fit_text(draw, report["our_name"], f_team, side_max_w)
    opp_name = _fit_text(draw, report["opp_name"], f_team, side_max_w)
    ow = draw.textlength(our_name, font=f_team)
    draw.text(((w / 2) - (sw / 2) - 24 - ow, 102), our_name, font=f_team, fill=(212, 175, 55))
    draw.text(((w / 2) + (sw / 2) + 24, 102), opp_name, font=f_team, fill=(226, 232, 240))

    summary_txt = (
        f"{len(report['players'])} Players   ·   {report['tot_shots']} Shots   ·   "
        f"{report['tot_psr']}% Pass   ·   {report['tot_tackles']} Tackles"
    )
    sum_w = draw.textlength(summary_txt, font=f_sub)
    draw.text(((w - sum_w) / 2, 177), summary_txt, font=f_sub, fill=(148, 163, 184))

    y = header_h + 4
    name_col_right = 252
    rat_x0, rat_x1 = 266, 352

    for gname, cols, plist in grouped:
        draw.text((26, y + 10), gname, font=f_sec, fill=(248, 250, 252))
        y += 48

        draw.rectangle((16, y, w - 16, y + 42), fill=(16, 20, 29))
        draw.rectangle((rat_x0, y, rat_x1, y + 42), fill=(26, 39, 68))

        p_hdr_w = draw.textlength("Player", font=f_col)
        draw.text((name_col_right - p_hdr_w, y + 10), "Player", font=f_col, fill=(203, 213, 225))

        rw = draw.textlength("RAT", font=f_col)
        draw.text(((rat_x0 + rat_x1 - rw) / 2, y + 10), "RAT", font=f_col, fill=(248, 250, 252))

        other_cols = cols[1:]
        span_w = (w - 20 - rat_x1) / max(len(other_cols), 1)
        for idx, cname in enumerate(other_cols):
            cx = rat_x1 + span_w * (idx + 0.5)
            cw_i = draw.textlength(cname, font=f_col)
            draw.text((cx - cw_i / 2, y + 10), cname, font=f_col, fill=(203, 213, 225))

        y += 44

        for r_idx, p in enumerate(plist):
            row_bg = (20, 25, 36) if r_idx % 2 == 0 else (15, 19, 28)
            draw.rectangle((16, y, w - 16, y + row_h - 2), fill=row_bg)

            is_motm = bool(p.get("is_motm"))
            rat_bg = (212, 175, 55) if is_motm else (28, 43, 75)
            rat_fg = (12, 15, 22) if is_motm else (241, 245, 249)
            draw.rectangle((rat_x0, y, rat_x1, y + row_h - 2), fill=rat_bg)

            raw_name = f"★ {p['name']}" if is_motm else p["name"]
            pname = _fit_text(draw, raw_name, f_row, name_col_right - 26)
            pw = draw.textlength(pname, font=f_row)
            draw.text(
                (name_col_right - pw, y + 14),
                pname,
                font=f_row,
                fill=(212, 175, 55) if is_motm else (241, 245, 249),
            )

            rat_str = f"{p['rating']:.1f}"
            rtw = draw.textlength(rat_str, font=f_row)
            draw.text(((rat_x0 + rat_x1 - rtw) / 2, y + 14), rat_str, font=f_row, fill=rat_fg)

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
                draw.text((cx - vw / 2, y + 14), v_txt, font=f_val, fill=(203, 213, 225))

            y += row_h

    foot_txt = f"NEXUS ROYALS FC  ·  {comp_txt}  ·  #{report['match_id']}"
    ft_w = draw.textlength(foot_txt, font=f_sub)
    draw.text(((w - ft_w) / 2, h - 34), foot_txt, font=f_sub, fill=(100, 116, 139))

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def build_league_tag_view(
    match_id: str,
    leagues: List[str],
    active_league: Optional[str] = None,
) -> discord.ui.View:
    """Mobile-aligned 4+4+1 persistent button layout (zero orphan wrapping on phones)."""
    view = discord.ui.View(timeout=None)
    for idx, lg in enumerate(leagues[:8]):
        is_sel = bool(active_league and active_league.lower() == lg.lower())
        row = 0 if idx < 4 else 1
        view.add_item(
            discord.ui.Button(
                label=lg,
                style=discord.ButtonStyle.success if is_sel else discord.ButtonStyle.secondary,
                custom_id=f"nrfc_ea_tag:{match_id}:{lg}",
                row=row,
            )
        )
    is_ign = bool(active_league and active_league.lower() == "ignore")
    view.add_item(
        discord.ui.Button(
            label="Ignore",
            style=discord.ButtonStyle.danger if is_ign else discord.ButtonStyle.secondary,
            custom_id=f"nrfc_ea_tag:{match_id}:Ignore",
            row=2,
        )
    )
    return view


class ProClubsCog(commands.Cog):
    ea_group = app_commands.Group(
        name="ea",
        description="EA Pro Clubs Friendly Match reports, scoreboard routing, and attendance",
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
                "club_id": DEFAULT_CLUB_ID,
                "platform": DEFAULT_PLATFORM,
                "channel_id": DEFAULT_MANAGEMENT_CHANNEL_ID,
                "proxy_base": "",
                "leagues": list(DEFAULT_LEAGUES),
                "league_routes": dict(DEFAULT_LEAGUE_ROUTES),
                "routes_version": 2,
                "seen_match_ids": [],
                "match_log": {},
                "player_links": {},
                "seeded": False,
            },
        )
        g.setdefault("club_name", DEFAULT_CLUB_NAME)
        if not g.get("club_id"):
            g["club_id"] = DEFAULT_CLUB_ID
        g.setdefault("platform", DEFAULT_PLATFORM)
        g.setdefault("seen_match_ids", [])
        g.setdefault("proxy_base", "")
        g.setdefault("match_log", {})
        g.setdefault("player_links", {})

        if int(g.get("routes_version") or 0) < 2:
            g["league_routes"] = dict(DEFAULT_LEAGUE_ROUTES)
            g["leagues"] = list(DEFAULT_LEAGUES)
            g["routes_version"] = 2
            self._save_data()
        else:
            routes = g.setdefault("league_routes", {})
            for k, v in DEFAULT_LEAGUE_ROUTES.items():
                if k not in routes:
                    routes[k] = v
            if not g.get("leagues"):
                g["leagues"] = list(DEFAULT_LEAGUES)
        return g

    def _get_leagues(self, cfg: dict) -> List[str]:
        lgs = cfg.get("leagues")
        if isinstance(lgs, list) and lgs:
            return [str(x)[:20] for x in lgs[:8]]
        return list(DEFAULT_LEAGUES)

    def _get_route_channel_id(self, cfg: dict, league: str) -> Optional[int]:
        routes = cfg.get("league_routes") or {}
        for k, v in routes.items():
            if k.lower() == league.lower() and v:
                return int(v)
        return None

    def _resolve_management_channel(self, guild: discord.Guild, cfg: dict) -> Optional[discord.TextChannel]:
        if cfg.get("channel_id"):
            ch = guild.get_channel(int(cfg["channel_id"]))
            if isinstance(ch, discord.TextChannel):
                return ch
        ch = guild.get_channel(DEFAULT_MANAGEMENT_CHANNEL_ID)
        if isinstance(ch, discord.TextChannel):
            return ch
        for c in guild.text_channels:
            if "management-team" in c.name.lower() or "management" in c.name.lower():
                return c
        return None

    async def _ea_get_json(self, path_and_query: str, proxy_base: str = "") -> Tuple[Optional[object], str]:
        base = (proxy_base or os.getenv("EA_API_PROXY", "")).strip().rstrip("/")
        if not base:
            base = "https://proclubs.ea.com/api/fc"
        url = f"{base}/{path_and_query.lstrip('/')}"
        status_note = "unknown"

        if cffi_requests is not None:
            def _fetch_cffi():
                headers = {
                    "Accept": "application/json, text/plain, */*",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": "https://www.ea.com/",
                    "Origin": "https://www.ea.com",
                }
                return cffi_requests.get(url, headers=headers, impersonate="chrome", timeout=15)

            try:
                resp = await asyncio.to_thread(_fetch_cffi)
                if resp.status_code == 200:
                    return resp.json(), "OK (curl_cffi)"
                status_note = f"curl_cffi HTTP {resp.status_code}"
            except Exception as e:
                status_note = f"curl_cffi {type(e).__name__}"

        if self.session:
            try:
                async with self.session.get(url, headers=EA_HEADERS) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        return data, "OK (aiohttp)"
                    status_note = f"{status_note} / aiohttp HTTP {resp.status}"
            except Exception as e:
                status_note = f"{status_note} / aiohttp {type(e).__name__}"

        return None, status_note

    async def resolve_club_id(self, cfg: dict) -> Tuple[Optional[str], str]:
        if cfg.get("club_id"):
            return str(cfg["club_id"]), "cached"

        cname = cfg.get("club_name", DEFAULT_CLUB_NAME).strip()
        plat = cfg.get("platform", DEFAULT_PLATFORM)
        enc = quote(cname)
        note = "not found"

        for endpoint in (
            f"allTimeLeaderboard/search?platform={plat}&clubName={enc}",
            f"clubs/search?platform={plat}&clubName={enc}",
        ):
            payload, note = await self._ea_get_json(endpoint, cfg.get("proxy_base", ""))
            if isinstance(payload, list) and payload:
                for item in payload:
                    info = item.get("clubInfo") or item
                    nm = str(info.get("name") or item.get("name") or "").strip()
                    cid = item.get("clubId") or info.get("clubId")
                    if cid and nm.lower() == cname.lower():
                        cfg["club_id"] = str(cid)
                        self._save_data()
                        return str(cid), note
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
            r"\b(\d{4,10})\b",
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

    def _encouraging_banner(self, report: dict) -> str:
        og, opp = report["our_goals"], report["opp_goals"]
        diff = og - opp
        if diff >= 4:
            return "🔥 **Dominant team performance from front to back — clinical display!**"
        if og > opp and opp == 0:
            return "🛡️ **Locked-in victory and a clean sheet — top shift across the pitch!**"
        if og > opp:
            return "⚡ **Great team win — strong effort from everyone on the pitch!**"
        if og == opp:
            return "🤝 **Hard-fought draw — solid shift from the squad, we build on this.**"
        return "💪 **Tough result, valuable reps — heads up, we regroup and come back stronger.**"

    def _build_recap_embed(
        self,
        guild: Optional[discord.Guild],
        cfg: dict,
        report: dict,
        prefix: str,
        footer_text: str,
    ) -> discord.Embed:
        players = report.get("players", [])
        clean_sheet = report["opp_goals"] == 0

        embed = discord.Embed(
            title=f"{prefix}  ·  {report['our_name']} {report['our_goals']} – {report['opp_goals']} {report['opp_name']}",
            description=(
                f"{self._encouraging_banner(report)}\n"
                f"🗓️ <t:{report['timestamp']}:f> (<t:{report['timestamp']}:R>)"
            ),
            color=GOLD_COLOR,
            timestamp=datetime.fromtimestamp(report["timestamp"], tz=timezone.utc),
        )

        # 1. Goals & Assists (one player per line for mobile readability)
        atk_lines: List[str] = []
        for p in sorted(players, key=lambda x: (x["goals"], x["assists"], x["rating"]), reverse=True):
            parts: List[str] = []
            if p["goals"] > 0:
                parts.append(f"**{p['goals']}G**")
            if p["assists"] > 0:
                parts.append(f"**{p['assists']}A**")
            if parts:
                tag = self._resolve_discord_tag(guild, cfg, p["name"])
                atk_lines.append(f"• {tag} — {' '.join(parts)}")
        if atk_lines:
            embed.add_field(name="⚽ Goals & Assists", value="\n".join(atk_lines)[:1024], inline=False)

        # 2. Defense & Tackles (one player per line)
        def_candidates = [
            p for p in players
            if p["group"] != "Goalkeepers" and (
                p["tackles_made"] >= 2
                or (p["group"] == "Defenders" and (p["tackles_made"] >= 1 or p["rating"] >= 7.0 or clean_sheet))
            )
        ]
        def_candidates.sort(
            key=lambda x: (x["tackles_made"], x["group"] == "Defenders", x["rating"]),
            reverse=True,
        )
        def_lines: List[str] = []
        for p in def_candidates[:6]:
            tag = self._resolve_discord_tag(guild, cfg, p["name"])
            details: List[str] = []
            if p["tackles_made"] > 0:
                t_str = f"{p['tackles_made']} TKL"
                if p["tackle_att"] > 0:
                    t_str += f" ({p['tkl_pct']}%)"
                details.append(t_str)
            if p["passes_made"] >= 4 and p["psr"] >= 80:
                details.append(f"{p['psr']}% Pass")
            if p["group"] == "Defenders" and clean_sheet:
                details.append("Clean Sheet")
            if not details:
                details.append(f"{p['rating']:.1f} RAT")
            def_lines.append(f"• {tag} — {' · '.join(details)}")
        if def_lines:
            embed.add_field(name="🛡️ Defense & Tackles", value="\n".join(def_lines)[:1024], inline=False)

        # 3. Goalkeeper (one player per line)
        gk_lines: List[str] = []
        for p in players:
            if p["group"] == "Goalkeepers":
                tag = self._resolve_discord_tag(guild, cfg, p["name"])
                gparts = [f"{p['saves']} Save" + ("s" if p["saves"] != 1 else "")]
                if p["passes_made"] >= 3 and p["psr"] >= 80:
                    gparts.append(f"{p['psr']}% Pass")
                if clean_sheet or p["clean_sheet"] > 0:
                    gparts.append("Clean Sheet")
                gk_lines.append(f"• {tag} — {' · '.join(gparts)}")
        if gk_lines:
            embed.add_field(name="🧤 Goalkeeper", value="\n".join(gk_lines)[:1024], inline=False)

        # 4. Man of the Match
        if report.get("motm_name"):
            motm_tag = self._resolve_discord_tag(guild, cfg, report["motm_name"])
            embed.add_field(
                name="★ Man of the Match",
                value=f"{motm_tag}  (`{report['motm_rating']:.1f}`)",
                inline=False,
            )

        # 5. Full Squad Played (easy attendance verification)
        squad_tags = [
            self._resolve_discord_tag(guild, cfg, p["name"])
            for p in sorted(players, key=lambda x: x["rating"], reverse=True)
        ]
        if squad_tags:
            embed.add_field(
                name=f"📋 Squad Played ({len(squad_tags)})",
                value=", ".join(squad_tags)[:1024],
                inline=False,
            )

        embed.set_footer(text=footer_text[:2048])
        return embed

    def _record_friendly_stats(self, cfg: dict, report: dict) -> str:
        match_log = cfg.setdefault("match_log", {})
        mid = str(report.get("match_id") or int(time.time()))
        match_day = datetime.fromtimestamp(report["timestamp"], tz=EST_TZ).strftime("%Y-%m-%d")
        existing = match_log.get(mid) or {}
        league = existing.get("league") or "Untagged"

        match_log[mid] = {
            "match_id": mid,
            "timestamp": int(report["timestamp"]),
            "day": match_day,
            "our_name": report["our_name"],
            "opp_name": report["opp_name"],
            "our_goals": int(report["our_goals"]),
            "opp_goals": int(report["opp_goals"]),
            "league": league,
            "mgmt_summary_msg_id": existing.get("mgmt_summary_msg_id"),
            "posted_channel_id": existing.get("posted_channel_id"),
            "posted_message_ids": existing.get("posted_message_ids") or [],
            "report": report,
            "players": [
                {
                    "name": p["name"],
                    "group": p["group"],
                    "rating": float(p["rating"]),
                    "goals": int(p["goals"]),
                    "assists": int(p["assists"]),
                    "tackles": int(p["tackles_made"]),
                    "saves": int(p["saves"]),
                    "cs": 1 if (p["group"] in ("Goalkeepers", "Defenders") and p["clean_sheet"] > 0) else 0,
                    "motm": 1 if p.get("is_motm") else 0,
                }
                for p in report.get("players", [])
            ],
        }

        recorded = cfg.setdefault("recorded_stat_matches", [])
        if mid not in recorded:
            recorded.append(mid)
            cfg["recorded_stat_matches"] = recorded[-500:]
        return league

    def _aggregate_from_match_log(
        self, cfg: dict, league_filter: Optional[str] = None
    ) -> Tuple[List[dict], int, Dict[str, int]]:
        match_log = cfg.get("match_log") or {}
        league_counts: Dict[str, int] = {}
        agg: Dict[str, dict] = {}
        matched_games = 0

        for entry in match_log.values():
            lg = str(entry.get("league") or "Untagged")
            league_counts[lg] = league_counts.get(lg, 0) + 1

            if league_filter:
                if lg.lower() != league_filter.lower():
                    continue
            else:
                if lg.lower() == "ignore":
                    continue

            matched_games += 1
            mday = entry.get("day") or ""
            for p in entry.get("players", []):
                key = p["name"].strip().lower()
                rec = agg.setdefault(
                    key,
                    {
                        "name": p["name"],
                        "games": 0,
                        "days": [],
                        "goals": 0,
                        "assists": 0,
                        "tackles": 0,
                        "saves": 0,
                        "cs": 0,
                        "motm": 0,
                    },
                )
                rec["name"] = p["name"]
                rec["games"] += 1
                if mday and mday not in rec["days"]:
                    rec["days"].append(mday)
                rec["goals"] += int(p.get("goals", 0))
                rec["assists"] += int(p.get("assists", 0))
                rec["tackles"] += int(p.get("tackles", 0))
                rec["saves"] += int(p.get("saves", 0))
                rec["cs"] += int(p.get("cs", 0))
                rec["motm"] += int(p.get("motm", 0))

        players = sorted(
            agg.values(),
            key=lambda x: (x["games"], len(x["days"]), x["goals"] + x["assists"]),
            reverse=True,
        )
        return players, matched_games, league_counts

    async def post_friendly_report(self, channel: discord.TextChannel, report: dict) -> None:
        cfg = self._guild_cfg(channel.guild)
        league = self._record_friendly_stats(cfg, report)
        mid = str(report.get("match_id") or "")

        prefix = league if league != "Untagged" else "Friendly Match"
        recap_embed = self._build_recap_embed(
            channel.guild,
            cfg,
            report,
            prefix=prefix,
            footer_text=f"Nexus Royals FC · {prefix} ({len(report['players'])} Players) · Select league below to auto-post",
        )

        # Post 1: Clean mobile-readable Recap Card
        summary_msg = await channel.send(
            embed=recap_embed,
            allowed_mentions=discord.AllowedMentions.none(),
        )

        # Post 2: Full-width mobile-optimized HD Stats Image + 4+4+1 League Routing Buttons
        png = await asyncio.to_thread(render_friendly_report_sync, report, prefix)
        file_obj = discord.File(io.BytesIO(png), filename="match_stats.png")
        view = build_league_tag_view(
            mid,
            self._get_leagues(cfg),
            active_league=None if league == "Untagged" else league,
        )
        await channel.send(
            file=file_obj,
            view=view,
        )

        entry = cfg.get("match_log", {}).get(mid)
        if entry:
            entry["mgmt_summary_msg_id"] = summary_msg.id
        self._save_data()

    @commands.Cog.listener("on_interaction")
    async def on_league_tag_button(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return
        data = interaction.data or {}
        cid = str(data.get("custom_id") or "")
        if not cid.startswith("nrfc_ea_tag:"):
            return
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        if not interaction.user.guild_permissions.manage_messages:
            await interaction.response.send_message("Only management can tag & route match reports.", ephemeral=True)
            return

        parts = cid.split(":", 2)
        if len(parts) != 3:
            return
        _, match_id, chosen_league = parts

        await interaction.response.defer(ephemeral=True)

        cfg = self._guild_cfg(interaction.guild)
        match_log = cfg.setdefault("match_log", {})
        entry = match_log.get(match_id)

        if not entry:
            await interaction.followup.send("Could not find this match in the log (try re-pulling with `/ea pull`).", ephemeral=True)
            return

        entry["league"] = chosen_league
        target_cid = None if chosen_league == "Ignore" else self._get_route_channel_id(cfg, chosen_league)
        target_ch = interaction.guild.get_channel(target_cid) if target_cid else None

        # Delete any previous cross-posted messages if switching destination or ignoring
        prev_cid = entry.get("posted_channel_id")
        prev_mids = list(entry.get("posted_message_ids") or [])
        if entry.get("posted_message_id") and entry["posted_message_id"] not in prev_mids:
            prev_mids.append(entry["posted_message_id"])

        if prev_cid and prev_mids and (not target_ch or int(prev_cid) != target_ch.id):
            old_ch = interaction.guild.get_channel(int(prev_cid))
            if isinstance(old_ch, discord.TextChannel):
                for old_mid in prev_mids:
                    try:
                        old_msg = await old_ch.fetch_message(int(old_mid))
                        await old_msg.delete()
                    except Exception:
                        pass
            entry["posted_channel_id"] = None
            entry["posted_message_ids"] = []
            entry.pop("posted_message_id", None)

        posted_status = ""
        report = entry.get("report")
        if isinstance(target_ch, discord.TextChannel):
            already_there = entry.get("posted_channel_id") == target_ch.id and bool(entry.get("posted_message_ids"))
            if not already_there and report:
                try:
                    pub_embed = self._build_recap_embed(
                        interaction.guild,
                        cfg,
                        report,
                        prefix=chosen_league,
                        footer_text=f"Nexus Royals FC · {chosen_league} Match Report ({len(report['players'])} Players)",
                    )
                    m1 = await target_ch.send(
                        embed=pub_embed,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                    png = await asyncio.to_thread(render_friendly_report_sync, report, chosen_league)
                    file_obj = discord.File(io.BytesIO(png), filename="match_stats.png")
                    m2 = await target_ch.send(file=file_obj)

                    entry["posted_channel_id"] = target_ch.id
                    entry["posted_message_ids"] = [m1.id, m2.id]
                    posted_status = f"Auto-posted to #{target_ch.name}"
                except Exception as e:
                    posted_status = f"Auto-post failed ({e})"
            elif already_there:
                posted_status = f"Already posted in #{target_ch.name}"

        self._save_data()

        # Update buttons on the stats-sheet message
        label = "Ignored Match" if chosen_league == "Ignore" else chosen_league
        new_view = build_league_tag_view(match_id, self._get_leagues(cfg), active_league=chosen_league)
        if interaction.message:
            try:
                await interaction.message.edit(view=new_view)
            except Exception:
                pass

        # Update the paired recap embed in #management-team
        mgmt_summary_id = entry.get("mgmt_summary_msg_id")
        if mgmt_summary_id and report and isinstance(interaction.channel, discord.TextChannel):
            try:
                sum_msg = await interaction.channel.fetch_message(int(mgmt_summary_id))
                foot = f"Nexus Royals FC · {label} ({len(report['players'])} Players) · Tagged by {interaction.user.display_name}"
                if posted_status:
                    foot = f"{posted_status} · {foot}"
                updated_embed = self._build_recap_embed(
                    interaction.guild,
                    cfg,
                    report,
                    prefix=label,
                    footer_text=foot,
                )
                await sum_msg.edit(embed=updated_embed)
            except Exception:
                pass

        if chosen_league not in ("Ignore", "Scrim") and not target_ch:
            await interaction.followup.send(
                f"Tagged as **{chosen_league}** (no scoreboard channel linked yet). "
                f"Link one with `/ea route league:{chosen_league} channel:#your-channel`.",
                ephemeral=True,
            )
        elif posted_status:
            await interaction.followup.send(f"Tagged as **{chosen_league}** — {posted_status}.", ephemeral=True)

    @tasks.loop(seconds=45)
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

            if not cfg.get("seeded"):
                for m in matches:
                    mid = str(m.get("matchId") or "")
                    if mid and mid not in seen:
                        seen.append(mid)
                cfg["seeded"] = True
                self._save_data()
                continue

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

    def _build_attendance_embed(
        self,
        guild: discord.Guild,
        cfg: dict,
        league_filter: Optional[str] = None,
    ) -> Tuple[Optional[discord.Embed], Optional[str]]:
        players, matched_games, league_counts = self._aggregate_from_match_log(cfg, league_filter=league_filter)
        if not players:
            if league_filter:
                avail = ", ".join(f"`{k}` ({v})" for k, v in sorted(league_counts.items())) or "None yet"
                return None, (
                    f"No matches tagged **`{league_filter}`** yet. Click a league button on any match card first.\n"
                    f"Logged tags: {avail}"
                )
            return None, "No friendly matches logged yet. Run `/ea pull` to log recent matches."

        total_apps = sum(p["games"] for p in players) or 1
        lines: List[str] = []
        for idx, p in enumerate(players, 1):
            games = p["games"]
            days_cnt = len(p["days"])
            share_pct = (games / total_apps) * 100.0
            tag = self._resolve_discord_tag(guild, cfg, p["name"])

            stat_bits: List[str] = []
            if p["goals"] > 0:
                stat_bits.append(f"{p['goals']}G")
            if p["assists"] > 0:
                stat_bits.append(f"{p['assists']}A")
            if p["tackles"] > 0:
                stat_bits.append(f"{p['tackles']} TKL")
            if p["saves"] > 0:
                stat_bits.append(f"{p['saves']} SAV")
            stats_txt = f" ({' · '.join(stat_bits)})" if stat_bits else ""

            lines.append(
                f"`{idx:02d}.` {tag} — **{games}** gm (`{days_cnt}d`) · `{share_pct:.1f}%`{stats_txt}"
            )

        scope = league_filter.upper() if league_filter else "All Leagues"
        tag_summary = " · ".join(f"{k}: {v}" for k, v in sorted(league_counts.items()) if k != "Ignore")
        embed = discord.Embed(
            title=f"Nexus Royals FC · {scope} Attendance",
            description="\n".join(lines)[:4000],
            color=GOLD_COLOR,
        )
        embed.set_footer(
            text=f"{matched_games} Match(es) · {total_apps} Appearances · Tags: {tag_summary or 'None'}"
        )
        return embed, None

    # ==========================================================================
    # SLASH COMMANDS (/ea ...)
    # ==========================================================================
    @ea_group.command(name="pull", description="Pull the latest EA Friendly Match report(s) into #management-team now")
    @app_commands.describe(count="How many recent friendly matches to post (1–5, defaults to 1)")
    async def ea_pull(
        self,
        interaction: discord.Interaction,
        count: app_commands.Range[int, 1, 5] = 1,
    ):
        await interaction.response.defer(ephemeral=True)
        cfg = self._guild_cfg(interaction.guild)
        mgmt_ch = self._resolve_management_channel(interaction.guild, cfg) or interaction.channel
        club_id, note = await self.resolve_club_id(cfg)
        if not club_id:
            await interaction.followup.send(f"Could not resolve EA Club ID (`{note}`).", ephemeral=True)
            return
        plat = cfg.get("platform", DEFAULT_PLATFORM)
        endpoint = f"clubs/matches?platform={plat}&clubIds={club_id}&matchType=friendlyMatch&maxResultCount=5"
        matches, m_note = await self._ea_get_json(endpoint, cfg.get("proxy_base", ""))
        if not isinstance(matches, list):
            await interaction.followup.send(f"EA API request failed (`{m_note}`).", ephemeral=True)
            return
        if not matches:
            await interaction.followup.send(f"Connected (`{m_note}`), but 0 recent Friendly Matches cached.", ephemeral=True)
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
        await interaction.followup.send(
            f"Posted **{len(selected)}** Friendly Match report(s) in {mgmt_ch.mention}.",
            ephemeral=True,
        )

    @ea_group.command(name="route", description="View or set which scoreboard channel a league button auto-posts to")
    @app_commands.describe(
        league="League button name (leave blank to view all routes)",
        channel="Target Discord channel (leave blank to keep in #management-team only)",
    )
    @app_commands.choices(
        league=[
            app_commands.Choice(name="NACL Pro", value="NACL Pro"),
            app_commands.Choice(name="NACL Cas", value="NACL Cas"),
            app_commands.Choice(name="DPL", value="DPL"),
            app_commands.Choice(name="NAL", value="NAL"),
            app_commands.Choice(name="PCA", value="PCA"),
            app_commands.Choice(name="NAPC", value="NAPC"),
            app_commands.Choice(name="Tourney", value="Tourney"),
            app_commands.Choice(name="Scrim", value="Scrim"),
        ]
    )
    async def ea_route(
        self,
        interaction: discord.Interaction,
        league: Optional[app_commands.Choice[str]] = None,
        channel: Optional[discord.TextChannel] = None,
    ):
        cfg = self._guild_cfg(interaction.guild)
        routes = cfg.setdefault("league_routes", dict(DEFAULT_LEAGUE_ROUTES))

        if league is None:
            lines = []
            for lg in self._get_leagues(cfg):
                cid = self._get_route_channel_id(cfg, lg)
                ch = interaction.guild.get_channel(cid) if cid else None
                lines.append(f"• **{lg}** → {ch.mention if ch else '*#management-team only*'}")
            embed = discord.Embed(
                title="Nexus Royals FC · League Auto-Post Channels",
                description="\n".join(lines),
                color=GOLD_COLOR,
            )
            embed.set_footer(text="Use /ea route league:<League> channel:#channel to change any destination")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        routes[league.value] = channel.id if channel else None
        self._save_data()
        if channel:
            await interaction.response.send_message(
                f"Auto-post route saved: clicking **`{league.value}`** will automatically post the match report to {channel.mention}.",
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                f"Disabled auto-posting for **`{league.value}`** (it will stay in `#management-team` only).",
                ephemeral=True,
            )

    @ea_group.command(name="attendance", description="View season attendance & match appearances by league (private)")
    @app_commands.describe(
        league="Optional league filter (leave blank for all non-ignored matches)",
    )
    @app_commands.choices(
        league=[
            app_commands.Choice(name="All Leagues", value="ALL"),
            app_commands.Choice(name="NACL Pro", value="NACL Pro"),
            app_commands.Choice(name="NACL Cas", value="NACL Cas"),
            app_commands.Choice(name="DPL", value="DPL"),
            app_commands.Choice(name="NAL", value="NAL"),
            app_commands.Choice(name="PCA", value="PCA"),
            app_commands.Choice(name="NAPC", value="NAPC"),
            app_commands.Choice(name="Tourney", value="Tourney"),
            app_commands.Choice(name="Scrim", value="Scrim"),
        ]
    )
    async def ea_attendance(
        self,
        interaction: discord.Interaction,
        league: Optional[app_commands.Choice[str]] = None,
    ):
        cfg = self._guild_cfg(interaction.guild)
        lg_filter = None if (league is None or league.value == "ALL") else league.value
        embed, err = self._build_attendance_embed(interaction.guild, cfg, league_filter=lg_filter)
        if err:
            await interaction.response.send_message(err, ephemeral=True)
            return
        await interaction.response.send_message(
            embed=embed,
            allowed_mentions=discord.AllowedMentions.none(),
            ephemeral=True,
        )

    @ea_group.command(name="matches", description="List logged friendly matches filtered by league")
    @app_commands.describe(league="Optional league filter (e.g. NACL Pro, NACL Cas, DPL, NAL, PCA, NAPC, Tourney)")
    async def ea_matches(self, interaction: discord.Interaction, league: Optional[str] = None):
        cfg = self._guild_cfg(interaction.guild)
        match_log = cfg.get("match_log") or {}
        entries = sorted(match_log.values(), key=lambda x: int(x.get("timestamp", 0)), reverse=True)
        if league:
            entries = [e for e in entries if str(e.get("league", "")).lower() == league.strip().lower()]
        if not entries:
            await interaction.response.send_message(
                f"No logged matches found{f' for `{league}`' if league else ''}.",
                ephemeral=True,
            )
            return
        lines = []
        for e in entries[:15]:
            ts = int(e.get("timestamp", 0))
            lg = e.get("league") or "Untagged"
            og, opp = e.get("our_goals", 0), e.get("opp_goals", 0)
            res = "W" if og > opp else ("D" if og == opp else "L")
            lines.append(
                f"• **`{lg}`** · **{res} {og}–{opp}** vs **{e.get('opp_name', 'Opponent')}** "
                f"({len(e.get('players', []))}p) · <t:{ts}:d>"
            )
        embed = discord.Embed(
            title=f"Nexus Royals FC · Logged Matches{f' ({league.upper()})' if league else ''}",
            description="\n".join(lines),
            color=GOLD_COLOR,
        )
        embed.set_footer(text=f"Showing latest {min(len(entries), 15)} of {len(entries)} match(es)")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @ea_group.command(name="link", description="Link a player's EA gamertag to their Discord profile (non-pinging)")
    @app_commands.describe(ea_name="Exact EA gamertag shown on match reports", member="Discord member")
    async def ea_link(self, interaction: discord.Interaction, ea_name: str, member: discord.Member):
        cfg = self._guild_cfg(interaction.guild)
        links = cfg.setdefault("player_links", {})
        links[ea_name.strip().lower()] = member.id
        self._save_data()
        await interaction.response.send_message(
            f"Linked EA player **`{ea_name}`** → {member.mention} (displays without pinging).",
            allowed_mentions=discord.AllowedMentions.none(),
            ephemeral=True,
        )

    @ea_group.command(name="status", description="Check EA Pro Clubs connection, Club ID, and polling status")
    async def ea_status(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        cfg = self._guild_cfg(interaction.guild)
        club_id, note = await self.resolve_club_id(cfg)
        mgmt_ch = self._resolve_management_channel(interaction.guild, cfg)
        embed = discord.Embed(title="EA Pro Clubs · Friendly Match Tracker", color=GOLD_COLOR)
        embed.add_field(name="Club", value=f"{cfg.get('club_name')} (`{club_id}` · {note})", inline=True)
        embed.add_field(name="Platform", value=f"`{cfg.get('platform')}`", inline=True)
        embed.add_field(name="Inbox Channel", value=mgmt_ch.mention if mgmt_ch else "Not Found", inline=True)
        embed.add_field(name="Poll Speed", value="Every 45 seconds", inline=True)
        embed.add_field(name="Last Poll", value=self.last_poll_note, inline=True)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @ea_group.command(name="setup", description="Update EA Club ID/link or management inbox channel")
    async def ea_setup(
        self,
        interaction: discord.Interaction,
        club_link_or_id: Optional[str] = None,
        channel: Optional[discord.TextChannel] = None,
    ):
        cfg = self._guild_cfg(interaction.guild)
        if club_link_or_id:
            cid = self._extract_club_id_from_input(club_link_or_id)
            if cid:
                cfg["club_id"] = cid
        if channel:
            cfg["channel_id"] = channel.id
        self._save_data()
        mgmt_ch = self._resolve_management_channel(interaction.guild, cfg)
        await interaction.response.send_message(
            f"Saved EA config: Club ID **`{cfg['club_id']}`** (`{cfg['platform']}`) → {mgmt_ch.mention if mgmt_ch else 'management channel'}.",
            ephemeral=True,
        )

    @ea_group.command(name="reset_season", description="Reset logged matches for a specific league or the whole season")
    @app_commands.describe(league="Optional league name to clear (leave blank to reset all)")
    async def ea_reset_season(self, interaction: discord.Interaction, league: Optional[str] = None):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return
        cfg = self._guild_cfg(interaction.guild)
        if league:
            mlog = cfg.get("match_log") or {}
            before = len(mlog)
            cfg["match_log"] = {
                mid: e for mid, e in mlog.items()
                if str(e.get("league", "")).lower() != league.strip().lower()
            }
            removed = before - len(cfg["match_log"])
            self._save_data()
            await interaction.response.send_message(f"Cleared **{removed}** logged match(es) for **`{league}`**.", ephemeral=True)
        else:
            cfg["match_log"] = {}
            cfg["career_stats"] = {}
            cfg["recorded_stat_matches"] = []
            self._save_data()
            await interaction.response.send_message("Reset the full friendly match log and attendance ledger.", ephemeral=True)

    # ==========================================================================
    # PREFIX FALLBACK COMMANDS (!ea_...)
    # ==========================================================================
    @commands.command(name="sync_slash")
    @commands.has_permissions(administrator=True)
    async def sync_slash_cmd(self, ctx: commands.Context):
        self.bot.tree.copy_global_to(guild=ctx.guild)
        synced = await self.bot.tree.sync(guild=ctx.guild)
        names = ", ".join(f"`/{c.name}`" for c in synced)
        await ctx.send(f"Synced **{len(synced)}** slash command groups: {names}")

    @commands.command(name="ea_pull")
    @commands.has_permissions(manage_messages=True)
    async def prefix_ea_pull(self, ctx: commands.Context, count: int = 1):
        count = max(1, min(5, count))
        cfg = self._guild_cfg(ctx.guild)
        mgmt_ch = self._resolve_management_channel(ctx.guild, cfg) or ctx.channel
        club_id, note = await self.resolve_club_id(cfg)
        if not club_id:
            await ctx.send(f"Could not resolve EA Club ID (`{note}`).")
            return
        plat = cfg.get("platform", DEFAULT_PLATFORM)
        endpoint = f"clubs/matches?platform={plat}&clubIds={club_id}&matchType=friendlyMatch&maxResultCount=5"
        matches, m_note = await self._ea_get_json(endpoint, cfg.get("proxy_base", ""))
        if not isinstance(matches, list):
            await ctx.send(f"EA API request failed (`{m_note}`).")
            return
        if not matches:
            await ctx.send(f"Connected (`{m_note}`), but 0 recent Friendly Matches cached.")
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

    @commands.command(name="ea_attendance")
    @commands.has_permissions(manage_messages=True)
    async def prefix_ea_attendance(self, ctx: commands.Context, *args: str):
        cfg = self._guild_cfg(ctx.guild)
        league_filter = " ".join(a for a in args if a.strip().lower() != "all").strip() or None
        embed, err = self._build_attendance_embed(ctx.guild, cfg, league_filter=league_filter)
        if err:
            await ctx.send(err)
            return
        await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    @commands.command(name="ea_link")
    @commands.has_permissions(manage_messages=True)
    async def prefix_ea_link(self, ctx: commands.Context, ea_name: str, member: discord.Member):
        cfg = self._guild_cfg(ctx.guild)
        links = cfg.setdefault("player_links", {})
        links[ea_name.strip().lower()] = member.id
        self._save_data()
        await ctx.send(
            f"Linked EA player **`{ea_name}`** → {member.mention} (displays without pinging).",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.command(name="ea_status")
    @commands.has_permissions(manage_messages=True)
    async def prefix_ea_status(self, ctx: commands.Context):
        cfg = self._guild_cfg(ctx.guild)
        club_id, note = await self.resolve_club_id(cfg)
        mgmt_ch = self._resolve_management_channel(ctx.guild, cfg)
        await ctx.send(
            f"**EA Tracker:** `{cfg.get('club_name')}` (`{club_id}` · `{note}`) · "
            f"**Inbox:** {mgmt_ch.mention if mgmt_ch else 'Not Found'} · **Last Poll:** {self.last_poll_note}"
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(ProClubsCog(bot))
