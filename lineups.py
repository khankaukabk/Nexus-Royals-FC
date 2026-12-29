import asyncio
import io
import json
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks
from discord.http import Route
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ==============================================================================
# CONFIG & CONSTANTS
# ==============================================================================

DATA_FILE = Path("lineups_data.json")
FONTS_DIR = Path(".fonts")
CLUB_TZ = ZoneInfo("America/New_York")

DEFAULT_FORMATION = "3-5-2"
DEFAULT_TIME = "20:00"  # 8:00 PM EST/EDT
DEFAULT_MATCH_TYPE = "League"

MATCH_TYPES = [
    "League",
    "Cup / Tournament",
    "Playoffs",
    "Friendly",
    "Tryout",
]

FONT_URLS = {
    "Roboto-Bold.ttf": "https://github.com/googlefonts/roboto/raw/main/src/hinted/Roboto-Bold.ttf",
    "Roboto-Medium.ttf": "https://github.com/googlefonts/roboto/raw/main/src/hinted/Roboto-Medium.ttf",
}

# Full-bleed coordinates tuned for 1280x1180 canvas and 144px avatars
FORMATIONS: Dict[str, List[Tuple[str, float, float]]] = {
    "3-5-2": [
        ("LS", 0.30, 0.00),
        ("RS", 0.70, 0.00),
        ("CAM", 0.50, 0.24),
        ("LM", 0.00, 0.38),
        ("LDM", 0.31, 0.50),
        ("RDM", 0.69, 0.50),
        ("RM", 1.00, 0.38),
        ("LCB", 0.17, 0.73),
        ("CB", 0.50, 0.74),
        ("RCB", 0.83, 0.73),
        ("GK", 0.50, 1.00),
    ],
    "4-2-3-1": [
        ("ST", 0.50, 0.00),
        ("LAM", 0.12, 0.24),
        ("CAM", 0.50, 0.26),
        ("RAM", 0.88, 0.24),
        ("LDM", 0.31, 0.50),
        ("RDM", 0.69, 0.50),
        ("LB", 0.00, 0.72),
        ("LCB", 0.33, 0.74),
        ("RCB", 0.67, 0.74),
        ("RB", 1.00, 0.72),
        ("GK", 0.50, 1.00),
    ],
    "4-3-3": [
        ("LW", 0.12, 0.06),
        ("ST", 0.50, 0.00),
        ("RW", 0.88, 0.06),
        ("LCM", 0.23, 0.37),
        ("CDM", 0.50, 0.50),
        ("RCM", 0.77, 0.37),
        ("LB", 0.00, 0.72),
        ("LCB", 0.33, 0.74),
        ("RCB", 0.67, 0.74),
        ("RB", 1.00, 0.72),
        ("GK", 0.50, 1.00),
    ],
    "4-1-2-1-2": [
        ("LS", 0.30, 0.00),
        ("RS", 0.70, 0.00),
        ("CAM", 0.50, 0.24),
        ("LM", 0.08, 0.39),
        ("RM", 0.92, 0.39),
        ("CDM", 0.50, 0.51),
        ("LB", 0.00, 0.72),
        ("LCB", 0.33, 0.74),
        ("RCB", 0.67, 0.74),
        ("RB", 1.00, 0.72),
        ("GK", 0.50, 1.00),
    ],
    "4-4-2": [
        ("LS", 0.30, 0.02),
        ("RS", 0.70, 0.02),
        ("LM", 0.00, 0.38),
        ("LCM", 0.33, 0.46),
        ("RCM", 0.67, 0.46),
        ("RM", 1.00, 0.38),
        ("LB", 0.00, 0.72),
        ("LCB", 0.33, 0.74),
        ("RCB", 0.67, 0.74),
        ("RB", 1.00, 0.72),
        ("GK", 0.50, 1.00),
    ],
    "3-4-1-2": [
        ("LS", 0.30, 0.00),
        ("RS", 0.70, 0.00),
        ("CAM", 0.50, 0.24),
        ("LM", 0.00, 0.42),
        ("LCM", 0.33, 0.50),
        ("RCM", 0.67, 0.50),
        ("RM", 1.00, 0.42),
        ("LCB", 0.17, 0.73),
        ("CB", 0.50, 0.74),
        ("RCB", 0.83, 0.73),
        ("GK", 0.50, 1.00),
    ],
    "5-3-2": [
        ("LS", 0.30, 0.01),
        ("RS", 0.70, 0.01),
        ("LCM", 0.19, 0.38),
        ("CM", 0.50, 0.45),
        ("RCM", 0.81, 0.38),
        ("LWB", 0.00, 0.60),
        ("LCB", 0.23, 0.74),
        ("CB", 0.50, 0.75),
        ("RCB", 0.77, 0.74),
        ("RWB", 1.00, 0.60),
        ("GK", 0.50, 1.00),
    ],
}

# Stadium Palette
GOLD = (212, 175, 55)
GOLD_LIGHT = (248, 222, 132)
OBSIDIAN = (11, 14, 19)
TURF_DARK = (17, 88, 49)
TURF_LIGHT = (23, 106, 60)
LINE_WHITE = (242, 252, 245, 215)

STATUS_COLORS = {
    "pending": (218, 178, 52),     # Royal Gold
    "checked_in": (34, 204, 98),   # Bright Emerald
    "sub_out": (242, 70, 70),      # Bright Crimson
}

PILL_BG = {
    "pending": (13, 16, 22, 245),
    "checked_in": (8, 26, 17, 245),
    "sub_out": (30, 12, 14, 245),
}

POS_TEXT_COLOR = {
    "pending": (248, 220, 125, 255),
    "checked_in": (86, 236, 142, 255),
    "sub_out": (255, 166, 166, 255),
}


# ==============================================================================
# HELPERS: EST DATES/TIMES, MODAL PARSING & FONTS
# ==============================================================================

def build_day_option_dicts(selected_date: Optional[str] = None) -> List[dict]:
    now = datetime.now(CLUB_TZ)
    options: List[dict] = []
    for offset in range(14):
        dt = now + timedelta(days=offset)
        val = dt.strftime("%Y-%m-%d")
        weekday = dt.strftime("%A")
        short_date = dt.strftime("%b %d")
        if offset == 0:
            label = f"Today ({weekday}) — {short_date}"
        elif offset == 1:
            label = f"Tomorrow ({weekday}) — {short_date}"
        else:
            label = f"{weekday} — {short_date}"
        is_def = (val == selected_date) if selected_date else (offset == 0)
        options.append({"label": label, "value": val, "default": is_def})
    return options


def build_time_option_dicts(selected_time: str = DEFAULT_TIME) -> List[dict]:
    options: List[dict] = []
    for hour in range(12, 24):
        for minute in (0, 30):
            val = f"{hour:02d}:{minute:02d}"
            display_hour = hour - 12 if hour > 12 else 12
            label = f"{display_hour}:{minute:02d} PM EST"
            options.append({"label": label, "value": val, "default": (val == selected_time)})
    return options


def combine_to_timestamp(date_str: str, time_str: str) -> int:
    dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M").replace(tzinfo=CLUB_TZ)
    return int(dt.timestamp())


def extract_modal_values(components: list) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for item in components or []:
        if not isinstance(item, dict):
            continue
        inner = item.get("component")
        if isinstance(inner, dict):
            cid = inner.get("custom_id")
            if cid:
                if "value" in inner and inner["value"] is not None:
                    out[cid] = str(inner["value"])
                elif "values" in inner and inner["values"]:
                    out[cid] = str(inner["values"][0])
        if isinstance(item.get("components"), list):
            out.update(extract_modal_values(item["components"]))
        cid = item.get("custom_id")
        if cid:
            if "value" in item and item["value"] is not None:
                out[cid] = str(item["value"])
            elif "values" in item and item["values"]:
                out[cid] = str(item["values"][0])
    return out


async def ensure_fonts() -> None:
    FONTS_DIR.mkdir(exist_ok=True)
    missing = [name for name in FONT_URLS if not (FONTS_DIR / name).exists()]
    if not missing:
        return
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            for name in missing:
                async with session.get(FONT_URLS[name]) as resp:
                    if resp.status == 200:
                        (FONTS_DIR / name).write_bytes(await resp.read())
    except Exception:
        pass


def load_font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        FONTS_DIR / ("Roboto-Bold.ttf" if bold else "Roboto-Medium.ttf"),
        Path("/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf"),
    ]
    for path in candidates:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except Exception:
                continue
    return ImageFont.load_default()


# ==============================================================================
# MAX-ZOOM WIDE STADIUM PITCH RENDERER (1280x1180 — 144px AVATARS)
# ==============================================================================

def _truncate_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> str:
    if draw.textbbox((0, 0), text, font=font)[2] <= max_w:
        return text
    while len(text) > 2 and draw.textbbox((0, 0), text + "…", font=font)[2] > max_w:
        text = text[:-1]
    return text + "…"


def _make_circular_avatar(avatar_bytes: Optional[bytes], size: int, initials: str) -> Image.Image:
    ss = 3
    big = size * ss
    mask = Image.new("L", (big, big), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.ellipse((0, 0, big - 1, big - 1), fill=255)

    src = None
    if avatar_bytes:
        try:
            src = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            w, h = src.size
            side = min(w, h)
            src = src.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
            src = src.resize((big, big), Image.Resampling.LANCZOS)
        except Exception:
            src = None

    if src is None:
        src = Image.new("RGBA", (big, big), (24, 30, 40, 255))
        sdraw = ImageDraw.Draw(src)
        fnt = load_font(True, int(big * 0.36))
        bbox = sdraw.textbbox((0, 0), initials, font=fnt)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        sdraw.text(((big - tw) // 2, (big - th) // 2 - bbox[1]), initials, font=fnt, fill=GOLD_LIGHT)

    out = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    out.paste(src, (0, 0), mask)
    return out.resize((size, size), Image.Resampling.LANCZOS)


def _draw_status_badge(draw: ImageDraw.ImageDraw, bx: int, by: int, status: str) -> None:
    r = 19
    color = STATUS_COLORS.get(status, STATUS_COLORS["pending"])
    draw.ellipse((bx - r - 3, by - r - 3, bx + r + 3, by + r + 3), fill=(*OBSIDIAN, 255))
    draw.ellipse((bx - r, by - r, bx + r, by + r), fill=(*color, 255))

    if status == "checked_in":
        draw.line([(bx - 8, by + 1), (bx - 2, by + 7), (bx + 9, by - 6)], fill=(255, 255, 255, 255), width=4)
    elif status == "sub_out":
        draw.line([(bx, by - 8), (bx, by + 2)], fill=(255, 255, 255, 255), width=4)
        draw.ellipse((bx - 2, by + 6, bx + 2, by + 10), fill=(255, 255, 255, 255))
    else:
        draw.ellipse((bx - 5, by - 5, bx + 5, by + 5), fill=(*OBSIDIAN, 235))


def render_pitch_sync(
    formation: str,
    slots: Dict[str, dict],
    avatars: Dict[int, Optional[bytes]],
) -> bytes:
    # Slightly wider-than-tall aspect ratio unlocks Discord's full 550px standalone media width
    W, H = 1280, 1180
    MARGIN = 12

    img = Image.new("RGBA", (W, H), (*TURF_DARK, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    stripe_count = 12
    stripe_h = H / stripe_count
    for i in range(stripe_count):
        y0 = int(i * stripe_h)
        y1 = int((i + 1) * stripe_h) + 1
        color = TURF_DARK if i % 2 == 0 else TURF_LIGHT
        draw.rectangle((0, y0, W, y1), fill=(*color, 255))

    # Supersampled 2x pitch lines
    S = 2
    lines_layer = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lines_layer, "RGBA")

    px0 = MARGIN * S
    py0 = MARGIN * S
    px1 = (W - MARGIN) * S
    py1 = (H - MARGIN) * S
    pw = px1 - px0
    ph = py1 - py0
    cx = (px0 + px1) // 2
    cy = (py0 + py1) // 2
    lw = 4 * S

    ld.rectangle((px0, py0, px1, py1), outline=LINE_WHITE, width=lw)
    ld.line((px0, cy, px1, cy), fill=LINE_WHITE, width=lw)

    cr = int(pw * 0.135)
    ld.ellipse((cx - cr, cy - cr, cx + cr, cy + cr), outline=LINE_WHITE, width=lw)
    cr_gold = cr - 12 * S
    ld.ellipse((cx - cr_gold, cy - cr_gold, cx + cr_gold, cy + cr_gold), outline=(*GOLD, 85), width=2 * S)
    ld.ellipse((cx - 6 * S, cy - 6 * S, cx + 6 * S, cy + 6 * S), fill=LINE_WHITE)

    pen_w = int(pw * 0.54)
    pen_h = int(ph * 0.15)
    six_w = int(pw * 0.26)
    six_h = int(ph * 0.058)
    arc_r = int(pw * 0.105)

    # Top box
    ld.rectangle((cx - pen_w // 2, py0, cx + pen_w // 2, py0 + pen_h), outline=LINE_WHITE, width=lw)
    ld.rectangle((cx - six_w // 2, py0, cx + six_w // 2, py0 + six_h), outline=LINE_WHITE, width=lw)
    spot_top = py0 + int(ph * 0.108)
    ld.ellipse((cx - 5 * S, spot_top - 5 * S, cx + 5 * S, spot_top + 5 * S), fill=LINE_WHITE)
    ld.arc((cx - arc_r, spot_top - arc_r, cx + arc_r, spot_top + arc_r), start=36, end=144, fill=LINE_WHITE, width=lw)

    # Bottom box
    ld.rectangle((cx - pen_w // 2, py1 - pen_h, cx + pen_w // 2, py1), outline=LINE_WHITE, width=lw)
    ld.rectangle((cx - six_w // 2, py1 - six_h, cx + six_w // 2, py1), outline=LINE_WHITE, width=lw)
    spot_bot = py1 - int(ph * 0.108)
    ld.ellipse((cx - 5 * S, spot_bot - 5 * S, cx + 5 * S, spot_bot + 5 * S), fill=LINE_WHITE)
    ld.arc((cx - arc_r, spot_bot - arc_r, cx + arc_r, spot_bot + arc_r), start=216, end=324, fill=LINE_WHITE, width=lw)

    # Corner arcs
    ca = 28 * S
    ld.arc((px0 - ca, py0 - ca, px0 + ca, py0 + ca), start=0, end=90, fill=LINE_WHITE, width=lw)
    ld.arc((px1 - ca, py0 - ca, px1 + ca, py0 + ca), start=90, end=180, fill=LINE_WHITE, width=lw)
    ld.arc((px0 - ca, py1 - ca, px0 + ca, py1 + ca), start=270, end=360, fill=LINE_WHITE, width=lw)
    ld.arc((px1 - ca, py1 - ca, px1 + ca, py1 + ca), start=180, end=270, fill=LINE_WHITE, width=lw)

    img = Image.alpha_composite(img, lines_layer.resize((W, H), Image.Resampling.LANCZOS))
    draw = ImageDraw.Draw(img, "RGBA")

    f_name = load_font(True, 26)
    f_pos = load_font(True, 19)
    f_blank = load_font(True, 30)

    coords = FORMATIONS.get(formation, FORMATIONS[DEFAULT_FORMATION])
    area_x0 = 128
    area_w = W - 256   # 1024px span
    area_y0 = 100
    area_h = 928       # cy from 100 to 1028

    AVATAR_SIZE = 144
    RING_PAD = 7

    shadow_size = AVATAR_SIZE + 50
    base_shadow = Image.new("RGBA", (shadow_size, shadow_size), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(base_shadow, "RGBA")
    sdraw.ellipse((14, 18, shadow_size - 14, shadow_size - 10), fill=(0, 0, 0, 180))
    base_shadow = base_shadow.filter(ImageFilter.GaussianBlur(8))

    for pos, nx, ny in coords:
        cx_p = int(area_x0 + nx * area_w)
        cy_p = int(area_y0 + ny * area_h)
        slot = slots.get(pos)

        if not slot or not slot.get("user_id"):
            r = 60
            draw.ellipse(
                (cx_p - r, cy_p - r, cx_p + r, cy_p + r),
                fill=(10, 20, 15, 175),
                outline=(255, 255, 255, 155),
                width=3,
            )
            bb = draw.textbbox((0, 0), pos, font=f_blank)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            draw.text((cx_p - tw // 2, cy_p - th // 2 - bb[1]), pos, font=f_blank, fill=(238, 248, 241, 240))
            continue

        uid = int(slot["user_id"])
        name = slot.get("name", "Player")
        status = slot.get("status", "pending")
        ring_color = STATUS_COLORS.get(status, STATUS_COLORS["pending"])

        img.alpha_composite(base_shadow, (cx_p - shadow_size // 2, cy_p - shadow_size // 2))
        draw = ImageDraw.Draw(img, "RGBA")

        rr = AVATAR_SIZE // 2 + RING_PAD
        draw.ellipse((cx_p - rr - 3, cy_p - rr - 3, cx_p + rr + 3, cy_p + rr + 3), fill=(*OBSIDIAN, 240))
        draw.ellipse((cx_p - rr, cy_p - rr, cx_p + rr, cy_p + rr), fill=(*ring_color, 255))

        initials = "".join(part[0] for part in name.split()[:2]).upper() or "NR"
        av_img = _make_circular_avatar(avatars.get(uid), AVATAR_SIZE, initials)
        img.alpha_composite(av_img, (cx_p - AVATAR_SIZE // 2, cy_p - AVATAR_SIZE // 2))
        draw = ImageDraw.Draw(img, "RGBA")

        _draw_status_badge(draw, cx_p + 53, cy_p + 53, status)

        display_name = _truncate_text(draw, name, f_name, 196)
        sub_label = f"{pos} • SUB OUT" if status == "sub_out" else pos
        sub_color = POS_TEXT_COLOR.get(status, POS_TEXT_COLOR["pending"])
        pill_fill = PILL_BG.get(status, PILL_BG["pending"])

        nb = draw.textbbox((0, 0), display_name, font=f_name)
        sb = draw.textbbox((0, 0), sub_label, font=f_pos)
        pill_w = min(224, max(max(nb[2] - nb[0], sb[2] - sb[0]) + 28, 128))
        pill_h = 58
        px = cx_p - pill_w // 2
        py = cy_p + AVATAR_SIZE // 2 + 6

        draw.rounded_rectangle(
            (px, py, px + pill_w, py + pill_h),
            radius=14,
            fill=pill_fill,
            outline=(*ring_color, 225),
            width=2,
        )
        draw.text((cx_p - (nb[2] - nb[0]) // 2, py + 6 - nb[1]), display_name, font=f_name, fill=(252, 253, 255, 255))
        draw.text((cx_p - (sb[2] - sb[0]) // 2, py + 34 - sb[1]), sub_label, font=f_pos, fill=sub_color)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", compress_level=6)
    return buf.getvalue()


# ==============================================================================
# PUBLIC TEAM SHEET VIEW (COMPACT MOBILE LABELS)
# ==============================================================================

class LineupPublicView(discord.ui.View):
    def __init__(self, cog: "LineupsCog"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Check In", style=discord.ButtonStyle.success, custom_id="nrfc_lineup:checkin")
    async def check_in_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_public_action(interaction, "check_in")

    @discord.ui.button(label="Sub Out", style=discord.ButtonStyle.danger, custom_id="nrfc_lineup:subout")
    async def sub_out_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_public_action(interaction, "sub_out")

    @discord.ui.button(label="Ready to Sub", style=discord.ButtonStyle.primary, custom_id="nrfc_lineup:subin")
    async def sub_in_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_public_action(interaction, "sub_in")


def build_dm_action_view(lineup_id: str, jump_url: Optional[str], include_actions: bool = True) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    if include_actions:
        view.add_item(
            discord.ui.Button(
                label="Check In",
                style=discord.ButtonStyle.success,
                custom_id=f"nrfc_dm:check_in:{lineup_id}",
            )
        )
        view.add_item(
            discord.ui.Button(
                label="Sub Out",
                style=discord.ButtonStyle.danger,
                custom_id=f"nrfc_dm:sub_out:{lineup_id}",
            )
        )
    if jump_url:
        view.add_item(
            discord.ui.Button(
                label="Team Sheet",
                style=discord.ButtonStyle.link,
                url=jump_url,
            )
        )
    return view


# ==============================================================================
# SQUAD BUILDER (STAFF EPHEMERAL PANEL)
# ==============================================================================

class LineupBuilderView(discord.ui.View):
    def __init__(self, cog: "LineupsCog", lineup_id: str, selected_pos: Optional[str] = None):
        super().__init__(timeout=900)
        self.cog = cog
        self.lineup_id = lineup_id
        data = self.cog.lineups[lineup_id]
        positions = [p[0] for p in FORMATIONS[data["formation"]]]
        if selected_pos in positions:
            self.selected_pos = selected_pos
        else:
            self.selected_pos = next((p for p in positions if not data["slots"].get(p)), positions[0])
        self._build_items()

    def build_header_and_embed(self) -> Tuple[str, discord.Embed]:
        data = self.cog.lineups[self.lineup_id]
        positions = [p[0] for p in FORMATIONS[data["formation"]]]
        filled = sum(1 for p in positions if data["slots"].get(p))
        posted = data.get("messages", [])
        channels_txt = ", ".join(f"<#{m['channel_id']}>" for m in posted) if posted else "Draft (not posted yet)"

        header = (
            f"## Squad Builder · {data['title']}\n"
            f"<t:{data['kickoff_ts']}:F> (<t:{data['kickoff_ts']}:R>)\n"
            f"Formation: **{data['formation']}**  ·  **{data.get('match_type', DEFAULT_MATCH_TYPE)}**  ·  XI: **{filled}/11**"
        )
        embed = discord.Embed(
            description=(
                f"**Posted In:** {channels_txt}\n"
                f"**Editing Slot:** `{self.selected_pos}` *(auto-advances as you pick)*"
            ),
            color=0xD4AF37,
        )
        return header, embed

    def _build_items(self) -> None:
        self.clear_items()
        data = self.cog.lineups[self.lineup_id]
        positions = [p[0] for p in FORMATIONS[data["formation"]]]

        # Row 0: Position Dropdown
        pos_opts = []
        for p in positions:
            slot = data["slots"].get(p)
            if slot:
                tag = {"checked_in": "Checked In", "sub_out": "Sub Out"}.get(slot.get("status"), "Pending")
                label = f"{p} — {slot['name']} ({tag})"[:100]
            else:
                label = f"{p} — Open"
            pos_opts.append(discord.SelectOption(label=label, value=p, default=(p == self.selected_pos)))

        pos_sel = discord.ui.Select(placeholder="Select Position Slot", options=pos_opts, row=0)
        pos_sel.callback = self._on_pos
        self.add_item(pos_sel)

        # Row 1: Searchable Discord Member Picker
        user_sel = discord.ui.UserSelect(
            placeholder=f"Assign Player to {self.selected_pos}...",
            min_values=1,
            max_values=1,
            row=1,
        )
        user_sel.callback = self._on_assign_user
        self.add_item(user_sel)

        # Row 2: Multi-Channel Post Dropdown
        ch_sel = discord.ui.ChannelSelect(
            placeholder="Post to Multiple Channels (Auto-DMs Squad)...",
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
            min_values=1,
            max_values=10,
            row=2,
        )
        ch_sel.callback = self._on_post_channels
        self.add_item(ch_sel)

        # Row 3: Primary Action Row
        btn_post_here = discord.ui.Button(label="Post Here", style=discord.ButtonStyle.primary, row=3)
        btn_post_here.callback = self._on_post_here
        self.add_item(btn_post_here)

        btn_dm = discord.ui.Button(label="Re-DM Squad", style=discord.ButtonStyle.success, row=3)
        btn_dm.callback = self._on_dm_squad
        self.add_item(btn_dm)

        btn_edit = discord.ui.Button(label="Edit Match", style=discord.ButtonStyle.secondary, row=3)
        btn_edit.callback = self._on_edit_details
        self.add_item(btn_edit)

        # Row 4: Secondary Action Row
        btn_remove = discord.ui.Button(label=f"Clear {self.selected_pos}", style=discord.ButtonStyle.danger, row=4)
        btn_remove.callback = self._on_remove
        self.add_item(btn_remove)

        btn_clear = discord.ui.Button(label="Clear XI", style=discord.ButtonStyle.secondary, row=4)
        btn_clear.callback = self._on_clear_all
        self.add_item(btn_clear)

        btn_done = discord.ui.Button(label="Done", style=discord.ButtonStyle.secondary, row=4)
        btn_done.callback = self._on_done
        self.add_item(btn_done)

    def _advance_to_next_open(self) -> None:
        data = self.cog.lineups[self.lineup_id]
        positions = [p[0] for p in FORMATIONS[data["formation"]]]
        for p in positions:
            if not data["slots"].get(p):
                self.selected_pos = p
                return

    async def _refresh_builder(self, interaction: discord.Interaction, regenerate_img: bool = True):
        self._build_items()
        header, embed = self.build_header_and_embed()
        if regenerate_img:
            png_bytes = await self.cog.render_lineup_png(self.lineup_id)
            file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
            await interaction.edit_original_response(content=header, embed=embed, attachments=[file], view=self)
        else:
            await interaction.response.edit_message(content=header, embed=embed, view=self)

    async def _on_pos(self, interaction: discord.Interaction):
        self.selected_pos = interaction.data["values"][0]
        await self._refresh_builder(interaction, regenerate_img=False)

    async def _on_assign_user(self, interaction: discord.Interaction):
        await interaction.response.defer()
        uid = int(interaction.data["values"][0])
        member = interaction.guild.get_member(uid) or await self.cog.bot.fetch_user(uid)
        display_name = member.display_name if isinstance(member, discord.Member) else member.name

        data = self.cog.lineups[self.lineup_id]
        notified = data.setdefault("notified_uids", [])

        # If replacing a different player in this slot, clear old player's notified flag
        prev_slot = data["slots"].get(self.selected_pos)
        if prev_slot and int(prev_slot["user_id"]) != uid and int(prev_slot["user_id"]) in notified:
            notified.remove(int(prev_slot["user_id"]))

        for pos_key, slot in list(data["slots"].items()):
            if slot and int(slot["user_id"]) == uid:
                del data["slots"][pos_key]
        if uid in data["sub_in"]:
            data["sub_in"].remove(uid)

        data["slots"][self.selected_pos] = {
            "user_id": uid,
            "name": display_name,
            "status": "pending",
        }
        self.cog.save_data()
        self._advance_to_next_open()
        await self.cog.refresh_all_channel_messages(self.lineup_id)
        await self._refresh_builder(interaction, regenerate_img=True)

        # If lineup is already live in a channel, immediately DM the newly added starter!
        if data.get("messages") and uid not in notified:
            sent, failed = await self.cog.send_squad_dms(self.lineup_id, mode="callup", only_unnotified=True)
            if failed:
                await interaction.followup.send(
                    f"Could not DM <@{uid}> (their Discord DMs are disabled).",
                    ephemeral=True,
                )

    async def _on_post_channels(self, interaction: discord.Interaction):
        await interaction.response.defer()
        channel_ids = [int(cid) for cid in interaction.data["values"]]
        posted_now, skipped = await self.cog.post_to_channels(self.lineup_id, channel_ids)

        # Immediately auto-DM any starters not yet notified
        sent, failed = await self.cog.send_squad_dms(self.lineup_id, mode="callup", only_unnotified=True)
        await self._refresh_builder(interaction, regenerate_img=True)

        notes = []
        if posted_now:
            notes.append("Posted to: " + ", ".join(f"<#{cid}>" for cid in posted_now))
        if skipped:
            notes.append("Already posted / skipped: " + ", ".join(f"<#{cid}>" for cid in skipped))
        if sent > 0:
            notes.append(f"Sent check-in DMs to **{sent}** starter(s).")
        if failed:
            notes.append("Could not DM (DMs disabled): " + ", ".join(f"<@{uid}>" for uid in failed))
        if notes:
            await interaction.followup.send("\n".join(notes), ephemeral=True)

    async def _on_post_here(self, interaction: discord.Interaction):
        await interaction.response.defer()
        if not interaction.channel_id:
            return
        posted_now, _ = await self.cog.post_to_channels(self.lineup_id, [interaction.channel_id])

        # Immediately auto-DM any starters not yet notified
        sent, failed = await self.cog.send_squad_dms(self.lineup_id, mode="callup", only_unnotified=True)
        await self._refresh_builder(interaction, regenerate_img=True)

        notes = []
        if posted_now:
            notes.append(f"Posted team sheet in <#{interaction.channel_id}>.")
        else:
            notes.append("Updated existing team sheet in this channel.")
        if sent > 0:
            notes.append(f"Sent check-in DMs to **{sent}** starter(s).")
        if failed:
            notes.append("Could not DM (DMs disabled): " + ", ".join(f"<@{uid}>" for uid in failed))
        await interaction.followup.send("\n".join(notes), ephemeral=True)

    async def _on_remove(self, interaction: discord.Interaction):
        await interaction.response.defer()
        data = self.cog.lineups[self.lineup_id]
        removed = data["slots"].pop(self.selected_pos, None)
        if removed and int(removed["user_id"]) in data.get("notified_uids", []):
            data["notified_uids"].remove(int(removed["user_id"]))
        self.cog.save_data()
        await self.cog.refresh_all_channel_messages(self.lineup_id)
        await self._refresh_builder(interaction, regenerate_img=True)

    async def _on_clear_all(self, interaction: discord.Interaction):
        await interaction.response.defer()
        data = self.cog.lineups[self.lineup_id]
        data["slots"] = {}
        data["notified_uids"] = []
        self.selected_pos = FORMATIONS[data["formation"]][0][0]
        self.cog.save_data()
        await self.cog.refresh_all_channel_messages(self.lineup_id)
        await self._refresh_builder(interaction, regenerate_img=True)

    async def _on_edit_details(self, interaction: discord.Interaction):
        await self.cog.open_details_modal(interaction, lineup_id=self.lineup_id)

    async def _on_dm_squad(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        sent, failed = await self.cog.send_squad_dms(self.lineup_id, mode="callup", only_unnotified=False)
        total = sent + len(failed)
        if total == 0:
            await interaction.followup.send("Assign at least one player before sending squad DMs.", ephemeral=True)
            return
        report = f"Squad call-up DMs sent: **{sent}/{total}**."
        if failed:
            report += "\nCould not DM (DMs disabled): " + ", ".join(f"<@{uid}>" for uid in failed)
        await interaction.followup.send(report, ephemeral=True)

    async def _on_done(self, interaction: discord.Interaction):
        await interaction.response.edit_message(
            content="Squad Builder closed. Run `/edit lineup` (or right-click / long-press a sheet -> **Apps** -> **Edit Team Sheet**) anytime.",
            embed=None,
            attachments=[],
            view=None,
        )


# ==============================================================================
# MAIN LINEUPS COG (/create lineup, /edit lineup, /remind lineup)
# ==============================================================================

class LineupsCog(commands.Cog):
    create_group = app_commands.Group(
        name="create",
        description="Create Nexus Royals FC team sheets",
        default_permissions=discord.Permissions(manage_messages=True),
    )
    edit_group = app_commands.Group(
        name="edit",
        description="Edit Nexus Royals FC team sheets",
        default_permissions=discord.Permissions(manage_messages=True),
    )
    remind_group = app_commands.Group(
        name="remind",
        description="Send Nexus Royals FC lineup reminders",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.lineups: Dict[str, dict] = {}
        self._avatar_cache: Dict[str, bytes] = {}
        self.load_data()

        self.bot.add_view(LineupPublicView(self))

        self.ctx_menu = app_commands.ContextMenu(
            name="Edit Team Sheet",
            callback=self.edit_context_menu,
        )
        self.ctx_menu.default_permissions = discord.Permissions(manage_messages=True)
        self.bot.tree.add_command(self.ctx_menu)

        self.reminder_loop.start()

    async def cog_load(self) -> None:
        await ensure_fonts()

    def cog_unload(self) -> None:
        self.reminder_loop.cancel()
        self.bot.tree.remove_command(self.ctx_menu.name, type=self.ctx_menu.type)

    # --- Persistence ---
    def load_data(self) -> None:
        if DATA_FILE.exists():
            try:
                self.lineups = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            except Exception:
                self.lineups = {}

    def save_data(self) -> None:
        DATA_FILE.write_text(json.dumps(self.lineups, indent=2), encoding="utf-8")

    # --- Native Modal Form ---
    async def open_details_modal(self, interaction: discord.Interaction, lineup_id: Optional[str] = None) -> None:
        is_edit = lineup_id is not None and lineup_id in self.lineups
        if is_edit:
            data = self.lineups[lineup_id]
            cur_title = data["title"]
            cur_type = data.get("match_type", DEFAULT_MATCH_TYPE)
            cur_form = data["formation"]
            dt = datetime.fromtimestamp(data["kickoff_ts"], tz=CLUB_TZ)
            cur_date = dt.strftime("%Y-%m-%d")
            snapped_h = max(12, min(23, dt.hour))
            snapped_m = 30 if dt.minute >= 30 else 0
            cur_time = f"{snapped_h:02d}:{snapped_m:02d}"
            custom_id = f"nrfc_modal:edit:{lineup_id}"
            modal_title = "Edit Match Details"
        else:
            cur_title = ""
            cur_type = DEFAULT_MATCH_TYPE
            cur_form = DEFAULT_FORMATION
            cur_date = datetime.now(CLUB_TZ).strftime("%Y-%m-%d")
            cur_time = DEFAULT_TIME
            custom_id = "nrfc_modal:create"
            modal_title = "Create Team Sheet"

        title_comp = {
            "type": 4,
            "custom_id": "title",
            "style": 1,
            "placeholder": "e.g. DPL/UFL Night",
            "required": True,
            "max_length": 60,
        }
        if cur_title:
            title_comp["value"] = cur_title

        payload = {
            "type": 9,
            "data": {
                "custom_id": custom_id,
                "title": modal_title,
                "components": [
                    {"type": 18, "label": "Match Title", "component": title_comp},
                    {
                        "type": 18,
                        "label": "Match Type",
                        "component": {
                            "type": 3,
                            "custom_id": "match_type",
                            "placeholder": "Select Match Type",
                            "options": [
                                {"label": mt, "value": mt, "default": (mt == cur_type)}
                                for mt in MATCH_TYPES
                            ],
                        },
                    },
                    {
                        "type": 18,
                        "label": "Formation",
                        "component": {
                            "type": 3,
                            "custom_id": "formation",
                            "placeholder": "Select Formation",
                            "options": [
                                {"label": f, "value": f, "default": (f == cur_form)}
                                for f in FORMATIONS.keys()
                            ],
                        },
                    },
                    {
                        "type": 18,
                        "label": "Match Day (America EST)",
                        "component": {
                            "type": 3,
                            "custom_id": "match_day",
                            "placeholder": "Select Match Day",
                            "options": build_day_option_dicts(cur_date),
                        },
                    },
                    {
                        "type": 18,
                        "label": "Kickoff Time (America EST)",
                        "component": {
                            "type": 3,
                            "custom_id": "kickoff_time",
                            "placeholder": "Select Kickoff Time",
                            "options": build_time_option_dicts(cur_time),
                        },
                    },
                ],
            },
        }

        route = Route(
            "POST",
            "/interactions/{interaction_id}/{interaction_token}/callback",
            interaction_id=interaction.id,
            interaction_token=interaction.token,
        )
        await self.bot.http.request(route, json=payload)

    # --- Data Helpers ---
    def create_draft_lineup(
        self,
        guild_id: int,
        title: str,
        match_type: str,
        formation: str,
        kickoff_ts: int,
    ) -> str:
        lineup_id = uuid.uuid4().hex[:10]
        self.lineups[lineup_id] = {
            "guild_id": guild_id,
            "title": title,
            "match_type": match_type,
            "formation": formation,
            "kickoff_ts": kickoff_ts,
            "created_at": int(time.time()),
            "messages": [],
            "slots": {},
            "sub_in": [],
            "notified_uids": [],
            "reminded_3h": False,
            "reminded_kickoff": False,
        }
        self.save_data()
        return lineup_id

    def apply_formation_change(self, data: dict, new_form: str) -> None:
        old_slots = data["slots"]
        new_positions = [p[0] for p in FORMATIONS[new_form]]
        new_slots: Dict[str, dict] = {}
        leftovers: List[dict] = []

        for pos, slot in old_slots.items():
            if pos in new_positions:
                new_slots[pos] = slot
            else:
                leftovers.append(slot)

        for pos in new_positions:
            if pos not in new_slots and leftovers:
                new_slots[pos] = leftovers.pop(0)

        data["formation"] = new_form
        data["slots"] = new_slots

    def find_lineup_by_message(self, message_id: int) -> Optional[str]:
        for lid, data in self.lineups.items():
            for m in data.get("messages", []):
                if int(m["message_id"]) == message_id:
                    return lid
        return None

    def get_primary_jump_url(self, data: dict) -> Optional[str]:
        msgs = data.get("messages", [])
        if not msgs:
            return None
        first = msgs[0]
        return f"https://discord.com/channels/{data['guild_id']}/{first['channel_id']}/{first['message_id']}"

    def latest_lineup_id(self, guild_id: int, channel_id: Optional[int] = None) -> Optional[str]:
        in_channel = []
        in_guild = []
        for lid, data in self.lineups.items():
            if data.get("guild_id") != guild_id:
                continue
            created = data.get("created_at", 0)
            in_guild.append((created, lid))
            if channel_id and any(int(m["channel_id"]) == channel_id for m in data.get("messages", [])):
                in_channel.append((created, lid))
        if in_channel:
            in_channel.sort(reverse=True)
            return in_channel[0][1]
        if in_guild:
            in_guild.sort(reverse=True)
            return in_guild[0][1]
        return None

    # --- Rendering & Cached Avatars ---
    async def fetch_avatars(self, guild: Optional[discord.Guild], slots: Dict[str, dict]) -> Dict[int, Optional[bytes]]:
        avatars: Dict[int, Optional[bytes]] = {}
        to_download: Dict[int, str] = {}

        for slot in slots.values():
            if not slot or not slot.get("user_id"):
                continue
            uid = int(slot["user_id"])
            member = guild.get_member(uid) if guild else None
            if member is None:
                try:
                    member = await self.bot.fetch_user(uid)
                except Exception:
                    member = None
            if member and member.display_avatar:
                url = member.display_avatar.with_size(256).url
                if url in self._avatar_cache:
                    avatars[uid] = self._avatar_cache[url]
                else:
                    to_download[uid] = url

        if to_download:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
                async def _get(uid: int, url: str):
                    try:
                        async with session.get(url) as resp:
                            if resp.status == 200:
                                raw = await resp.read()
                                if len(self._avatar_cache) > 200:
                                    self._avatar_cache.clear()
                                self._avatar_cache[url] = raw
                                avatars[uid] = raw
                    except Exception:
                        avatars[uid] = None

                await asyncio.gather(*(_get(u, url) for u, url in to_download.items()))
        return avatars

    async def render_lineup_png(self, lineup_id: str) -> bytes:
        data = self.lineups[lineup_id]
        guild = self.bot.get_guild(data["guild_id"])
        avatars = await self.fetch_avatars(guild, data["slots"])
        return await asyncio.to_thread(
            render_pitch_sync,
            data["formation"],
            data["slots"],
            avatars,
        )

    # --- Full-Size Public Layout: [Top Content] -> [Standalone 550px+ Pitch Attachment] -> [Bottom Embed] ---
    def build_public_content_and_embed(self, data: dict) -> Tuple[str, discord.Embed]:
        slots = data["slots"]
        mtype = data.get("match_type", DEFAULT_MATCH_TYPE)
        checked = sum(1 for s in slots.values() if s and s.get("status") == "checked_in")
        assigned = len(slots)

        top_content = (
            f"## Lineup · {data['title']}\n"
            f"<t:{data['kickoff_ts']}:F> (<t:{data['kickoff_ts']}:R>)\n"
            f"Formation: **{data['formation']}**  ·  **{mtype}**"
        )

        sub_out = [f"**{pos}** (<@{s['user_id']}>)" for pos, s in slots.items() if s and s.get("status") == "sub_out"]
        sub_in_ids = data.get("sub_in", [])
        sub_in_txt = ", ".join(f"<@{uid}>" for uid in sub_in_ids) if sub_in_ids else "None yet"

        lines = [f"**Checked In:** `{checked}/{assigned}`"]
        if sub_out:
            lines.append(f"**Sub Out Requested:** {', '.join(sub_out)}")
        lines.append(f"**Ready to Sub In:** {sub_in_txt}")

        bottom_embed = discord.Embed(
            description="\n".join(lines),
            color=0xD4AF37,
        )
        bottom_embed.set_footer(text="Gold = Pending  •  Green = Checked In  •  Red = Sub Out")
        return top_content, bottom_embed

    # --- Multi-Channel Posting & Live Sync ---
    async def post_to_channels(self, lineup_id: str, channel_ids: List[int]) -> Tuple[List[int], List[int]]:
        data = self.lineups[lineup_id]
        existing_cids = {int(m["channel_id"]) for m in data.get("messages", [])}
        png_bytes = await self.render_lineup_png(lineup_id)
        top_content, bottom_embed = self.build_public_content_and_embed(data)

        posted_now: List[int] = []
        skipped: List[int] = []

        for cid in channel_ids:
            if cid in existing_cids:
                skipped.append(cid)
                continue
            channel = self.bot.get_channel(cid)
            if channel is None:
                try:
                    channel = await self.bot.fetch_channel(cid)
                except Exception:
                    skipped.append(cid)
                    continue
            try:
                file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                msg = await channel.send(
                    content=top_content,
                    file=file,
                    embed=bottom_embed,
                    view=LineupPublicView(self),
                )
                data["messages"].append({"channel_id": cid, "message_id": msg.id})
                posted_now.append(cid)
            except Exception:
                skipped.append(cid)

        if posted_now:
            self.save_data()
        return posted_now, skipped

    async def refresh_all_channel_messages(self, lineup_id: str) -> None:
        data = self.lineups.get(lineup_id)
        if not data or not data.get("messages"):
            return

        png_bytes = await self.render_lineup_png(lineup_id)
        top_content, bottom_embed = self.build_public_content_and_embed(data)
        valid_msgs = []

        for m in data["messages"]:
            channel = self.bot.get_channel(int(m["channel_id"]))
            if not channel:
                valid_msgs.append(m)
                continue
            try:
                msg = await channel.fetch_message(int(m["message_id"]))
                file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                await msg.edit(
                    content=top_content,
                    embeds=[bottom_embed],
                    attachments=[file],
                    view=LineupPublicView(self),
                )
                valid_msgs.append(m)
            except discord.NotFound:
                continue
            except Exception:
                valid_msgs.append(m)

        if len(valid_msgs) != len(data["messages"]):
            data["messages"] = valid_msgs
            self.save_data()

    # --- Direct Messages (Top Header -> Full-Size Standalone Pitch -> Action Card Below Pitch) ---
    def build_dm_payload(
        self,
        data: dict,
        pos: Optional[str],
        mode: str,
        status: str = "pending",
    ) -> Tuple[str, discord.Embed]:
        title = data["title"]
        mtype = data.get("match_type", DEFAULT_MATCH_TYPE)
        form = data["formation"]
        ts = data["kickoff_ts"]

        top_content = (
            f"## Lineup · {title}\n"
            f"<t:{ts}:F> (<t:{ts}:R>)\n"
            f"Formation: **{form}**  ·  **{mtype}**"
        )

        if mode == "callup":
            body = f"**Squad Call-Up:** You are starting at **`{pos}`**.\nTap **Check In** or **Sub Out** below."
        elif mode == "reminder_pending":
            body = f"**3-Hour Reminder:** You are still **Pending** at **`{pos}`** — please confirm below."
        elif mode == "reminder_confirmed":
            body = f"**3 Hours to Kickoff:** You are confirmed at **`{pos}`**."
        elif mode == "reminder_subin":
            body = "**Sub Cover Needed:** Open or sub-out spots on the sheet — stay ready if called in."
        elif mode == "kickoff":
            body = f"**KICKOFF IS NOW:** Playing **`{pos}`** — head to the club lobby and voice channel now."
        else:
            status_label = "Checked In" if status == "checked_in" else "Sub Out Requested"
            body = f"**Status Updated:** **`{pos}`** is now **{status_label}**."

        bottom_embed = discord.Embed(description=body, color=0xD4AF37)
        bottom_embed.set_footer(text="Gold = Pending  •  Green = Checked In  •  Red = Sub Out")
        return top_content, bottom_embed

    async def send_squad_dms(
        self,
        lineup_id: str,
        mode: str,
        only_unnotified: bool = False,
    ) -> Tuple[int, List[int]]:
        data = self.lineups.get(lineup_id)
        if not data:
            return 0, []

        notified = data.setdefault("notified_uids", [])
        png_bytes = await self.render_lineup_png(lineup_id)
        jump_url = self.get_primary_jump_url(data)
        sent = 0
        failed: List[int] = []
        changed = False

        for pos, slot in data["slots"].items():
            if not slot or not slot.get("user_id"):
                continue
            uid = int(slot["user_id"])
            status = slot.get("status", "pending")

            if mode == "callup" and only_unnotified and uid in notified:
                continue
            if mode == "kickoff" and status == "sub_out":
                continue

            if mode == "callup":
                dm_mode = "callup"
                include_actions = True
            elif mode == "reminder_3h":
                if status == "sub_out":
                    continue
                dm_mode = "reminder_confirmed" if status == "checked_in" else "reminder_pending"
                include_actions = (status == "pending")
            else:
                dm_mode = "kickoff"
                include_actions = False

            user = self.bot.get_user(uid)
            if user is None:
                try:
                    user = await self.bot.fetch_user(uid)
                except Exception:
                    failed.append(uid)
                    continue

            try:
                top_content, bottom_embed = self.build_dm_payload(data, pos, dm_mode, status)
                file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                view = build_dm_action_view(lineup_id, jump_url, include_actions=include_actions)
                await user.send(content=top_content, file=file, embed=bottom_embed, view=view)
                sent += 1
                if mode == "callup" and uid not in notified:
                    notified.append(uid)
                    changed = True
            except Exception:
                failed.append(uid)

        if changed:
            self.save_data()

        if mode == "reminder_3h":
            has_cover_need = (len(data["slots"]) < 11) or any(
                s.get("status") == "sub_out" for s in data["slots"].values()
            )
            if has_cover_need:
                for uid in data.get("sub_in", []):
                    try:
                        user = self.bot.get_user(uid) or await self.bot.fetch_user(uid)
                        top_content, bottom_embed = self.build_dm_payload(data, None, "reminder_subin")
                        file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                        view = build_dm_action_view(lineup_id, jump_url, include_actions=False)
                        await user.send(content=top_content, file=file, embed=bottom_embed, view=view)
                    except Exception:
                        pass

        return sent, failed

    # --- Public Channel Button Handler ---
    async def handle_public_action(self, interaction: discord.Interaction, action: str) -> None:
        lineup_id = self.find_lineup_by_message(interaction.message.id)
        if not lineup_id:
            await interaction.response.send_message("This team sheet is no longer active.", ephemeral=True)
            return

        data = self.lineups[lineup_id]
        uid = interaction.user.id
        starter_pos = next((pos for pos, s in data["slots"].items() if s and int(s["user_id"]) == uid), None)

        if action in ("check_in", "sub_out"):
            if not starter_pos:
                await interaction.response.send_message(
                    "You are not in the Starting XI. Tap **Ready to Sub** if you can cover off the bench.",
                    ephemeral=True,
                )
                return
            await interaction.response.defer(ephemeral=True)
            data["slots"][starter_pos]["status"] = "checked_in" if action == "check_in" else "sub_out"
            data["slots"][starter_pos]["name"] = interaction.user.display_name
            self.save_data()
            await self.refresh_all_channel_messages(lineup_id)
            if action == "check_in":
                await interaction.followup.send(f"Checked in at **{starter_pos}**.", ephemeral=True)
            else:
                await interaction.followup.send(f"Marked **{starter_pos}** as Sub Out Requested.", ephemeral=True)

        elif action == "sub_in":
            if starter_pos:
                await interaction.response.send_message(
                    f"You are starting at **{starter_pos}**. Use **Check In** or **Sub Out** instead.",
                    ephemeral=True,
                )
                return
            await interaction.response.defer(ephemeral=True)
            if uid in data["sub_in"]:
                data["sub_in"].remove(uid)
                feedback = "Removed from **Ready to Sub In**."
            else:
                data["sub_in"].append(uid)
                feedback = "Added to **Ready to Sub In**."
            self.save_data()
            await self.refresh_all_channel_messages(lineup_id)
            await interaction.followup.send(feedback, ephemeral=True)

    # --- Modal Submissions & Persistent DM Button Listener ---
    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.modal_submit:
            custom_id = (interaction.data or {}).get("custom_id", "")
            if not custom_id.startswith("nrfc_modal:"):
                return

            vals = extract_modal_values((interaction.data or {}).get("components", []))
            title = (vals.get("title") or "Matchday Lineup").strip()
            match_type = vals.get("match_type") or DEFAULT_MATCH_TYPE
            formation = vals.get("formation") or DEFAULT_FORMATION
            date_str = vals.get("match_day") or datetime.now(CLUB_TZ).strftime("%Y-%m-%d")
            time_str = vals.get("kickoff_time") or DEFAULT_TIME
            kickoff_ts = combine_to_timestamp(date_str, time_str)

            if custom_id == "nrfc_modal:create":
                await interaction.response.defer(ephemeral=True)
                lineup_id = self.create_draft_lineup(
                    guild_id=interaction.guild_id,
                    title=title,
                    match_type=match_type,
                    formation=formation,
                    kickoff_ts=kickoff_ts,
                )
                builder = LineupBuilderView(self, lineup_id)
                header, embed = builder.build_header_and_embed()
                png_bytes = await self.render_lineup_png(lineup_id)
                file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                await interaction.followup.send(
                    content=header,
                    file=file,
                    embed=embed,
                    view=builder,
                    ephemeral=True,
                )
                return

            if custom_id.startswith("nrfc_modal:edit:"):
                lineup_id = custom_id.split(":", 2)[2]
                data = self.lineups.get(lineup_id)
                if not data:
                    await interaction.response.send_message("Team sheet no longer exists.", ephemeral=True)
                    return

                has_msg = interaction.message is not None
                if has_msg:
                    await interaction.response.defer()
                else:
                    await interaction.response.defer(ephemeral=True)

                data["title"] = title
                data["match_type"] = match_type
                if formation != data["formation"]:
                    self.apply_formation_change(data, formation)
                if kickoff_ts != data["kickoff_ts"]:
                    data["kickoff_ts"] = kickoff_ts
                    data["reminded_3h"] = False
                    data["reminded_kickoff"] = False
                self.save_data()
                await self.refresh_all_channel_messages(lineup_id)

                builder = LineupBuilderView(self, lineup_id)
                header, embed = builder.build_header_and_embed()
                png_bytes = await self.render_lineup_png(lineup_id)
                file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                if has_msg:
                    await interaction.edit_original_response(
                        content=header,
                        embed=embed,
                        attachments=[file],
                        view=builder,
                    )
                else:
                    await interaction.followup.send(
                        content=header,
                        file=file,
                        embed=embed,
                        view=builder,
                        ephemeral=True,
                    )
                return

        if interaction.type != discord.InteractionType.component:
            return
        custom_id = (interaction.data or {}).get("custom_id", "")
        if not custom_id.startswith("nrfc_dm:"):
            return

        parts = custom_id.split(":")
        if len(parts) != 3:
            return
        _, action, lineup_id = parts

        data = self.lineups.get(lineup_id)
        if not data:
            await interaction.response.send_message("This team sheet is no longer active.", ephemeral=True)
            return

        uid = interaction.user.id
        starter_pos = next((pos for pos, s in data["slots"].items() if s and int(s["user_id"]) == uid), None)
        if not starter_pos:
            await interaction.response.send_message("You are no longer in the Starting XI for this sheet.", ephemeral=True)
            return

        await interaction.response.defer()
        new_status = "checked_in" if action == "check_in" else "sub_out"
        data["slots"][starter_pos]["status"] = new_status
        self.save_data()

        await self.refresh_all_channel_messages(lineup_id)

        png_bytes = await self.render_lineup_png(lineup_id)
        top_content, bottom_embed = self.build_dm_payload(data, starter_pos, "updated", new_status)
        file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
        view = build_dm_action_view(lineup_id, self.get_primary_jump_url(data), include_actions=True)
        await interaction.edit_original_response(
            content=top_content,
            embeds=[bottom_embed],
            attachments=[file],
            view=view,
        )

    # --- Automated 3-Hour & Exact Kickoff DM Loop ---
    @tasks.loop(seconds=30)
    async def reminder_loop(self) -> None:
        now = int(time.time())
        to_prune = []
        changed = False

        for lid, data in list(self.lineups.items()):
            kickoff = data.get("kickoff_ts", 0)
            if now - kickoff > 48 * 3600:
                to_prune.append(lid)
                continue

            if not data.get("reminded_3h") and 0 < (kickoff - now) <= 3 * 3600:
                data["reminded_3h"] = True
                changed = True
                await self.send_squad_dms(lid, mode="reminder_3h")

            if not data.get("reminded_kickoff") and 0 <= (now - kickoff) <= 300:
                data["reminded_kickoff"] = True
                changed = True
                await self.send_squad_dms(lid, mode="kickoff")

        if to_prune:
            for lid in to_prune:
                self.lineups.pop(lid, None)
            changed = True

        if changed:
            self.save_data()

    @reminder_loop.before_loop
    async def before_reminder_loop(self) -> None:
        await self.bot.wait_until_ready()

    # --- Slash Commands: /create lineup, /edit lineup, /remind lineup ---
    @create_group.command(name="lineup", description="Open the form to create a new team sheet")
    async def create_lineup(self, interaction: discord.Interaction):
        await self.open_details_modal(interaction)

    @edit_group.command(name="lineup", description="Reopen the Squad Builder for the latest team sheet")
    async def edit_lineup(self, interaction: discord.Interaction):
        lid = self.latest_lineup_id(interaction.guild_id, interaction.channel_id)
        if not lid:
            await interaction.response.send_message("No active team sheet found.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        builder = LineupBuilderView(self, lid)
        header, embed = builder.build_header_and_embed()
        png_bytes = await self.render_lineup_png(lid)
        file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
        await interaction.followup.send(content=header, file=file, embed=embed, view=builder, ephemeral=True)

    @remind_group.command(name="lineup", description="DM all starters a check-in reminder with the latest lineup")
    async def remind_lineup(self, interaction: discord.Interaction):
        lid = self.latest_lineup_id(interaction.guild_id, interaction.channel_id)
        if not lid:
            await interaction.response.send_message("No active team sheet found.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        sent, failed = await self.send_squad_dms(lid, mode="reminder_3h")
        report = f"Reminder DMs sent: **{sent}/{sent + len(failed)}**."
        if failed:
            report += "\nCould not DM (DMs disabled): " + ", ".join(f"<@{uid}>" for uid in failed)
        await interaction.followup.send(report, ephemeral=True)

    # --- Right-Click / Mobile Long-Press Context Menu ---
    async def edit_context_menu(self, interaction: discord.Interaction, message: discord.Message):
        lid = self.find_lineup_by_message(message.id)
        if not lid:
            await interaction.response.send_message("That message is not an active team sheet.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        builder = LineupBuilderView(self, lid)
        header, embed = builder.build_header_and_embed()
        png_bytes = await self.render_lineup_png(lid)
        file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
        await interaction.followup.send(content=header, file=file, embed=embed, view=builder, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(LineupsCog(bot))
    for guild in bot.guilds:
        try:
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            names = [c.name for c in synced]
            print(f"[Lineups] Synced {len(synced)} commands to {guild.name}: {names}", flush=True)
        except Exception as e:
            print(f"[Lineups] Guild sync failed for {guild.name}: {e}", flush=True)
