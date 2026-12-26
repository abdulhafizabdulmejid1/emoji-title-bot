"""Tiny pre-cached animated Diamond spinner previews for instant 2-step preview loading.

Encodes as silent faststart H.264 MP4 when `ffmpeg` is available (instant auto-play in Telegram,
~6-10 KB!) with automatic GIF89a fallback. Generated once in memory (0 runtime CPU cost).
"""
from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw

from .mp4_preview import PreviewMedia, encode_preview_animation


def _build_spinner_media(width: int, height: int, dark: bool = False) -> PreviewMedia:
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
        frames.append(im.resize((width, height), Image.Resampling.LANCZOS))

    return encode_preview_animation(frames, frame_duration_ms=75, stem="loading", gif_colors=64)


@lru_cache(maxsize=4)
def get_text_loader_media(dark: bool = False) -> PreviewMedia:
    return _build_spinner_media(420, 200, dark=dark)


@lru_cache(maxsize=2)
def get_image_loader_media() -> PreviewMedia:
    return _build_spinner_media(240, 240, dark=False)
