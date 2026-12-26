"""Image-to-Sticker & Custom Emoji Studio (pure Pillow — light on 256 MiB RAM).

Styles: original, circle, rounded, square, diamond (Diamond Glow), cutout (white outline), dark (dark badge)
Borders: diamond (#2C88CF->#57ABE7), white, gold, emerald, pink, black, none
Filters: none, vivid, bright, gray, warm, cool
Background removal: fast corner-sampled flood-fill alpha knockout (no heavy ML deps).
"""
from __future__ import annotations

import io
import json
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from .config import BASE_DIR
from .renderer import RenderedEmoji, _image_to_png_bytes

DRAFT_DIR = BASE_DIR / "data" / "img_drafts"
CANVAS = 512

IMG_STYLES: dict[str, tuple[str, str, str]] = {
    "original": ("🖼", "Original", "ቀጥታ"),
    "circle": ("⚪", "Circle", "ክብ"),
    "rounded": ("💟", "Rounded", "ክብ ማዕዘን"),
    "square": ("🟪", "Square", "ካሬ"),
    "diamond": ("💎", "Diamond Glow", "ዳይመንድ"),
    "cutout": ("✨", "White Cutout", "ነጭ ጠርዝ"),
    "dark": ("🖤", "Dark Badge", "ጥቁር ባጅ"),
}

IMG_BORDERS: dict[str, tuple[str, str, tuple[tuple[int, int, int], tuple[int, int, int]] | None]] = {
    "diamond": ("💎", "Diamond", ((44, 136, 207), (87, 171, 231))),
    "white": ("🤍", "White", ((255, 255, 255), (241, 245, 249))),
    "gold": ("🟡", "Gold", ((245, 158, 11), (253, 224, 71))),
    "emerald": ("🟢", "Emerald", ((16, 185, 129), (52, 211, 153))),
    "pink": ("💗", "Neon Pink", ((236, 72, 153), (244, 114, 182))),
    "black": ("⚫", "Dark", ((15, 23, 42), (30, 41, 59))),
    "none": ("🚫", "No Border", None),
}

IMG_FILTERS: dict[str, tuple[str, str, str]] = {
    "none": ("🚫", "Normal", "መደበኛ"),
    "vivid": ("🌈", "Vivid", "ደማቅ"),
    "bright": ("☀️", "Bright", "ብሩህ"),
    "gray": ("🖤", "B&W", "ጥቁር & ነጭ"),
    "warm": ("🔥", "Warm", "ሞቃት"),
    "cool": ("❄️", "Cool", "ቀዝቃዛ"),
}


@dataclass
class ImageDraftOptions:
    style: str = "rounded"
    border: str = "diamond"
    flt: str = "none"
    bg_remove: bool = False
    output: str = "sticker"  # "sticker" (512x512) | "emoji" (100x100)

    def to_json(self) -> str:
        return json.dumps(asdict(self), separators=(",", ":"))

    @classmethod
    def from_json(cls, raw: str) -> "ImageDraftOptions":
        try:
            d = json.loads(raw)
        except Exception:
            return cls()
        return cls(
            style=d.get("style", "rounded") if d.get("style") in IMG_STYLES else "rounded",
            border=d.get("border", "diamond") if d.get("border") in IMG_BORDERS else "diamond",
            flt=d.get("flt", "none") if d.get("flt") in IMG_FILTERS else "none",
            bg_remove=bool(d.get("bg_remove", False)),
            output="emoji" if d.get("output") == "emoji" else "sticker",
        )


def save_user_image_bytes(user_id: int, raw_bytes: bytes) -> Path:
    """Normalize uploaded image to RGBA PNG <= 1024px and save under data/img_drafts/."""
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(raw_bytes)) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
        im.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        out_path = DRAFT_DIR / f"{int(user_id)}.png"
        im.save(out_path, format="PNG", optimize=True)
    return out_path


def load_user_image_bytes(user_id: int) -> bytes | None:
    p = DRAFT_DIR / f"{int(user_id)}.png"
    if not p.exists():
        return None
    return p.read_bytes()


def _horizontal_gradient(size: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    grad = Image.new("RGBA", (size, size))
    px = grad.load()
    denom = max(1, size - 1)
    for x in range(size):
        t = x / denom
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        for y in range(size):
            px[x, y] = (r, g, b, 255)
    return grad


def _remove_corner_background(img: Image.Image, tolerance: int = 44) -> Image.Image:
    """Flood-fill remove uniform/light backgrounds connected to the 4 image corners."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    if w < 4 or h < 4:
        return rgba
    px = rgba.load()
    seeds = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    refs = [px[x, y][:3] for x, y in seeds]

    # Fast tolerance check against corner colors
    def _matches(r: int, g: int, b: int) -> bool:
        for rr, rg, rb in refs:
            if abs(r - rr) <= tolerance and abs(g - rg) <= tolerance and abs(b - rb) <= tolerance:
                return True
        return False

    visited = bytearray(w * h)
    q: deque[tuple[int, int]] = deque()
    for sx, sy in seeds:
        idx = sy * w + sx
        if not visited[idx]:
            visited[idx] = 1
            q.append((sx, sy))

    tol_soft = tolerance + 16
    while q:
        x, y = q.popleft()
        r, g, b, a = px[x, y]
        if a == 0:
            continue
        if _matches(r, g, b):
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
        else:
            # Soft feather edge pixel
            for rr, rg, rb in refs:
                if abs(r - rr) <= tol_soft and abs(g - rg) <= tol_soft and abs(b - rb) <= tol_soft:
                    px[x, y] = (r, g, b, int(a * 0.45))
                    break

    # Slightly smooth alpha edge
    alpha = rgba.getchannel("A").filter(ImageFilter.GaussianBlur(radius=0.6))
    rgba.putalpha(alpha)
    return rgba


def _apply_filter(img: Image.Image, flt: str) -> Image.Image:
    if flt == "none":
        return img
    rgba = img.convert("RGBA")
    alpha = rgba.getchannel("A")
    rgb = rgba.convert("RGB")
    if flt == "vivid":
        rgb = ImageEnhance.Color(rgb).enhance(1.45)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.18)
    elif flt == "bright":
        rgb = ImageEnhance.Brightness(rgb).enhance(1.18)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.10)
    elif flt == "gray":
        rgb = ImageOps.grayscale(rgb).convert("RGB")
        rgb = ImageEnhance.Contrast(rgb).enhance(1.15)
    elif flt == "warm":
        r, g, b = rgb.split()
        r = r.point(lambda v: min(255, int(v * 1.12)))
        g = g.point(lambda v: min(255, int(v * 1.03)))
        b = b.point(lambda v: int(v * 0.88))
        rgb = Image.merge("RGB", (r, g, b))
    elif flt == "cool":
        r, g, b = rgb.split()
        r = r.point(lambda v: int(v * 0.88))
        g = g.point(lambda v: min(255, int(v * 1.04)))
        b = b.point(lambda v: min(255, int(v * 1.14)))
        rgb = Image.merge("RGB", (r, g, b))
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def _compose_shape(img: Image.Image, opts: ImageDraftOptions) -> Image.Image:
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    border_spec = IMG_BORDERS.get(opts.border, IMG_BORDERS["diamond"])[2]

    if opts.style == "original":
        fit = img.copy()
        fit.thumbnail((CANVAS - 24, CANVAS - 24), Image.Resampling.LANCZOS)
        x = (CANVAS - fit.width) // 2
        y = (CANVAS - fit.height) // 2
        canvas.alpha_composite(fit, (x, y))
        return canvas

    if opts.style == "cutout":
        pad = 36
        fit = img.copy()
        fit.thumbnail((CANVAS - pad * 2, CANVAS - pad * 2), Image.Resampling.LANCZOS)
        x = (CANVAS - fit.width) // 2
        y = (CANVAS - fit.height) // 2
        base = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        base.alpha_composite(fit, (x, y))
        alpha = base.getchannel("A")
        # Thick crisp white sticker outline using MaxFilter
        expanded = alpha.filter(ImageFilter.MaxFilter(29))
        expanded = expanded.filter(ImageFilter.GaussianBlur(radius=1.2))
        outline = Image.new("RGBA", (CANVAS, CANVAS), (255, 255, 255, 255))
        if border_spec is not None and opts.border != "white":
            outline = _horizontal_gradient(CANVAS, border_spec[0], border_spec[1])
        outline.putalpha(expanded)
        canvas.alpha_composite(outline)
        canvas.alpha_composite(base)
        return canvas

    if opts.style == "diamond":
        # Glowing Diamond gradient ring around circular or rounded crop
        pad = 42
        inner = CANVAS - pad * 2
        cropped = ImageOps.fit(img, (inner, inner), method=Image.Resampling.LANCZOS)
        ring_colors = border_spec if border_spec is not None else ((44, 136, 207), (87, 171, 231))
        grad = _horizontal_gradient(CANVAS, ring_colors[0], ring_colors[1])
        glow_mask = Image.new("L", (CANVAS, CANVAS), 0)
        ImageDraw.Draw(glow_mask).rounded_rectangle((pad - 12, pad - 12, CANVAS - pad + 12, CANVAS - pad + 12), radius=96, fill=235)
        glow_mask = glow_mask.filter(ImageFilter.GaussianBlur(radius=14))
        glow_layer = grad.copy()
        glow_layer.putalpha(glow_mask)
        canvas.alpha_composite(glow_layer)

        ring_mask = Image.new("L", (CANVAS, CANVAS), 0)
        ImageDraw.Draw(ring_mask).rounded_rectangle((pad - 10, pad - 10, CANVAS - pad + 10, CANVAS - pad + 10), radius=88, fill=255)
        ring_layer = grad.copy()
        ring_layer.putalpha(ring_mask)
        canvas.alpha_composite(ring_layer)

        inner_mask = Image.new("L", (inner, inner), 0)
        ImageDraw.Draw(inner_mask).rounded_rectangle((0, 0, inner - 1, inner - 1), radius=78, fill=255)
        cropped.putalpha(Image.composite(cropped.getchannel("A"), Image.new("L", (inner, inner), 0), inner_mask))
        canvas.alpha_composite(cropped, (pad, pad))
        return canvas

    if opts.style == "dark":
        pad = 24
        inner = CANVAS - pad * 2
        bg_mask = Image.new("L", (CANVAS, CANVAS), 0)
        ImageDraw.Draw(bg_mask).rounded_rectangle((pad, pad, CANVAS - pad, CANVAS - pad), radius=84, fill=255)
        bg = Image.new("RGBA", (CANVAS, CANVAS), (15, 23, 42, 245))
        bg.putalpha(bg_mask)
        canvas.alpha_composite(bg)
        if border_spec is not None:
            b_layer = _horizontal_gradient(CANVAS, border_spec[0], border_spec[1])
            stroke_mask = Image.new("L", (CANVAS, CANVAS), 0)
            ImageDraw.Draw(stroke_mask).rounded_rectangle(
                (pad, pad, CANVAS - pad, CANVAS - pad), radius=84, outline=255, width=10
            )
            b_layer.putalpha(stroke_mask)
            canvas.alpha_composite(b_layer)
        fit = img.copy()
        fit.thumbnail((inner - 48, inner - 48), Image.Resampling.LANCZOS)
        canvas.alpha_composite(fit, ((CANVAS - fit.width) // 2, (CANVAS - fit.height) // 2))
        return canvas

    # circle / rounded / square with optional gradient border
    b_w = 18 if border_spec is not None else 0
    pad = 20 + b_w
    inner = CANVAS - pad * 2
    cropped = ImageOps.fit(img, (inner, inner), method=Image.Resampling.LANCZOS)

    if opts.style == "circle":
        radius = inner // 2
        outer_r = (CANVAS - 40) // 2
    elif opts.style == "rounded":
        radius = 74
        outer_r = 74 + b_w
    else:  # square
        radius = 22
        outer_r = 22 + b_w

    if border_spec is not None:
        grad = _horizontal_gradient(CANVAS, border_spec[0], border_spec[1])
        om = Image.new("L", (CANVAS, CANVAS), 0)
        ImageDraw.Draw(om).rounded_rectangle((20, 20, CANVAS - 20, CANVAS - 20), radius=outer_r, fill=255)
        grad.putalpha(om)
        canvas.alpha_composite(grad)

    im_mask = Image.new("L", (inner, inner), 0)
    ImageDraw.Draw(im_mask).rounded_rectangle((0, 0, inner - 1, inner - 1), radius=radius, fill=255)
    merged_a = Image.composite(cropped.getchannel("A"), Image.new("L", (inner, inner), 0), im_mask)
    cropped.putalpha(merged_a)
    canvas.alpha_composite(cropped, (pad, pad))
    return canvas


def render_image_sticker(raw_bytes: bytes, opts: ImageDraftOptions, target_size: int | None = None) -> Image.Image:
    with Image.open(io.BytesIO(raw_bytes)) as src:
        img = ImageOps.exif_transpose(src).convert("RGBA")
    if opts.bg_remove:
        img = _remove_corner_background(img)
    img = _apply_filter(img, opts.flt)
    composed = _compose_shape(img, opts)
    if target_size and target_size != CANVAS:
        composed = composed.resize((target_size, target_size), Image.Resampling.LANCZOS)
    return composed


def render_image_preview_bytes(raw_bytes: bytes, opts: ImageDraftOptions) -> bytes:
    """Render styled image onto a subtle checkerboard card so transparency & glows show clearly."""
    st = render_image_sticker(raw_bytes, opts, target_size=CANVAS)
    bg = Image.new("RGBA", (CANVAS, CANVAS), (241, 245, 249, 255))
    dr = ImageDraw.Draw(bg)
    cell = 24
    for y in range(0, CANVAS, cell):
        for x in range(0, CANVAS, cell):
            if ((x // cell) + (y // cell)) % 2 == 0:
                dr.rectangle((x, y, x + cell - 1, y + cell - 1), fill=(226, 232, 240, 255))
    bg.alpha_composite(st)
    out = io.BytesIO()
    bg.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()


def build_image_pack_tile(raw_bytes: bytes, opts: ImageDraftOptions, emoji: str = "💎") -> RenderedEmoji:
    size = 100 if opts.output == "emoji" else 512
    img = render_image_sticker(raw_bytes, opts, target_size=size)
    png = _image_to_png_bytes(img)
    return RenderedEmoji(
        filename=f"sticker_{opts.style}_{size}.png",
        data=png,
        sticker_format="static",
        alt=emoji,
        label=opts.style,
    )
