"""Professional Image-to-Sticker & Custom Emoji Studio (pure Pillow — 256 MiB RAM safe).

Features:
- Always renders an animated GIF live preview (`edit_media(InputMediaAnimation)`) so every
  design change updates seamlessly in-place with zero spam.
- 8 pro shapes with soft drop shadows: Cutout, Diamond Glow, Circle, Rounded, Square,
  Polaroid, Glass Card, Original.
- 7 ultra-smooth animations: Shine Sweep, Glow Pulse, Float, Heartbeat, Sway, Shimmer, Still.
- 8 border palettes (incl. exact Diamond #2C88CF->#57ABE7, metallic Gold, Sunset, Obsidian).
- 7 color-grade filters: Normal, Vivid, Bright, B&W, Warm, Cool, Retro (vintage vignette).
- Smart corner flood-fill Background Removal with soft edge feathering.
- Bold outlined / Polaroid caption text overlay (English + Amharic via FontManager).
- Fallback emoji selector, Sticker (512px) or Custom Emoji (100px), plus optional append.
"""
from __future__ import annotations

import io
import json
import math
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
import warnings

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

# Hard safety limits against PNG/WebP decompression bombs on 256 MiB free containers
MAX_IMAGE_BYTES = 5 * 1024 * 1024   # 5 MB max download size
MAX_IMAGE_PIXELS = 16_000_000       # 4000 x 4000 max pixel area
MAX_IMAGE_SIDE = 4096
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
warnings.simplefilter("error", Image.DecompressionBombWarning)

from .bidi_text import shape_for_render
from .config import BASE_DIR
from .fonts import FontManager
from .mp4_preview import PreviewMedia, encode_preview_animation
from .renderer import RenderedEmoji, _image_to_png_bytes

DRAFT_DIR = BASE_DIR / "data" / "img_drafts"
CANVAS = 512
PREVIEW_SIZE = 240
GIF_FRAMES = 14
GIF_DURATION_MS = 175  # ~2.5s silky slow loop, fast ~1.5s render!

IMG_STYLES: dict[str, tuple[str, str, str]] = {
    "cutout": ("✨", "Die-Cut", "ነጭ ጠርዝ"),
    "diamond": ("💎", "Diamond Glow", "ሰማያዊ ብርሃን"),
    "circle": ("⚪", "Circle Ring", "ክብ"),
    "rounded": ("💟", "Squircle", "ክብ ማዕዘን"),
    "hexagon": ("⬡", "Hexagon", "ባለ 6 ጎን"),
    "badge": ("🏷", "Stamp Tag", "ቲኬት ፍሬም"),
    "double": ("🖼", "Double Ring", "ድርብ ፍሬም"),
    "neoncard": ("💡", "Neon Card", "አንጸባራቂ ካርድ"),
    "polaroid": ("📸", "Polaroid", "ፖላሮይድ"),
    "glass": ("🪟", "Glass Card", "መስታወት"),
    "square": ("🟪", "Frame", "ካሬ ፍሬም"),
    "original": ("🖼", "Clean Fit", "ንፁህ"),
}

IMG_BORDERS: dict[str, tuple[str, str, tuple[tuple[int, int, int], tuple[int, int, int]] | None]] = {
    "diamond": ("💎", "Diamond", ((44, 136, 207), (87, 171, 231))),
    "cyber": ("💠", "Cyber Cyan", ((8, 145, 178), (34, 211, 238))),
    "aurora": ("🌌", "Aurora", ((5, 150, 105), (99, 102, 241))),
    "white": ("🤍", "White", ((255, 255, 255), (226, 232, 240))),
    "gold": ("🟡", "Gold", ((245, 158, 11), (254, 240, 138))),
    "rosegold": ("🌹", "Rose Gold", ((190, 24, 93), (251, 113, 133))),
    "emerald": ("🟢", "Emerald", ((16, 185, 129), (52, 211, 153))),
    "purple": ("🟣", "Purple", ((109, 40, 217), (192, 132, 252))),
    "pink": ("💗", "Neon Pink", ((236, 72, 153), (244, 114, 182))),
    "crimson": ("🔴", "Crimson", ((153, 27, 27), (239, 68, 68))),
    "sunset": ("🌅", "Sunset", ((249, 115, 22), (236, 72, 153))),
    "silver": ("🩶", "Silver", ((71, 85, 105), (148, 163, 184))),
    "obsidian": ("🖤", "Obsidian", ((15, 23, 42), (51, 65, 85))),
    "none": ("🚫", "No Border", None),
}

IMG_FILTERS: dict[str, tuple[str, str, str]] = {
    "none": ("🚫", "Original", "መደበኛ"),
    "crisp": ("✨", "Crisp HD", "ጥርት ያለ"),
    "vivid": ("🌈", "Vivid", "ደማቅ"),
    "bright": ("☀️", "Bright", "ብሩህ"),
    "cinema": ("🎬", "Cinema", "ሲኒማ"),
    "pastel": ("🌸", "Soft Pastel", "ለስላሳ"),
    "sepia": ("☕", "Sepia", "ሴፒያ"),
    "gray": ("🖤", "B&W", "ጥቁርና ነጭ"),
    "warm": ("🔥", "Warm", "ሞቃት"),
    "cool": ("❄️", "Cool", "ቀዝቃዛ"),
    "retro": ("🎞", "Retro", "ድሮ ዘመን"),
}

IMG_ANIMS: dict[str, tuple[str, str, str]] = {
    "shine": ("✨", "Shine", "አንጸባራቂ"),
    "breathe": ("🫁", "Soft Breathe", "ረጋ ያለ ትንፋሽ"),
    "glow": ("🌟", "Soft Glow", "ለስላሳ ብርሃን"),
    "drift": ("🍃", "Micro Drift", "ቀስ ያለ ንፋስ"),
    "tilt": ("🪶", "Feather Tilt", "ቀስ ያለ ማዘንበል"),
    "fade": ("🌫️", "Silk Fade", "ለስላሳ መደብዘዝ"),
    "pulse": ("💎", "Glow Pulse", "የሚያበራ"),
    "float": ("🎈", "Float", "ተንሳፋፊ"),
    "heartbeat": ("💓", "Heartbeat", "ምት"),
    "sway": ("🌀", "Sway", "የሚወዛወዝ"),
    "shimmer": ("🌈", "Shimmer", "ቀለም ፍሰት"),
    "none": ("🚫", "Still", "ቋሚ"),
}

EMOJI_CHOICES: tuple[str, ...] = ("💎", "🔥", "❤️", "😂", "👍", "✨", "👑", "🚀", "💰", "🎯")


@dataclass
class ImageDraftOptions:
    style: str = "diamond"
    border: str = "diamond"
    flt: str = "none"
    anim: str = "shine"
    bg_remove: bool = False
    shadow: bool = True
    caption: str = ""
    emoji: str = "💎"
    output: str = "sticker"  # "sticker" (512x512) | "emoji" (100x100)
    append_pack_name: str = ""
    photo_file_id: str = ""  # Permanent Telegram file_id stored in Supabase so restarts never lose drafts!

    def to_json(self) -> str:
        return json.dumps(asdict(self), separators=(",", ":"), ensure_ascii=False)

    @classmethod
    def from_json(cls, raw: str) -> "ImageDraftOptions":
        try:
            d = json.loads(raw)
        except Exception:
            return cls()
        return cls(
            style=d.get("style", "diamond") if d.get("style") in IMG_STYLES else "diamond",
            border=d.get("border", "diamond") if d.get("border") in IMG_BORDERS else "diamond",
            flt=d.get("flt", "none") if d.get("flt") in IMG_FILTERS else "none",
            anim=d.get("anim", "shine") if d.get("anim") in IMG_ANIMS else "shine",
            bg_remove=bool(d.get("bg_remove", False)),
            shadow=bool(d.get("shadow", True)),
            caption=str(d.get("caption", ""))[:40],
            emoji=str(d.get("emoji", "💎"))[:8] or "💎",
            output="emoji" if d.get("output") == "emoji" else "sticker",
            append_pack_name=str(d.get("append_pack_name", ""))[:64],
            photo_file_id=str(d.get("photo_file_id", ""))[:200],
        )


def cleanup_old_image_drafts(max_age_sec: int = 900, max_files: int = 20) -> None:
    """Keep container disk near zero by pruning stale cached PNGs (Telegram holds originals permanently!)."""
    import time

    if not DRAFT_DIR.exists():
        return
    try:
        now = time.time()
        files = sorted(
            (p for p in DRAFT_DIR.glob("*.png") if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for idx, p in enumerate(files):
            if idx >= max_files or (now - p.stat().st_mtime) > max_age_sec:
                try:
                    p.unlink(missing_ok=True)
                except OSError:
                    pass
    except OSError:
        pass


def validate_image_safety(raw_bytes: bytes) -> None:
    """Reject oversized files and decompression bombs BEFORE decoding pixels into RAM."""
    if not raw_bytes:
        raise ValueError("Empty image data.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise ValueError(f"Image is too large ({len(raw_bytes) // (1024 * 1024)} MB). Max allowed is 5 MB.")
    try:
        with Image.open(io.BytesIO(raw_bytes)) as im:
            w, h = im.size
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError("Image resolution is dangerously large (max 4000×4000 px).") from exc
    except Exception as exc:
        raise ValueError(f"Invalid or unsupported image file: {exc}") from exc
    if w <= 0 or h <= 0 or w > MAX_IMAGE_SIDE or h > MAX_IMAGE_SIDE or (w * h) > MAX_IMAGE_PIXELS:
        raise ValueError(f"Image resolution {w}×{h} exceeds max allowed 4000×4000 px.")


def save_user_image_bytes(user_id: int, raw_bytes: bytes) -> Path:
    validate_image_safety(raw_bytes)
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(raw_bytes)) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
        im.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        out_path = DRAFT_DIR / f"{int(user_id)}.png"
        im.save(out_path, format="PNG", optimize=True)
    cleanup_old_image_drafts()
    return out_path


def load_user_image_bytes(user_id: int) -> bytes | None:
    p = DRAFT_DIR / f"{int(user_id)}.png"
    if not p.exists():
        return None
    return p.read_bytes()


async def ensure_user_image_bytes(bot, user_id: int, file_id: str = "") -> bytes | None:
    """Load cached PNG or seamlessly re-fetch the photo from Telegram using its saved file_id."""
    import asyncio

    raw = await asyncio.to_thread(load_user_image_bytes, user_id)
    if raw:
        return raw
    if not file_id:
        return None
    try:
        tg_file = await bot.get_file(file_id)
        buf = io.BytesIO()
        await bot.download_file(tg_file.file_path, destination=buf)
        data = buf.getvalue()
        if data:
            await asyncio.to_thread(save_user_image_bytes, user_id, data)
            return data
    except Exception:
        return None
    return None


def _horizontal_gradient(w: int, h: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    strip = Image.new("RGBA", (max(1, w), 1))
    px = strip.load()
    denom = max(1, w - 1)
    for x in range(w):
        t = x / denom
        px[x, 0] = (
            int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t),
            255,
        )
    return strip.resize((max(1, w), max(1, h)), Image.Resampling.NEAREST)


def _add_drop_shadow(layer: Image.Image, offset: tuple[int, int] = (0, 14), blur: int = 16, opacity: int = 115) -> Image.Image:
    alpha = layer.getchannel("A")
    shadow_a = alpha.filter(ImageFilter.GaussianBlur(radius=blur))
    shadow_a = shadow_a.point(lambda v: int(v * (opacity / 255.0)))
    shadow = Image.new("RGBA", layer.size, (10, 18, 36, 255))
    shadow.putalpha(shadow_a)
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    out.alpha_composite(shadow, offset)
    out.alpha_composite(layer)
    return out


def _remove_corner_background(img: Image.Image, tolerance: int = 46) -> Image.Image:
    """Fast corner-sampled flood-fill alpha knockout with soft edge feathering."""
    rgba = img.convert("RGBA")
    # Downsample slightly for speed if huge
    orig_size = rgba.size
    work = rgba.copy()
    if max(work.size) > 512:
        work.thumbnail((512, 512), Image.Resampling.LANCZOS)
    w, h = work.size
    if w < 4 or h < 4:
        return rgba
    px = work.load()
    seeds = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (w // 2, h - 1)]
    refs = [px[x, y][:3] for x, y in seeds]

    def _dist_min(r: int, g: int, b: int) -> int:
        best = 999
        for rr, rg, rb in refs:
            d = max(abs(r - rr), abs(g - rg), abs(b - rb))
            if d < best:
                best = d
        return best

    visited = bytearray(w * h)
    q: deque[tuple[int, int]] = deque()
    for sx, sy in seeds:
        idx = sy * w + sx
        if not visited[idx]:
            visited[idx] = 1
            q.append((sx, sy))

    tol_soft = tolerance + 22
    while q:
        x, y = q.popleft()
        r, g, b, a = px[x, y]
        if a == 0:
            continue
        d = _dist_min(r, g, b)
        if d <= tolerance:
            px[x, y] = (r, g, b, 0)
            if x > 0 and not visited[y * w + (x - 1)]:
                visited[y * w + (x - 1)] = 1
                q.append((x - 1, y))
            if x + 1 < w and not visited[y * w + (x + 1)]:
                visited[y * w + (x + 1)] = 1
                q.append((x + 1, y))
            if y > 0 and not visited[(y - 1) * w + x]:
                visited[(y - 1) * w + x] = 1
                q.append((x, y - 1))
            if y + 1 < h and not visited[(y + 1) * w + x]:
                visited[(y + 1) * w + x] = 1
                q.append((x, y + 1))
        elif d <= tol_soft:
            t = (d - tolerance) / max(1, tol_soft - tolerance)
            px[x, y] = (r, g, b, int(a * t))

    alpha = work.getchannel("A").filter(ImageFilter.GaussianBlur(radius=0.8))
    work.putalpha(alpha)
    if work.size != orig_size:
        work = work.resize(orig_size, Image.Resampling.LANCZOS)
    return work


def _apply_vignette(rgb: Image.Image, strength: float = 0.48) -> Image.Image:
    w, h = rgb.size
    mask = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(mask)
    dr.ellipse((-w * 0.12, -h * 0.12, w * 1.12, h * 1.12), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=int(min(w, h) * 0.18)))
    dark = ImageEnhance.Brightness(rgb).enhance(1.0 - strength)
    return Image.composite(rgb, dark, mask)


def _apply_filter(img: Image.Image, flt: str) -> Image.Image:
    if flt == "none":
        return img
    rgba = img.convert("RGBA")
    alpha = rgba.getchannel("A")
    rgb = rgba.convert("RGB")
    if flt == "vivid":
        rgb = ImageEnhance.Color(rgb).enhance(1.48)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.18)
    elif flt == "bright":
        rgb = ImageEnhance.Brightness(rgb).enhance(1.18)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.12)
    elif flt == "gray":
        rgb = ImageOps.grayscale(rgb).convert("RGB")
        rgb = ImageEnhance.Contrast(rgb).enhance(1.18)
    elif flt == "warm":
        r, g, b = rgb.split()
        rgb = Image.merge(
            "RGB",
            (r.point(lambda v: min(255, int(v * 1.13))), g.point(lambda v: min(255, int(v * 1.04))), b.point(lambda v: int(v * 0.86))),
        )
    elif flt == "cool":
        r, g, b = rgb.split()
        rgb = Image.merge(
            "RGB",
            (r.point(lambda v: int(v * 0.86)), g.point(lambda v: min(255, int(v * 1.05))), b.point(lambda v: min(255, int(v * 1.15)))),
        )
    elif flt == "crisp":
        rgb = ImageEnhance.Sharpness(rgb).enhance(1.65)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.14)
        rgb = ImageEnhance.Color(rgb).enhance(1.08)
    elif flt == "cinema":
        r, g, b = rgb.split()
        rgb = Image.merge(
            "RGB",
            (
                r.point(lambda v: min(255, int(v * 1.06 + (12 if v > 128 else -6)))),
                g.point(lambda v: min(255, int(v * 1.02 + 2))),
                b.point(lambda v: min(255, int(v * 0.94 + (14 if v < 110 else -4)))),
            ),
        )
        rgb = ImageEnhance.Contrast(rgb).enhance(1.16)
        rgb = _apply_vignette(rgb, 0.28)
    elif flt == "pastel":
        rgb = ImageEnhance.Color(rgb).enhance(0.78)
        rgb = ImageEnhance.Brightness(rgb).enhance(1.12)
        rgb = ImageEnhance.Contrast(rgb).enhance(0.88)
        tint = Image.new("RGB", rgb.size, (255, 240, 246))
        rgb = Image.blend(rgb, tint, 0.14)
    elif flt == "sepia":
        gray = ImageOps.grayscale(rgb)
        r = gray.point(lambda v: min(255, int(v * 1.12 + 12)))
        g = gray.point(lambda v: min(255, int(v * 0.96 + 4)))
        b = gray.point(lambda v: int(v * 0.72))
        rgb = Image.merge("RGB", (r, g, b))
        rgb = ImageEnhance.Contrast(rgb).enhance(1.08)
    elif flt == "retro":
        r, g, b = rgb.split()
        rgb = Image.merge(
            "RGB",
            (r.point(lambda v: min(255, int(v * 1.12 + 10))), g.point(lambda v: min(255, int(v * 1.02 + 4))), b.point(lambda v: int(v * 0.82))),
        )
        rgb = ImageEnhance.Contrast(rgb).enhance(1.12)
        rgb = _apply_vignette(rgb, 0.42)
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def _draw_caption(canvas: Image.Image, caption: str, style: str, border: str, fonts: FontManager | None) -> Image.Image:
    text = shape_for_render((caption or "").strip())
    if not text:
        return canvas
    out = canvas.copy()
    is_polaroid = style == "polaroid"
    max_w = 340 if is_polaroid else 390
    font_size = 52 if len(text) <= 8 else (44 if len(text) <= 14 else (34 if len(text) <= 22 else 28))

    def _measure_runs(sz: int):
        tmp_dr = ImageDraw.Draw(out)
        if fonts is not None:
            runs = fonts.split_runs(text, "impact", sz)
        else:
            from PIL import ImageFont

            runs = [(text, ImageFont.load_default())]
        total_w = 0
        min_y, max_y = 0, 0
        for rtxt, rfont in runs:
            bb = tmp_dr.textbbox((0, 0), rtxt, font=rfont)
            total_w += bb[2] - bb[0]
            min_y = min(min_y, bb[1])
            max_y = max(max_y, bb[3])
        return runs, total_w, max_y - min_y, min_y

    runs, tw, th, min_y = _measure_runs(font_size)
    while tw > max_w and font_size > 22 and fonts is not None:
        font_size -= 4
        runs, tw, th, min_y = _measure_runs(font_size)

    def _paint_runs(draw: ImageDraw.ImageDraw, x0: int, y0: int, fill: tuple[int, int, int, int]) -> None:
        cx = x0
        for rtxt, rfont in runs:
            bb = draw.textbbox((0, 0), rtxt, font=rfont)
            draw.text((cx - bb[0], y0 - min_y), rtxt, font=rfont, fill=fill)
            cx += bb[2] - bb[0]

    if is_polaroid:
        cap_layer = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        cdr = ImageDraw.Draw(cap_layer)
        _paint_runs(cdr, (CANVAS - tw) // 2, 412 - th // 2, (15, 23, 42, 255))
        cap_layer = cap_layer.rotate(-3.5, resample=Image.Resampling.BICUBIC, expand=False)
        out.alpha_composite(cap_layer)
        return out

    # Floating sleek gradient pill badge at bottom
    border_spec = IMG_BORDERS.get(border, IMG_BORDERS["diamond"])[2]
    c1, c2 = border_spec if border_spec is not None else ((44, 136, 207), (87, 171, 231))
    px_pad, py_pad = 32, 16
    pw, ph = min(468, tw + px_pad * 2), max(56, th + py_pad * 2)
    px0 = (CANVAS - pw) // 2
    py0 = CANVAS - ph - 22
    pill_grad = _horizontal_gradient(pw, ph, c1, c2)
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=ph // 2, fill=255)
    pill_grad.putalpha(mask)
    pill_layer = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    pill_layer.alpha_composite(pill_grad, (px0, py0))
    # Crisp thin white inner rim on colored pill
    rim_mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(rim_mask).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=ph // 2, outline=255, width=4)
    rim = Image.new("RGBA", (pw, ph), (255, 255, 255, 195))
    rim.putalpha(rim_mask)
    pill_layer.alpha_composite(rim, (px0, py0))
    pill_layer = _add_drop_shadow(pill_layer, offset=(0, 8), blur=10, opacity=130)
    out.alpha_composite(pill_layer)
    dr2 = ImageDraw.Draw(out)
    luma = 0.299 * c1[0] + 0.587 * c1[1] + 0.114 * c1[2]
    fg = (15, 23, 42, 255) if luma > 205 else (255, 255, 255, 255)
    _paint_runs(dr2, (CANVAS - tw) // 2, py0 + (ph - th) // 2, fg)
    return out


def _compose_shape(img: Image.Image, opts: ImageDraftOptions, fonts: FontManager | None = None) -> Image.Image:
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    border_spec = IMG_BORDERS.get(opts.border, IMG_BORDERS["diamond"])[2]

    if opts.style == "original":
        fit = img.copy()
        fit.thumbnail((CANVAS - 64, CANVAS - 64), Image.Resampling.LANCZOS)
        layer = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        layer.alpha_composite(fit, ((CANVAS - fit.width) // 2, (CANVAS - fit.height) // 2))
        if opts.shadow:
            layer = _add_drop_shadow(layer, offset=(0, 12), blur=14, opacity=105)
        canvas = layer

    elif opts.style == "cutout":
        pad = 58
        fit = img.copy()
        fit.thumbnail((CANVAS - pad * 2, CANVAS - pad * 2), Image.Resampling.LANCZOS)
        base = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        base.alpha_composite(fit, ((CANVAS - fit.width) // 2, (CANVAS - fit.height) // 2))
        sticker = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        if border_spec is not None:
            alpha = base.getchannel("A")
            expanded = alpha.filter(ImageFilter.MaxFilter(29)).filter(ImageFilter.GaussianBlur(radius=1.1))
            outline = (
                _horizontal_gradient(CANVAS, CANVAS, border_spec[0], border_spec[1])
                if opts.border != "white"
                else Image.new("RGBA", (CANVAS, CANVAS), (255, 255, 255, 255))
            )
            outline.putalpha(expanded)
            sticker.alpha_composite(outline)
        sticker.alpha_composite(base)
        if opts.shadow:
            sticker = _add_drop_shadow(sticker, offset=(0, 12), blur=14, opacity=120)
        canvas = sticker

    elif opts.style == "diamond":
        pad = 64
        inner = CANVAS - pad * 2
        cropped = ImageOps.fit(img, (inner, inner), method=Image.Resampling.LANCZOS)
        if border_spec is not None:
            c1, c2 = border_spec
            grad = _horizontal_gradient(CANVAS, CANVAS, c1, c2)

            glow_mask = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(glow_mask).rounded_rectangle(
                (pad - 18, pad - 18, CANVAS - pad + 18, CANVAS - pad + 18), radius=96, fill=220
            )
            glow_mask = glow_mask.filter(ImageFilter.GaussianBlur(radius=18))
            glow = grad.copy()
            glow.putalpha(glow_mask)
            canvas.alpha_composite(glow)

            ring_mask = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(ring_mask).rounded_rectangle(
                (pad - 12, pad - 12, CANVAS - pad + 12, CANVAS - pad + 12), radius=84, fill=255
            )
            ring = grad.copy()
            ring.putalpha(ring_mask)
            canvas.alpha_composite(ring)

            # Crisp inner white bevel
            bevel_mask = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(bevel_mask).rounded_rectangle(
                (pad - 4, pad - 4, CANVAS - pad + 4, CANVAS - pad + 4), radius=76, fill=255
            )
            bevel = Image.new("RGBA", (CANVAS, CANVAS), (255, 255, 255, 210))
            bevel.putalpha(bevel_mask)
            canvas.alpha_composite(bevel)

        inner_mask = Image.new("L", (inner, inner), 0)
        ImageDraw.Draw(inner_mask).rounded_rectangle((0, 0, inner - 1, inner - 1), radius=72, fill=255)
        cropped.putalpha(Image.composite(cropped.getchannel("A"), Image.new("L", (inner, inner), 0), inner_mask))
        canvas.alpha_composite(cropped, (pad, pad))

    elif opts.style == "hexagon":
        pad = 46
        c1, c2 = border_spec if border_spec is not None else ((44, 136, 207), (87, 171, 231))
        cx, cy = CANVAS / 2.0, CANVAS / 2.0
        r_out = (CANVAS - pad * 2) / 2.0
        r_in = r_out - (20 if border_spec is not None else 0)

        def _hex_pts(radius: float) -> list[tuple[float, float]]:
            return [
                (cx + radius * math.cos(math.radians(60 * k - 30)), cy + radius * math.sin(math.radians(60 * k - 30)))
                for k in range(6)
            ]

        layer = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        if border_spec is not None:
            om = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(om).polygon(_hex_pts(r_out), fill=255)
            grad = _horizontal_gradient(CANVAS, CANVAS, c1, c2)
            grad.putalpha(om)
            layer.alpha_composite(grad)
        inner_sz = int(r_in * 2)
        cropped = ImageOps.fit(img, (inner_sz, inner_sz), method=Image.Resampling.LANCZOS)
        holder = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        holder.alpha_composite(cropped, ((CANVAS - inner_sz) // 2, (CANVAS - inner_sz) // 2))
        im_mask = Image.new("L", (CANVAS, CANVAS), 0)
        ImageDraw.Draw(im_mask).polygon(_hex_pts(r_in), fill=255)
        holder.putalpha(Image.composite(holder.getchannel("A"), Image.new("L", (CANVAS, CANVAS), 0), im_mask))
        layer.alpha_composite(holder)
        if opts.shadow:
            layer = _add_drop_shadow(layer, offset=(0, 12), blur=15, opacity=115)
        canvas = layer

    elif opts.style == "badge":
        pad = 48
        c1, c2 = border_spec if border_spec is not None else ((44, 136, 207), (87, 171, 231))
        card_mask = Image.new("L", (CANVAS, CANVAS), 0)
        md = ImageDraw.Draw(card_mask)
        md.rounded_rectangle((pad, pad, CANVAS - pad, CANVAS - pad), radius=34, fill=255)
        notch = 30
        for nx, ny in [(pad, CANVAS // 2), (CANVAS - pad, CANVAS // 2)]:
            md.ellipse((nx - notch, ny - notch, nx + notch, ny + notch), fill=0)
        layer = _horizontal_gradient(CANVAS, CANVAS, c1, c2)
        layer.putalpha(card_mask)
        inset_x, inset_y = 32, 22
        iw, ih = CANVAS - (pad + inset_x) * 2, CANVAS - (pad + inset_y) * 2
        cropped = ImageOps.fit(img, (iw, ih), method=Image.Resampling.LANCZOS)
        pm = Image.new("L", (iw, ih), 0)
        ImageDraw.Draw(pm).rounded_rectangle((0, 0, iw - 1, ih - 1), radius=24, fill=255)
        cropped.putalpha(Image.composite(cropped.getchannel("A"), Image.new("L", (iw, ih), 0), pm))
        layer.alpha_composite(cropped, (pad + inset_x, pad + inset_y))
        # Crisp white inner rim clipped cleanly to the ticket silhouette
        rim_m = Image.new("L", (CANVAS, CANVAS), 0)
        ImageDraw.Draw(rim_m).rounded_rectangle(
            (pad + 10, pad + 10, CANVAS - pad - 10, CANVAS - pad - 10),
            radius=28,
            outline=255,
            width=4,
        )
        rim = Image.new("RGBA", (CANVAS, CANVAS), (255, 255, 255, 205))
        rim.putalpha(Image.composite(rim_m, Image.new("L", (CANVAS, CANVAS), 0), card_mask))
        layer.alpha_composite(rim)
        if opts.shadow:
            layer = _add_drop_shadow(layer, offset=(0, 12), blur=15, opacity=115)
        canvas = layer

    elif opts.style == "double":
        pad = 42
        mid_pad = pad + (18 if border_spec is not None else 0)
        inner_sz = CANVAS - (mid_pad + 10) * 2
        cropped = ImageOps.fit(img, (inner_sz, inner_sz), method=Image.Resampling.LANCZOS)
        im_mask = Image.new("L", (inner_sz, inner_sz), 0)
        ImageDraw.Draw(im_mask).rounded_rectangle((0, 0, inner_sz - 1, inner_sz - 1), radius=60, fill=255)
        cropped.putalpha(Image.composite(cropped.getchannel("A"), Image.new("L", (inner_sz, inner_sz), 0), im_mask))
        layer = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        if border_spec is not None:
            c1, c2 = border_spec
            outer_mask = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(outer_mask).rounded_rectangle((pad, pad, CANVAS - pad, CANVAS - pad), radius=82, outline=255, width=10)
            ring1 = _horizontal_gradient(CANVAS, CANVAS, c1, c2)
            ring1.putalpha(outer_mask)
            inner_ring = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(inner_ring).rounded_rectangle((mid_pad, mid_pad, CANVAS - mid_pad, CANVAS - mid_pad), radius=68, fill=255)
            white_base = Image.new("RGBA", (CANVAS, CANVAS), (255, 255, 255, 245))
            white_base.putalpha(inner_ring)
            layer.alpha_composite(ring1)
            layer.alpha_composite(white_base)
        layer.alpha_composite(cropped, (mid_pad + 10, mid_pad + 10))
        if opts.shadow:
            layer = _add_drop_shadow(layer, offset=(0, 12), blur=15, opacity=120)
        canvas = layer

    elif opts.style == "neoncard":
        pad = 54
        dark_m = Image.new("L", (CANVAS, CANVAS), 0)
        ImageDraw.Draw(dark_m).rounded_rectangle((pad, pad, CANVAS - pad, CANVAS - pad), radius=70, fill=248)
        dark_bg = Image.new("RGBA", (CANVAS, CANVAS), (11, 18, 32, 255))
        dark_bg.putalpha(dark_m)
        if border_spec is not None:
            c1, c2 = border_spec
            grad = _horizontal_gradient(CANVAS, CANVAS, c1, c2)
            glow_m = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(glow_m).rounded_rectangle(
                (pad - 6, pad - 6, CANVAS - pad + 6, CANVAS - pad + 6), radius=76, outline=255, width=22
            )
            glow_m = glow_m.filter(ImageFilter.GaussianBlur(radius=16))
            glow_l = grad.copy()
            glow_l.putalpha(glow_m)
            canvas.alpha_composite(glow_l)
        canvas.alpha_composite(dark_bg)

        inner_sz = CANVAS - (pad + 18) * 2
        cropped = ImageOps.fit(img, (inner_sz, inner_sz), method=Image.Resampling.LANCZOS)
        pm = Image.new("L", (inner_sz, inner_sz), 0)
        ImageDraw.Draw(pm).rounded_rectangle((0, 0, inner_sz - 1, inner_sz - 1), radius=54, fill=255)
        cropped.putalpha(Image.composite(cropped.getchannel("A"), Image.new("L", (inner_sz, inner_sz), 0), pm))
        canvas.alpha_composite(cropped, (pad + 18, pad + 18))

        if border_spec is not None:
            c1, c2 = border_spec
            grad = _horizontal_gradient(CANVAS, CANVAS, c1, c2)
            rim_m = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(rim_m).rounded_rectangle((pad, pad, CANVAS - pad, CANVAS - pad), radius=70, outline=255, width=8)
            rim = grad.copy()
            rim.putalpha(rim_m)
            canvas.alpha_composite(rim)

    elif opts.style == "polaroid":
        card_w, card_h = 376, 424
        card = Image.new("RGBA", (card_w, card_h), (255, 255, 255, 255))
        card_mask = Image.new("L", (card_w, card_h), 0)
        ImageDraw.Draw(card_mask).rounded_rectangle((0, 0, card_w - 1, card_h - 1), radius=18, fill=255)
        card.putalpha(card_mask)
        photo_box = (22, 22, card_w - 22, card_h - 92)
        pw, ph = photo_box[2] - photo_box[0], photo_box[3] - photo_box[1]
        cropped = ImageOps.fit(img, (pw, ph), method=Image.Resampling.LANCZOS)
        pmask = Image.new("L", (pw, ph), 0)
        ImageDraw.Draw(pmask).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=8, fill=255)
        cropped.putalpha(Image.composite(cropped.getchannel("A"), Image.new("L", (pw, ph), 0), pmask))
        card.alpha_composite(cropped, (photo_box[0], photo_box[1]))
        if border_spec is not None and opts.border != "white":
            outline = _horizontal_gradient(card_w, card_h, border_spec[0], border_spec[1])
            om = Image.new("L", (card_w, card_h), 0)
            ImageDraw.Draw(om).rounded_rectangle((0, 0, card_w - 1, card_h - 1), radius=18, outline=255, width=6)
            outline.putalpha(om)
            card.alpha_composite(outline)
        holder = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        holder.alpha_composite(card, ((CANVAS - card_w) // 2, 34))
        holder = holder.rotate(-3.5, resample=Image.Resampling.BICUBIC, expand=False)
        if opts.shadow:
            holder = _add_drop_shadow(holder, offset=(4, 14), blur=16, opacity=120)
        canvas = holder

    elif opts.style == "glass":
        pad = 42
        inner_pad = 64
        card_mask = Image.new("L", (CANVAS, CANVAS), 0)
        ImageDraw.Draw(card_mask).rounded_rectangle(
            (pad, pad, CANVAS - pad, CANVAS - pad), radius=76, fill=255
        )
        bg = Image.new("RGBA", (CANVAS, CANVAS), (15, 23, 42, 225))
        # Subtle top glass highlight gradient
        sheen = Image.new("RGBA", (CANVAS, CANVAS), (255, 255, 255, 0))
        ImageDraw.Draw(sheen).ellipse((pad - 40, pad - 120, CANVAS - pad + 40, CANVAS // 2 + 20), fill=(255, 255, 255, 38))
        bg.alpha_composite(sheen)
        bg.putalpha(card_mask)
        canvas.alpha_composite(bg)

        if border_spec is not None:
            c1, c2 = border_spec
            border_l = _horizontal_gradient(CANVAS, CANVAS, c1, c2)
            b_mask = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(b_mask).rounded_rectangle(
                (pad, pad, CANVAS - pad, CANVAS - pad), radius=76, outline=255, width=9
            )
            border_l.putalpha(b_mask)
            canvas.alpha_composite(border_l)

        fit = img.copy()
        fit.thumbnail((CANVAS - inner_pad * 2, CANVAS - inner_pad * 2), Image.Resampling.LANCZOS)
        canvas.alpha_composite(fit, ((CANVAS - fit.width) // 2, (CANVAS - fit.height) // 2))
        if opts.shadow:
            canvas = _add_drop_shadow(canvas, offset=(0, 14), blur=16, opacity=120)

    else:
        # circle / rounded / square with crisp gradient border & shadow
        b_w = 18 if border_spec is not None else 0
        outer_pad = 44
        inner = CANVAS - (outer_pad + b_w) * 2
        cropped = ImageOps.fit(img, (inner, inner), method=Image.Resampling.LANCZOS)
        if opts.style == "circle":
            radius = inner // 2
            outer_r = (CANVAS - outer_pad * 2) // 2
        elif opts.style == "rounded":
            radius = 74
            outer_r = 74 + b_w
        else:
            radius = 24
            outer_r = 24 + b_w

        layer = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        if border_spec is not None:
            grad = _horizontal_gradient(CANVAS, CANVAS, border_spec[0], border_spec[1])
            om = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(om).rounded_rectangle(
                (outer_pad, outer_pad, CANVAS - outer_pad, CANVAS - outer_pad), radius=outer_r, fill=255
            )
            grad.putalpha(om)
            layer.alpha_composite(grad)

        im_mask = Image.new("L", (inner, inner), 0)
        ImageDraw.Draw(im_mask).rounded_rectangle((0, 0, inner - 1, inner - 1), radius=radius, fill=255)
        cropped.putalpha(Image.composite(cropped.getchannel("A"), Image.new("L", (inner, inner), 0), im_mask))
        layer.alpha_composite(cropped, (outer_pad + b_w, outer_pad + b_w))
        if opts.shadow:
            layer = _add_drop_shadow(layer, offset=(0, 12), blur=15, opacity=115)
        canvas = layer

    if opts.caption:
        canvas = _draw_caption(canvas, opts.caption, opts.style, opts.border, fonts)
    return canvas


def _make_checkerboard_bg(size: int) -> Image.Image:
    bg = Image.new("RGBA", (size, size), (244, 247, 251, 255))
    dr = ImageDraw.Draw(bg)
    cell = max(12, size // 18)
    for y in range(0, size, cell):
        for x in range(0, size, cell):
            if ((x // cell) + (y // cell)) % 2 == 0:
                dr.rectangle((x, y, x + cell - 1, y + cell - 1), fill=(228, 234, 243, 255))
    return bg


def _render_anim_frame(base: Image.Image, anim: str, phase: float, size: int) -> Image.Image:
    """Apply smooth looping animation transform to a PREVIEW_SIZE RGBA sticker."""
    t = phase * 2.0 * math.pi  # 0 .. 2*pi
    if anim == "none":
        return base

    if anim == "shine":
        out = base.copy()
        alpha = base.getchannel("A")
        # Diagonal light band sweeping smoothly left -> right
        pos = -0.35 + 1.70 * phase
        cx = pos * size
        band_w = size * 0.22
        sheen = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        dr = ImageDraw.Draw(sheen)
        pts = [
            (cx - band_w, 0),
            (cx + band_w * 0.35, 0),
            (cx + band_w * 0.35 - size * 0.45, size),
            (cx - band_w - size * 0.45, size),
        ]
        dr.polygon(pts, fill=(255, 255, 255, 118))
        sheen = sheen.filter(ImageFilter.GaussianBlur(radius=8))
        # Clip shine cleanly inside the sticker's alpha silhouette
        clipped_a = Image.composite(sheen.getchannel("A"), Image.new("L", (size, size), 0), alpha)
        sheen.putalpha(clipped_a)
        out.alpha_composite(sheen)
        return out

    if anim == "breathe":
        # Smooth medium scale breath (±6%)
        s = 0.94 + 0.12 * (0.5 + 0.5 * math.sin(t))
        ns = max(1, int(size * s))
        resized = base.resize((ns, ns), Image.Resampling.LANCZOS)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.alpha_composite(resized, ((size - ns) // 2, (size - ns) // 2))
        return out

    if anim == "glow":
        # Smooth medium pulsing ambient halo behind the sticker
        glow_strength = 0.25 + 0.70 * (0.5 + 0.5 * math.sin(t))
        alpha = base.getchannel("A")
        aura_a = alpha.filter(ImageFilter.GaussianBlur(radius=13))
        aura_a = aura_a.point(lambda v: int(v * glow_strength * 0.85))
        aura = Image.new("RGBA", (size, size), (125, 211, 252, 255))
        aura.putalpha(aura_a)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.alpha_composite(aura)
        out.alpha_composite(base)
        return out

    if anim == "drift":
        # Smooth medium 4% vertical float
        dy = int(round(math.sin(t) * (size * 0.04)))
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.alpha_composite(base, (0, dy))
        return out

    if anim == "tilt":
        # Smooth medium ±6.5° pendulum tilt
        angle = math.sin(t) * 6.5
        return base.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False)

    if anim == "fade":
        # Smooth medium 58% <-> 100% opacity wave
        factor = 0.58 + 0.42 * (0.5 + 0.5 * math.sin(t))
        out = base.copy()
        out.putalpha(out.getchannel("A").point(lambda v: int(v * factor)))
        return out

    if anim == "pulse":
        # Gentle breathing aura glow behind the sticker
        glow_strength = 0.25 + 0.75 * (0.5 + 0.5 * math.sin(t))
        alpha = base.getchannel("A")
        aura_a = alpha.filter(ImageFilter.GaussianBlur(radius=12))
        aura_a = aura_a.point(lambda v: int(v * glow_strength * 0.85))
        aura = Image.new("RGBA", (size, size), (87, 171, 231, 255))
        aura.putalpha(aura_a)
        scale = 0.96 + 0.04 * (0.5 + 0.5 * math.sin(t))
        ns = max(1, int(size * scale))
        resized = base.resize((ns, ns), Image.Resampling.LANCZOS)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.alpha_composite(aura)
        out.alpha_composite(resized, ((size - ns) // 2, (size - ns) // 2))
        return out

    if anim == "float":
        dy = int(round(math.sin(t) * (size * 0.032)))
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.alpha_composite(base, (0, dy))
        return out

    if anim == "heartbeat":
        # Double-beat pulse
        beat = max(0.0, math.sin(t)) ** 2 * 0.065 + max(0.0, math.sin(t - 0.8)) ** 4 * 0.035
        scale = 0.94 + beat
        ns = max(1, int(size * scale))
        resized = base.resize((ns, ns), Image.Resampling.LANCZOS)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.alpha_composite(resized, ((size - ns) // 2, (size - ns) // 2))
        return out

    if anim == "sway":
        angle = math.sin(t) * 8.0
        return base.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False)

    if anim == "shimmer":
        # Subtle slow RGB tint wave across edges/highlights
        s = 0.5 + 0.5 * math.sin(t)
        tint = Image.new("RGBA", (size, size), (int(60 + 140 * s), int(150 + 60 * (1 - s)), 245, 58))
        alpha = base.getchannel("A")
        tint.putalpha(Image.composite(tint.getchannel("A"), Image.new("L", (size, size), 0), alpha))
        out = base.copy()
        out.alpha_composite(tint)
        return out

    return base


def render_image_sticker(
    raw_bytes: bytes,
    opts: ImageDraftOptions,
    target_size: int | None = None,
    fonts: FontManager | None = None,
) -> Image.Image:
    with Image.open(io.BytesIO(raw_bytes)) as src:
        img = ImageOps.exif_transpose(src).convert("RGBA")
    if opts.bg_remove:
        img = _remove_corner_background(img)
    img = _apply_filter(img, opts.flt)
    composed = _compose_shape(img, opts, fonts=fonts)
    if target_size and target_size != CANVAS:
        composed = composed.resize((target_size, target_size), Image.Resampling.LANCZOS)
    return composed


def render_image_preview_media(
    raw_bytes: bytes,
    opts: ImageDraftOptions,
    fonts: FontManager | None = None,
) -> PreviewMedia:
    """Return silent faststart H.264 MP4 (auto-plays instantly in Telegram!) or GIF fallback."""
    base = render_image_sticker(raw_bytes, opts, target_size=PREVIEW_SIZE, fonts=fonts)
    bg = _make_checkerboard_bg(PREVIEW_SIZE)

    if opts.anim == "none":
        comp = bg.copy()
        comp.alpha_composite(base)
        rgb = comp.convert("RGB")
        return encode_preview_animation([rgb, rgb], frame_duration_ms=500, stem="sticker_preview", gif_colors=160)

    rgb_frames: list[Image.Image] = []
    for i in range(GIF_FRAMES):
        phase = i / GIF_FRAMES
        fg = _render_anim_frame(base, opts.anim, phase, PREVIEW_SIZE)
        comp = bg.copy()
        comp.alpha_composite(fg)
        rgb_frames.append(comp.convert("RGB"))

    return encode_preview_animation(
        rgb_frames,
        frame_duration_ms=GIF_DURATION_MS,
        stem="sticker_preview",
        gif_colors=140,
    )


def render_image_preview_gif(
    raw_bytes: bytes,
    opts: ImageDraftOptions,
    fonts: FontManager | None = None,
) -> bytes:
    return render_image_preview_media(raw_bytes, opts, fonts=fonts).data


def build_image_pack_tile(
    raw_bytes: bytes,
    opts: ImageDraftOptions,
    fonts: FontManager | None = None,
) -> RenderedEmoji:
    size = 100 if opts.output == "emoji" else 512
    img = render_image_sticker(raw_bytes, opts, target_size=size, fonts=fonts)
    png = _image_to_png_bytes(img)
    return RenderedEmoji(
        filename=f"sticker_{opts.style}_{size}.png",
        data=png,
        sticker_format="static",
        alt=opts.emoji or "💎",
        label=opts.style,
    )
