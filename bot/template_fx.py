"""Exclusive signature studio FX for ready-made templates (cannot be recreated manually).

Renders lightweight, razor-sharp accents in BOTH:
1. Pillow live MP4/GIF previews & static PNG tiles (`apply_template_fx_pillow`).
2. Telegram-compliant 60fps Lottie vector `.TGS` custom emojis (`build_tgs_fx_layers`).
"""
from __future__ import annotations

import math
from typing import Any

from PIL import Image, ImageDraw

from .presets import ColorPalette, hex_to_rgb


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def _spark(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill: tuple[int, int, int, int]) -> None:
    inn = r * 0.28
    d.polygon(
        [
            (cx, cy - r),
            (cx + inn, cy - inn),
            (cx + r, cy),
            (cx + inn, cy + inn),
            (cx, cy + r),
            (cx - inn, cy + inn),
            (cx - r, cy),
            (cx - inn, cy - inn),
        ],
        fill=fill,
    )


def _crown(
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    cw: float,
    ch: float,
    fill: tuple[int, int, int, int],
    edge: tuple[int, int, int, int],
    jewel: tuple[int, int, int, int],
    five_point: bool = False,
) -> None:
    hw = cw * 0.5
    if five_point:
        pts = [
            (cx - hw, cy + ch * 0.45),
            (cx - hw * 1.08, cy - ch * 0.15),
            (cx - hw * 0.52, cy + ch * 0.08),
            (cx - hw * 0.34, cy - ch * 0.45),
            (cx, cy + ch * 0.02),
            (cx + hw * 0.34, cy - ch * 0.45),
            (cx + hw * 0.52, cy + ch * 0.08),
            (cx + hw * 1.08, cy - ch * 0.15),
            (cx + hw, cy + ch * 0.45),
        ]
    else:
        pts = [
            (cx - hw, cy + ch * 0.42),
            (cx - hw * 1.02, cy - ch * 0.32),
            (cx - hw * 0.40, cy + ch * 0.06),
            (cx, cy - ch * 0.52),
            (cx + hw * 0.40, cy + ch * 0.06),
            (cx + hw * 1.02, cy - ch * 0.32),
            (cx + hw, cy + ch * 0.42),
        ]
    d.polygon(pts, fill=fill, outline=edge, width=max(1, int(ch * 0.07)))
    # Base band
    d.rounded_rectangle(
        (cx - hw * 0.92, cy + ch * 0.32, cx + hw * 0.92, cy + ch * 0.58),
        radius=max(2, int(ch * 0.1)),
        fill=fill,
        outline=edge,
        width=max(1, int(ch * 0.06)),
    )
    jr = max(2.0, ch * 0.12)
    d.ellipse((cx - jr, cy + ch * 0.08 - jr, cx + jr, cy + ch * 0.08 + jr), fill=jewel)
    # Tip pearls
    pr = max(1.8, ch * 0.09)
    tips = [pts[1], pts[3], pts[5], pts[7]] if five_point else [pts[1], pts[3], pts[5]]
    for tx, ty in tips:
        d.ellipse((tx - pr, ty - pr, tx + pr, ty + pr), fill=fill)


def _bolt(
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    bh: float,
    fill: tuple[int, int, int, int],
    edge: tuple[int, int, int, int],
) -> None:
    s = bh * 0.5
    pts = [
        (cx + s * 0.18, cy - s),
        (cx - s * 0.55, cy + s * 0.08),
        (cx - s * 0.02, cy + s * 0.08),
        (cx - s * 0.22, cy + s),
        (cx + s * 0.58, cy - s * 0.10),
        (cx + s * 0.04, cy - s * 0.10),
    ]
    d.polygon(pts, fill=fill, outline=edge, width=max(1, int(bh * 0.05)))


def _brackets(
    d: ImageDraw.ImageDraw,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    arm: float,
    lw: int,
    color: tuple[int, int, int, int],
) -> None:
    for sx, sy, dx, dy in (
        (x1, y1, 1, 1),
        (x2, y1, -1, 1),
        (x1, y2, 1, -1),
        (x2, y2, -1, -1),
    ):
        d.line([(sx, sy), (sx + dx * arm, sy)], fill=color, width=lw)
        d.line([(sx, sy), (sx, sy + dy * arm)], fill=color, width=lw)


def apply_template_fx_pillow(canvas: Image.Image, fx: str, palette: ColorPalette) -> Image.Image:
    """Composite exclusive signature vector accents onto a styled banner/badge canvas."""
    if not fx:
        return canvas
    w, h = canvas.size
    sc = h / 300.0
    bg1 = hex_to_rgb(palette.bg_start)
    bg2 = hex_to_rgb(palette.bg_end)
    glow = hex_to_rgb(palette.glow)
    gold = (255, 215, 72)
    gold_edge = (120, 72, 10)
    hi = _mix(glow, (255, 255, 255), 0.55)
    dark = _mix(bg1, (0, 0, 0), 0.45)

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if fx == "vip_crown":
        _crown(d, w * 0.5, 30 * sc, 108 * sc, 60 * sc, (*gold, 255), (*gold_edge, 255), (125, 211, 252, 255))
        _brackets(d, 10 * sc, 42 * sc, w - 10 * sc, h - 40 * sc, 28 * sc, max(2, int(5 * sc)), (*gold, 250))
        _spark(d, 40 * sc, 58 * sc, 20 * sc, (255, 255, 255, 250))
        _spark(d, w - 40 * sc, h - 54 * sc, 19 * sc, (*gold, 250))
        _spark(d, w - 40 * sc, 58 * sc, 12 * sc, (255, 240, 170, 230))

    elif fx == "king_tiara":
        # Royal velvet crimson & 24K gold: bold 5-point ruby-jeweled crown + sweeping gold side wings
        _crown(d, w * 0.5, 26 * sc, 124 * sc, 68 * sc, (*gold, 255), (*gold_edge, 255), (255, 45, 85, 255), five_point=True)
        lw = max(3, int(5 * sc))
        d.line([(w * 0.5 - 76 * sc, 36 * sc), (w * 0.5 - 150 * sc, 36 * sc)], fill=(*gold, 245), width=lw)
        d.line([(w * 0.5 + 76 * sc, 36 * sc), (w * 0.5 + 150 * sc, 36 * sc)], fill=(*gold, 245), width=lw)
        d.line([(42 * sc, h - 40 * sc), (w - 42 * sc, h - 40 * sc)], fill=(*gold, 240), width=max(2, int(4 * sc)))
        _spark(d, w * 0.5 - 164 * sc, 36 * sc, 16 * sc, (*gold, 255))
        _spark(d, w * 0.5 + 164 * sc, 36 * sc, 16 * sc, (*gold, 255))
        _spark(d, 38 * sc, h - 54 * sc, 17 * sc, (255, 235, 130, 245))
        _spark(d, w - 38 * sc, h - 54 * sc, 17 * sc, (255, 235, 130, 245))

    elif fx == "live_dot":
        cy = h * 0.5
        dot_x = max(78 * sc, w * 0.14)
        # Bold glowing broadcast beacon on left
        d.ellipse((dot_x - 36 * sc, cy - 36 * sc, dot_x + 36 * sc, cy + 36 * sc), fill=(255, 255, 255, 70))
        d.ellipse((dot_x - 24 * sc, cy - 24 * sc, dot_x + 24 * sc, cy + 24 * sc), fill=(255, 255, 255, 255))
        d.ellipse((dot_x - 15 * sc, cy - 15 * sc, dot_x + 15 * sc, cy + 15 * sc), fill=(255, 35, 35, 255))
        # Crisp broadcast signal arcs on right
        rx = w - max(82 * sc, w * 0.14)
        lw = max(3, int(6 * sc))
        for rr in (26 * sc, 44 * sc):
            d.arc((rx - rr, cy - rr, rx + rr, cy + rr), start=-55, end=55, fill=(255, 255, 255, 240), width=lw)
            d.arc((rx - rr, cy - rr, rx + rr, cy + rr), start=125, end=235, fill=(255, 255, 240), width=lw)
        d.ellipse((rx - 9 * sc, cy - 9 * sc, rx + 9 * sc, cy + 9 * sc), fill=(255, 255, 255, 250))

    elif fx == "sale_slash":
        # Top-right folded corner ribbon tag + burst sparkles
        rx1 = w - 68 * sc
        d.polygon([(rx1, 34 * sc), (w - 10 * sc, 34 * sc), (w - 10 * sc, 88 * sc)], fill=(*gold, 240))
        d.line([(rx1 + 6 * sc, 38 * sc), (w - 14 * sc, 82 * sc)], fill=(255, 255, 255, 220), width=max(2, int(3 * sc)))
        _spark(d, 38 * sc, 60 * sc, 18 * sc, (*gold, 250))
        _spark(d, 64 * sc, 48 * sc, 10 * sc, (255, 255, 255, 235))
        _spark(d, w - 42 * sc, h - 56 * sc, 16 * sc, (*gold, 240))

    elif fx == "open_marquee":
        # Marquee cinema bulbs along top & bottom rails
        pad = 36 * sc
        count = max(5, min(14, int(round((w - 2 * pad) / (58 * sc)))))
        r = max(3.5, 6.0 * sc)
        for i in range(count):
            t = i / max(1, count - 1)
            bx = pad + t * (w - 2 * pad)
            for by in (50 * sc, h - 50 * sc):
                d.ellipse((bx - r * 1.6, by - r * 1.6, bx + r * 1.6, by + r * 1.6), fill=(*hi, 95))
                d.ellipse((bx - r, by - r, bx + r, by + r), fill=(255, 255, 255, 248))

    elif fx == "new_burst":
        _spark(d, 42 * sc, 54 * sc, 21 * sc, (*gold, 250))
        _spark(d, w - 42 * sc, 54 * sc, 18 * sc, (*hi, 250))
        _spark(d, w - 64 * sc, h - 54 * sc, 14 * sc, (*gold, 235))
        _brackets(d, 16 * sc, 46 * sc, w - 16 * sc, h - 46 * sc, 20 * sc, max(2, int(3.5 * sc)), (255, 255, 255, 215))

    elif fx == "bolt_flash":
        _bolt(d, 74 * sc, h * 0.5, 76 * sc, (*gold, 255), (*dark, 235))
        _bolt(d, w - 58 * sc, h * 0.5, 76 * sc, (*gold, 255), (*dark, 235))
        _spark(d, w * 0.5, 40 * sc, 14 * sc, (*hi, 240))

    elif fx == "aurora_ribbon":
        # Top crescent star crest + glowing dots
        lw = max(2, int(4 * sc))
        arc_w = min(w * 0.42, 180 * sc)
        d.arc((w * 0.5 - arc_w * 0.5, 16 * sc, w * 0.5 + arc_w * 0.5, 76 * sc), start=195, end=345, fill=(*hi, 235), width=lw)
        _spark(d, w * 0.5, 28 * sc, 14 * sc, (*gold, 245))
        _spark(d, w * 0.5 - arc_w * 0.52, 46 * sc, 10 * sc, (*hi, 235))
        _spark(d, w * 0.5 + arc_w * 0.52, 46 * sc, 10 * sc, (*hi, 235))
        _spark(d, 38 * sc, h - 52 * sc, 12 * sc, (*glow, 225))
        _spark(d, w - 38 * sc, h - 52 * sc, 12 * sc, (*glow, 225))

    elif fx == "diamond_crest":
        # Top faceted diamond gem + platinum corner locks + diagonal crystal rays
        cx, cy, s = w * 0.5, 36 * sc, 21 * sc
        d.line([(cx - 48 * sc, cy + 4 * sc), (cx - 110 * sc, cy + 4 * sc)], fill=(*hi, 190), width=max(2, int(3 * sc)))
        d.line([(cx + 48 * sc, cy + 4 * sc), (cx + 110 * sc, cy + 4 * sc)], fill=(*hi, 190), width=max(2, int(3 * sc)))
        d.polygon([(cx, cy - s), (cx + s * 1.25, cy), (cx, cy + s), (cx - s * 1.25, cy)], fill=(*hi, 250), outline=(*bg2, 240), width=max(1, int(2.5 * sc)))
        d.polygon([(cx, cy - s * 0.55), (cx + s * 0.65, cy), (cx, cy + s * 0.55), (cx - s * 0.65, cy)], fill=(255, 255, 255, 248))
        _brackets(d, 16 * sc, 48 * sc, w - 16 * sc, h - 46 * sc, 28 * sc, max(2, int(4.5 * sc)), (*hi, 235))
        _spark(d, 38 * sc, h - 54 * sc, 13 * sc, (255, 255, 255, 235))
        _spark(d, w - 38 * sc, 54 * sc, 13 * sc, (*hi, 235))

    elif fx == "verified_seal":
        # Clean modern social badge: ONLY a crisp sky-blue verified checkmark circle pinned top-right!
        sx, sy, sr = w - 40 * sc, 50 * sc, 28 * sc
        d.ellipse((sx - sr - 5 * sc, sy - sr - 5 * sc, sx + sr + 5 * sc, sy + sr + 5 * sc), fill=(255, 255, 255, 255))
        d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(29, 155, 240, 255))
        lw = max(3, int(6.5 * sc))
        d.line([(sx - sr * 0.44, sy + sr * 0.04), (sx - sr * 0.12, sy + sr * 0.36), (sx + sr * 0.48, sy - sr * 0.30)], fill=(255, 255, 255, 255), width=lw, joint="curve")

    elif fx == "official_crest":
        # Prestigious institutional seal: ornate golden laurel wreath wings tucked cleanly inside sides + royal top star!
        cy = h * 0.5
        for side in (-1, 1):
            bx = w * 0.5 + side * (w * 0.5 - 56 * sc)
            for k in range(-2, 3):
                ly = cy + k * 21 * sc
                ang_x = bx - side * (abs(k) * 5 * sc)
                leaf = [
                    (ang_x, ly - 10 * sc),
                    (ang_x + side * 15 * sc, ly - 2 * sc),
                    (ang_x + side * 4 * sc, ly + 10 * sc),
                    (ang_x - side * 10 * sc, ly + 2 * sc),
                ]
                d.polygon(leaf, fill=(*gold, 255), outline=(*gold_edge, 230), width=max(1, int(2 * sc)))
        _spark(d, w * 0.5, 36 * sc, 22 * sc, (*gold, 255))
        d.line([(w * 0.5 - 98 * sc, 36 * sc), (w * 0.5 - 30 * sc, 36 * sc)], fill=(*gold, 240), width=max(2, int(4 * sc)))
        d.line([(w * 0.5 + 30 * sc, 36 * sc), (w * 0.5 + 98 * sc, 36 * sc)], fill=(*gold, 240), width=max(2, int(4 * sc)))
        d.line([(w * 0.5 - 78 * sc, h - 42 * sc), (w * 0.5 + 78 * sc, h - 42 * sc)], fill=(*gold, 225), width=max(2, int(3.5 * sc)))

    elif fx == "breaking_bars":
        # TV Newsroom lower-third: bold slanted alert hazard stripes + amber ticker bars top & bottom
        amber = (255, 196, 0, 245)
        bar_h = 10 * sc
        d.rounded_rectangle((18 * sc, 38 * sc, w - 18 * sc, 38 * sc + bar_h), radius=int(4 * sc), fill=amber)
        d.rounded_rectangle((18 * sc, h - 38 * sc - bar_h, w - 18 * sc, h - 38 * sc), radius=int(4 * sc), fill=amber)
        for sx in (26 * sc, 48 * sc, w - 70 * sc, w - 48 * sc):
            d.polygon(
                [(sx, 54 * sc), (sx + 14 * sc, 54 * sc), (sx + 2 * sc, h - 54 * sc), (sx - 12 * sc, h - 54 * sc)],
                fill=(255, 255, 255, 85),
            )
        _spark(d, 40 * sc, 38 * sc + bar_h * 0.5, 11 * sc, (255, 255, 255, 250))
        _spark(d, w - 40 * sc, h - 38 * sc - bar_h * 0.5, 11 * sc, (255, 255, 255, 250))

    elif fx == "welcome_sparkles":
        # Warm dreamy greeting: sweeping ribbon smile-arc beneath + floating pastel hearts/stars
        pink_hi = (255, 182, 224, 245)
        lw = max(2, int(4.5 * sc))
        arc_w = min(w * 0.56, 260 * sc)
        d.arc((w * 0.5 - arc_w * 0.5, h - 78 * sc, w * 0.5 + arc_w * 0.5, h - 30 * sc), start=15, end=165, fill=(255, 255, 255, 235), width=lw)
        # Mini cute heart top-left
        hx, hy, hs = 46 * sc, 56 * sc, 11 * sc
        d.ellipse((hx - hs, hy - hs * 0.8, hx + hs * 0.1, hy + hs * 0.3), fill=pink_hi)
        d.ellipse((hx - hs * 0.1, hy - hs * 0.8, hx + hs, hy + hs * 0.3), fill=pink_hi)
        d.polygon([(hx - hs * 0.96, hy), (hx + hs * 0.96, hy), (hx, hy + hs * 1.15)], fill=pink_hi)
        _spark(d, w - 44 * sc, 56 * sc, 18 * sc, (255, 255, 255, 248))
        _spark(d, w - 68 * sc, 72 * sc, 10 * sc, pink_hi)
        _spark(d, 56 * sc, h - 56 * sc, 13 * sc, (*gold, 235))
        _spark(d, w * 0.5, 34 * sc, 14 * sc, (255, 255, 255, 240))

    elif fx == "drop_splash":
        # Fashion/Sneaker Drop: triple speed chevrons `»` on both sides + crisp top teardrop gem
        lw = max(3, int(5.5 * sc))
        cy = h * 0.5
        for ox in (32 * sc, 50 * sc):
            d.line([(ox - 8 * sc, cy - 22 * sc), (ox + 6 * sc, cy), (ox - 8 * sc, cy + 22 * sc)], fill=(*hi, 235), width=lw, joint="curve")
        for ox in (w - 32 * sc, w - 50 * sc):
            d.line([(ox + 8 * sc, cy - 22 * sc), (ox - 6 * sc, cy), (ox + 8 * sc, cy + 22 * sc)], fill=(*hi, 235), width=lw, joint="curve")
        # Droplet crest on top
        dx, dy, ds = w * 0.5, 34 * sc, 15 * sc
        d.polygon([(dx, dy - ds * 1.25), (dx + ds * 0.9, dy + ds * 0.2), (dx, dy + ds * 0.95), (dx - ds * 0.9, dy + ds * 0.2)], fill=(125, 211, 252, 250))
        d.ellipse((dx - ds * 0.65, dy - ds * 0.1, dx + ds * 0.65, dy + ds * 1.1), fill=(125, 211, 252, 250))
        d.ellipse((dx - ds * 0.25, dy + ds * 0.25, dx + ds * 0.1, dy + ds * 0.6), fill=(255, 255, 255, 240))

    elif fx == "update_sync":
        # Tech changelog badge: circular refresh arcs cleanly inset on left + glowing status dots `•••` on right
        cx, cy, r = 58 * sc, h * 0.5, 22 * sc
        lw = max(3, int(6 * sc))
        d.arc((cx - r, cy - r, cx + r, cy + r), start=-150, end=-20, fill=(255, 255, 255, 255), width=lw)
        d.arc((cx - r, cy - r, cx + r, cy + r), start=30, end=160, fill=(*hi, 255), width=lw)
        d.polygon([(cx + r * 0.92, cy - r * 0.28), (cx + r * 0.45, cy - r * 0.6), (cx + r * 1.15, cy - r * 0.72)], fill=(255, 255, 255, 255))
        d.polygon([(cx - r * 0.92, cy + r * 0.28), (cx - r * 0.45, cy + r * 0.6), (cx - r * 1.15, cy + r * 0.72)], fill=(*hi, 255))
        # Terminal status pills on right
        for i in range(3):
            dr = (8.0 - i * 1.2) * sc
            px = w - 42 * sc - i * 20 * sc
            d.ellipse((px - dr, cy - dr, px + dr, cy + dr), fill=(255, 255, 255, 250 - i * 40))

    elif fx == "soon_clock":
        # Teaser Countdown: glowing hourglass centered on top crest + twin stars + dotted progress bar along bottom
        hx, hy, hs = w * 0.5, 34 * sc, 21 * sc
        d.polygon([(hx - hs * 0.85, hy - hs * 0.9), (hx + hs * 0.85, hy - hs * 0.9), (hx, hy)], fill=(255, 255, 255, 245))
        d.polygon([(hx - hs * 0.85, hy + hs * 0.9), (hx + hs * 0.85, hy + hs * 0.9), (hx, hy)], fill=(*gold, 255))
        lw = max(2, int(4.5 * sc))
        d.line([(hx - hs, hy - hs * 0.9), (hx + hs, hy - hs * 0.9)], fill=(255, 255, 255, 255), width=lw)
        d.line([(hx - hs, hy + hs * 0.9), (hx + hs, hy + hs * 0.9)], fill=(*gold, 255), width=lw)
        _spark(d, hx - 58 * sc, hy + 4 * sc, 12 * sc, (*hi, 235))
        _spark(d, hx + 58 * sc, hy + 4 * sc, 12 * sc, (*gold, 235))
        # Rising countdown dots along bottom edge
        n_dots = 9
        for i in range(n_dots):
            px = w * 0.18 + i * ((w * 0.64) / (n_dots - 1))
            r_d = (5.5 + (2.0 if i < 5 else 0.0)) * sc
            col = (*gold, 255) if i < 5 else (255, 255, 255, 140)
            d.ellipse((px - r_d, h - 42 * sc - r_d, px + r_d, h - 42 * sc + r_d), fill=col)

    elif fx == "hot_flame":
        # Blazing HOT DEAL: bold layered red/orange/yellow flames rising on BOTH sides + warm gold sparks!
        def _draw_flame(fx_c: float, fy_b: float, s_f: float, flip: int = 1) -> None:
            outer = [
                (fx_c, fy_b),
                (fx_c - 26 * s_f * flip, fy_b - 22 * s_f),
                (fx_c - 22 * s_f * flip, fy_b - 62 * s_f),
                (fx_c - 6 * s_f * flip, fy_b - 44 * s_f),
                (fx_c + 5 * s_f * flip, fy_b - 94 * s_f),
                (fx_c + 24 * s_f * flip, fy_b - 52 * s_f),
                (fx_c + 30 * s_f * flip, fy_b - 18 * s_f),
            ]
            inner = [
                (fx_c, fy_b - 5 * s_f),
                (fx_c - 13 * s_f * flip, fy_b - 20 * s_f),
                (fx_c - 6 * s_f * flip, fy_b - 40 * s_f),
                (fx_c + 4 * s_f * flip, fy_b - 62 * s_f),
                (fx_c + 14 * s_f * flip, fy_b - 26 * s_f),
            ]
            d.polygon(outer, fill=(255, 69, 0, 255))
            d.polygon(inner, fill=(255, 224, 24, 255))

        _draw_flame(52 * sc, h - 40 * sc, 1.38 * sc, flip=1)
        _draw_flame(w - 52 * sc, h - 40 * sc, 1.38 * sc, flip=-1)
        # Golden ember rim & flying sparks
        d.line([(62 * sc, 42 * sc), (w - 62 * sc, 42 * sc)], fill=(255, 214, 10, 245), width=max(2, int(4.5 * sc)))
        _spark(d, w * 0.5, 34 * sc, 19 * sc, (255, 230, 80, 255))
        _spark(d, 86 * sc, 54 * sc, 13 * sc, (255, 240, 140, 245))
        _spark(d, w - 86 * sc, 54 * sc, 13 * sc, (255, 240, 140, 245))

    elif fx == "join_arrow":
        # Telegram Invite CTA: sleek paper-plane icon on left + bold forward double chevrons on right
        px, py, ps = 48 * sc, h * 0.5, 26 * sc
        d.polygon(
            [(px - ps, py - ps * 0.1), (px + ps, py - ps * 0.78), (px + ps * 0.42, py + ps * 0.82), (px - ps * 0.08, py + ps * 0.22)],
            fill=(255, 255, 255, 250),
        )
        d.polygon(
            [(px - ps * 0.08, py + ps * 0.22), (px + ps * 0.72, py - ps * 0.55), (px + ps * 0.08, py + ps * 0.38)],
            fill=(*bg1, 200),
        )
        lw = max(3, int(6 * sc))
        for ox in (w - 52 * sc, w - 34 * sc):
            d.line([(ox - 9 * sc, py - 18 * sc), (ox + 7 * sc, py), (ox - 9 * sc, py + 18 * sc)], fill=(255, 255, 255, 240), width=lw, joint="curve")

    elif fx == "best_trophy":
        # #1 Champion Gold Medal: gleaming gold seal with star & crisp red ribbons + radiant crown arc & gold bursts!
        mx, my, mr = 64 * sc, h * 0.5 - 6 * sc, 30 * sc
        d.polygon([(mx - 13 * sc, my + 12 * sc), (mx - 24 * sc, my + 54 * sc), (mx - 5 * sc, my + 40 * sc)], fill=(220, 38, 38, 255))
        d.polygon([(mx + 13 * sc, my + 12 * sc), (mx + 24 * sc, my + 54 * sc), (mx + 5 * sc, my + 40 * sc)], fill=(220, 38, 38, 255))
        d.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=(*gold, 255), outline=(*gold_edge, 255), width=max(2, int(5 * sc)))
        _spark(d, mx, my, 17 * sc, (255, 255, 255, 255))
        d.arc((w * 0.5 - 110 * sc, 16 * sc, w * 0.5 + 110 * sc, 72 * sc), start=200, end=340, fill=(255, 240, 160, 240), width=max(2, int(4 * sc)))
        _spark(d, w * 0.5, 28 * sc, 17 * sc, (255, 255, 255, 255))
        _spark(d, w - 48 * sc, 52 * sc, 22 * sc, (*gold, 255))
        _spark(d, w - 48 * sc, h - 52 * sc, 17 * sc, (255, 255, 255, 250))

    elif fx == "urgent_alert":
        # Emergency Alert Siren: diagonal yellow/black hazard stripes top & bottom + warning triangle `!`
        yel = (255, 214, 10, 255)
        blk = (20, 20, 20, 240)
        sh = 14 * sc
        for by in (34 * sc, h - 34 * sc - sh):
            d.rectangle((14 * sc, by, w - 14 * sc, by + sh), fill=yel)
            step = 26 * sc
            sx = 14 * sc
            while sx < w - 14 * sc:
                d.polygon([(sx, by + sh), (sx + 10 * sc, by), (sx + 20 * sc, by), (sx + 10 * sc, by + sh)], fill=blk)
                sx += step
        # Warning triangle `!` on left
        tx, ty, ts = 46 * sc, h * 0.5, 28 * sc
        d.polygon([(tx, ty - ts), (tx + ts, ty + ts * 0.8), (tx - ts, ty + ts * 0.8)], fill=yel, outline=blk, width=max(2, int(3.5 * sc)))
        d.line([(tx, ty - ts * 0.35), (tx, ty + ts * 0.25)], fill=blk, width=max(3, int(6 * sc)))
        d.ellipse((tx - 4 * sc, ty + ts * 0.42 - 4 * sc, tx + 4 * sc, ty + ts * 0.42 + 4 * sc), fill=blk)

    elif fx == "pro_circuit":
        # High-tech luxury PRO badge: electric cyan neon rails, chamfered glow brackets, circuit nodes & twin power chevrons!
        cyan = (34, 211, 238, 255)
        cyan_soft = (103, 232, 249, 240)
        lw = max(3, int(4.5 * sc))
        _brackets(d, 10 * sc, 40 * sc, w - 10 * sc, h - 40 * sc, 34 * sc, lw, cyan)
        d.line([(56 * sc, 40 * sc), (w - 56 * sc, 40 * sc)], fill=cyan, width=max(2, int(3.5 * sc)))
        d.line([(56 * sc, h - 40 * sc), (w - 56 * sc, h - 40 * sc)], fill=cyan, width=max(2, int(3.5 * sc)))
        for nx, ny in ((46 * sc, 40 * sc), (w - 46 * sc, 40 * sc), (46 * sc, h - 40 * sc), (w - 46 * sc, h - 40 * sc)):
            nr = 7.0 * sc
            d.ellipse((nx - nr * 1.6, ny - nr * 1.6, nx + nr * 1.6, ny + nr * 1.6), fill=(34, 211, 238, 95))
            d.ellipse((nx - nr, ny - nr, nx + nr, ny + nr), fill=(255, 255, 255, 255))
        cy = h * 0.5
        d.line([(36 * sc, cy - 22 * sc), (22 * sc, cy), (36 * sc, cy + 22 * sc)], fill=cyan_soft, width=max(3, int(5 * sc)), joint="curve")
        d.line([(w - 36 * sc, cy - 22 * sc), (w - 22 * sc, cy), (w - 36 * sc, cy + 22 * sc)], fill=cyan_soft, width=max(3, int(5 * sc)), joint="curve")
        _spark(d, w * 0.5, 40 * sc, 13 * sc, (255, 255, 255, 250))

    elif fx == "limited_seal":
        # Luxury top rosette diamond + 4 corner jewel studs + double shimmer stars
        cx, cy, r = w * 0.5, 36 * sc, 17 * sc
        for ang in (0, 45):
            rad_a = math.radians(ang)
            pts = [
                (cx + math.cos(rad_a + k * math.pi * 0.5) * r, cy + math.sin(rad_a + k * math.pi * 0.5) * r)
                for k in range(4)
            ]
            d.polygon(pts, fill=(*(gold if ang == 0 else hi), 245))
        d.ellipse((cx - 6 * sc, cy - 6 * sc, cx + 6 * sc, cy + 6 * sc), fill=(255, 255, 255, 255))
        for jx, jy in ((26 * sc, 56 * sc), (w - 26 * sc, 56 * sc), (26 * sc, h - 56 * sc), (w - 26 * sc, h - 56 * sc)):
            jr = 6.5 * sc
            d.ellipse((jx - jr, jy - jr, jx + jr, jy + jr), fill=(*gold, 245))
        _spark(d, 56 * sc, 58 * sc, 12 * sc, (*hi, 240))
        _spark(d, w - 56 * sc, h - 58 * sc, 12 * sc, (*hi, 240))

    else:
        return canvas

    out = canvas.copy()
    out.alpha_composite(ov)
    return out


# ---------------- Lightweight Lottie (.TGS) vector FX layers ----------------

def _rgba(rgb: tuple[int, int, int]) -> list[float]:
    return [round(rgb[0] / 255.0, 3), round(rgb[1] / 255.0, 3), round(rgb[2] / 255.0, 3), 1]


def _poly_layer(
    ind: int,
    nm: str,
    pts: list[list[float]],
    fill_rgb: tuple[int, int, int],
    p_ks: dict[str, Any],
    s_ks: dict[str, Any],
    r_ks: dict[str, Any],
    o_ks: dict[str, Any],
    op: int = 120,
    stroke_rgb: tuple[int, int, int] | None = None,
    stroke_w: float = 0.0,
) -> dict[str, Any]:
    it: list[dict[str, Any]] = [
        {
            "ty": "sh",
            "d": 1,
            "ks": {"a": 0, "k": {"c": True, "v": pts, "i": [[0, 0]] * len(pts), "o": [[0, 0]] * len(pts)}},
            "nm": "p",
            "hd": False,
        },
        {"ty": "fl", "c": {"a": 0, "k": _rgba(fill_rgb)}, "o": {"a": 0, "k": 100}, "r": 1, "bm": 0, "nm": "fl", "hd": False},
    ]
    if stroke_rgb is not None and stroke_w > 0:
        it.append(
            {
                "ty": "st",
                "c": {"a": 0, "k": _rgba(stroke_rgb)},
                "o": {"a": 0, "k": 100},
                "w": {"a": 0, "k": stroke_w},
                "lc": 2,
                "lj": 2,
                "ml": 4,
                "bm": 0,
                "nm": "st",
                "hd": False,
            }
        )
    it.append(
        {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}}
    )
    return {
        "ddd": 0,
        "ind": ind,
        "ty": 4,
        "nm": nm,
        "sr": 1,
        "ks": {"o": o_ks, "r": r_ks, "p": p_ks, "a": {"a": 0, "k": [0, 0, 0]}, "s": s_ks},
        "ao": 0,
        "shapes": [{"ty": "gr", "nm": nm, "it": it}],
        "ip": 0,
        "op": op,
        "st": 0,
        "bm": 0,
    }


def _circle_layer(
    ind: int,
    nm: str,
    pos: list[float],
    diam: float,
    fill_rgb: tuple[int, int, int],
    p_ks: dict[str, Any],
    s_ks: dict[str, Any],
    r_ks: dict[str, Any],
    o_ks: dict[str, Any],
    op: int = 120,
) -> dict[str, Any]:
    return {
        "ddd": 0,
        "ind": ind,
        "ty": 4,
        "nm": nm,
        "sr": 1,
        "ks": {"o": o_ks, "r": r_ks, "p": p_ks, "a": {"a": 0, "k": [0, 0, 0]}, "s": s_ks},
        "ao": 0,
        "shapes": [
            {
                "ty": "gr",
                "nm": nm,
                "it": [
                    {"ty": "el", "d": 1, "s": {"a": 0, "k": [diam, diam]}, "p": {"a": 0, "k": pos}, "nm": "el", "hd": False},
                    {"ty": "fl", "c": {"a": 0, "k": _rgba(fill_rgb)}, "o": {"a": 0, "k": 100}, "r": 1, "bm": 0, "nm": "fl", "hd": False},
                    {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                ],
            }
        ],
        "ip": 0,
        "op": op,
        "st": 0,
        "bm": 0,
    }


def build_tgs_fx_layers(
    fx: str,
    palette: ColorPalette,
    ind_start: int,
    p_ks: dict[str, Any],
    s_ks: dict[str, Any],
    r_ks: dict[str, Any],
    o_ks: dict[str, Any],
    op: int = 120,
) -> list[dict[str, Any]]:
    """Return compact vector Lottie layers for exclusive template FX (rendered above badge)."""
    if not fx:
        return []
    gold = (255, 215, 72)
    gold_edge = (120, 72, 10)
    glow = hex_to_rgb(palette.glow)
    hi = _mix(glow, (255, 255, 255), 0.55)
    layers: list[dict[str, Any]] = []
    ind = ind_start

    def _star_pts(cx: float, cy: float, r: float) -> list[list[float]]:
        inn = round(r * 0.28, 1)
        return [
            [cx, cy - r], [cx + inn, cy - inn], [cx + r, cy], [cx + inn, cy + inn],
            [cx, cy + r], [cx - inn, cy + inn], [cx - r, cy], [cx - inn, cy - inn],
        ]

    if fx in ("vip_crown", "king_tiara"):
        # Lottie draws index 0 on top -> foreground gem first, crown behind
        w_half = 66 if fx == "king_tiara" else 56
        top_pts = [
            [-w_half, -126], [-w_half - 6, -182], [-w_half * 0.35, -152],
            [0, -198 if fx == "king_tiara" else -190],
            [w_half * 0.35, -152], [w_half + 6, -182], [w_half, -126],
        ]
        layers.append(_circle_layer(ind, "gem", [0, -150], 18, (255, 60, 90) if fx == "king_tiara" else hi, p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "crown", top_pts, gold, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=gold_edge, stroke_w=5))
    elif fx == "live_dot":
        # Foreground white core first, red halo behind
        layers.append(_circle_layer(ind, "live_core", [-172, 0], 22, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_circle_layer(ind, "live_halo", [-172, 0], 42, (255, 80, 80), p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "bolt_flash":
        b1 = [[-168, -42], [-194, 4], [-174, 4], [-182, 42], [-152, -4], [-172, -4]]
        b2 = [[172, -42], [146, 4], [166, 4], [158, 42], [188, -4], [168, -4]]
        layers.append(_poly_layer(ind, "bolt_l", b1, gold, p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "bolt_r", b2, gold, p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "verified_seal":
        # Foreground checkmark -> blue badge -> white rim behind
        chk = [[155, -128], [165, -118], [186, -140], [182, -144], [165, -126], [159, -132]]
        layers.append(_poly_layer(ind, "v_chk", chk, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_circle_layer(ind, "v_bg", [170, -128], 54, (37, 150, 255), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_circle_layer(ind, "v_rim", [170, -128], 66, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
    elif fx in ("diamond_crest", "aurora_ribbon", "limited_seal"):
        dm = [[0, -176], [28, -146], [0, -116], [-28, -146]]
        layers.append(_poly_layer(ind, "crest", dm, gold if fx == "limited_seal" else hi, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=(255, 255, 255), stroke_w=4))
        ind += 1
        layers.append(_poly_layer(ind, "st_l", _star_pts(-158, -122, 22), hi, p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "st_r", _star_pts(158, 122, 20), gold, p_ks, s_ks, r_ks, o_ks, op))
    elif fx in ("sale_slash", "new_burst"):
        layers.append(_poly_layer(ind, "sp1", _star_pts(-168, -124, 28), gold, p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "sp2", _star_pts(168, 124, 24), hi, p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "open_marquee":
        for i, bx in enumerate((-132, -44, 44, 132)):
            layers.append(_circle_layer(ind, f"bt{i}", [bx, -136], 16, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
    elif fx == "pro_circuit":
        cyan = (34, 211, 238)
        layers.append(_poly_layer(ind, "pr_t", [[-188, -138], [188, -138], [188, -126], [-188, -126]], cyan, p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "pr_b", [[-188, 126], [188, 126], [188, 138], [-188, 138]], cyan, p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        for i, pos in enumerate(([-188, -132], [188, -132], [-188, 132], [188, 132])):
            layers.append(_circle_layer(ind, f"nd{i}", pos, 22, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
    elif fx == "hot_flame":
        fl1 = [[-196, 124], [-216, 86], [-210, 42], [-192, 62], [-178, 12], [-164, 58], [-156, 98]]
        fl2 = [[196, 124], [216, 86], [210, 42], [192, 62], [178, 12], [164, 58], [156, 98]]
        layers.append(_poly_layer(ind, "fl_l", fl1, (255, 214, 10), p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=(255, 69, 0), stroke_w=8))
        ind += 1
        layers.append(_poly_layer(ind, "fl_r", fl2, (255, 214, 10), p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=(255, 69, 0), stroke_w=8))
        ind += 1
        layers.append(_poly_layer(ind, "fl_sp", _star_pts(0, -148, 22), (255, 230, 80), p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "official_crest":
        for side in (-1, 1):
            for k in (-1, 0, 1):
                lx = side * (196 - abs(k) * 8)
                ly = k * 34
                lf = [[lx, ly - 16], [lx + side * 20, ly - 4], [lx + side * 6, ly + 16], [lx - side * 12, ly + 4]]
                layers.append(_poly_layer(ind, f"lr{side}_{k}", lf, gold, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=gold_edge, stroke_w=3))
                ind += 1
        layers.append(_poly_layer(ind, "off_st", _star_pts(0, -152, 26), gold, p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "breaking_bars":
        layers.append(_poly_layer(ind, "bk_t", [[-205, -138], [205, -138], [205, -120], [-205, -120]], (255, 196, 0), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "bk_b", [[-205, 120], [205, 120], [205, 138], [-205, 138]], (255, 196, 0), p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "welcome_sparkles":
        layers.append(_poly_layer(ind, "wk_st1", _star_pts(0, -150, 22), (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "wk_st2", _star_pts(-166, -122, 20), (255, 182, 224), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "wk_st3", _star_pts(166, -122, 24), (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "drop_splash":
        dr = [[0, -172], [22, -134], [0, -118], [-22, -134]]
        layers.append(_poly_layer(ind, "dr_gem", dr, (125, 211, 252), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "dr_cl", [[-194, -26], [-174, 0], [-194, 26], [-182, 0]], hi, p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "dr_cr", [[194, -26], [174, 0], [194, 26], [182, 0]], hi, p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "update_sync":
        layers.append(_circle_layer(ind, "up_c", [-184, 0], 42, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        for i in range(3):
            layers.append(_circle_layer(ind, f"up_d{i}", [160 + i * 22, 0], 12, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
    elif fx == "soon_clock":
        layers.append(_poly_layer(ind, "sn_t", [[-20, -172], [20, -172], [0, -148]], (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "sn_b", [[-20, -124], [20, -124], [0, -148]], gold, p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        for i in range(5):
            layers.append(_circle_layer(ind, f"sn_d{i}", [-80 + i * 40, 128], 14, gold if i < 3 else (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
    elif fx == "join_arrow":
        pp = [[-206, -4], [-156, -28], [-170, 26], [-184, 8]]
        layers.append(_poly_layer(ind, "jn_pp", pp, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "jn_ar", [[168, -22], [190, 0], [168, 22], [178, 0]], (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "best_trophy":
        layers.append(_poly_layer(ind, "bs_st", _star_pts(-184, 0, 20), (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_circle_layer(ind, "bs_md", [-184, 0], 54, gold, p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "bs_sp", _star_pts(182, -124, 24), gold, p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "urgent_alert":
        tri = [[-184, -38], [-152, 24], [-216, 24]]
        layers.append(_poly_layer(ind, "ur_tri", tri, (255, 214, 10), p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=(20, 20, 20), stroke_w=5))
        ind += 1
        layers.append(_poly_layer(ind, "ur_t", [[-205, -140], [205, -140], [205, -120], [-205, -120]], (255, 214, 10), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "ur_b", [[-205, 120], [205, 120], [205, 140], [-205, 140]], (255, 214, 10), p_ks, s_ks, r_ks, o_ks, op))
    return layers
