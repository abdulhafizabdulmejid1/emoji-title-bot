"""Luxury 100% TEXT-FREE Nano Banana 3D VIP badge templates (6 museum-grade designs).

Every base in `assets/vip_nb/<key>.webp` is generated completely blank from scratch
(zero baked letters, zero ghost outlines, zero rim cuts) with silky transparent alpha edges.
Total size: ~100 KB for all 6 combined — safe on 256 MiB containers!

All text placement flows through the shared `bot/text_engine.py` adaptive engine so
English, Amharic, Arabic RTL, Chinese, and punctuation always fit cleanly inside
each badge's exact glass interior without touching any crown, gem, shield, or icon.
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from .fonts import FontManager
from .renderer import RenderedEmoji
from .text_engine import TextStyleSpec, render_styled_text_layer

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "vip_nb"
TILE_SIZE = 100


@dataclass(frozen=True)
class VipNanoBadge:
    key: str
    emoji: str
    label_en: str
    label_am: str
    # Normalized text-safe rectangle inside the cropped blank glass interior (x0, y0, x1, y1)
    box: tuple[float, float, float, float]
    font_key: str
    fill_top: tuple[int, int, int]
    fill_bot: tuple[int, int, int]
    stroke_rgb: tuple[int, int, int]
    stroke_ratio: float = 0.028
    shadow_alpha: int = 160
    angle_deg: float = 0.0
    shear_x: float = 0.0
    max_lines: int = 1

    @property
    def webp_path(self) -> Path:
        return ASSETS_DIR / f"{self.key}.webp"


# Exact 6 museum-grade, 100% TEXT-FREE Nano Banana VIP 3D badges (3 neat rows × 2)
VIP_NANO_BADGES: tuple[VipNanoBadge, ...] = (
    VipNanoBadge(
        "vip_crown", "👑", "VIP", "VIP",
        (0.16, 0.36, 0.78, 0.80), "akira",
        (255, 245, 168), (236, 172, 24), (48, 26, 0),
    ),
    VipNanoBadge(
        "ruby_crown", "👑", "ROYAL", "ንጉሣዊ",
        (0.16, 0.37, 0.84, 0.82), "akira",
        (255, 242, 160), (232, 166, 24), (58, 12, 14),
    ),
    VipNanoBadge(
        "sapphire_shield", "🛡️", "ADMIN", "አድሚን",
        (0.28, 0.24, 0.88, 0.76), "akira",
        (255, 248, 200), (234, 179, 8), (15, 23, 42),
    ),
    VipNanoBadge(
        "cyber_pro", "⚡", "PRO", "PRO",
        (0.28, 0.28, 0.88, 0.74), "akira",
        (232, 252, 255), (103, 232, 249), (8, 47, 73),
    ),
    VipNanoBadge(
        "gift_giveaway", "🎁", "GIVEAWAY", "ስጦታ",
        (0.12, 0.22, 0.70, 0.78), "akira",
        (255, 245, 168), (236, 172, 24), (59, 7, 100),
    ),
    VipNanoBadge(
        "announce_emerald", "📢", "ANNOUNCE", "ማስታወቂያ",
        (0.32, 0.28, 0.88, 0.72), "impact",
        (255, 255, 255), (226, 244, 233), (8, 42, 24),
        angle_deg=3.8, shear_x=0.12,
    ),
)

VIP_NANO_MAP: dict[str, VipNanoBadge] = {b.key: b for b in VIP_NANO_BADGES}


def render_vip_nano_rgba(
    key: str,
    text: str,
    fonts: FontManager,
    *,
    raise_on_overflow: bool = False,
) -> Image.Image:
    meta = VIP_NANO_MAP.get(key)
    if not meta or not meta.webp_path.exists():
        raise FileNotFoundError(f"VIP Nano badge missing: {key}")
    base = Image.open(meta.webp_path).convert("RGBA")
    bw, bh = base.size
    x0f, y0f, x1f, y1f = meta.box
    x0, y0 = int(round(bw * x0f)), int(round(bh * y0f))
    x1, y1 = int(round(bw * x1f)), int(round(bh * y1f))
    zw, zh = max(24, x1 - x0), max(18, y1 - y0)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2

    spec = TextStyleSpec(
        font_key=meta.font_key,
        font_weight="bold",
        uppercase=False,
        letter_spacing=0.015,
        fill_top=meta.fill_top,
        fill_bot=meta.fill_bot,
        stroke_rgb=meta.stroke_rgb,
        stroke_ratio=meta.stroke_ratio,
        shadow_rgb=(0, 0, 0),
        shadow_alpha=meta.shadow_alpha,
        shadow_offset=(0.03, 0.055),
        shadow_blur=0.05,
        extrude_steps=0,
        shear_x=meta.shear_x,
        angle_deg=meta.angle_deg,
        align="center",
        min_font_size=12,
        max_font_size=max(30, int(round(zh * 0.78))),
        line_gap_ratio=0.10,
        safe_pad_x=0.05,
        safe_pad_y=0.08,
        gloss_highlight=True,
        is_dark_text=False,
        max_lines=meta.max_lines,
    )
    raw = (text or "").strip()[:40] or meta.label_en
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
    raise_on_overflow: bool = False,
) -> bytes:
    return _rgba_to_card_png(render_vip_nano_rgba(key, text, fonts, raise_on_overflow=raise_on_overflow))


def slice_vip_nano_tiles(
    key: str,
    text: str,
    fonts: FontManager,
    tiles: int = 3,
    *,
    raise_on_overflow: bool = False,
) -> list[RenderedEmoji]:
    meta = VIP_NANO_MAP.get(key)
    if not meta:
        raise FileNotFoundError(f"Unknown VIP Nano badge: {key}")
    src = render_vip_nano_rgba(key, text, fonts, raise_on_overflow=raise_on_overflow)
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
