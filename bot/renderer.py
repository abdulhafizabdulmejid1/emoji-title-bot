from __future__ import annotations

import io
import math
from dataclasses import dataclass
from typing import Callable

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

try:
    import av
    import numpy as np

    VIDEO_AVAILABLE = True
except ImportError:
    av = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]
    VIDEO_AVAILABLE = False

from .fonts import FontManager
from .presets import ColorPalette, RenderOptions, hex_to_rgb, resolve_palette

TILE_SIZE = 100
SCALE = 3  # 3x supersampling for razor-sharp edges & anti-aliasing
MAX_WEBM_BYTES = 250 * 1024  # Strictly under Telegram's 256 KB limit
ANIM_FPS = 30
ANIM_FRAMES = 60  # 2.0 seconds exact seamless loop


@dataclass
class RenderedEmoji:
    filename: str
    data: bytes
    is_video: bool
    alt: str


@dataclass
class RenderResult:
    tiles: list[RenderedEmoji]
    preview_bytes: bytes
    preview_is_gif: bool
    needs_repainting: bool
    tile_count: int
    width_tiles: int
    height_tiles: int


def _normalize_lines(text: str, lines_mode: int, uppercase: bool) -> list[str]:
    raw = text.strip().replace("\r\n", "\n").replace("\r", "\n")
    if uppercase:
        raw = raw.upper()

    if "|" in raw:
        parts = [p.strip() for p in raw.split("|") if p.strip()]
        return parts[:2] if parts else [""]
    if "\n" in raw:
        parts = [p.strip() for p in raw.split("\n") if p.strip()]
        return parts[:2] if parts else [""]

    if lines_mode >= 2 and " " in raw:
        words = raw.split()
        if len(words) >= 2:
            # Split words into two balanced lines
            best_idx = 1
            best_diff = 10**9
            for i in range(1, len(words)):
                left = " ".join(words[:i])
                right = " ".join(words[i:])
                diff = abs(len(left) - len(right))
                if diff < best_diff:
                    best_diff = diff
                    best_idx = i
            return [" ".join(words[:best_idx]), " ".join(words[best_idx:])]
    return [raw]


def estimate_banner_tiles(
    fonts: FontManager,
    lines: list[str],
    font_key: str,
    style: str,
    requested_tiles: int = 0,
    max_tiles: int = 12,
) -> int:
    if requested_tiles > 0:
        return max(1, min(requested_tiles, max_tiles))

    probe_size = 180
    pad_x = 64 if style in ("pill", "luxury", "glass") else 34
    max_w = 0.0
    for line in lines:
        w = _measure_line_width(fonts, line, font_key, probe_size)
        if w > max_w:
            max_w = w

    # Account for two lines using smaller per-line font height (~0.42 of canvas height)
    target_canvas_h = 300.0
    if len(lines) == 1:
        effective_ratio = (max_w + pad_x * 2) / target_canvas_h
        # Slight horizontal generosity so wide titles read big and clear
        tiles = int(math.ceil(effective_ratio * 0.90))
    else:
        scaled_w = max_w * 0.54 + pad_x * 2
        tiles = int(math.ceil((scaled_w / target_canvas_h) * 0.92))

    # Clamp nicely
    return max(2 if len("".join(lines)) >= 4 else 1, min(tiles, max_tiles))


def _measure_line_width(fonts: FontManager, line: str, font_key: str, size: int) -> float:
    if not line:
        return 0.0
    width = 0.0
    for seg, f in fonts.split_runs(line, font_key, size):
        if hasattr(f, "getlength"):
            width += float(f.getlength(seg))
        else:
            bb = f.getbbox(seg)
            width += float(bb[2] - bb[0])
    return width


def _measure_line_bounds(
    fonts: FontManager, line: str, font_key: str, size: int
) -> tuple[float, int, int]:
    """Return (advance_width, top_offset_from_baseline, bottom_offset_from_baseline)."""
    if not line:
        return 0.0, -size, 0
    width = 0.0
    min_top = 10**9
    max_bot = -10**9
    for seg, f in fonts.split_runs(line, font_key, size):
        try:
            bb = f.getbbox(seg, anchor="ls")
            min_top = min(min_top, bb[1])
            max_bot = max(max_bot, bb[3])
        except (TypeError, ValueError):
            bb = f.getbbox(seg)
            min_top = min(min_top, -(bb[3] - bb[1]))
            max_bot = max(max_bot, 0)
        if hasattr(f, "getlength"):
            width += float(f.getlength(seg))
        else:
            width += float(bb[2] - bb[0])
    if min_top > max_bot:
        min_top, max_bot = -size, 0
    return width, int(min_top), int(max_bot)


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
) -> int:
    lo, hi = 18, 260
    best = lo
    while lo <= hi:
        mid = (lo + hi) // 2
        total_h = 0.0
        fits_w = True
        for idx, line in enumerate(lines):
            lw, top, bot = _measure_line_bounds(fonts, line, font_key, mid)
            if lw > max_w:
                fits_w = False
                break
            total_h += (bot - top)
            if idx < len(lines) - 1:
                total_h += mid * line_gap_ratio
        if fits_w and total_h <= max_h:
            best = mid
            lo = mid + 2
        else:
            hi = mid - 2
    return best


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
    w, h = canvas_size
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)

    metrics = [_measure_line_bounds(fonts, line, font_key, font_size) for line in lines]
    gap = font_size * line_gap_ratio
    total_h = sum(bot - top for _, top, bot in metrics) + gap * max(0, len(lines) - 1)
    cur_y = (h - total_h) / 2.0 + y_shift

    for line, (lw, top, bot) in zip(lines, metrics):
        baseline_y = cur_y - top
        cur_x = (w - lw) / 2.0 + x_shift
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
        cur_y += (bot - top) + gap
    return mask


def _colorize_mask(mask: Image.Image, fill_rgba: Image.Image | tuple[int, int, int, int]) -> Image.Image:
    w, h = mask.size
    if isinstance(fill_rgba, tuple):
        layer = Image.new("RGBA", (w, h), fill_rgba)
    else:
        layer = fill_rgba.copy()
    layer.putalpha(mask)
    return layer


def _add_alpha_glow(mask: Image.Image, color_rgb: tuple[int, int, int], radius: float, intensity: float = 1.0) -> Image.Image:
    blurred = mask.filter(ImageFilter.GaussianBlur(radius=radius))
    if intensity != 1.0:
        alpha = blurred.point(lambda p: max(0, min(255, int(round(p * intensity)))))
    else:
        alpha = blurred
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
) -> Image.Image:
    """Render full supersampled RGBA canvas for a banner, badge, or single letter."""
    w, h = width_px, height_px
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    fg1 = hex_to_rgb(palette.fg_start)
    fg2 = hex_to_rgb(palette.fg_end)
    bg1 = hex_to_rgb(palette.bg_start)
    bg2 = hex_to_rgb(palette.bg_end)
    outline_rgb = hex_to_rgb(palette.outline)
    glow_rgb = hex_to_rgb(palette.glow)

    has_bg = style in ("pill", "luxury", "glass")
    margin_x = 12 if has_bg else 18
    margin_y = 22 if has_bg else 20

    # 1) Background ribbon spanning all tiles seamlessly
    if style == "pill":
        pill_box = (margin_x, margin_y, w - margin_x, h - margin_y)
        radius = (h - 2 * margin_y) // 2

        # Soft drop shadow underneath ribbon
        shadow_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(shadow_mask).rounded_rectangle(
            (margin_x, margin_y + 10, w - margin_x, h - margin_y + 10),
            radius=radius,
            fill=115,
        )
        shadow = Image.new("RGBA", (w, h), (0, 0, 0, 255))
        shadow.putalpha(shadow_mask.filter(ImageFilter.GaussianBlur(10)))
        canvas.alpha_composite(shadow)

        # Gradient fill pill
        pill_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(pill_mask).rounded_rectangle(pill_box, radius=radius, fill=255)
        bg_grad = _linear_gradient(w, h, bg1, bg2, horizontal=True)
        canvas.alpha_composite(_colorize_mask(pill_mask, bg_grad))

        # Subtle glossy top band
        gloss_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(gloss_mask).rounded_rectangle(
            (margin_x + 8, margin_y + 6, w - margin_x - 8, margin_y + int((h - 2 * margin_y) * 0.45)),
            radius=max(10, radius // 2),
            fill=48,
        )
        gloss_mask = ImageChops.darker(gloss_mask, pill_mask)
        canvas.alpha_composite(_colorize_mask(gloss_mask, (255, 255, 255, 255)))

        # Crisp border rim
        rim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(rim).rounded_rectangle(pill_box, radius=radius, outline=(255, 255, 255, 95), width=6)
        canvas.alpha_composite(rim)

    elif style == "luxury":
        box = (margin_x, margin_y, w - margin_x, h - margin_y)
        radius = min(72, (h - 2 * margin_y) // 3)

        # Deep warm outer glow
        glow_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(glow_mask).rounded_rectangle(box, radius=radius, fill=140)
        canvas.alpha_composite(_add_alpha_glow(glow_mask, (251, 191, 36), radius=12, intensity=0.55))

        # Dark luxury interior
        inner_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(inner_mask).rounded_rectangle(box, radius=radius, fill=248)
        dark_grad = _linear_gradient(w, h, (18, 18, 22), (38, 30, 14), horizontal=False)
        canvas.alpha_composite(_colorize_mask(inner_mask, dark_grad))

        # Gold outer & inner frames
        frame_mask = Image.new("L", (w, h), 0)
        fd = ImageDraw.Draw(frame_mask)
        fd.rounded_rectangle(box, radius=radius, outline=255, width=10)
        fd.rounded_rectangle(
            (margin_x + 18, margin_y + 18, w - margin_x - 18, h - margin_y - 18),
            radius=max(10, radius - 14),
            outline=200,
            width=3,
        )
        gold_grad = _linear_gradient(w, h, (254, 243, 199), (217, 119, 6), horizontal=True)
        canvas.alpha_composite(_colorize_mask(frame_mask, gold_grad))

        # Corner sparkles
        sp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        spd = ImageDraw.Draw(sp)
        _draw_sparkle(spd, margin_x + 36, margin_y + 36, 13, (254, 243, 199, 235))
        _draw_sparkle(spd, w - margin_x - 36, h - margin_y - 36, 11, (251, 191, 36, 220))
        canvas.alpha_composite(sp)

    elif style == "glass":
        box = (margin_x, margin_y, w - margin_x, h - margin_y)
        radius = (h - 2 * margin_y) // 2

        g_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(g_mask).rounded_rectangle(box, radius=radius, fill=145)
        glass_grad = _linear_gradient(w, h, bg1, bg2, horizontal=True)
        canvas.alpha_composite(_colorize_mask(g_mask, glass_grad))

        shine = Image.new("L", (w, h), 0)
        ImageDraw.Draw(shine).rounded_rectangle(
            (margin_x + 12, margin_y + 10, w - margin_x - 12, h // 2),
            radius=max(10, radius // 2),
            fill=75,
        )
        shine = ImageChops.darker(shine, g_mask)
        canvas.alpha_composite(_colorize_mask(shine, (255, 255, 255, 255)))

        rim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(rim).rounded_rectangle(box, radius=radius, outline=(255, 255, 255, 190), width=6)
        canvas.alpha_composite(rim)

    # 2) Compute optimal font size filling the canvas cleanly
    pad_inner_x = 58 if has_bg else 28
    pad_inner_y = 58 if has_bg else 34
    avail_w = max(80, w - 2 * pad_inner_x)
    avail_h = max(80, h - 2 * pad_inner_y)
    font_size = _fit_font_size(fonts, lines, font_key, avail_w, avail_h)

    # 3) Text rendering per style
    fg_grad = _linear_gradient(w, h, fg1, fg2, horizontal=False)

    if style == "adaptive":
        # Pure solid white mask so Telegram needs_repainting tints it to user theme/text color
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
        return canvas

    if style == "block3d":
        stroke_mask_outer = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=10)
        # Extrusion steps
        depth = 18
        for step in range(depth, 0, -2):
            m = _draw_runs_mask(
                (w, h), fonts, lines, font_key, font_size, stroke_width=6,
                x_shift=int(step * 0.55), y_shift=step
            )
            shade = tuple(max(0, int(c * (0.42 + 0.35 * (1 - step / depth)))) for c in outline_rgb)
            canvas.alpha_composite(_colorize_mask(m, (*shade, 255)))
        canvas.alpha_composite(_colorize_mask(stroke_mask_outer, (*outline_rgb, 255)))
        top_mask = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=0)
        top_grad = _linear_gradient(w, h, fg1, glow_rgb, horizontal=False)
        canvas.alpha_composite(_colorize_mask(top_mask, top_grad))
        return canvas

    if style == "outline":
        outer = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=22)
        mid = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=10)
        core = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=0)
        # Subtle shadow
        sh = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=22, y_shift=10)
        canvas.alpha_composite(_add_alpha_glow(sh, (0, 0, 0), radius=8, intensity=0.55))
        canvas.alpha_composite(_colorize_mask(outer, (*outline_rgb, 255)))
        canvas.alpha_composite(_colorize_mask(mid, (255, 255, 255, 255)))
        fill_grad = _linear_gradient(w, h, bg2, glow_rgb, horizontal=True)
        canvas.alpha_composite(_colorize_mask(core, fill_grad))
        return canvas

    # Default clean high-contrast text (used inside pill, luxury, glass, and 'text')
    stroke_w = 14 if style == "text" else 5
    shadow_shift = 9 if style == "text" else 6
    shadow_m = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=stroke_w, y_shift=shadow_shift)
    canvas.alpha_composite(_add_alpha_glow(shadow_m, (0, 0, 0), radius=8, intensity=0.65))

    if stroke_w > 0:
        out_m = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=stroke_w)
        out_color = outline_rgb if style != "luxury" else (35, 24, 5)
        canvas.alpha_composite(_colorize_mask(out_m, (*out_color, 255)))

    core_m = _draw_runs_mask((w, h), fonts, lines, font_key, font_size, stroke_width=0)
    if style == "luxury":
        gold_text = _linear_gradient(w, h, (255, 251, 235), (245, 158, 11), horizontal=False)
        canvas.alpha_composite(_colorize_mask(core_m, gold_text))
    elif style == "text":
        text_grad = _linear_gradient(w, h, fg1, glow_rgb, horizontal=False)
        canvas.alpha_composite(_colorize_mask(core_m, text_grad))
    else:
        canvas.alpha_composite(_colorize_mask(core_m, fg_grad))

    return canvas


def _image_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _hue_shift_rgba(arr: np.ndarray, shift_deg: float) -> np.ndarray:
    """Fast vectorized HSV hue shift keeping near-white/near-black and alpha intact."""
    rgb = arr[:, :, :3].astype(np.float32) / 255.0
    alpha = arr[:, :, 3:4]
    maxc = rgb.max(axis=2)
    minc = rgb.min(axis=2)
    delta = maxc - minc
    sat = np.where(maxc > 1e-4, delta / np.maximum(maxc, 1e-4), 0.0)

    # Shift strongly colored pixels more; give subtle tint even to bright text
    h = np.zeros_like(maxc)
    mask = delta > 1e-4
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    rm = mask & (maxc == r)
    gm = mask & (maxc == g)
    bm = mask & (maxc == b)
    h[rm] = ((g[rm] - b[rm]) / delta[rm]) % 6.0
    h[gm] = ((b[gm] - r[gm]) / delta[gm]) + 2.0
    h[bm] = ((r[bm] - g[bm]) / delta[bm]) + 4.0

    h = (h + (shift_deg / 60.0)) % 6.0
    # Boost saturation slightly on mid/bright pixels when low saturation so rainbow reads nicely
    new_sat = np.where((maxc > 0.25) & (sat < 0.25), 0.55, sat)
    v = maxc

    c = v * new_sat
    x = c * (1.0 - np.abs((h % 2.0) - 1.0))
    m = v - c

    out = np.zeros_like(rgb)
    i = np.floor(h).astype(np.int32) % 6
    conds = [
        (i == 0, (c, x, 0)),
        (i == 1, (x, c, 0)),
        (i == 2, (0, c, x)),
        (i == 3, (0, x, c)),
        (i == 4, (x, 0, c)),
        (i == 5, (c, 0, x)),
    ]
    for cond, (cr, cg, cb) in conds:
        out[:, :, 0] = np.where(cond, cr + m, out[:, :, 0])
        out[:, :, 1] = np.where(cond, cg + m, out[:, :, 1])
        out[:, :, 2] = np.where(cond, cb + m, out[:, :, 2])

    # Keep pure dark shadows/outlines untouched
    dark_mask = maxc < 0.14
    out = np.where(dark_mask[:, :, None], rgb, out)
    out_u8 = np.clip(out * 255.0, 0, 255).astype(np.uint8)
    return np.concatenate([out_u8, alpha], axis=2)


def _apply_animation_frame(base_rgba: Image.Image, anim: str, frame_idx: int, total_frames: int) -> Image.Image:
    """Apply frame t of a seamless loop animation across the ENTIRE full-width banner."""
    t = frame_idx / float(total_frames)
    w, h = base_rgba.size
    arr = np.array(base_rgba, dtype=np.uint8)
    alpha = arr[:, :, 3]

    if anim == "shimmer":
        # Diagonal glossy light band sweeping smoothly from left (-0.35w) to right (1.35w)
        # Active sweep on 0..0.72, calm shine hold on 0.72..1.0
        sweep_t = min(1.0, t / 0.72) if t <= 0.72 else -1.0
        if sweep_t < 0:
            return base_rgba.copy()
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        center = (-0.25 * w) + sweep_t * (1.5 * w)
        band_w = max(24.0, h * 0.42)
        dist = (xx - center) + (yy - h * 0.5) * 0.55
        strength = np.exp(-0.5 * (dist / (band_w * 0.42)) ** 2) * 0.72
        strength *= (alpha.astype(np.float32) / 255.0)
        out = arr.astype(np.float32)
        out[:, :, 0] = out[:, :, 0] + (255.0 - out[:, :, 0]) * strength
        out[:, :, 1] = out[:, :, 1] + (255.0 - out[:, :, 1]) * strength
        out[:, :, 2] = out[:, :, 2] + (255.0 - out[:, :, 2]) * strength
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGBA")

    if anim == "pulse":
        s = 1.0 + 0.055 * math.sin(2.0 * math.pi * t)
        glow_boost = 0.22 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        nw = max(1, int(round(w * s)))
        nh = max(1, int(round(h * s)))
        scaled = base_rgba.resize((nw, nh), Image.Resampling.BILINEAR)
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ox = (w - nw) // 2
        oy = (h - nh) // 2
        canvas.paste(scaled, (ox, oy))
        if glow_boost > 0.02:
            sa = np.array(canvas, dtype=np.float32)
            a_norm = sa[:, :, 3:4] / 255.0
            sa[:, :, :3] = sa[:, :, :3] + (255.0 - sa[:, :, :3]) * (glow_boost * a_norm)
            return Image.fromarray(np.clip(sa, 0, 255).astype(np.uint8), mode="RGBA")
        return canvas

    if anim == "wave":
        # Vertical sinusoidal wave travelling seamlessly across all tiles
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
        shifted = _hue_shift_rgba(arr, t * 360.0)
        return Image.fromarray(shifted, mode="RGBA")

    if anim == "reveal":
        # Wipe in 0..0.40, hold 0.40..0.82, fade out 0.82..1.0
        out = arr.astype(np.float32)
        if t < 0.40:
            p = t / 0.40
            edge = p * (w + 30) - 15
            xx = np.arange(w, dtype=np.float32)[None, :]
            mask = np.clip((edge - xx) / 18.0, 0.0, 1.0)
            out[:, :, 3] *= mask
            # Bright leading sparkle edge
            spark = np.exp(-0.5 * ((xx - edge) / 10.0) ** 2) * (out[:, :, 3] > 0)
            out[:, :, :3] += (255.0 - out[:, :, :3]) * spark[:, :, None] * 0.8
        elif t > 0.82:
            fade = max(0.0, 1.0 - (t - 0.82) / 0.18)
            out[:, :, 3] *= fade
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGBA")

    if anim == "glitch":
        # Crisp readable base with brief energetic RGB-split bursts
        active = (0.15 <= t <= 0.23) or (0.58 <= t <= 0.65)
        if not active:
            return base_rgba.copy()
        shift = 5 if (frame_idx % 2 == 0) else -4
        out = np.zeros_like(arr)
        # Red shifted left, Cyan/Blue shifted right
        r_src = np.roll(arr[:, :, 0], shift, axis=1)
        b_src = np.roll(arr[:, :, 2], -shift, axis=1)
        a_r = np.roll(arr[:, :, 3], shift, axis=1)
        a_b = np.roll(arr[:, :, 3], -shift, axis=1)
        out[:, :, 0] = r_src
        out[:, :, 1] = arr[:, :, 1]
        out[:, :, 2] = b_src
        out[:, :, 3] = np.maximum(arr[:, :, 3], np.maximum(a_r, a_b) // 2)
        # Slice tear on middle band
        band_y = (h // 3) + (frame_idx * 7) % (h // 3)
        band_h = 8
        out[band_y : min(h, band_y + band_h)] = np.roll(
            out[band_y : min(h, band_y + band_h)], shift * 2, axis=1
        )
        return Image.fromarray(out, mode="RGBA")

    return base_rgba.copy()


def _encode_webm_vp9_alpha(frames_rgba: list[np.ndarray], fps: int = ANIM_FPS) -> bytes:
    """Encode 100x100 RGBA frames into VP9 WebM with true 8-bit alpha under 256 KB."""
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


def _make_static_preview(banner_rgba: Image.Image, tile_px: int = TILE_SIZE) -> bytes:
    """Composite banner onto a sleek dark Telegram-style rounded card so transparency reads clearly."""
    bw, bh = banner_rgba.size
    pad = 24
    pw = max(360, bw + pad * 2)
    ph = bh + pad * 2
    card = Image.new("RGBA", (pw, ph), (17, 24, 39, 255))
    # Subtle dark diagonal checkerboard for clear transparency preview
    draw = ImageDraw.Draw(card)
    cell = 16
    for y in range(0, ph, cell):
        for x in range(0, pw, cell):
            if ((x // cell) + (y // cell)) % 2 == 0:
                draw.rectangle((x, y, x + cell, y + cell), fill=(24, 33, 51, 255))
    ox = (pw - bw) // 2
    oy = (ph - bh) // 2
    card.alpha_composite(banner_rgba, (ox, oy))
    # Faint tile separator lines aligned strictly to real 100x100 tile cuts
    if bw > tile_px:
        for tx in range(tile_px, bw, tile_px):
            lx = ox + tx
            for yy in range(oy + 4, oy + bh - 4, 8):
                draw.line((lx, yy, lx, min(oy + bh - 4, yy + 3)), fill=(255, 255, 255, 55), width=1)
    if bh > tile_px:
        for ty in range(tile_px, bh, tile_px):
            ly = oy + ty
            for xx in range(ox + 4, ox + bw - 4, 8):
                draw.line((xx, ly, min(ox + bw - 4, xx + 3), ly), fill=(255, 255, 255, 55), width=1)
    return _image_to_png_bytes(card.convert("RGB"))


def _make_gif_preview(frames_rgba: list[Image.Image]) -> bytes:
    """Create a lightweight animated GIF preview on dark Telegram-style background."""
    sample = frames_rgba[::2]  # 15 fps smooth preview, half size
    bw, bh = sample[0].size
    pad = 16
    pw = max(240, bw + pad * 2)
    ph = bh + pad * 2
    bg_color = (17, 24, 39, 255)
    ox = (pw - bw) // 2
    oy = (ph - bh) // 2
    gif_frames: list[Image.Image] = []
    for fr in sample:
        card = Image.new("RGBA", (pw, ph), bg_color)
        card.alpha_composite(fr, (ox, oy))
        gif_frames.append(card.convert("RGB").quantize(colors=128))
    buf = io.BytesIO()
    gif_frames[0].save(
        buf,
        format="GIF",
        save_all=True,
        append_images=gif_frames[1:],
        duration=int(1000 / 15),
        loop=0,
        optimize=True,
    )
    return buf.getvalue()


def _compose_letters_preview(tiles_img: list[Image.Image]) -> Image.Image:
    cols = min(8, max(1, len(tiles_img)))
    rows = int(math.ceil(len(tiles_img) / cols))
    w = cols * TILE_SIZE
    h = rows * TILE_SIZE
    sheet = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for i, im in enumerate(tiles_img):
        r, c = divmod(i, cols)
        sheet.alpha_composite(im, (c * TILE_SIZE, r * TILE_SIZE))
    return sheet


def _unique_non_space_chars(text: str) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for ch in text:
        if ch.isspace() or ch == "|":
            continue
        if ch not in seen:
            seen.add(ch)
            out.append(ch)
    return out


class EmojiRenderer:
    def __init__(self, fonts: FontManager, max_tiles_banner: int = 12) -> None:
        self.fonts = fonts
        self.max_tiles_banner = max_tiles_banner
        self.video_available = VIDEO_AVAILABLE

    def estimate_count(self, opts: RenderOptions) -> int:
        lines = _normalize_lines(opts.text, opts.lines, opts.uppercase)
        if opts.mode == "badge":
            return 1
        if opts.mode == "letters":
            chars = _unique_non_space_chars(" ".join(lines))
            return max(1, min(len(chars), 50))
        return estimate_banner_tiles(
            self.fonts, lines, opts.font, opts.style, opts.tiles, self.max_tiles_banner
        )

    def _build_base_strip(self, opts: RenderOptions) -> tuple[list[Image.Image], Image.Image, int, int]:
        """Return (list of 100x100 RGBA tile bases, preview composite RGBA, cols, rows)."""
        lines = _normalize_lines(opts.text, opts.lines, opts.uppercase)
        palette = resolve_palette(opts.color)

        if opts.mode == "badge":
            hi = _render_styled_canvas(
                self.fonts, lines, TILE_SIZE * SCALE, TILE_SIZE * SCALE, opts.style, palette, opts.font
            )
            tile = hi.resize((TILE_SIZE, TILE_SIZE), Image.Resampling.LANCZOS)
            return [tile], tile, 1, 1

        if opts.mode == "letters":
            chars = _unique_non_space_chars(" ".join(lines))[:50] or ["?"]
            tiles_img: list[Image.Image] = []
            for ch in chars:
                hi = _render_styled_canvas(
                    self.fonts, [ch], TILE_SIZE * SCALE, TILE_SIZE * SCALE, opts.style, palette, opts.font
                )
                tiles_img.append(hi.resize((TILE_SIZE, TILE_SIZE), Image.Resampling.LANCZOS))
            sheet = _compose_letters_preview(tiles_img)
            cols = min(8, len(tiles_img))
            rows = int(math.ceil(len(tiles_img) / cols))
            return tiles_img, sheet, cols, rows

        # Default: seamless wide Title Banner split across N 100x100 tiles
        n_tiles = estimate_banner_tiles(
            self.fonts, lines, opts.font, opts.style, opts.tiles, self.max_tiles_banner
        )
        hi_w = n_tiles * TILE_SIZE * SCALE
        hi_h = TILE_SIZE * SCALE
        hi = _render_styled_canvas(self.fonts, lines, hi_w, hi_h, opts.style, palette, opts.font)
        full = hi.resize((n_tiles * TILE_SIZE, TILE_SIZE), Image.Resampling.LANCZOS)
        tiles_img = [
            full.crop((i * TILE_SIZE, 0, (i + 1) * TILE_SIZE, TILE_SIZE))
            for i in range(n_tiles)
        ]
        return tiles_img, full, n_tiles, 1

    def render_preview(self, opts: RenderOptions) -> RenderResult:
        """Render lightweight preview only (PNG for static, GIF for animated)."""
        needs_repaint = opts.style == "adaptive"
        tiles_img, sheet, cols, rows = self._build_base_strip(opts)

        if opts.fmt == "video" and not needs_repaint and VIDEO_AVAILABLE:
            anim_frames = [
                _apply_animation_frame(sheet, opts.animation, idx, ANIM_FRAMES)
                for idx in range(ANIM_FRAMES)
            ]
            preview_bytes = _make_gif_preview(anim_frames)
            is_gif = True
        else:
            # Upscale 2x slightly for crisp chat preview card
            preview_scaled = sheet.resize((sheet.width * 2, sheet.height * 2), Image.Resampling.LANCZOS)
            preview_bytes = _make_static_preview(preview_scaled, tile_px=TILE_SIZE * 2)
            is_gif = False

        return RenderResult(
            tiles=[],
            preview_bytes=preview_bytes,
            preview_is_gif=is_gif,
            needs_repainting=needs_repaint,
            tile_count=len(tiles_img),
            width_tiles=cols,
            height_tiles=rows,
        )

    def render_pack_assets(
        self,
        opts: RenderOptions,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> RenderResult:
        """Render final Telegram-compliant 100x100 PNG or VP9 WebM alpha tiles."""
        needs_repaint = opts.style == "adaptive"
        use_video = opts.fmt == "video" and not needs_repaint and VIDEO_AVAILABLE
        tiles_img, sheet, cols, rows = self._build_base_strip(opts)
        total = len(tiles_img)
        rendered: list[RenderedEmoji] = []

        if not use_video:
            for idx, im in enumerate(tiles_img):
                rendered.append(
                    RenderedEmoji(
                        filename=f"tile_{idx + 1:02d}.png",
                        data=_image_to_png_bytes(im),
                        is_video=False,
                        alt=opts.emoji_alt,
                    )
                )
                if on_progress:
                    on_progress(idx + 1, total)
            preview_scaled = sheet.resize((sheet.width * 2, sheet.height * 2), Image.Resampling.LANCZOS)
            preview_bytes = _make_static_preview(preview_scaled, tile_px=TILE_SIZE * 2)
            return RenderResult(
                tiles=rendered,
                preview_bytes=preview_bytes,
                preview_is_gif=False,
                needs_repainting=needs_repaint,
                tile_count=total,
                width_tiles=cols,
                height_tiles=rows,
            )

        # Animated VP9 WebM with alpha — animate full banner together so shimmer/wave/rgb sync seamlessly across tiles!
        if opts.mode == "letters":
            for idx, tile_im in enumerate(tiles_img):
                frames_np = [
                    np.array(_apply_animation_frame(tile_im, opts.animation, fi, ANIM_FRAMES), dtype=np.uint8)
                    for fi in range(ANIM_FRAMES)
                ]
                webm_bytes = _encode_webm_vp9_alpha(frames_np, fps=ANIM_FPS)
                rendered.append(
                    RenderedEmoji(
                        filename=f"tile_{idx + 1:02d}.webm",
                        data=webm_bytes,
                        is_video=True,
                        alt=opts.emoji_alt,
                    )
                )
                if on_progress:
                    on_progress(idx + 1, total)
            preview_bytes = _make_static_preview(
                sheet.resize((sheet.width * 2, sheet.height * 2), Image.Resampling.LANCZOS),
                tile_px=TILE_SIZE * 2,
            )
            return RenderResult(
                tiles=rendered,
                preview_bytes=preview_bytes,
                preview_is_gif=False,
                needs_repainting=False,
                tile_count=total,
                width_tiles=cols,
                height_tiles=rows,
            )

        # Banner or badge animated seamlessly as one whole canvas, then sliced per frame!
        full_frames: list[Image.Image] = [
            _apply_animation_frame(sheet, opts.animation, fi, ANIM_FRAMES)
            for fi in range(ANIM_FRAMES)
        ]
        for idx in range(total):
            tile_frames_np = [
                np.array(
                    fr.crop((idx * TILE_SIZE, 0, (idx + 1) * TILE_SIZE, TILE_SIZE)),
                    dtype=np.uint8,
                )
                for fr in full_frames
            ]
            webm_bytes = _encode_webm_vp9_alpha(tile_frames_np, fps=ANIM_FPS)
            rendered.append(
                RenderedEmoji(
                    filename=f"tile_{idx + 1:02d}.webm",
                    data=webm_bytes,
                    is_video=True,
                    alt=opts.emoji_alt,
                )
            )
            if on_progress:
                on_progress(idx + 1, total)

        preview_bytes = _make_gif_preview(full_frames)
        return RenderResult(
            tiles=rendered,
            preview_bytes=preview_bytes,
            preview_is_gif=True,
            needs_repainting=False,
            tile_count=total,
            width_tiles=cols,
            height_tiles=rows,
        )

    def split_image_to_tiles(
        self,
        image_bytes: bytes,
        cols: int,
        rows: int,
        emoji_alt: str = "🖼",
        rounded: bool = True,
    ) -> RenderResult:
        """Slice any photo/logo into a cols x rows grid of 100x100 transparent PNG custom emojis."""
        cols = max(1, min(cols, 10))
        rows = max(1, min(rows, 10))
        src = Image.open(io.BytesIO(image_bytes)).convert("RGBA")

        target_w = cols * TILE_SIZE
        target_h = rows * TILE_SIZE

        # Cover-crop smoothly to fill grid
        src_ratio = src.width / max(1, src.height)
        tgt_ratio = target_w / target_h
        if src_ratio > tgt_ratio:
            new_h = target_h
            new_w = int(round(new_h * src_ratio))
        else:
            new_w = target_w
            new_h = int(round(new_w / src_ratio))
        resized = src.resize((new_w, new_h), Image.Resampling.LANCZOS)
        left = (new_w - target_w) // 2
        top = (new_h - target_h) // 2
        cropped = resized.crop((left, top, left + target_w, top + target_h))

        if rounded:
            mask = Image.new("L", (target_w, target_h), 0)
            r = max(10, min(target_w, target_h) // 12)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, target_w - 1, target_h - 1), radius=r, fill=255)
            # Combine with original alpha
            new_a = ImageChops.darker(cropped.getchannel("A"), mask)
            cropped.putalpha(new_a)

        tiles: list[RenderedEmoji] = []
        idx = 1
        for r_i in range(rows):
            for c_i in range(cols):
                box = (c_i * TILE_SIZE, r_i * TILE_SIZE, (c_i + 1) * TILE_SIZE, (r_i + 1) * TILE_SIZE)
                tile = cropped.crop(box)
                tiles.append(
                    RenderedEmoji(
                        filename=f"grid_{idx:02d}.png",
                        data=_image_to_png_bytes(tile),
                        is_video=False,
                        alt=emoji_alt,
                    )
                )
                idx += 1

        preview_bytes = _make_static_preview(
            cropped.resize((cropped.width * 2, cropped.height * 2), Image.Resampling.LANCZOS),
            tile_px=TILE_SIZE * 2,
        )
        return RenderResult(
            tiles=tiles,
            preview_bytes=preview_bytes,
            preview_is_gif=False,
            needs_repainting=False,
            tile_count=len(tiles),
            width_tiles=cols,
            height_tiles=rows,
        )
