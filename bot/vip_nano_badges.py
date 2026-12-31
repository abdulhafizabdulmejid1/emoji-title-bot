"""Luxury 100% TEXT-FREE Nano Banana 3D VIP badge templates with FULL typography customization.

Every base in `assets/vip_nb/<key>.webp` is generated completely blank from scratch
(zero baked letters, zero ghost outlines, zero rim cuts) with silky transparent alpha edges.
Total size: ~109.5 KB for all 6 combined — safe on 256 MiB containers!

Supports full per-draft customization through `bot/text_engine.py`:
- Font family (all 8 Latin fonts & all 9 Ethiopic fonts!)
- Glossy text color gradient (11 curated luxury gradients!)
- Case (`Preserve` / `UPPER` / `lower`)
- Slant (`Auto` / `Italic` / `Upright`)
- Line count (`1 Line` / `2 Lines`)
- Tile width (`2` / `3` / `4` tiles)
- 1-tap handoff to the full 60fps `.TGS` Animated Studio!
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from .fonts import FontManager
from .presets import ETHIOPIC_FONT_KEYS, RenderOptions
from .renderer import RenderedEmoji
from .text_engine import TextStyleSpec, normalize_case, render_styled_text_layer

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "vip_nb"
TILE_SIZE = 100

# key -> (emoji, label_en, label_am, fill_top, fill_bot, stroke_rgb, is_dark_text)
NB_TEXT_COLORS: dict[str, tuple[str, str, str, tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], bool]] = {
    "gold":      ("🟡", "Gold",      "ወርቃማ",        (255, 245, 168), (236, 172, 24),  (48, 26, 0),   False),
    "white":     ("⚪", "White",     "ነጭ",          (255, 255, 255), (226, 236, 248), (12, 18, 30),  False),
    "diamond":   ("💎", "Diamond",   "ዳይመንድ",       (232, 252, 255), (103, 232, 249), (8, 47, 73),   False),
    "champagne": ("🥂", "Champagne", "ሻምፓኝ",        (255, 251, 235), (245, 208, 120), (66, 38, 8),   False),
    "rose":      ("🌹", "Rose Gold", "ሮዝ ጎልድ",      (255, 235, 240), (251, 146, 168), (76, 5, 25),   False),
    "emerald":   ("🟢", "Emerald",   "ኤመራልድ",       (220, 252, 231), (52, 211, 153),  (6, 78, 59),   False),
    "red":       ("🔴", "Ruby Red",  "ቀይ ሩቢ",       (255, 228, 230), (248, 113, 113), (69, 10, 10),  False),
    "purple":    ("🟣", "Amethyst",  "ወይን ጠጅ",      (246, 238, 255), (192, 132, 252), (59, 7, 100),  False),
    "sunset":    ("🌅", "Sunset",    "ጀንበር",        (255, 247, 205), (251, 146, 60),  (124, 45, 18), False),
    "silver":    ("🩶", "Silver",    "ብር",          (255, 255, 255), (148, 163, 184), (15, 23, 42),  False),
    "black":     ("⚫", "Obsidian",  "ጥቁር",         (30, 41, 59),    (10, 14, 24),    (255, 230, 130), True),
}

NB_COLOR_KEYS: list[str] = list(NB_TEXT_COLORS.keys())


@dataclass(frozen=True)
class VipNanoBadge:
    key: str
    emoji: str
    label_en: str
    label_am: str
    # Normalized text-safe rectangle inside the cropped blank glass interior (x0, y0, x1, y1)
    box: tuple[float, float, float, float]
    font_key: str
    default_color: str
    fill_top: tuple[int, int, int]
    fill_bot: tuple[int, int, int]
    stroke_rgb: tuple[int, int, int]
    stroke_ratio: float = 0.028
    shadow_alpha: int = 160
    angle_deg: float = 0.0
    shear_x: float = 0.0
    max_lines: int = 1
    studio_style: str = "luxury"
    studio_fx: str = "vip_crown"

    @property
    def webp_path(self) -> Path:
        return ASSETS_DIR / f"{self.key}.webp"


VIP_NANO_BADGES: tuple[VipNanoBadge, ...] = (
    VipNanoBadge(
        "vip_crown", "👑", "VIP", "VIP",
        (0.16, 0.36, 0.78, 0.80), "akira", "gold",
        (255, 245, 168), (236, 172, 24), (48, 26, 0),
        studio_style="luxury", studio_fx="vip_crown",
    ),
    VipNanoBadge(
        "ruby_crown", "👑", "ROYAL", "ንጉሣዊ",
        (0.16, 0.37, 0.84, 0.82), "akira", "gold",
        (255, 242, 160), (232, 166, 24), (58, 12, 14),
        studio_style="luxury", studio_fx="king_tiara",
    ),
    VipNanoBadge(
        "sapphire_shield", "🛡️", "ADMIN", "አድሚን",
        (0.28, 0.24, 0.88, 0.76), "akira", "gold",
        (255, 248, 200), (234, 179, 8), (15, 23, 42),
        studio_style="luxury", studio_fx="shield_badge",
    ),
    VipNanoBadge(
        "cyber_pro", "⚡", "PRO", "PRO",
        (0.28, 0.28, 0.88, 0.74), "akira", "diamond",
        (232, 252, 255), (103, 232, 249), (8, 47, 73),
        studio_style="stripe", studio_fx="pro_circuit",
    ),
    VipNanoBadge(
        "gift_giveaway", "🎁", "GIVEAWAY", "ስጦታ",
        (0.12, 0.22, 0.70, 0.78), "akira", "gold",
        (255, 245, 168), (236, 172, 24), (59, 7, 100),
        studio_style="banner3d", studio_fx="gift_bow",
    ),
    VipNanoBadge(
        "announce_emerald", "📢", "ANNOUNCE", "ማስታወቂያ",
        (0.32, 0.28, 0.88, 0.72), "impact", "white",
        (255, 255, 255), (226, 244, 233), (8, 42, 24),
        angle_deg=3.8, shear_x=0.12,
        studio_style="pill", studio_fx="megaphone_fx",
    ),
)

VIP_NANO_MAP: dict[str, VipNanoBadge] = {b.key: b for b in VIP_NANO_BADGES}


def default_vip_nano_draft(meta: VipNanoBadge, text: str) -> RenderOptions:
    """Build the default customizable RenderOptions bound to a Nano Banana VIP 3D badge."""
    from .presets import default_font_for_text

    return RenderOptions(
        text=text.strip()[:40] or meta.label_en,
        mode="banner",
        style="luxury",
        color=meta.default_color,
        font=default_font_for_text(text, meta.font_key),
        fmt="static",
        animation="none",
        lines=meta.max_lines,
        tiles=3,
        uppercase=False,
        lowercase=False,
        vip_nb_key=meta.key,
        nb_slant="",
    )


def vip_nano_to_studio_options(meta: VipNanoBadge, draft: RenderOptions) -> RenderOptions:
    """Hand off the user's exact text, font & color into the full 60fps `.TGS` Animated Studio."""
    from .presets import PALETTES, default_font_for_text

    txt = draft.text.strip() or meta.label_en
    color = draft.color if draft.color in PALETTES else meta.default_color
    return RenderOptions(
        text=txt,
        mode="banner",
        style=meta.studio_style,
        color=color,
        font=default_font_for_text(txt, draft.font),
        fmt="tgs",
        animation="glow",
        lines=draft.lines if draft.lines in (1, 2) else 1,
        tiles=0,
        uppercase=draft.uppercase,
        lowercase=draft.lowercase,
        template_fx=meta.studio_fx,
    )


def render_vip_nano_rgba(
    key: str,
    text: str,
    fonts: FontManager,
    *,
    font_key: str | None = None,
    color_key: str | None = None,
    uppercase: bool = False,
    lowercase: bool = False,
    lines: int | None = None,
    slant: str = "",
    draft: RenderOptions | None = None,
    raise_on_overflow: bool = False,
) -> Image.Image:
    meta = VIP_NANO_MAP.get(key)
    if not meta or not meta.webp_path.exists():
        raise FileNotFoundError(f"VIP Nano badge missing: {key}")
    if draft is not None:
        font_key = font_key or draft.font
        color_key = color_key or draft.color
        uppercase = draft.uppercase
        lowercase = draft.lowercase
        lines = draft.lines if lines is None else lines
        slant = slant or draft.nb_slant

    base = Image.open(meta.webp_path).convert("RGBA")
    bw, bh = base.size
    x0f, y0f, x1f, y1f = meta.box
    x0, y0 = int(round(bw * x0f)), int(round(bh * y0f))
    x1, y1 = int(round(bw * x1f)), int(round(bh * y1f))
    zw, zh = max(24, x1 - x0), max(18, y1 - y0)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2

    if color_key and color_key in NB_TEXT_COLORS:
        _, _, _, f_top, f_bot, s_rgb, is_dark = NB_TEXT_COLORS[color_key]
    else:
        f_top, f_bot, s_rgb, is_dark = meta.fill_top, meta.fill_bot, meta.stroke_rgb, False

    eff_shear = meta.shear_x
    if slant == "italic":
        eff_shear = 0.16
    elif slant == "upright":
        eff_shear = 0.0

    eff_lines = max(1, min(2, int(lines if lines is not None else meta.max_lines)))
    raw = normalize_case((text or "").strip()[:40] or meta.label_en, uppercase=uppercase, lowercase=lowercase)
    use_font = font_key or meta.font_key
    # Keep Ethiopic fonts gracefully auto-matched when needed if user picked a Latin font or vice versa
    from .presets import default_font_for_text

    use_font = default_font_for_text(raw, use_font)

    spec = TextStyleSpec(
        font_key=use_font,
        font_weight="bold",
        uppercase=False,  # Already applied explicitly above so lowercase is preserved too!
        letter_spacing=0.015,
        fill_top=f_top,
        fill_bot=f_bot,
        stroke_rgb=s_rgb,
        stroke_ratio=meta.stroke_ratio,
        shadow_rgb=(0, 0, 0),
        shadow_alpha=0 if is_dark else meta.shadow_alpha,
        shadow_offset=(0.03, 0.055),
        shadow_blur=0.05,
        extrude_steps=0,
        shear_x=eff_shear,
        angle_deg=meta.angle_deg,
        align="center",
        min_font_size=12,
        max_font_size=max(30, int(round(zh * (0.78 if eff_lines == 1 else 0.62)))),
        line_gap_ratio=0.10,
        safe_pad_x=0.05,
        safe_pad_y=0.08,
        gloss_highlight=not is_dark,
        is_dark_text=is_dark,
        max_lines=eff_lines,
    )
    layer, _ = render_styled_text_layer(fonts, raw, zw, zh, spec, ss=3, raise_on_overflow=raise_on_overflow)
    px = max(0, min(bw - layer.width, cx - layer.width // 2))
    py = max(0, min(bh - layer.height, cy - layer.height // 2))
    base.alpha_composite(layer, (px, py))
    return base


def _rgba_to_card_png(badge: Image.Image) -> bytes:
    cw, ch = 560, 250
    card = Image.new("RGBA", (cw, ch), (13, 18, 30, 255))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((6, 6, cw - 7, ch - 7), radius=26, fill=(20, 28, 44, 255), outline=(56, 74, 102, 255), width=2)
    ratio = min((cw - 56) / badge.width, (ch - 44) / badge.height)
    nw = max(1, int(round(badge.width * ratio)))
    nh = max(1, int(round(badge.height * ratio)))
    resized = badge.resize((nw, nh), Image.Resampling.LANCZOS)
    card.alpha_composite(resized, ((cw - nw) // 2, (ch - nh) // 2))
    buf = io.BytesIO()
    card.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_vip_nano_preview(
    key: str,
    text: str,
    fonts: FontManager,
    *,
    draft: RenderOptions | None = None,
    raise_on_overflow: bool = False,
) -> bytes:
    return _rgba_to_card_png(render_vip_nano_rgba(key, text, fonts, draft=draft, raise_on_overflow=raise_on_overflow))


def slice_vip_nano_tiles(
    key: str,
    text: str,
    fonts: FontManager,
    tiles: int = 3,
    *,
    draft: RenderOptions | None = None,
    raise_on_overflow: bool = False,
) -> list[RenderedEmoji]:
    meta = VIP_NANO_MAP.get(key)
    if not meta:
        raise FileNotFoundError(f"Unknown VIP Nano badge: {key}")
    src = render_vip_nano_rgba(key, text, fonts, draft=draft, raise_on_overflow=raise_on_overflow)
    n_tiles = max(2, min(4, int(tiles)))
    tw, th = n_tiles * TILE_SIZE, TILE_SIZE
    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    ratio = min((tw - 4) / src.width, (th - 4) / src.height)
    nw = max(1, int(round(src.width * ratio)))
    nh = max(1, int(round(src.height * ratio)))
    resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas.alpha_composite(resized, ((tw - nw) // 2, (th - nh) // 2))

    out: list[RenderedEmoji] = []
    for i in range(n_tiles):
        crop = canvas.crop((i * TILE_SIZE, 0, (i + 1) * TILE_SIZE, TILE_SIZE))
        buf = io.BytesIO()
        crop.save(buf, format="WEBP", lossless=False, quality=92, method=4)
        data = buf.getvalue()
        if len(data) > 62000:
            buf = io.BytesIO()
            crop.save(buf, format="WEBP", lossless=False, quality=80, method=4)
            data = buf.getvalue()
        out.append(
            RenderedEmoji(
                filename=f"vipnb_{key}_{i + 1}.webp",
                data=data,
                sticker_format="static",
                alt=meta.emoji,
                label=f"{key}_{i + 1}",
            )
        )
    return out
