"""Tiny pre-cached animated Diamond spinner GIFs for instant 2-step preview loading.

Generated once in memory (< 15 KB total, 0 runtime CPU cost) so every button tap in
Text->Emoji and Image->Sticker studios immediately shows a sleek spinner + updated
button label while the real animated GIF renders (~1.5-2.5s) and replaces itself in-place.
"""
from __future__ import annotations

import io
from functools import lru_cache

from PIL import Image, ImageDraw


def _build_spinner_gif(width: int, height: int, dark: bool = False) -> bytes:
    frames: list[Image.Image] = []
    n_frames = 12
    scale = 2
    sw, sh = width * scale, height * scale
    cx, cy = sw // 2, sh // 2
    r = int(min(sw, sh) * 0.16)
    lw = max(8, int(min(sw, sh) * 0.036))

    bg_rgb = (15, 23, 42) if dark else (255, 255, 255)
    track_rgb = (51, 65, 85) if dark else (226, 232, 240)
    arc_rgb = (87, 171, 231)  # Exact Diamond #57ABE7

    bbox = (cx - r, cy - r, cx + r, cy + r)
    for i in range(n_frames):
        im = Image.new("RGB", (sw, sh), bg_rgb)
        dr = ImageDraw.Draw(im)
        dr.ellipse(bbox, outline=track_rgb, width=lw)
        start = (i * (360 / n_frames)) - 90
        dr.arc(bbox, start=start, end=start + 108, fill=arc_rgb, width=lw)
        small = im.resize((width, height), Image.Resampling.LANCZOS)
        frames.append(small.quantize(colors=64, method=Image.Quantize.MEDIANCUT))

    buf = io.BytesIO()
    frames[0].save(
        buf,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=75,
        loop=0,
        optimize=True,
    )
    return buf.getvalue()


@lru_cache(maxsize=4)
def get_text_loader_gif(dark: bool = False) -> bytes:
    return _build_spinner_gif(420, 200, dark=dark)


@lru_cache(maxsize=2)
def get_image_loader_gif() -> bytes:
    return _build_spinner_gif(260, 260, dark=False)
