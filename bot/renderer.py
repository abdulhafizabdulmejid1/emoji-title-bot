from __future__ import annotations

import io
import math
from dataclasses import dataclass
from typing import Callable

from PIL import Image, ImageChops, ImageDraw, ImageFilter

try:
    import av
    import numpy as np

    VIDEO_AVAILABLE = True
except ImportError:
    av = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]
    VIDEO_AVAILABLE = False

try:
    from .tgs_engine import render_tgs_emoji

    TGS_AVAILABLE = True
except ImportError:
    render_tgs_emoji = None  # type: ignore[assignment]
    TGS_AVAILABLE = False

from .bidi_text import shape_for_render
from .fonts import FontManager
from .mp4_preview import PreviewMedia, encode_preview_animation
from .presets import ColorPalette, RenderOptions, hex_to_rgb, resolve_palette

TILE_SIZE = 100
SCALE = 3  # 3x supersampling for razor-sharp edges & anti-aliasing
MAX_WEBM_BYTES = 250 * 1024  # Strictly under Telegram's 256 KB limit
ANIM_FPS = 30
ANIM_FRAMES = 90  # 3.0 seconds max Telegram duration for ultra-slow, smooth loops


@dataclass
class RenderedEmoji:
    filename: str
    data: bytes
    sticker_format: str  # "static" | "animated" | "video"
    alt: str
    label: str = ""

    @property
    def is_video(self) -> bool:
        return self.sticker_format == "video"


@dataclass
class RenderResult:
    tiles: list[RenderedEmoji]
    preview_bytes: bytes
    preview_is_gif: bool
    needs_repainting: bool
    sticker_format: str  # "static" | "animated" | "video"
    tile_count: int
    width_tiles: int
    height_tiles: int
    preview_media: PreviewMedia | None = None


def _apply_case(text: str, uppercase: bool, lowercase: bool) -> str:
    if uppercase and not lowercase:
        return text.upper()
    if lowercase and not uppercase:
        return text.lower()
    return text


def _wrap_long_line(text: str, max_chars_per_line: int = 24, max_lines: int = 4) -> list[str]:
    """Word-wrap long text cleanly into balanced lines (falls back to char split for mega-words)."""
    words = text.split()
    if not words:
        return [text]
    if len(text) <= max_chars_per_line:
        return [text]

    # Try minimal number of balanced lines (2..max_lines)
    for target_lines in range(2, max_lines + 1):
        target_len = max(max_chars_per_line // 2, math.ceil(len(text) / target_lines) + 2)
        lines: list[str] = []
        cur = ""
        for w in words:
            if not cur:
                if len(w) > target_len and len(lines) < target_lines - 1:
                    lines.append(w)
                    continue
                cur = w
            elif len(cur) + 1 + len(w) <= target_len:
                cur = f"{cur} {w}"
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        if len(lines) <= max_lines and all(len(ln) <= max(max_chars_per_line, target_len + 6) for ln in lines):
            return lines

    # Fallback: split strictly by characters if a single word is gigantic (e.g. 100 chars no spaces)
    joined = " ".join(words)
    chunk_size = max(12, math.ceil(len(joined) / max_lines))
    return [joined[i : i + chunk_size].strip() for i in range(0, len(joined), chunk_size) if joined[i : i + chunk_size].strip()][:max_lines]


def _normalize_lines(text: str, lines_mode: int, uppercase: bool, lowercase: bool = False) -> list[str]:
    raw = _apply_case(text.strip().replace("\r\n", "\n").replace("\r", "\n"), uppercase, lowercase)

    if "|" in raw:
        parts = [shape_for_render(p.strip()) for p in raw.split("|") if p.strip()]
        return parts[:4] if parts else [""]
    if "\n" in raw:
        parts = [shape_for_render(p.strip()) for p in raw.split("\n") if p.strip()]
        return parts[:4] if parts else [""]

    if lines_mode >= 2 and " " in raw:
        words = raw.split()
        if len(words) >= 2:
            best_idx = 1
            best_diff = 10**9
            for i in range(1, len(words)):
                left = " ".join(words[:i])
                right = " ".join(words[i:])
                diff = abs(len(left) - len(right))
                if diff < best_diff:
                    best_diff = diff
                    best_idx = i
            return [shape_for_render(" ".join(words[:best_idx])), shape_for_render(" ".join(words[best_idx:]))]

    # Auto-wrap genuinely long single-line phrases so text stays big, crisp & readable
    lines = _wrap_long_line(raw, max_chars_per_line=26, max_lines=4) if len(raw) > 26 else [raw]
    return [shape_for_render(ln) for ln in lines]


def _extract_letter_chars(text: str, unique_only: bool = False) -> list[str]:
    """Return characters for per-letter custom emoji packs (supports Upper, lower, numbers, symbols, Ethiopic)."""
    out: list[str] = []
    seen: set[str] = set()
    for ch in text:
        if ch in ("\r", "\n", "\t", "|"):
            continue
        if ch.isspace():
            continue
        if unique_only:
            if ch in seen:
                continue
            seen.add(ch)
        out.append(ch)
    return out[:200]


def _measure_line_width(fonts: FontManager, line: str, font_key: str, size: int) -> float:
    from .text_engine import measure_line_metrics

    return measure_line_metrics(fonts, line, font_key, size).width


def estimate_banner_tiles(
    fonts: FontManager,
    lines: list[str],
    font_key: str,
    style: str,
    requested_tiles: int = 0,
    max_tiles: int = 12,
    template_fx: str = "",
) -> int:
    if requested_tiles > 0:
        return max(1, min(requested_tiles, max_tiles))

    from .template_fx import fx_safe_pads

    probe_size = 180
    pad_x = 64 if style in ("pill", "luxury", "glass") else 34
    fx_l, fx_r, _, _ = fx_safe_pads(template_fx, 600, 300, 1.0) if template_fx else (0.0, 0.0, 0.0, 0.0)
    eff_extra = max(0.0, fx_l + fx_r - pad_x)
    max_w = max((_measure_line_width(fonts, line, font_key, probe_size) for line in lines), default=0.0)
    target_canvas_h = 300.0
    if len(lines) == 1:
        effective_ratio = (max_w + pad_x * 2 + eff_extra) / target_canvas_h
        tiles = int(math.ceil(effective_ratio * 0.90))
    else:
        scaled_w = max_w * 0.54 + pad_x * 2 + eff_extra
        tiles = int(math.ceil((scaled_w / target_canvas_h) * 0.92))
    # Guarantee enough room for left/right ornaments even on very short words like "HI" or "ነፃ"!
    has_side_fx = (fx_l + fx_r) >= 95.0
    min_tiles = 3 if has_side_fx else (2 if len("".join(lines)) >= 4 else 1)
    return max(min_tiles, min(tiles, max_tiles))


def _measure_line_bounds(
    fonts: FontManager, line: str, font_key: str, size: int
) -> tuple[float, int, int]:
    from .text_engine import measure_line_metrics

    m = measure_line_metrics(fonts, line, font_key, size)
    return m.width, m.top, m.bot


def _linear_gradient(
    w: int,
    h: int,
    c_start: tuple[int, int, int],
    c_end: tuple[int, int, int],
    horizontal: bool = True,
) -> Image.Image:
    w = max(1, w)
    h = max(1, h)
    if horizontal:
        strip = Image.new("RGB", (w, 1))
        px = strip.load()
        denom = max(1, w - 1)
        for x in range(w):
            t = x / denom
            px[x, 0] = (
                int(round(c_start[0] + (c_end[0] - c_start[0]) * t)),
                int(round(c_start[1] + (c_end[1] - c_start[1]) * t)),
                int(round(c_start[2] + (c_end[2] - c_start[2]) * t)),
            )
        return strip.resize((w, h), Image.Resampling.NEAREST).convert("RGBA")
    strip = Image.new("RGB", (1, h))
    px = strip.load()
    denom = max(1, h - 1)
    for y in range(h):
        t = y / denom
        px[0, y] = (
            int(round(c_start[0] + (c_end[0] - c_start[0]) * t)),
            int(round(c_start[1] + (c_end[1] - c_start[1]) * t)),
            int(round(c_start[2] + (c_end[2] - c_start[2]) * t)),
        )
    return strip.resize((w, h), Image.Resampling.NEAREST).convert("RGBA")


def _fit_font_size(
    fonts: FontManager,
    lines: list[str],
    font_key: str,
    max_w: float,
    max_h: float,
    line_gap_ratio: float = 0.16,
    stroke_ratio: float = 0.0,
) -> int:
    from .text_engine import _fit_size_raw

    return _fit_size_raw(
        fonts,
        lines,
        font_key,
        max_w,
        max_h,
        line_gap_ratio,
        letter_spacing=0.0,
        min_sz=8,
        max_sz=260,
        stroke_ratio=stroke_ratio,
        already_shaped=True,
    )


def _draw_runs_mask(
    canvas_size: tuple[int, int],
    fonts: FontManager,
    lines: list[str],
    font_key: str,
    font_size: int,
    stroke_width: int = 0,
    line_gap_ratio: float = 0.16,
    y_shift: int = 0,
    x_shift: int = 0,
) -> Image.Image:
    from .text_engine import measure_line_metrics

    w, h = canvas_size
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    metrics = [measure_line_metrics(fonts, line, font_key, font_size) for line in lines]
    gap = font_size * line_gap_ratio
    total_h = sum(m.bot - m.top for m in metrics) + gap * max(0, len(lines) - 1)
    cur_y = (h - total_h) / 2.0 + y_shift

    for line, m in zip(lines, metrics):
        baseline_y = cur_y - m.top
        # Center strictly on optical ink bounds so glyph bearings never shift lines off-center!
        ink_center = (m.x_min_ink + m.x_max_ink) * 0.5
        cur_x = (w * 0.5) - ink_center + x_shift
        for seg, f in fonts.split_runs(line, font_key, font_size):
            try:
                draw.text(
                    (cur_x, baseline_y),
                    seg,
                    font=f,
                    fill=255,
                    anchor="ls",
                    stroke_width=stroke_width,
                    stroke_fill=255,
                )
            except (TypeError, ValueError):
                draw.text(
                    (cur_x, cur_y),
                    seg,
                    font=f,
                    fill=255,
                    stroke_width=stroke_width,
                    stroke_fill=255,
                )
            if hasattr(f, "getlength"):
                cur_x += float(f.getlength(seg))
            else:
                bb = f.getbbox(seg)
                cur_x += float(bb[2] - bb[0])
        cur_y += (m.bot - m.top) + gap
    return mask


def _colorize_mask(mask: Image.Image, fill_rgba: Image.Image | tuple[int, int, int, int]) -> Image.Image:
    w, h = mask.size
    layer = Image.new("RGBA", (w, h), fill_rgba) if isinstance(fill_rgba, tuple) else fill_rgba.copy()
    layer.putalpha(mask)
    return layer


def _add_alpha_glow(mask: Image.Image, color_rgb: tuple[int, int, int], radius: float, intensity: float = 1.0) -> Image.Image:
    blurred = mask.filter(ImageFilter.GaussianBlur(radius=radius))
    alpha = blurred.point(lambda p: max(0, min(255, int(round(p * intensity))))) if intensity != 1.0 else blurred
    layer = Image.new("RGBA", mask.size, (*color_rgb, 255))
    layer.putalpha(alpha)
    return layer


def _draw_sparkle(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, fill: tuple[int, int, int, int]) -> None:
    inner = max(2, int(r * 0.28))
    pts = [
        (cx, cy - r),
        (cx + inner, cy - inner),
        (cx + r, cy),
        (cx + inner, cy + inner),
        (cx, cy + r),
        (cx - inner, cy + inner),
        (cx - r, cy),
        (cx - inner, cy - inner),
    ]
    draw.polygon(pts, fill=fill)


def _render_styled_canvas(
    fonts: FontManager,
    lines: list[str],
    width_px: int,
    height_px: int,
    style: str,
    palette: ColorPalette,
    font_key: str,
    template_fx: str = "",
) -> Image.Image:
    w, h = width_px, height_px
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    fg1 = hex_to_rgb(palette.fg_start)
    fg2 = hex_to_rgb(palette.fg_end)
    bg1 = hex_to_rgb(palette.bg_start)
    bg2 = hex_to_rgb(palette.bg_end)
    outline_rgb = hex_to_rgb(palette.outline)
    glow_rgb = hex_to_rgb(palette.glow)

    sc = h / 300.0
    has_bg = style in (
        "pill", "rounded", "square", "ticket", "ribbon",
        "chatbubble", "shield", "banner3d", "dashed", "stripe", "double",
        "luxury", "glass",
    )
    margin_x = max(4, int(round((14 if has_bg else 18) * sc)))
    margin_y = max(6, int(round((66 if style in ("pill", "rounded", "square", "ticket", "chatbubble", "banner3d", "dashed", "stripe") else (52 if style in ("ribbon", "shield", "double") else (22 if has_bg else 20))) * sc)))
    # Multi-line long text needs more vertical breathing room inside the capsule/box
    if len(lines) >= 2 and style in ("pill", "rounded", "square", "ticket", "chatbubble", "banner3d", "dashed", "stripe", "double"):
        margin_y = max(6, int(round(24 * sc)))
    elif len(lines) >= 2 and style in ("ribbon", "shield"):
        margin_y = max(6, int(round(28 * sc)))

    def _badge_polish(
        mask: Image.Image,
        rim_draw_fn=None,
        gloss_alpha: int = 46,
        shadow_shift: int = 8,
    ) -> None:
        """Apply tasteful soft drop shadow + subtle curved top specular sheen (zero blinding glare)."""
        if shadow_shift > 0:
            sh = Image.new("L", (w, h), 0)
            sh.paste(mask, (0, max(2, int(round(shadow_shift * sc)))))
            sh_rgba = _add_alpha_glow(sh, (0, 0, 0), radius=max(2.0, 9.0 * sc), intensity=0.42)
            # Draw shadow behind existing badge pixels!
            base_copy = canvas.copy()
            canvas.paste((0, 0, 0, 0), (0, 0, w, h))
            canvas.alpha_composite(sh_rgba)
            canvas.alpha_composite(base_copy)
        # Subtle curved upper-half gloss highlight clipped strictly inside mask
        top_cut = Image.new("L", (w, h), 0)
        ImageDraw.Draw(top_cut).rectangle((0, 0, w, int(h * 0.48)), fill=gloss_alpha)
        sheen_m = ImageChops.darker(mask, top_cut)
        canvas.alpha_composite(_colorize_mask(sheen_m, (255, 255, 255, 255)))
        if rim_draw_fn is not None:
            rim_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            rim_draw_fn(ImageDraw.Draw(rim_layer))
            canvas.alpha_composite(rim_layer)

    def _rich_vgrad(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
        # Subtle lighter crown + deeper grounded bottom while staying 100% faithful to user palette!
        top_c = tuple(min(255, int(c + (255 - c) * 0.14)) for c in c2)
        bot_c = tuple(max(0, int(c * 0.80)) for c in c1)
        return _linear_gradient(w, h, top_c, bot_c, horizontal=False)

    if style == "pill":
        pill_box = (margin_x, margin_y, w - margin_x, h - margin_y)
        radius = (h - 2 * margin_y) // 2
        pill_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(pill_mask).rounded_rectangle(pill_box, radius=radius, fill=255)
        canvas.alpha_composite(_colorize_mask(pill_mask, _rich_vgrad(bg1, bg2)))
        _badge_polish(
            pill_mask,
            rim_draw_fn=lambda d: d.rounded_rectangle(pill_box, radius=radius, outline=(255, 255, 255, 118), width=max(2, int(round(4 * sc)))),
            gloss_alpha=44,
        )

    elif style == "rounded":
        box = (margin_x, margin_y, w - margin_x, h - margin_y)
        radius = min(38, (h - 2 * margin_y) // 4)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
        canvas.alpha_composite(_colorize_mask(mask, _rich_vgrad(bg1, bg2)))
        _badge_polish(
            mask,
            rim_draw_fn=lambda d: d.rounded_rectangle(box, radius=radius, outline=(*outline_rgb, 210) if template_fx == "open_marquee" else (255, 255, 255, 115), width=max(2, int(round(6 * sc if template_fx == "open_marquee" else 4 * sc)))),
            gloss_alpha=42,
        )

    elif style == "square":
        box = (margin_x, margin_y, w - margin_x, h - margin_y)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle(box, radius=max(4, int(round(10 * sc))), fill=255)
        canvas.alpha_composite(_colorize_mask(mask, _rich_vgrad(bg1, bg2)))
        _badge_polish(
            mask,
            rim_draw_fn=lambda d: d.rounded_rectangle(box, radius=max(4, int(round(10 * sc))), outline=(255, 255, 255, 115), width=max(2, int(round(4 * sc)))),
            gloss_alpha=40,
        )

    elif style == "ticket":
        box = (margin_x, margin_y, w - margin_x, h - margin_y)
        mask = Image.new("L", (w, h), 0)
        md = ImageDraw.Draw(mask)
        md.rounded_rectangle(box, radius=max(10, int(round(20 * sc))), fill=255)
        notch_r = max(10, int(round(20 * sc)))
        mid_y = h // 2
        for cx, cy in [
            (margin_x, margin_y),
            (w - margin_x, margin_y),
            (margin_x, h - margin_y),
            (w - margin_x, h - margin_y),
            (margin_x, mid_y),
            (w - margin_x, mid_y),
        ]:
            md.ellipse((cx - notch_r, cy - notch_r, cx + notch_r, cy + notch_r), fill=0)
        canvas.alpha_composite(_colorize_mask(mask, _rich_vgrad(bg1, bg2)))

        def _ticket_rim(d: ImageDraw.ImageDraw) -> None:
            # Subtle vertical stub perforation near left edge for authentic ticket feel
            px = margin_x + int(round(32 * sc))
            yy = margin_y + int(round(22 * sc))
            while yy < h - margin_y - int(round(18 * sc)):
                d.line([(px, yy), (px, yy + int(round(9 * sc)))], fill=(255, 255, 255, 130), width=max(2, int(round(2.5 * sc))))
                yy += int(round(16 * sc))

        _badge_polish(mask, rim_draw_fn=_ticket_rim, gloss_alpha=42)

    elif style == "chatbubble":
        tail_h = max(12, int(round(28 * sc)))
        b_bot = h - margin_y - tail_h // 2
        b_top = max(8, margin_y - tail_h // 2)
        box = (margin_x, b_top, w - margin_x, b_bot)
        radius = min(int(round(56 * sc)), max(12, (b_bot - b_top) // 2))
        mask = Image.new("L", (w, h), 0)
        md = ImageDraw.Draw(mask)
        md.rounded_rectangle(box, radius=radius, fill=255)
        tx = margin_x + min(w // 4, int(round(82 * sc)))
        md.polygon(
            [(tx, b_bot - 6), (tx + int(round(44 * sc)), b_bot - 6), (tx - int(round(12 * sc)), b_bot + tail_h)],
            fill=255,
        )
        canvas.alpha_composite(_colorize_mask(mask, _rich_vgrad(bg1, bg2)))
        _badge_polish(
            mask,
            rim_draw_fn=lambda d: d.rounded_rectangle(box, radius=radius, outline=(255, 255, 255, 118), width=max(2, int(round(3.5 * sc)))),
            gloss_alpha=44,
        )

    elif style == "shield":
        top_y = margin_y
        bot_y = h - margin_y
        mid_y = (top_y + bot_y) // 2
        notch = min(w // 7, int(round(52 * sc)))
        poly = [
            (margin_x + notch, top_y),
            (w - margin_x - notch, top_y),
            (w - margin_x, mid_y),
            (w - margin_x - notch, bot_y),
            (margin_x + notch, bot_y),
            (margin_x, mid_y),
        ]
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon(poly, fill=255)
        canvas.alpha_composite(_colorize_mask(mask, _rich_vgrad(bg1, bg2)))
        _badge_polish(
            mask,
            rim_draw_fn=lambda d: d.polygon(poly, outline=(255, 255, 255, 195), width=max(2, int(round(4.5 * sc)))),
            gloss_alpha=44,
        )

    elif style == "banner3d":
        dx = max(4, int(round(10 * sc)))
        dy = max(5, int(round(12 * sc)))
        radius = max(12, (h - 2 * margin_y - dy) // 2)
        depth_box = (margin_x + dx, margin_y + dy, w - margin_x, h - margin_y)
        d_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(d_mask).rounded_rectangle(depth_box, radius=radius, fill=255)
        canvas.alpha_composite(_colorize_mask(d_mask, (*outline_rgb, 255)))
        front_box = (margin_x, margin_y, w - margin_x - dx, h - margin_y - dy)
        f_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(f_mask).rounded_rectangle(front_box, radius=radius, fill=255)
        canvas.alpha_composite(_colorize_mask(f_mask, _rich_vgrad(bg1, bg2)))
        _badge_polish(
            f_mask,
            rim_draw_fn=lambda d: d.rounded_rectangle(front_box, radius=radius, outline=(255, 255, 255, 128), width=max(2, int(round(3.5 * sc)))),
            gloss_alpha=48,
            shadow_shift=0,
        )

    elif style == "dashed":
        box = (margin_x, margin_y, w - margin_x, h - margin_y)
        radius = min(int(round(44 * sc)), (h - 2 * margin_y) // 3)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
        canvas.alpha_composite(_colorize_mask(mask, _rich_vgrad(bg1, bg2)))
        _badge_polish(mask, gloss_alpha=42)
        inset = max(6, int(round(12 * sc)))
        x0, y0, x1, y1 = margin_x + inset, margin_y + inset, w - margin_x - inset, h - margin_y - inset
        sd = ImageDraw.Draw(canvas)
        sw = max(2, int(round(4 * sc)))
        dash = max(8, int(round(16 * sc)))
        gap = max(6, int(round(11 * sc)))
        x = x0 + radius // 2
        while x < x1 - radius // 2:
            x_end = min(x1 - radius // 2, x + dash)
            sd.line([(x, y0), (x_end, y0)], fill=(255, 255, 255, 232), width=sw)
            sd.line([(x, y1), (x_end, y1)], fill=(255, 255, 255, 232), width=sw)
            x += dash + gap
        y = y0 + max(8, int(round(14 * sc)))
        while y < y1 - max(8, int(round(14 * sc))):
            y_end = min(y1 - max(8, int(round(14 * sc))), y + dash)
            sd.line([(x0, y), (x0, y_end)], fill=(255, 255, 255, 232), width=sw)
            sd.line([(x1, y), (x1, y_end)], fill=(255, 255, 255, 232), width=sw)
            y += dash + gap

    elif style == "stripe":
        # Rich dark obsidian card tinted slightly toward palette + blazing glowing left accent bar!
        box = (margin_x, margin_y, w - margin_x, h - margin_y)
        radius = min(int(round(36 * sc)), (h - 2 * margin_y) // 3)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
        dark_top = tuple(max(12, int(14 + c * 0.14)) for c in bg1)
        dark_bot = tuple(max(8, int(10 + c * 0.08)) for c in outline_rgb)
        canvas.alpha_composite(_colorize_mask(mask, _linear_gradient(w, h, dark_top, dark_bot, horizontal=False)))
        bar_w = max(14, int(round(28 * sc)))
        bar_m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(bar_m).rectangle((margin_x, margin_y, margin_x + bar_w, h - margin_y), fill=255)
        bar_m = ImageChops.darker(bar_m, mask)
        canvas.alpha_composite(_colorize_mask(bar_m, _rich_vgrad(bg1, bg2)))
        _badge_polish(
            mask,
            rim_draw_fn=lambda d: d.rounded_rectangle(box, radius=radius, outline=(*glow_rgb, 185), width=max(2, int(round(3.5 * sc)))),
            gloss_alpha=28,
        )

    elif style == "double":
        box = (margin_x, margin_y, w - margin_x, h - margin_y)
        radius = min(int(round(46 * sc)), (h - 2 * margin_y) // 3)
        outer_m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(outer_m).rounded_rectangle(box, radius=radius, fill=255)
        canvas.alpha_composite(_colorize_mask(outer_m, _rich_vgrad(bg1, bg2)))
        _badge_polish(outer_m, gloss_alpha=42)
        gap1 = max(5, int(round(11 * sc)))
        gap2 = max(9, int(round(18 * sc)))
        inner_col = (255, 214, 68, 240) if template_fx == "official_crest" else (255, 255, 255, 225)
        inner_col2 = (255, 240, 175, 130) if template_fx == "official_crest" else (255, 255, 255, 118)
        frame_d = ImageDraw.Draw(canvas)
        frame_d.rounded_rectangle(
            (margin_x + gap1, margin_y + gap1, w - margin_x - gap1, h - margin_y - gap1),
            radius=max(6, radius - gap1),
            outline=inner_col,
            width=max(2, int(round(4.5 * sc))),
        )
        frame_d.rounded_rectangle(
            (margin_x + gap2, margin_y + gap2, w - margin_x - gap2, h - margin_y - gap2),
            radius=max(4, radius - gap2),
            outline=inner_col2,
            width=max(1, int(round(2 * sc))),
        )

    elif style == "ribbon":
        top_pts: list[tuple[float, float]] = []
        bot_pts: list[tuple[float, float]] = []
        steps = max(32, w // 18)
        amp = 18.0 * sc
        for i in range(steps + 1):
            t = i / steps
            x = margin_x + t * (w - 2 * margin_x)
            wave_y = math.sin(t * 2.0 * math.pi) * amp
            top_pts.append((x, margin_y + wave_y))
            bot_pts.append((x, h - margin_y + wave_y))
        poly = top_pts + list(reversed(bot_pts))
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon(poly, fill=255)
        canvas.alpha_composite(_colorize_mask(mask, _rich_vgrad(bg1, bg2)))
        _badge_polish(
            mask,
            rim_draw_fn=lambda d: d.polygon(poly, outline=(255, 255, 255, 120), width=max(2, int(round(3 * sc)))),
            gloss_alpha=42,
        )

    elif style == "luxury":
        box = (margin_x, margin_y, w - margin_x, h - margin_y)
        radius = min(72, (h - 2 * margin_y) // 3)
        glow_c = glow_rgb
        frame_c1 = tuple(min(255, int(c + (255 - c) * 0.58)) for c in glow_rgb)
        frame_c2 = bg1
        dark_start = tuple(max(8, int(c * 0.16)) for c in outline_rgb)
        dark_end = tuple(max(12, int(c * 0.38)) for c in bg1)

        glow_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(glow_mask).rounded_rectangle(box, radius=radius, fill=145)
        canvas.alpha_composite(_add_alpha_glow(glow_mask, glow_c, radius=13, intensity=0.58))

        inner_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(inner_mask).rounded_rectangle(box, radius=radius, fill=248)
        dark_grad = _linear_gradient(w, h, dark_start, dark_end, horizontal=False)
        canvas.alpha_composite(_colorize_mask(inner_mask, dark_grad))

        frame_mask = Image.new("L", (w, h), 0)
        fd = ImageDraw.Draw(frame_mask)
        fd.rounded_rectangle(box, radius=radius, outline=255, width=10)
        fd.rounded_rectangle(
            (margin_x + 18, margin_y + 18, w - margin_x - 18, h - margin_y - 18),
            radius=max(10, radius - 14),
            outline=200,
            width=3,
        )
        canvas.alpha_composite(_colorize_mask(frame_mask, _linear_gradient(w, h, frame_c1, frame_c2, horizontal=True)))

        sp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        spd = ImageDraw.Draw(sp)
        _draw_sparkle(spd, margin_x + 36, margin_y + 36, 14, (*frame_c1, 240))
        _draw_sparkle(spd, w - margin_x - 36, h - margin_y - 36, 12, (*glow_c, 225))
        canvas.alpha_composite(sp)

    elif style == "glass":
        box = (margin_x, margin_y, w - margin_x, h - margin_y)
        radius = (h - 2 * margin_y) // 2

        g_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(g_mask).rounded_rectangle(box, radius=radius, fill=148)
        canvas.alpha_composite(_colorize_mask(g_mask, _linear_gradient(w, h, bg1, bg2, horizontal=True)))

        shine = Image.new("L", (w, h), 0)
        ImageDraw.Draw(shine).rounded_rectangle(
            (margin_x + 12, margin_y + 10, w - margin_x - 12, h // 2),
            radius=max(10, radius // 2),
            fill=78,
        )
        shine = ImageChops.darker(shine, g_mask)
        canvas.alpha_composite(_colorize_mask(shine, (255, 255, 255, 255)))

        rim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(rim).rounded_rectangle(box, radius=radius, outline=(255, 255, 255, 195), width=6)
        canvas.alpha_composite(rim)

    from .template_fx import fx_safe_pads

    flat_badge = style in ("pill", "rounded", "square", "ticket", "ribbon", "chatbubble", "shield", "banner3d", "dashed", "stripe", "double")
    pad_inner_x = max(14, int(round((72 if style == "shield" else (56 if style in ("pill", "ticket", "stripe", "double") else (50 if has_bg else 32))) * sc)))
    pad_inner_y = max(10, int(round(((margin_y + (20 if len(lines) >= 2 else (36 if style in ("chatbubble", "double", "dashed") else 34)) * sc) if flat_badge else (64 * sc if style == "outline" else (58 * sc if has_bg else 44 * sc))))))
    fx_l, fx_r, fx_t, fx_b = fx_safe_pads(template_fx, w, h, sc) if (template_fx and style != "adaptive") else (0.0, 0.0, 0.0, 0.0)
    eff_left = max(pad_inner_x, int(round(fx_l)))
    eff_right = max(pad_inner_x, int(round(fx_r)))
    eff_top = max(pad_inner_y, int(round(fx_t + margin_y * 0.45))) if fx_t > 0 else pad_inner_y
    eff_bot = max(pad_inner_y, int(round(fx_b + margin_y * 0.45))) if fx_b > 0 else pad_inner_y
    avail_w = max(80, w - eff_left - eff_right)
    avail_h = max(48, h - eff_top - eff_bot)
    txt_x_shift = int(round((eff_left - eff_right) * 0.5))
    txt_y_shift = int(round((eff_top - eff_bot) * 0.5))
    # Reserve space for style-specific outline stroke so letters NEVER touch/cross the badge border!
    est_stroke_ratio = 0.0
    if style == "outline":
        est_stroke_ratio = 0.14
    elif style == "block3d":
        est_stroke_ratio = 0.10
    elif style == "neon":
        est_stroke_ratio = 0.06
    elif not flat_badge and style not in ("adaptive",):
        est_stroke_ratio = 0.08 if style == "text" else 0.04
    font_size = _fit_font_size(fonts, lines, font_key, avail_w, avail_h, stroke_ratio=est_stroke_ratio)

    fg_grad = _linear_gradient(w, h, fg1, fg2, horizontal=False)

    if flat_badge:
        text_rgb = fg1
        if style == "stripe" and (0.299 * fg1[0] + 0.587 * fg1[1] + 0.114 * fg1[2]) < 140:
            text_rgb = (248, 250, 252)
        # Subtle crisp grounding shadow so letters pop cleanly on bright emerald, gold, cyan & red!
        sh_m = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=max(1, int(round(3 * sc))), x_shift=txt_x_shift, y_shift=txt_y_shift + max(2, int(round(5 * sc))))
        canvas.alpha_composite(_add_alpha_glow(sh_m, (0, 0, 0), radius=max(1.5, 4.0 * sc), intensity=0.45))
        core_m = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=0, x_shift=txt_x_shift, y_shift=txt_y_shift)
        canvas.alpha_composite(_colorize_mask(core_m, (*text_rgb, 255)))
        if template_fx:
            from .template_fx import apply_template_fx_pillow

            canvas = apply_template_fx_pillow(canvas, template_fx, palette)
        return canvas

    if style == "adaptive":
        text_mask = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=0)
        canvas.alpha_composite(_colorize_mask(text_mask, (255, 255, 255, 255)))
        return canvas

    if style == "neon":
        core_mask = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=0)
        tube_mask = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=8)
        canvas.alpha_composite(_add_alpha_glow(tube_mask, glow_rgb, radius=24, intensity=0.95))
        canvas.alpha_composite(_add_alpha_glow(tube_mask, glow_rgb, radius=10, intensity=1.1))
        canvas.alpha_composite(_colorize_mask(tube_mask, (*glow_rgb, 235)))
        canvas.alpha_composite(_colorize_mask(core_mask, (255, 255, 255, 255)))
    elif style == "block3d":
        stroke_mask_outer = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=10)
        depth = 18
        for step in range(depth, 0, -2):
            m = _draw_runs_mask(
                (w, h), fonts, lines, font_key, font_size, stroke_width=6,
                x_shift=int(step * 0.55), y_shift=step,
            )
            shade = tuple(max(0, int(c * (0.42 + 0.35 * (1 - step / depth)))) for c in outline_rgb)
            canvas.alpha_composite(_colorize_mask(m, (*shade, 255)))
        canvas.alpha_composite(_colorize_mask(stroke_mask_outer, (*outline_rgb, 255)))
        top_mask = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=0)
        canvas.alpha_composite(_colorize_mask(top_mask, _linear_gradient(w, h, fg1, glow_rgb, horizontal=False)))
    elif style == "outline":
        ow = max(6, int(round(20 * sc)))
        mw = max(3, int(round(9 * sc)))
        outer = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=ow)
        mid = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=mw)
        core = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=0)
        sh = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=ow, y_shift=max(3, int(round(9 * sc))))
        canvas.alpha_composite(_add_alpha_glow(sh, (0, 0, 0), radius=max(2.0, 7 * sc), intensity=0.52))
        canvas.alpha_composite(_colorize_mask(outer, (*outline_rgb, 255)))
        canvas.alpha_composite(_colorize_mask(mid, (255, 255, 255, 255)))
        canvas.alpha_composite(_colorize_mask(core, _linear_gradient(w, h, bg2, glow_rgb, horizontal=True)))
    else:
        stroke_w = 14 if style == "text" else 5
        shadow_shift = 9 if style == "text" else 6
        shadow_m = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=stroke_w, x_shift=txt_x_shift, y_shift=txt_y_shift + shadow_shift)
        canvas.alpha_composite(_add_alpha_glow(shadow_m, (0, 0, 0), radius=8, intensity=0.65))
        if stroke_w > 0:
            out_m = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=stroke_w, x_shift=txt_x_shift, y_shift=txt_y_shift)
            out_color = outline_rgb
            canvas.alpha_composite(_colorize_mask(out_m, (*out_color, 255)))
        core_m = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=0, x_shift=txt_x_shift, y_shift=txt_y_shift)
        if style == "luxury":
            lux_top = tuple(min(255, int(c + (255 - c) * 0.78)) for c in glow_rgb)
            lux_bot = bg2 if palette.key != "black" else (148, 163, 184)
            canvas.alpha_composite(_colorize_mask(core_m, _linear_gradient(w, h, lux_top, lux_bot, horizontal=False)))
        elif style == "text":
            canvas.alpha_composite(_colorize_mask(core_m, _linear_gradient(w, h, fg1, glow_rgb, horizontal=False)))
        else:
            canvas.alpha_composite(_colorize_mask(core_m, fg_grad))

    if palette.key == "diamond" and style not in ("adaptive", "luxury"):
        sp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        spd = ImageDraw.Draw(sp)
        _draw_sparkle(spd, 46, 52, 18, (240, 249, 255, 240))
        _draw_sparkle(spd, w - 50, h - 56, 15, (186, 230, 253, 230))
        _draw_sparkle(spd, w - 76, 48, 11, (224, 242, 254, 210))
        canvas.alpha_composite(sp)

    if template_fx and style != "adaptive":
        from .template_fx import apply_template_fx_pillow

        canvas = apply_template_fx_pillow(canvas, template_fx, palette)

    return canvas


def _image_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _apply_preview_anim_frame_pillow(base_rgba: Image.Image, anim: str, frame_idx: int, total_frames: int) -> Image.Image:
    t = frame_idx / float(total_frames)
    w, h = base_rgba.size
    if anim == "breathe":
        # Smooth medium scale breath (±6%)
        s = 0.94 + 0.12 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
        scaled = base_rgba.resize((nw, nh), Image.Resampling.BILINEAR)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.paste(scaled, ((w - nw) // 2, (h - nh) // 2))
        return out
    if anim == "glow":
        # Smooth medium ambient halo + luminance pulse
        g_wave = 0.5 + 0.5 * math.sin(2.0 * math.pi * t)
        alpha = base_rgba.getchannel("A")
        halo_a = alpha.filter(ImageFilter.GaussianBlur(radius=9)).point(lambda v: int(v * (0.12 + 0.24 * g_wave)))
        halo = Image.new("RGBA", (w, h), (125, 211, 252, 255))
        halo.putalpha(halo_a)
        lit = base_rgba.copy()
        lift = Image.new("RGBA", (w, h), (255, 255, 255, int(round(32 * g_wave))))
        lift.putalpha(ImageChops.darker(lift.getchannel("A"), alpha))
        lit.alpha_composite(lift)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.alpha_composite(halo)
        out.alpha_composite(lit)
        return out
    if anim == "drift":
        # Smooth medium vertical float (±10px)
        dy = int(round(math.sin(2.0 * math.pi * t) * 10.0))
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.alpha_composite(base_rgba, (0, dy))
        return out
    if anim == "sheen":
        # Crisp medium diagonal mirror sweep
        out = base_rgba.copy()
        cx = int((-0.25 + t * 1.50) * w)
        band = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(band)
        bw = max(12, int(h * 0.14))
        bd.polygon(
            [(cx - bw, 0), (cx + bw // 2, 0), (cx - bw // 3, h), (cx - bw * 1.7, h)],
            fill=(255, 255, 255, 28),
        )
        band = band.filter(ImageFilter.GaussianBlur(14))
        band.putalpha(ImageChops.darker(band.getchannel("A"), out.getchannel("A")))
        out.alpha_composite(band)
        return out
    if anim == "fade":
        # Smooth medium opacity wave (56% <-> 100%)
        fade = 0.56 + 0.44 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        out = base_rgba.copy()
        out.putalpha(out.getchannel("A").point(lambda v: int(v * fade)))
        return out
    if anim == "tilt":
        # Smooth medium ±6.5° pendulum tilt
        angle = math.sin(2.0 * math.pi * t) * 6.5
        return base_rgba.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False)
    if anim == "sway":
        # Smooth medium ±12px horizontal glide
        dx = int(round(math.sin(2.0 * math.pi * t) * 12.0))
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.alpha_composite(base_rgba, (dx, 0))
        return out
    if anim == "pulse":
        s = 1.0 + 0.075 * math.sin(2.0 * math.pi * t)
        nw, nh = max(1, int(w * s)), max(1, int(h * s))
        scaled = base_rgba.resize((nw, nh), Image.Resampling.BILINEAR)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.paste(scaled, ((w - nw) // 2, (h - nh) // 2))
        return out
    if anim == "wave":
        # Smooth medium traveling horizontal sine ripple
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        slice_w = max(4, w // 48)
        for x in range(0, w, slice_w):
            sw = min(slice_w, w - x)
            phase = (x / max(1.0, w)) * 2.0 * math.pi - (2.0 * math.pi * t)
            dy = int(round(math.sin(phase) * 10.0))
            strip = base_rgba.crop((x, 0, x + sw, h))
            out.paste(strip, (x, dy))
        return out
    if anim == "reveal":
        if t < 0.45:
            p = 0.72 + 0.28 * (t / 0.45)
            nw, nh = max(1, int(w * p)), max(1, int(h * p))
            scaled = base_rgba.resize((nw, nh), Image.Resampling.BILINEAR)
            out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            out.paste(scaled, ((w - nw) // 2, (h - nh) // 2))
            return out
        if t > 0.78:
            fade = max(0.2, 1.0 - 0.8 * ((t - 0.78) / 0.22))
            out = base_rgba.copy()
            out.putalpha(out.getchannel("A").point(lambda v: int(v * fade)))
            return out
        return base_rgba.copy()
    if anim == "glitch":
        active = 0.42 <= t <= 0.56
        if not active:
            return base_rgba.copy()
        dx = 7 if frame_idx % 2 == 0 else -7
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.paste(base_rgba, (dx, 0))
        return out
    if anim == "rgb":
        # Pure-Pillow HSV hue cycle so Rainbow previews animate even without NumPy
        alpha_ch = base_rgba.getchannel("A")
        hsv = base_rgba.convert("RGB").convert("HSV")
        h_ch, s_ch, v_ch = hsv.split()
        shift = int(round(t * 255.0)) % 256
        h_rot = h_ch.point(lambda val: (val + shift) % 256)
        s_boost = s_ch.point(lambda val: max(val, 140) if val > 20 else val)
        shifted = Image.merge("HSV", (h_rot, s_boost, v_ch)).convert("RGBA")
        shifted.putalpha(alpha_ch)
        return shifted
    if anim == "shimmer":
        out = base_rgba.copy()
        cx = int((-0.25 + t * 1.5) * w)
        band = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(band)
        bw = max(16, int(h * 0.22))
        bd.polygon(
            [(cx - bw, 0), (cx + bw // 2, 0), (cx - bw // 2, h), (cx - bw * 2, h)],
            fill=(255, 255, 255, 26),
        )
        band = band.filter(ImageFilter.GaussianBlur(18))
        band.putalpha(ImageChops.darker(band.getchannel("A"), out.getchannel("A")))
        out.alpha_composite(band)
        return out
    return base_rgba.copy()


def _hue_shift_rgba(arr, shift_deg: float):
    rgb = arr[:, :, :3].astype(np.float32) / 255.0
    alpha = arr[:, :, 3:4]
    maxc = rgb.max(axis=2)
    minc = rgb.min(axis=2)
    delta = maxc - minc
    sat = np.where(maxc > 1e-4, delta / np.maximum(maxc, 1e-4), 0.0)
    h = np.zeros_like(maxc)
    mask = delta > 1e-4
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    h[mask & (maxc == r)] = ((g[mask & (maxc == r)] - b[mask & (maxc == r)]) / delta[mask & (maxc == r)]) % 6.0
    h[mask & (maxc == g)] = ((b[mask & (maxc == g)] - r[mask & (maxc == g)]) / delta[mask & (maxc == g)]) + 2.0
    h[mask & (maxc == b)] = ((r[mask & (maxc == b)] - g[mask & (maxc == b)]) / delta[mask & (maxc == b)]) + 4.0
    h = (h + (shift_deg / 60.0)) % 6.0
    new_sat = np.where((maxc > 0.25) & (sat < 0.25), 0.55, sat)
    v = maxc
    c = v * new_sat
    x = c * (1.0 - np.abs((h % 2.0) - 1.0))
    m = v - c
    out = np.zeros_like(rgb)
    i = np.floor(h).astype(np.int32) % 6
    for idx, (cr, cg, cb) in enumerate([(c, x, 0), (x, c, 0), (0, c, x), (0, x, c), (x, 0, c), (c, 0, x)]):
        cond = i == idx
        out[:, :, 0] = np.where(cond, cr + m, out[:, :, 0])
        out[:, :, 1] = np.where(cond, cg + m, out[:, :, 1])
        out[:, :, 2] = np.where(cond, cb + m, out[:, :, 2])
    out = np.where((maxc < 0.14)[:, :, None], rgb, out)
    return np.concatenate([np.clip(out * 255.0, 0, 255).astype(np.uint8), alpha], axis=2)


def _apply_animation_frame_np(base_rgba: Image.Image, anim: str, frame_idx: int, total_frames: int) -> Image.Image:
    t = frame_idx / float(total_frames)
    w, h = base_rgba.size
    arr = np.array(base_rgba, dtype=np.uint8)
    alpha = arr[:, :, 3]
    if anim == "breathe":
        s = 0.992 + 0.016 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
        scaled = base_rgba.resize((nw, nh), Image.Resampling.BILINEAR)
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        canvas.paste(scaled, ((w - nw) // 2, (h - nh) // 2))
        return canvas
    if anim == "glow":
        g_lvl = 0.14 + 0.30 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        alpha_ch = base_rgba.getchannel("A")
        halo_a = alpha_ch.filter(ImageFilter.GaussianBlur(radius=9)).point(lambda v: int(v * g_lvl))
        halo = Image.new("RGBA", (w, h), (255, 255, 255, 255))
        halo.putalpha(halo_a)
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        canvas.alpha_composite(halo)
        canvas.alpha_composite(base_rgba)
        return canvas
    if anim == "drift":
        dy = int(round(math.sin(2.0 * math.pi * t) * 2.5))
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        canvas.alpha_composite(base_rgba, (0, dy))
        return canvas
    if anim == "sheen":
        return _apply_preview_anim_frame_pillow(base_rgba, "sheen", frame_idx, total_frames)
    if anim == "fade":
        fade = 0.78 + 0.22 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        out = base_rgba.copy()
        out.putalpha(out.getchannel("A").point(lambda v: int(v * fade)))
        return out
    if anim == "tilt":
        angle = math.sin(2.0 * math.pi * t) * 1.8
        return base_rgba.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False)
    if anim == "sway":
        dx = int(round(math.sin(2.0 * math.pi * t) * 2.5))
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        canvas.alpha_composite(base_rgba, (dx, 0))
        return canvas
    if anim == "shimmer":
        sweep_t = min(1.0, t / 0.72) if t <= 0.72 else -1.0
        if sweep_t < 0:
            return base_rgba.copy()
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        center = (-0.25 * w) + sweep_t * (1.5 * w)
        band_w = max(18.0, h * 0.28)
        dist = (xx - center) + (yy - h * 0.5) * 0.55
        strength = np.exp(-0.5 * (dist / (band_w * 0.42)) ** 2) * 0.22 * (alpha.astype(np.float32) / 255.0)
        out = arr.astype(np.float32)
        for ch in range(3):
            out[:, :, ch] += (255.0 - out[:, :, ch]) * strength
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGBA")
    if anim == "breathe":
        # Ultra-low-movement serene 1.6% scale breath
        s = 0.992 + 0.016 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
        scaled = base_rgba.resize((nw, nh), Image.Resampling.BILINEAR)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.paste(scaled, ((w - nw) // 2, (h - nh) // 2))
        return out
    if anim == "glow":
        # Zero movement — gentle ambient light halo + soft inner luminance pulse (visible on light & dark!)
        g_wave = 0.5 + 0.5 * math.sin(2.0 * math.pi * t)
        alpha = base_rgba.getchannel("A")
        halo_a = alpha.filter(ImageFilter.GaussianBlur(radius=8)).point(lambda v: int(v * (0.10 + 0.20 * g_wave)))
        halo = Image.new("RGBA", (w, h), (125, 211, 252, 255))
        halo.putalpha(halo_a)
        lit = base_rgba.copy()
        lift = Image.new("RGBA", (w, h), (255, 255, 255, int(round(22 * g_wave))))
        lift.putalpha(ImageChops.darker(lift.getchannel("A"), alpha))
        lit.alpha_composite(lift)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.alpha_composite(halo)
        out.alpha_composite(lit)
        return out
    if anim == "drift":
        # Micro whisper-soft vertical float (±2.5px)
        dy = int(round(math.sin(2.0 * math.pi * t) * 2.5))
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.alpha_composite(base_rgba, (0, dy))
        return out
    if anim == "sheen":
        # Zero movement — thin razor-clean mirror highlight sliding gently across
        out = base_rgba.copy()
        cx = int((-0.20 + t * 1.40) * w)
        band = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(band)
        bw = max(10, int(h * 0.13))
        bd.polygon(
            [(cx - bw, 0), (cx + bw // 2, 0), (cx - bw // 3, h), (cx - bw * 1.7, h)],
            fill=(255, 255, 255, 38),
        )
        band = band.filter(ImageFilter.GaussianBlur(5))
        band.putalpha(ImageChops.darker(band.getchannel("A"), out.getchannel("A")))
        out.alpha_composite(band)
        return out
    if anim == "fade":
        # Zero movement — slow silky opacity pulse (78% <-> 100%)
        fade = 0.78 + 0.22 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        out = base_rgba.copy()
        out.putalpha(out.getchannel("A").point(lambda v: int(v * fade)))
        return out
    if anim == "tilt":
        # Ultra-gentle feather-light ±1.8° tilt
        angle = math.sin(2.0 * math.pi * t) * 1.8
        return base_rgba.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False)
    if anim == "sway":
        # Calm slow ±2.5px horizontal glide
        dx = int(round(math.sin(2.0 * math.pi * t) * 2.5))
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.alpha_composite(base_rgba, (dx, 0))
        return out
    if anim == "pulse":
        s = 1.0 + 0.055 * math.sin(2.0 * math.pi * t)
        glow_boost = 0.22 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
        scaled = base_rgba.resize((nw, nh), Image.Resampling.BILINEAR)
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        canvas.paste(scaled, ((w - nw) // 2, (h - nh) // 2))
        if glow_boost > 0.02:
            sa = np.array(canvas, dtype=np.float32)
            a_norm = sa[:, :, 3:4] / 255.0
            sa[:, :, :3] += (255.0 - sa[:, :, :3]) * (glow_boost * a_norm)
            return Image.fromarray(np.clip(sa, 0, 255).astype(np.uint8), mode="RGBA")
        return canvas
    if anim == "wave":
        x = np.arange(w, dtype=np.float32)
        wavelength = max(160.0, w / 1.4)
        shifts = np.round(np.sin(2.0 * math.pi * (x / wavelength - t)) * 6.5).astype(np.int32)
        out = np.zeros_like(arr)
        for col in range(w):
            dy = int(shifts[col])
            if dy == 0:
                out[:, col, :] = arr[:, col, :]
            elif dy > 0:
                out[dy:, col, :] = arr[: h - dy, col, :]
            else:
                out[: h + dy, col, :] = arr[-dy:, col, :]
        return Image.fromarray(out, mode="RGBA")
    if anim == "rgb":
        return Image.fromarray(_hue_shift_rgba(arr, t * 360.0), mode="RGBA")
    if anim == "reveal":
        out = arr.astype(np.float32)
        if t < 0.40:
            edge = (t / 0.40) * (w + 30) - 15
            xx = np.arange(w, dtype=np.float32)[None, :]
            mask = np.clip((edge - xx) / 18.0, 0.0, 1.0)
            out[:, :, 3] *= mask
            spark = np.exp(-0.5 * ((xx - edge) / 10.0) ** 2) * (out[:, :, 3] > 0)
            out[:, :, :3] += (255.0 - out[:, :, :3]) * spark[:, :, None] * 0.8
        elif t > 0.82:
            out[:, :, 3] *= max(0.0, 1.0 - (t - 0.82) / 0.18)
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGBA")
    if anim == "glitch":
        active = (0.15 <= t <= 0.23) or (0.58 <= t <= 0.65)
        if not active:
            return base_rgba.copy()
        shift = 5 if (frame_idx % 2 == 0) else -4
        out = np.zeros_like(arr)
        out[:, :, 0] = np.roll(arr[:, :, 0], shift, axis=1)
        out[:, :, 1] = arr[:, :, 1]
        out[:, :, 2] = np.roll(arr[:, :, 2], -shift, axis=1)
        out[:, :, 3] = np.maximum(
            arr[:, :, 3],
            np.maximum(np.roll(arr[:, :, 3], shift, axis=1), np.roll(arr[:, :, 3], -shift, axis=1)) // 2,
        )
        band_y = (h // 3) + (frame_idx * 7) % (h // 3)
        out[band_y : min(h, band_y + 8)] = np.roll(out[band_y : min(h, band_y + 8)], shift * 2, axis=1)
        return Image.fromarray(out, mode="RGBA")
    return base_rgba.copy()


def _encode_webm_vp9_alpha(frames_rgba: list, fps: int = ANIM_FPS) -> bytes:
    if not VIDEO_AVAILABLE:
        raise RuntimeError(
            "WEBM video encoding requires PyAV + NumPy (not installed on this host). Use Animated TGS or Static PNG."
        )
    data = b""
    for crf in ("30", "36", "42", "48", "54"):
        buf = io.BytesIO()
        container = av.open(buf, mode="w", format="webm")
        stream = container.add_stream("libvpx-vp9", rate=fps)
        stream.width = TILE_SIZE
        stream.height = TILE_SIZE
        stream.pix_fmt = "yuva420p"
        stream.options = {
            "crf": crf,
            "b": "0",
            "auto-alt-ref": "0",
            "lag-in-frames": "0",
            "deadline": "good",
            "cpu-used": "4",
            "alpha_bits": "8",
        }
        for arr in frames_rgba:
            vf = av.VideoFrame.from_ndarray(arr, format="rgba")
            for pkt in stream.encode(vf):
                container.mux(pkt)
        for pkt in stream.encode():
            container.mux(pkt)
        container.close()
        data = buf.getvalue()
        if len(data) <= MAX_WEBM_BYTES:
            return data
    return data


def _make_static_preview(banner_rgba: Image.Image, tile_px: int = TILE_SIZE, dark_bg: bool = False) -> bytes:
    # Guard Telegram PHOTO_INVALID_DIMENSIONS: cap max width & keep aspect ratio safe (<= 7:1)
    if banner_rgba.width > 1200:
        ratio = 1200.0 / banner_rgba.width
        banner_rgba = banner_rgba.resize(
            (1200, max(40, int(round(banner_rgba.height * ratio)))),
            Image.Resampling.LANCZOS,
        )
    bw, bh = banner_rgba.size
    pad_x, pad_y = 48, 36
    pw = max(480, bw + pad_x * 2)
    ph = max(240, bh + pad_y * 2)
    if pw > ph * 7:
        ph = int(math.ceil(pw / 7))
    bg = (11, 18, 32, 255) if dark_bg else (255, 255, 255, 255)
    card = Image.new("RGBA", (pw, ph), bg)
    ox = (pw - bw) // 2
    oy = (ph - bh) // 2
    card.alpha_composite(banner_rgba, (ox, oy))
    return _image_to_png_bytes(card.convert("RGB"))


def _make_gif_preview_media(frames_rgba: list[Image.Image], step: int = 2, dark_bg: bool = False) -> PreviewMedia:
    sample = frames_rgba[::step]
    bw, bh = sample[0].size
    pad_x, pad_y = 40, 32
    pw = max(420, bw + pad_x * 2)
    ph = max(200, bh + pad_y * 2)
    if pw > ph * 7:
        ph = int(math.ceil(pw / 7))
    bg_color = (11, 18, 32, 255) if dark_bg else (255, 255, 255, 255)
    ox = (pw - bw) // 2
    oy = (ph - bh) // 2
    rgb_frames: list[Image.Image] = []
    for fr in sample:
        card = Image.new("RGBA", (pw, ph), bg_color)
        card.alpha_composite(fr, (ox, oy))
        rgb_frames.append(card.convert("RGB"))
    return encode_preview_animation(rgb_frames, frame_duration_ms=220, stem="preview", gif_colors=128)


def _make_gif_preview(frames_rgba: list[Image.Image], step: int = 2, dark_bg: bool = False) -> bytes:
    return _make_gif_preview_media(frames_rgba, step=step, dark_bg=dark_bg).data


def _compose_letters_preview(tiles_img: list[Image.Image]) -> Image.Image:
    cols = min(8, max(1, len(tiles_img)))
    rows = int(math.ceil(len(tiles_img) / cols))
    sheet = Image.new("RGBA", (cols * TILE_SIZE, rows * TILE_SIZE), (0, 0, 0, 0))
    for i, im in enumerate(tiles_img):
        r, c = divmod(i, cols)
        sheet.alpha_composite(im, (c * TILE_SIZE, r * TILE_SIZE))
    return sheet


def _chunk_text_for_tgs(lines: list[str], max_chunk: int = 6) -> list[str]:
    """Split long sentences cleanly into readable TGS word/chunk tokens.

    Preserves RTL Arabic/Persian words intact so cursive joining & reading order never break!
    """
    from .bidi_text import has_rtl_script

    raw = " ".join(lines).strip()
    words = raw.split()
    if not words:
        return ["?"]
    tokens: list[str] = []
    for w in words:
        # Never slice Arabic/Persian words mid-word!
        if has_rtl_script(w) or len(w) <= max_chunk:
            tokens.append(w)
        else:
            for i in range(0, len(w), max_chunk):
                tokens.append(w[i : i + max_chunk])
    # Keep words whole in banner mode — never split a single word into individual letters!
    return tokens[:120]


class EmojiRenderer:
    def __init__(self, fonts: FontManager, max_tiles_banner: int = 16) -> None:
        self.fonts = fonts
        self.max_tiles_banner = max_tiles_banner
        self.video_available = VIDEO_AVAILABLE
        self.tgs_available = TGS_AVAILABLE

    def resolve_format(self, opts: RenderOptions) -> str:
        if opts.animation == "none":
            return "static"
        if opts.fmt == "video":
            return "video"
        if opts.fmt == "tgs":
            return "animated"
        return "static"

    def estimate_count(self, opts: RenderOptions) -> int:
        lines = _normalize_lines(opts.text, opts.lines, opts.uppercase, opts.lowercase)
        if opts.mode == "badge":
            return 1
        if opts.mode == "letters":
            return max(1, len(_extract_letter_chars(" ".join(lines), opts.unique_letters)))
        return estimate_banner_tiles(self.fonts, lines, opts.font, opts.style, opts.tiles, self.max_tiles_banner, template_fx=opts.template_fx)

    def _build_base_strip(self, opts: RenderOptions) -> tuple[list[Image.Image], list[str], Image.Image, int, int]:
        lines = _normalize_lines(opts.text, opts.lines, opts.uppercase, opts.lowercase)
        palette = resolve_palette(opts.color)

        if opts.mode == "badge":
            hi = _render_styled_canvas(self.fonts, lines, TILE_SIZE * SCALE, TILE_SIZE * SCALE, opts.style, palette, opts.font, template_fx=opts.template_fx)
            tile = hi.resize((TILE_SIZE, TILE_SIZE), Image.Resampling.LANCZOS)
            return [tile], [" ".join(lines)], tile, 1, 1

        if opts.mode == "letters":
            chars = _extract_letter_chars(" ".join(lines), opts.unique_letters) or ["?"]
            tiles_img: list[Image.Image] = []
            for ch in chars:
                hi = _render_styled_canvas(self.fonts, [ch], TILE_SIZE * SCALE, TILE_SIZE * SCALE, opts.style, palette, opts.font, template_fx=opts.template_fx)
                tiles_img.append(hi.resize((TILE_SIZE, TILE_SIZE), Image.Resampling.LANCZOS))
            sheet = _compose_letters_preview(tiles_img)
            cols = min(8, len(tiles_img))
            rows = int(math.ceil(len(tiles_img) / cols))
            return tiles_img, chars, sheet, cols, rows

        n_tiles = estimate_banner_tiles(self.fonts, lines, opts.font, opts.style, opts.tiles, self.max_tiles_banner, template_fx=opts.template_fx)
        # Keep peak RAM safe on 256 MiB free containers when rendering very wide banners
        eff_scale = 2 if n_tiles >= 10 else SCALE
        hi = _render_styled_canvas(self.fonts, lines, n_tiles * TILE_SIZE * eff_scale, TILE_SIZE * eff_scale, opts.style, palette, opts.font, template_fx=opts.template_fx)
        full = hi.resize((n_tiles * TILE_SIZE, TILE_SIZE), Image.Resampling.LANCZOS)
        tiles_img = [full.crop((i * TILE_SIZE, 0, (i + 1) * TILE_SIZE, TILE_SIZE)) for i in range(n_tiles)]
        labels = [f"tile_{i + 1}" for i in range(n_tiles)]
        return tiles_img, labels, full, n_tiles, 1

    def render_preview(self, opts: RenderOptions) -> RenderResult:
        needs_repaint = opts.style == "adaptive"
        sticker_fmt = self.resolve_format(opts)
        tiles_img, _labels, sheet, cols, rows = self._build_base_strip(opts)
        dark_bg = needs_repaint or opts.color == "white" or opts.style in ("neon", "luxury") or bool(opts.template_fx)

        if sticker_fmt != "static" and opts.animation != "none" and not needs_repaint:
            n_prev = 10
            # Downscale each frame immediately before retaining to keep peak RAM low on 256 MiB containers
            target_size = None
            if sheet.width > 480:
                ratio = 480.0 / sheet.width
                target_size = (480, max(54, int(sheet.height * ratio)))
            anim_frames: list[Image.Image] = []
            for i in range(n_prev):
                fr = (
                    _apply_animation_frame_np(sheet, opts.animation, i, n_prev)
                    if (sticker_fmt == "video" and VIDEO_AVAILABLE)
                    else _apply_preview_anim_frame_pillow(sheet, opts.animation, i, n_prev)
                )
                if target_size is not None:
                    fr = fr.resize(target_size, Image.Resampling.BILINEAR)
                anim_frames.append(fr)
            pm = _make_gif_preview_media(anim_frames, step=1, dark_bg=dark_bg)
            return RenderResult(
                tiles=[],
                preview_bytes=pm.data,
                preview_is_gif=True,
                needs_repainting=needs_repaint,
                sticker_format=sticker_fmt,
                tile_count=self.estimate_count(opts),
                width_tiles=cols,
                height_tiles=rows,
                preview_media=pm,
            )

        preview_scaled = sheet.resize((sheet.width * 2, sheet.height * 2), Image.Resampling.LANCZOS)
        static_png = _make_static_preview(preview_scaled, tile_px=TILE_SIZE * 2, dark_bg=dark_bg)
        with Image.open(io.BytesIO(static_png)) as card_im:
            rgb_card = card_im.convert("RGB")
            pm = encode_preview_animation([rgb_card, rgb_card], frame_duration_ms=500, stem="preview", gif_colors=160)
        return RenderResult(
            tiles=[],
            preview_bytes=pm.data,
            preview_is_gif=True,
            needs_repainting=needs_repaint,
            sticker_format=sticker_fmt,
            tile_count=self.estimate_count(opts),
            width_tiles=cols,
            height_tiles=rows,
            preview_media=pm,
        )

    def render_pack_assets(
        self,
        opts: RenderOptions,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> RenderResult:
        needs_repaint = opts.style == "adaptive"
        sticker_fmt = self.resolve_format(opts)
        palette = resolve_palette(opts.color)
        lines = _normalize_lines(opts.text, opts.lines, opts.uppercase, opts.lowercase)
        tiles_img, labels, sheet, cols, rows = self._build_base_strip(opts)

        if sticker_fmt == "video":
            if needs_repaint:
                raise RuntimeError("Adaptive color (needs_repainting) is supported on Static PNG and Animated TGS, not WEBM video.")
            if not VIDEO_AVAILABLE:
                raise RuntimeError("WEBM video encoding requires PyAV/NumPy (not installed on this 256MB server). Switch format to Animated TGS or Static PNG.")
            total = len(tiles_img)
            rendered: list[RenderedEmoji] = []
            if opts.mode == "letters":
                for idx, (tile_im, lbl) in enumerate(zip(tiles_img, labels)):
                    frames_np = [np.array(_apply_animation_frame_np(tile_im, opts.animation, fi, ANIM_FRAMES), dtype=np.uint8) for fi in range(ANIM_FRAMES)]
                    rendered.append(RenderedEmoji(f"letter_{idx + 1:03d}.webm", _encode_webm_vp9_alpha(frames_np), "video", opts.emoji_alt, lbl))
                    if on_progress:
                        on_progress(idx + 1, total)
                prev = _make_static_preview(sheet.resize((sheet.width * 2, sheet.height * 2), Image.Resampling.LANCZOS), tile_px=TILE_SIZE * 2)
                return RenderResult(rendered, prev, False, False, "video", total, cols, rows)

            full_frames = [_apply_animation_frame_np(sheet, opts.animation, fi, ANIM_FRAMES) for fi in range(ANIM_FRAMES)]
            for idx in range(total):
                tile_np = [np.array(fr.crop((idx * TILE_SIZE, 0, (idx + 1) * TILE_SIZE, TILE_SIZE)), dtype=np.uint8) for fr in full_frames]
                rendered.append(RenderedEmoji(f"tile_{idx + 1:02d}.webm", _encode_webm_vp9_alpha(tile_np), "video", opts.emoji_alt, labels[idx]))
                if on_progress:
                    on_progress(idx + 1, total)
            return RenderResult(rendered, _make_gif_preview(full_frames), True, False, "video", total, cols, rows)

        if sticker_fmt == "animated":
            if not TGS_AVAILABLE or render_tgs_emoji is None:
                raise RuntimeError("TGS vector engine requires fontTools. Install requirements-lite.txt.")
            rendered = []
            if opts.mode == "banner":
                n_tiles = estimate_banner_tiles(self.fonts, lines, opts.font, opts.style, opts.tiles, self.max_tiles_banner, template_fx=opts.template_fx)
                banner_text = "\n".join(lines).strip() or "?"
                for idx in range(n_tiles):
                    tgs_bytes = render_tgs_emoji(
                        fonts=self.fonts,
                        text=banner_text,
                        style=opts.style,
                        palette=palette,
                        font_key=opts.font,
                        animation=opts.animation,
                        needs_repainting=needs_repaint,
                        template_fx=opts.template_fx,
                        already_shaped=True,
                        tile_index=idx,
                        tile_count=n_tiles,
                    )
                    rendered.append(RenderedEmoji(f"banner_{idx + 1:02d}.tgs", tgs_bytes, "animated", opts.emoji_alt, f"tile_{idx + 1}"))
                    if on_progress:
                        on_progress(idx + 1, n_tiles)
                prev_res = self.render_preview(opts)
                return RenderResult(rendered, prev_res.preview_bytes, prev_res.preview_is_gif, needs_repaint, "animated", n_tiles, prev_res.width_tiles, prev_res.height_tiles)

            if opts.mode == "letters":
                tokens = _extract_letter_chars(" ".join(lines), opts.unique_letters) or ["?"]
            else:
                tokens = [" ".join(lines).strip() or "?"]

            total = len(tokens)
            for idx, tok in enumerate(tokens):
                tgs_bytes = render_tgs_emoji(
                    fonts=self.fonts,
                    text=tok,
                    style=opts.style,
                    palette=palette,
                    font_key=opts.font,
                    animation=opts.animation,
                    needs_repainting=needs_repaint,
                    template_fx=opts.template_fx,
                    already_shaped=True,
                )
                rendered.append(RenderedEmoji(f"anim_{idx + 1:03d}.tgs", tgs_bytes, "animated", opts.emoji_alt, tok))
                if on_progress:
                    on_progress(idx + 1, total)
            prev_res = self.render_preview(opts)
            return RenderResult(rendered, prev_res.preview_bytes, prev_res.preview_is_gif, needs_repaint, "animated", total, prev_res.width_tiles, prev_res.height_tiles)

        total = len(tiles_img)
        rendered = []
        for idx, (im, lbl) in enumerate(zip(tiles_img, labels)):
            rendered.append(RenderedEmoji(f"emoji_{idx + 1:03d}.png", _image_to_png_bytes(im), "static", opts.emoji_alt, lbl))
            if on_progress:
                on_progress(idx + 1, total)
        prev = _make_static_preview(sheet.resize((sheet.width * 2, sheet.height * 2), Image.Resampling.LANCZOS), tile_px=TILE_SIZE * 2)
        return RenderResult(rendered, prev, False, needs_repaint, "static", total, cols, rows)

    def split_image_to_tiles(
        self,
        image_bytes: bytes,
        cols: int,
        rows: int,
        emoji_alt: str = "🖼",
        rounded: bool = True,
    ) -> RenderResult:
        from .image_studio import validate_image_safety

        validate_image_safety(image_bytes)
        cols = max(1, min(cols, 10))
        rows = max(1, min(rows, 10))
        src = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
        target_w, target_h = cols * TILE_SIZE, rows * TILE_SIZE
        src_ratio = src.width / max(1, src.height)
        tgt_ratio = target_w / target_h
        if src_ratio > tgt_ratio:
            new_h, new_w = target_h, int(round(target_h * src_ratio))
        else:
            new_w, new_h = target_w, int(round(target_w / src_ratio))
        resized = src.resize((new_w, new_h), Image.Resampling.LANCZOS)
        cropped = resized.crop(((new_w - target_w) // 2, (new_h - target_h) // 2, (new_w - target_w) // 2 + target_w, (new_h - target_h) // 2 + target_h))
        if rounded:
            mask = Image.new("L", (target_w, target_h), 0)
            r = max(10, min(target_w, target_h) // 12)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, target_w - 1, target_h - 1), radius=r, fill=255)
            cropped.putalpha(ImageChops.darker(cropped.getchannel("A"), mask))
        tiles: list[RenderedEmoji] = []
        idx = 1
        for r_i in range(rows):
            for c_i in range(cols):
                tile = cropped.crop((c_i * TILE_SIZE, r_i * TILE_SIZE, (c_i + 1) * TILE_SIZE, (r_i + 1) * TILE_SIZE))
                tiles.append(RenderedEmoji(f"grid_{idx:02d}.png", _image_to_png_bytes(tile), "static", emoji_alt, f"{c_i+1},{r_i+1}"))
                idx += 1
        prev = _make_static_preview(cropped.resize((cropped.width * 2, cropped.height * 2), Image.Resampling.LANCZOS), tile_px=TILE_SIZE * 2)
        return RenderResult(tiles, prev, False, False, "static", len(tiles), cols, rows)
