"""Exclusive signature studio FX for ready-made vector templates.

Renders crisp, balanced, collision-free accents in BOTH:
1. Pillow live MP4/GIF previews & static PNG tiles (`apply_template_fx_pillow`).
2. Telegram-compliant 60fps Lottie vector `.TGS` custom emojis (`build_tgs_fx_layers`).

Also exposes `fx_safe_pads(fx, w, h, sc)` as the single source of truth for text safe zones
so short and long user text (English, Amharic, Arabic, Chinese, etc.) NEVER collides with ornaments.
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


def fx_safe_pads(fx: str, w: int, h: int, sc: float) -> tuple[float, float, float, float]:
    """Return extra (pad_left, pad_right, pad_top, pad_bot) reserved for `fx` ornaments."""
    _ = w, h
    if not fx:
        return (0.0, 0.0, 0.0, 0.0)
    if fx == "live_dot":
        return (94 * sc, 94 * sc, 0.0, 0.0)
    if fx == "update_sync":
        return (84 * sc, 72 * sc, 0.0, 0.0)
    if fx == "join_arrow":
        return (78 * sc, 64 * sc, 0.0, 0.0)
    if fx == "hot_flame":
        return (74 * sc, 74 * sc, 10 * sc, 0.0)
    if fx == "official_crest":
        return (66 * sc, 66 * sc, 8 * sc, 8 * sc)
    if fx == "best_trophy":
        return (82 * sc, 42 * sc, 8 * sc, 0.0)
    if fx == "urgent_alert":
        return (78 * sc, 28 * sc, 14 * sc, 14 * sc)
    if fx == "breaking_bars":
        return (30 * sc, 30 * sc, 12 * sc, 12 * sc)
    if fx == "open_marquee":
        return (24 * sc, 24 * sc, 10 * sc, 10 * sc)
    if fx == "soon_clock":
        return (26 * sc, 26 * sc, 10 * sc, 18 * sc)
    if fx == "verified_seal":
        return (12 * sc, 54 * sc, 6 * sc, 0.0)
    if fx == "drop_splash":
        return (56 * sc, 56 * sc, 10 * sc, 0.0)
    if fx == "pro_circuit":
        return (44 * sc, 34 * sc, 8 * sc, 8 * sc)
    if fx == "vip_crown":
        return (26 * sc, 26 * sc, 20 * sc, 8 * sc)
    if fx == "king_tiara":
        return (26 * sc, 26 * sc, 18 * sc, 8 * sc)
    if fx == "diamond_crest":
        return (26 * sc, 26 * sc, 16 * sc, 8 * sc)
    if fx == "special_star":
        return (56 * sc, 56 * sc, 16 * sc, 8 * sc)
    if fx == "limited_seal":
        return (32 * sc, 32 * sc, 12 * sc, 8 * sc)
    if fx == "news_desk":
        return (82 * sc, 34 * sc, 8 * sc, 8 * sc)
    if fx == "price_tag":
        return (22 * sc, 84 * sc, 0.0, 0.0)
    if fx == "discount_pct":
        return (22 * sc, 84 * sc, 0.0, 0.0)
    if fx == "gift_bow":
        return (22 * sc, 86 * sc, 6 * sc, 0.0)
    if fx == "dm_bubbles":
        return (22 * sc, 86 * sc, 0.0, 0.0)
    if fx == "sale_slash":
        return (20 * sc, 48 * sc, 6 * sc, 0.0)
    if fx == "welcome_sparkles":
        return (36 * sc, 36 * sc, 6 * sc, 14 * sc)
    if fx == "new_burst":
        return (24 * sc, 24 * sc, 6 * sc, 6 * sc)
    if fx == "bolt_flash":
        return (72 * sc, 72 * sc, 0.0, 0.0)
    if fx == "sold_stamp":
        return (34 * sc, 86 * sc, 8 * sc, 8 * sc)
    if fx == "check_circle":
        return (86 * sc, 24 * sc, 0.0, 0.0)
    if fx == "closed_sign":
        return (84 * sc, 24 * sc, 0.0, 0.0)
    if fx == "wifi_signal":
        return (24 * sc, 86 * sc, 0.0, 0.0)
    if fx == "plus_badge":
        return (86 * sc, 24 * sc, 0.0, 0.0)
    if fx == "bell_ring":
        return (24 * sc, 88 * sc, 6 * sc, 0.0)
    if fx == "share_arrow":
        return (24 * sc, 84 * sc, 0.0, 0.0)
    if fx == "gear_chip":
        return (24 * sc, 88 * sc, 0.0, 0.0)
    if fx == "shield_badge":
        return (86 * sc, 28 * sc, 12 * sc, 8 * sc)
    if fx == "megaphone_fx":
        return (94 * sc, 48 * sc, 8 * sc, 8 * sc)
    if fx == "heart_glow":
        return (24 * sc, 86 * sc, 0.0, 0.0)
    return (0.0, 0.0, 0.0, 0.0)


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
    d.polygon(pts, fill=fill, outline=edge, width=max(2, int(ch * 0.08)))
    d.rounded_rectangle(
        (cx - hw * 0.92, cy + ch * 0.32, cx + hw * 0.92, cy + ch * 0.58),
        radius=max(2, int(ch * 0.1)),
        fill=fill,
        outline=edge,
        width=max(1, int(ch * 0.06)),
    )
    jr = max(2.5, ch * 0.13)
    d.ellipse((cx - jr, cy + ch * 0.08 - jr, cx + jr, cy + ch * 0.08 + jr), fill=jewel)
    pr = max(2.0, ch * 0.095)
    tips = [pts[1], pts[3], pts[5], pts[7]] if five_point else [pts[1], pts[3], pts[5]]
    for tx, ty in tips:
        d.ellipse((tx - pr, ty - pr, tx + pr, ty + pr), fill=(255, 250, 210, 255), outline=edge, width=1)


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


def _star5(d: ImageDraw.ImageDraw, cx: float, cy: float, r_out: float, fill: tuple[int, int, int, int], edge: tuple[int, int, int, int] | None = None, width: int = 2) -> None:
    r_in = r_out * 0.44
    pts = []
    for k in range(10):
        ang = -math.pi * 0.5 + k * (math.pi / 5.0)
        rr = r_out if k % 2 == 0 else r_in
        pts.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr))
    d.polygon(pts, fill=fill, outline=edge, width=width if edge else 0)


def apply_template_fx_pillow(canvas: Image.Image, fx: str, palette: ColorPalette) -> Image.Image:
    """Composite crisp, balanced, collision-free vector accents onto a styled banner canvas."""
    if not fx:
        return canvas
    w, h = canvas.size
    sc = h / 300.0
    bg1 = hex_to_rgb(palette.bg_start)
    bg2 = hex_to_rgb(palette.bg_end)
    glow = hex_to_rgb(palette.glow)
    gold = (255, 214, 68)
    gold_edge = (118, 68, 8)
    hi = _mix(glow, (255, 255, 255), 0.58)
    dark = _mix(bg1, (0, 0, 0), 0.52)

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if fx == "vip_crown":
        _crown(d, w * 0.5, 34 * sc, 118 * sc, 64 * sc, (*gold, 255), (*gold_edge, 255), (125, 211, 252, 255))
        _brackets(d, 16 * sc, 44 * sc, w - 16 * sc, h - 42 * sc, 30 * sc, max(2, int(5 * sc)), (*gold, 250))
        _spark(d, 44 * sc, 62 * sc, 18 * sc, (255, 255, 255, 245))
        _spark(d, w - 44 * sc, h - 58 * sc, 18 * sc, (*gold, 248))
        _spark(d, w - 44 * sc, 62 * sc, 12 * sc, (255, 240, 170, 225))

    elif fx == "king_tiara":
        _crown(d, w * 0.5, 30 * sc, 128 * sc, 68 * sc, (*gold, 255), (*gold_edge, 255), (255, 45, 85, 255), five_point=True)
        lw = max(3, int(5 * sc))
        wing = min(w * 0.22, 115 * sc)
        d.line([(w * 0.5 - 78 * sc, 42 * sc), (w * 0.5 - 78 * sc - wing, 42 * sc)], fill=(*gold, 245), width=lw)
        d.line([(w * 0.5 + 78 * sc, 42 * sc), (w * 0.5 + 78 * sc + wing, 42 * sc)], fill=(*gold, 245), width=lw)
        d.line([(48 * sc, h - 42 * sc), (w - 48 * sc, h - 42 * sc)], fill=(*gold, 235), width=max(2, int(4 * sc)))
        _spark(d, w * 0.5 - 92 * sc - wing, 42 * sc, 15 * sc, (*gold, 255))
        _spark(d, w * 0.5 + 92 * sc + wing, 42 * sc, 15 * sc, (*gold, 255))
        _spark(d, 42 * sc, h - 58 * sc, 15 * sc, (255, 235, 130, 240))
        _spark(d, w - 42 * sc, h - 58 * sc, 15 * sc, (255, 235, 130, 240))

    elif fx == "live_dot":
        cy = h * 0.5
        dot_x = 76 * sc
        d.ellipse((dot_x - 36 * sc, cy - 36 * sc, dot_x + 36 * sc, cy + 36 * sc), fill=(255, 255, 255, 72))
        d.ellipse((dot_x - 24 * sc, cy - 24 * sc, dot_x + 24 * sc, cy + 24 * sc), fill=(255, 255, 255, 255))
        d.ellipse((dot_x - 14 * sc, cy - 14 * sc, dot_x + 14 * sc, cy + 14 * sc), fill=(255, 28, 36, 255))
        d.ellipse((dot_x - 9 * sc, cy - 9 * sc, dot_x - 2 * sc, cy - 2 * sc), fill=(255, 190, 190, 220))
        # Crisp broadcast signal arcs on right
        rx = w - 76 * sc
        lw = max(3, int(6 * sc))
        for rr in (24 * sc, 40 * sc):
            d.arc((rx - rr, cy - rr, rx + rr, cy + rr), start=-52, end=52, fill=(255, 255, 255, 242), width=lw)
            d.arc((rx - rr, cy - rr, rx + rr, cy + rr), start=128, end=232, fill=(255, 255, 255, 242), width=lw)
        d.ellipse((rx - 9 * sc, cy - 9 * sc, rx + 9 * sc, cy + 9 * sc), fill=(255, 255, 255, 255))

    elif fx == "sale_slash":
        # Crisp folded gold corner tag ribbon + subtle gold stars
        rx1 = w - 78 * sc
        d.polygon([(rx1, 66 * sc), (w - 18 * sc, 66 * sc), (w - 18 * sc, 126 * sc)], fill=(*gold, 250))
        d.line([(rx1 + 8 * sc, 72 * sc), (w - 24 * sc, 120 * sc)], fill=(255, 255, 255, 225), width=max(2, int(3.5 * sc)))
        _spark(d, 44 * sc, 80 * sc, 16 * sc, (*gold, 250))
        _spark(d, 68 * sc, 68 * sc, 9 * sc, (255, 255, 255, 235))
        _spark(d, w - 46 * sc, h - 78 * sc, 15 * sc, (*gold, 245))

    elif fx == "open_marquee":
        # Lit warm-gold storefront bulbs cleanly mounted along the top & bottom sign rails
        pad = 50 * sc
        count = max(5, min(14, int(round((w - 2 * pad) / (56 * sc)))))
        r = max(3.5, 5.5 * sc)
        for i in range(count):
            t = i / max(1, count - 1)
            bx = pad + t * (w - 2 * pad)
            for by in (78 * sc, h - 78 * sc):
                d.ellipse((bx - r * 1.9, by - r * 1.9, bx + r * 1.9, by + r * 1.9), fill=(255, 230, 120, 75))
                d.ellipse((bx - r, by - r, bx + r, by + r), fill=(255, 248, 200, 255), outline=(*gold, 220), width=1)

    elif fx == "new_burst":
        _spark(d, 46 * sc, 62 * sc, 19 * sc, (*gold, 252))
        _spark(d, w - 46 * sc, 62 * sc, 16 * sc, (*hi, 250))
        _spark(d, w - 66 * sc, h - 76 * sc, 13 * sc, (*gold, 235))
        _brackets(d, 20 * sc, 56 * sc, w - 20 * sc, h - 68 * sc, 18 * sc, max(2, int(3.5 * sc)), (255, 255, 255, 210))

    elif fx == "bolt_flash":
        _bolt(d, 60 * sc, h * 0.5, 72 * sc, (*gold, 255), (*dark, 235))
        _bolt(d, w - 60 * sc, h * 0.5, 72 * sc, (*gold, 255), (*dark, 235))
        _spark(d, w * 0.5, 44 * sc, 14 * sc, (*hi, 240))

    elif fx == "aurora_ribbon":
        lw = max(2, int(4 * sc))
        arc_w = min(w * 0.42, 180 * sc)
        d.arc((w * 0.5 - arc_w * 0.5, 16 * sc, w * 0.5 + arc_w * 0.5, 76 * sc), start=195, end=345, fill=(*hi, 235), width=lw)
        _spark(d, w * 0.5, 28 * sc, 14 * sc, (*gold, 245))
        _spark(d, w * 0.5 - arc_w * 0.52, 46 * sc, 10 * sc, (*hi, 235))
        _spark(d, w * 0.5 + arc_w * 0.52, 46 * sc, 10 * sc, (*hi, 235))

    elif fx == "diamond_crest":
        # Royal faceted diamond gem crest + platinum brackets + crisp aurora rays
        cx, cy, s = w * 0.5, 36 * sc, 24 * sc
        wing = min(w * 0.20, 105 * sc)
        d.line([(cx - 44 * sc, cy + 4 * sc), (cx - 44 * sc - wing, cy + 4 * sc)], fill=(*hi, 210), width=max(2, int(3.5 * sc)))
        d.line([(cx + 44 * sc, cy + 4 * sc), (cx + 44 * sc + wing, cy + 4 * sc)], fill=(*hi, 210), width=max(2, int(3.5 * sc)))
        d.polygon([(cx, cy - s), (cx + s * 1.28, cy - s * 0.12), (cx + s * 0.9, cy + s * 0.85), (cx - s * 0.9, cy + s * 0.85), (cx - s * 1.28, cy - s * 0.12)], fill=(125, 211, 252, 255), outline=(255, 255, 255, 245), width=max(2, int(3 * sc)))
        d.polygon([(cx, cy - s * 0.85), (cx + s * 0.6, cy - s * 0.12), (cx, cy + s * 0.72), (cx - s * 0.6, cy - s * 0.12)], fill=(255, 255, 255, 245))
        _brackets(d, 16 * sc, 46 * sc, w - 16 * sc, h - 44 * sc, 28 * sc, max(2, int(4.5 * sc)), (*hi, 240))
        _spark(d, 40 * sc, h - 56 * sc, 15 * sc, (255, 255, 255, 240))
        _spark(d, w - 40 * sc, 56 * sc, 15 * sc, (*hi, 240))

    elif fx == "verified_seal":
        # Clean social verified seal pinned neatly top-right
        sx, sy, sr = w - 48 * sc, 64 * sc, 30 * sc
        d.ellipse((sx - sr - 6 * sc, sy - sr - 6 * sc, sx + sr + 6 * sc, sy + sr + 6 * sc), fill=(255, 255, 255, 255))
        d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(29, 155, 240, 255))
        lw = max(3, int(7 * sc))
        d.line([(sx - sr * 0.44, sy + sr * 0.04), (sx - sr * 0.12, sy + sr * 0.36), (sx + sr * 0.48, sy - sr * 0.30)], fill=(255, 255, 255, 255), width=lw, joint="curve")

    elif fx == "official_crest":
        # Ornate golden laurel wings safely inset on left & right + top royal gold star
        cy = h * 0.5
        for side in (-1, 1):
            bx = w * 0.5 + side * (w * 0.5 - 58 * sc)
            for k in range(-2, 3):
                ly = cy + k * 21 * sc
                ang_x = bx - side * (abs(k) * 4.5 * sc)
                leaf = [
                    (ang_x, ly - 10 * sc),
                    (ang_x + side * 14 * sc, ly - 2 * sc),
                    (ang_x + side * 3.5 * sc, ly + 10 * sc),
                    (ang_x - side * 9.5 * sc, ly + 2 * sc),
                ]
                d.polygon(leaf, fill=(*gold, 255), outline=(*gold_edge, 235), width=max(1, int(2 * sc)))
        _star5(d, w * 0.5, 42 * sc, 22 * sc, (*gold, 255), (*gold_edge, 245), max(1, int(2 * sc)))
        wing = min(w * 0.16, 80 * sc)
        d.line([(w * 0.5 - 30 * sc - wing, 42 * sc), (w * 0.5 - 30 * sc, 42 * sc)], fill=(*gold, 245), width=max(2, int(4 * sc)))
        d.line([(w * 0.5 + 30 * sc, 42 * sc), (w * 0.5 + 30 * sc + wing, 42 * sc)], fill=(*gold, 245), width=max(2, int(4 * sc)))

    elif fx == "breaking_bars":
        # Broadcast Newsroom lower-third: bold amber ticker bars + slanted glass speed marks
        amber = (255, 196, 0, 250)
        bar_h = 10 * sc
        d.rounded_rectangle((28 * sc, 64 * sc, w - 28 * sc, 64 * sc + bar_h), radius=max(2, int(4 * sc)), fill=amber)
        d.rounded_rectangle((28 * sc, h - 64 * sc - bar_h, w - 28 * sc, h - 64 * sc), radius=max(2, int(4 * sc)), fill=amber)
        for sx in (52 * sc, 72 * sc, w - 72 * sc, w - 52 * sc):
            d.polygon(
                [(sx, 82 * sc), (sx + 11 * sc, 82 * sc), (sx + 1 * sc, h - 82 * sc), (sx - 10 * sc, h - 82 * sc)],
                fill=(255, 255, 255, 92),
            )
        _spark(d, 44 * sc, 64 * sc + bar_h * 0.5, 10 * sc, (255, 255, 255, 250))
        _spark(d, w - 44 * sc, h - 64 * sc - bar_h * 0.5, 10 * sc, (255, 255, 255, 250))

    elif fx == "welcome_sparkles":
        pink_hi = (255, 198, 232, 250)
        lw = max(2, int(4.5 * sc))
        arc_w = min(w * 0.44, 200 * sc)
        # Seated cleanly inside the purple pill!
        d.arc((w * 0.5 - arc_w * 0.5, h - 116 * sc, w * 0.5 + arc_w * 0.5, h - 76 * sc), start=18, end=162, fill=(255, 255, 255, 225), width=lw)
        hx, hy, hs = 56 * sc, 92 * sc, 11 * sc
        d.ellipse((hx - hs, hy - hs * 0.8, hx + hs * 0.1, hy + hs * 0.3), fill=pink_hi)
        d.ellipse((hx - hs * 0.1, hy - hs * 0.8, hx + hs, hy + hs * 0.3), fill=pink_hi)
        d.polygon([(hx - hs * 0.96, hy), (hx + hs * 0.96, hy), (hx, hy + hs * 1.15)], fill=pink_hi)
        _spark(d, w - 50 * sc, 84 * sc, 16 * sc, (255, 255, 255, 250))
        _spark(d, w - 74 * sc, 100 * sc, 9 * sc, pink_hi)
        _spark(d, 58 * sc, h - 84 * sc, 11 * sc, (*gold, 240))

    elif fx == "drop_splash":
        lw = max(3, int(5.5 * sc))
        cy = h * 0.5
        for ox in (50 * sc, 68 * sc):
            d.line([(ox - 8 * sc, cy - 20 * sc), (ox + 6 * sc, cy), (ox - 8 * sc, cy + 20 * sc)], fill=(*hi, 242), width=lw, joint="curve")
        for ox in (w - 50 * sc, w - 68 * sc):
            d.line([(ox + 8 * sc, cy - 20 * sc), (ox - 6 * sc, cy), (ox + 8 * sc, cy + 20 * sc)], fill=(*hi, 242), width=lw, joint="curve")
        # Clean diamond-drop crest seated above the top rim
        dx, dy, ds = w * 0.5, 42 * sc, 14 * sc
        d.polygon([(dx, dy - ds * 1.3), (dx + ds * 0.9, dy + ds * 0.1), (dx, dy + ds * 0.95), (dx - ds * 0.9, dy + ds * 0.1)], fill=(125, 211, 252, 255), outline=(255, 255, 255, 220), width=max(1, int(2 * sc)))
        d.ellipse((dx - ds * 0.28, dy - ds * 0.1, dx + ds * 0.08, dy + ds * 0.3), fill=(255, 255, 255, 235))

    elif fx == "update_sync":
        cx, cy, r = 64 * sc, h * 0.5, 22 * sc
        lw = max(3, int(6 * sc))
        d.arc((cx - r, cy - r, cx + r, cy + r), start=-150, end=-20, fill=(255, 255, 255, 255), width=lw)
        d.arc((cx - r, cy - r, cx + r, cy + r), start=30, end=160, fill=(*hi, 255), width=lw)
        d.polygon([(cx + r * 0.92, cy - r * 0.28), (cx + r * 0.45, cy - r * 0.62), (cx + r * 1.18, cy - r * 0.72)], fill=(255, 255, 255, 255))
        d.polygon([(cx - r * 0.92, cy + r * 0.28), (cx - r * 0.45, cy + r * 0.62), (cx - r * 1.18, cy + r * 0.72)], fill=(*hi, 255))
        for i in range(3):
            dr = (7.2 - i * 1.0) * sc
            px = w - 48 * sc - i * 18 * sc
            d.ellipse((px - dr, cy - dr, px + dr, cy + dr), fill=(255, 255, 255, 250 - i * 42))

    elif fx == "soon_clock":
        hx, hy, hs = w * 0.5, 36 * sc, 21 * sc
        d.polygon([(hx - hs * 0.85, hy - hs * 0.9), (hx + hs * 0.85, hy - hs * 0.9), (hx, hy)], fill=(255, 255, 255, 250))
        d.polygon([(hx - hs * 0.85, hy + hs * 0.9), (hx + hs * 0.85, hy + hs * 0.9), (hx, hy)], fill=(*gold, 255))
        lw = max(2, int(4.5 * sc))
        d.line([(hx - hs, hy - hs * 0.9), (hx + hs, hy - hs * 0.9)], fill=(255, 255, 255, 255), width=lw)
        d.line([(hx - hs, hy + hs * 0.9), (hx + hs, hy + hs * 0.9)], fill=(*gold, 255), width=lw)
        _spark(d, hx - 54 * sc, hy + 4 * sc, 12 * sc, (*hi, 240))
        _spark(d, hx + 54 * sc, hy + 4 * sc, 12 * sc, (*gold, 240))
        n_dots = 9
        for i in range(n_dots):
            px = w * 0.20 + i * ((w * 0.60) / (n_dots - 1))
            r_d = (5.0 + (2.0 if i < 5 else 0.0)) * sc
            col = (*gold, 255) if i < 5 else (255, 255, 255, 130)
            d.ellipse((px - r_d, h - 42 * sc - r_d, px + r_d, h - 42 * sc + r_d), fill=col)

    elif fx == "hot_flame":
        def _draw_flame(fx_c: float, fy_b: float, s_f: float, flip: int = 1) -> None:
            outer = [
                (fx_c, fy_b),
                (fx_c - 22 * s_f * flip, fy_b - 20 * s_f),
                (fx_c - 18 * s_f * flip, fy_b - 58 * s_f),
                (fx_c - 4 * s_f * flip, fy_b - 42 * s_f),
                (fx_c + 6 * s_f * flip, fy_b - 92 * s_f),
                (fx_c + 22 * s_f * flip, fy_b - 52 * s_f),
                (fx_c + 26 * s_f * flip, fy_b - 18 * s_f),
            ]
            inner = [
                (fx_c, fy_b - 6 * s_f),
                (fx_c - 11 * s_f * flip, fy_b - 20 * s_f),
                (fx_c - 4 * s_f * flip, fy_b - 38 * s_f),
                (fx_c + 5 * s_f * flip, fy_b - 60 * s_f),
                (fx_c + 12 * s_f * flip, fy_b - 24 * s_f),
            ]
            d.polygon(outer, fill=(255, 68, 0, 255))
            d.polygon(inner, fill=(255, 224, 32, 255))

        _draw_flame(48 * sc, h - 54 * sc, 1.24 * sc, flip=1)
        _draw_flame(w - 48 * sc, h - 54 * sc, 1.24 * sc, flip=-1)
        d.line([(68 * sc, 56 * sc), (w - 68 * sc, 56 * sc)], fill=(255, 214, 10, 245), width=max(2, int(4 * sc)))
        _spark(d, w * 0.5, 44 * sc, 18 * sc, (255, 234, 96, 255))

    elif fx == "join_arrow":
        px, py, ps = 58 * sc, h * 0.5, 25 * sc
        d.polygon(
            [(px - ps, py - ps * 0.1), (px + ps, py - ps * 0.78), (px + ps * 0.42, py + ps * 0.82), (px - ps * 0.08, py + ps * 0.22)],
            fill=(255, 255, 255, 255),
        )
        d.polygon(
            [(px - ps * 0.08, py + ps * 0.22), (px + ps * 0.72, py - ps * 0.55), (px + ps * 0.08, py + ps * 0.38)],
            fill=(*bg1, 215),
        )
        lw = max(3, int(6 * sc))
        for ox in (w - 58 * sc, w - 40 * sc):
            d.line([(ox - 9 * sc, py - 18 * sc), (ox + 7 * sc, py), (ox - 9 * sc, py + 18 * sc)], fill=(255, 255, 255, 242), width=lw, joint="curve")

    elif fx == "best_trophy":
        mx, my, mr = 72 * sc, h * 0.5 - 6 * sc, 28 * sc
        d.polygon([(mx - 12 * sc, my + 12 * sc), (mx - 22 * sc, my + 52 * sc), (mx - 4 * sc, my + 38 * sc)], fill=(220, 38, 38, 255))
        d.polygon([(mx + 12 * sc, my + 12 * sc), (mx + 22 * sc, my + 52 * sc), (mx + 4 * sc, my + 38 * sc)], fill=(220, 38, 38, 255))
        d.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=(*gold, 255), outline=(*gold_edge, 255), width=max(2, int(4.5 * sc)))
        _star5(d, mx, my, 15 * sc, (255, 255, 255, 255))
        _spark(d, w * 0.5, 42 * sc, 15 * sc, (255, 255, 255, 250))
        _spark(d, w - 58 * sc, 64 * sc, 19 * sc, (*gold, 255))
        _spark(d, w - 58 * sc, h - 64 * sc, 15 * sc, (255, 255, 255, 245))

    elif fx == "urgent_alert":
        yel = (255, 214, 10, 255)
        blk = (18, 20, 24, 245)
        sh = 13 * sc
        for by in (60 * sc, h - 60 * sc - sh):
            d.rectangle((22 * sc, by, w - 22 * sc, by + sh), fill=yel)
            step = 26 * sc
            sx = 22 * sc
            while sx < w - 22 * sc:
                d.polygon([(sx, by + sh), (sx + 10 * sc, by), (sx + 20 * sc, by), (sx + 10 * sc, by + sh)], fill=blk)
                sx += step
        tx, ty, ts = 62 * sc, h * 0.5, 27 * sc
        d.polygon([(tx, ty - ts), (tx + ts, ty + ts * 0.8), (tx - ts, ty + ts * 0.8)], fill=yel, outline=blk, width=max(2, int(3.5 * sc)))
        d.line([(tx, ty - ts * 0.34), (tx, ty + ts * 0.24)], fill=blk, width=max(3, int(6 * sc)))
        d.ellipse((tx - 4 * sc, ty + ts * 0.42 - 4 * sc, tx + 4 * sc, ty + ts * 0.42 + 4 * sc), fill=blk)

    elif fx == "pro_circuit":
        cyan = (34, 211, 238, 255)
        cyan_soft = (125, 240, 255, 240)
        lw = max(3, int(4.5 * sc))
        _brackets(d, 16 * sc, 58 * sc, w - 16 * sc, h - 58 * sc, 30 * sc, lw, cyan)
        d.line([(56 * sc, 58 * sc), (w - 56 * sc, 58 * sc)], fill=cyan, width=max(2, int(3.5 * sc)))
        d.line([(56 * sc, h - 58 * sc), (w - 56 * sc, h - 58 * sc)], fill=cyan, width=max(2, int(3.5 * sc)))
        for nx, ny in ((50 * sc, 58 * sc), (w - 50 * sc, 58 * sc), (50 * sc, h - 58 * sc), (w - 50 * sc, h - 58 * sc)):
            nr = 6.5 * sc
            d.ellipse((nx - nr * 1.7, ny - nr * 1.7, nx + nr * 1.7, ny + nr * 1.7), fill=(34, 211, 238, 95))
            d.ellipse((nx - nr, ny - nr, nx + nr, ny + nr), fill=(255, 255, 255, 255))
        _bolt(d, 48 * sc, h * 0.5, 58 * sc, cyan, (14, 116, 144, 255))
        _spark(d, w * 0.5, 58 * sc, 13 * sc, (255, 255, 255, 250))

    elif fx == "limited_seal":
        cx, cy, r = w * 0.5, 50 * sc, 17 * sc
        for ang in (0, 45):
            rad_a = math.radians(ang)
            pts = [
                (cx + math.cos(rad_a + k * math.pi * 0.5) * r, cy + math.sin(rad_a + k * math.pi * 0.5) * r)
                for k in range(4)
            ]
            d.polygon(pts, fill=(*(gold if ang == 0 else hi), 250))
        d.ellipse((cx - 6 * sc, cy - 6 * sc, cx + 6 * sc, cy + 6 * sc), fill=(255, 255, 255, 255))
        for jx, jy in ((34 * sc, 78 * sc), (w - 34 * sc, 78 * sc), (34 * sc, h - 78 * sc), (w - 34 * sc, h - 78 * sc)):
            jr = 6.5 * sc
            d.ellipse((jx - jr, jy - jr, jx + jr, jy + jr), fill=(*gold, 248))
        _spark(d, 62 * sc, 78 * sc, 11 * sc, (*hi, 240))
        _spark(d, w - 62 * sc, h - 78 * sc, 11 * sc, (*hi, 240))

    # -------- 6 NEW crisp signature vector icons --------
    elif fx == "news_desk":
        # Stylized folded newspaper card on the left
        nx, ny, nw, nh = 38 * sc, h * 0.5 - 28 * sc, 52 * sc, 56 * sc
        d.rounded_rectangle((nx, ny, nx + nw, ny + nh), radius=max(3, int(6 * sc)), fill=(255, 255, 255, 252), outline=(15, 23, 42, 220), width=max(2, int(3 * sc)))
        d.rectangle((nx + 8 * sc, ny + 9 * sc, nx + nw - 8 * sc, ny + 21 * sc), fill=(29, 78, 216, 255))
        for ry in (29 * sc, 37 * sc, 45 * sc):
            d.line([(nx + 8 * sc, ny + ry), (nx + nw - 8 * sc, ny + ry)], fill=(51, 65, 85, 240), width=max(2, int(3.5 * sc)))
        _spark(d, w - 42 * sc, 76 * sc, 13 * sc, (*gold, 245))

    elif fx == "price_tag":
        # Clean golden price tag with exact circular eyelet pinned on the right
        tx, ty, ts = w - 60 * sc, h * 0.5, 26 * sc
        tag = [
            (tx - ts * 0.9, ty),
            (tx - ts * 0.15, ty - ts * 0.82),
            (tx + ts * 0.92, ty - ts * 0.82),
            (tx + ts * 0.92, ty + ts * 0.82),
            (tx - ts * 0.15, ty + ts * 0.82),
        ]
        d.polygon(tag, fill=(*gold, 255), outline=(*gold_edge, 240), width=max(2, int(3 * sc)))
        hr = 4.6 * sc
        hcx = tx - ts * 0.34
        d.ellipse((hcx - hr, ty - hr, hcx + hr, ty + hr), fill=(*dark, 235))
        d.line([(tx + ts * 0.12, ty - ts * 0.30), (tx + ts * 0.62, ty - ts * 0.30)], fill=(*gold_edge, 230), width=max(2, int(3.5 * sc)))
        d.line([(tx + ts * 0.12, ty + ts * 0.26), (tx + ts * 0.50, ty + ts * 0.26)], fill=(*gold_edge, 230), width=max(2, int(3.5 * sc)))

    elif fx == "discount_pct":
        # Crisp circular `%` badge pinned on the right
        cx, cy, rr = w - 60 * sc, h * 0.5, 30 * sc
        d.ellipse((cx - rr - 4 * sc, cy - rr - 4 * sc, cx + rr + 4 * sc, cy + rr + 4 * sc), fill=(255, 255, 255, 255))
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(236, 72, 153, 255))
        d.line([(cx - rr * 0.42, cy + rr * 0.42), (cx + rr * 0.42, cy - rr * 0.42)], fill=(255, 255, 255, 255), width=max(3, int(6 * sc)))
        dr = 6.5 * sc
        d.ellipse((cx - rr * 0.34 - dr, cy - rr * 0.34 - dr, cx - rr * 0.34 + dr, cy - rr * 0.34 + dr), fill=(255, 255, 255, 255))
        d.ellipse((cx + rr * 0.34 - dr, cy + rr * 0.34 - dr, cx + rr * 0.34 + dr, cy + rr * 0.34 + dr), fill=(255, 255, 255, 255))

    elif fx == "gift_bow":
        # Bright red/gold luxury gift box on the right
        gx, gy, gs = w - 62 * sc, h * 0.5 + 4 * sc, 26 * sc
        d.rounded_rectangle((gx - gs, gy - gs * 0.65, gx + gs, gy + gs * 0.95), radius=max(3, int(5 * sc)), fill=(239, 68, 68, 255), outline=(127, 29, 29, 240), width=max(2, int(3 * sc)))
        d.rounded_rectangle((gx - gs * 1.12, gy - gs * 0.95, gx + gs * 1.12, gy - gs * 0.45), radius=max(2, int(4 * sc)), fill=(248, 113, 113, 255), outline=(127, 29, 29, 240), width=max(2, int(2.5 * sc)))
        d.rectangle((gx - gs * 0.22, gy - gs * 0.95, gx + gs * 0.22, gy + gs * 0.95), fill=(*gold, 255))
        d.ellipse((gx - gs * 0.68, gy - gs * 1.48, gx - 1 * sc, gy - gs * 0.85), outline=(*gold, 255), width=max(2, int(4.5 * sc)))
        d.ellipse((gx + 1 * sc, gy - gs * 1.48, gx + gs * 0.68, gy - gs * 0.85), outline=(*gold, 255), width=max(2, int(4.5 * sc)))
        _spark(d, 44 * sc, 72 * sc, 13 * sc, (255, 255, 255, 245))

    elif fx == "dm_bubbles":
        # Twin layered Telegram-style chat bubbles on the right
        b2x, b2y, b2r = w - 50 * sc, h * 0.5 - 16 * sc, 16 * sc
        d.rounded_rectangle((b2x - b2r * 0.95, b2y - b2r * 0.72, b2x + b2r * 0.95, b2y + b2r * 0.56), radius=max(5, int(9 * sc)), fill=(210, 255, 240, 220))
        bx, by, br = w - 68 * sc, h * 0.5 - 2 * sc, 22 * sc
        d.rounded_rectangle((bx - br * 0.95, by - br * 0.72, bx + br * 0.95, by + br * 0.58), radius=max(6, int(12 * sc)), fill=(255, 255, 255, 255), outline=(*bg1, 140), width=max(1, int(2 * sc)))
        d.polygon([(bx - br * 0.45, by + br * 0.48), (bx - br * 0.08, by + br * 0.48), (bx - br * 0.58, by + br * 0.98)], fill=(255, 255, 255, 255))
        for dx in (-8 * sc, 0.0, 8 * sc):
            d.ellipse((bx + dx - 3 * sc, by - 3 * sc, bx + dx + 3 * sc, by + 3 * sc), fill=(*bg1, 255))

    elif fx == "special_star":
        # Royal 5-point gold crest star on top + gleaming twin side stars
        _star5(d, w * 0.5, 36 * sc, 24 * sc, (*gold, 255), (*gold_edge, 255), max(2, int(3 * sc)))
        wing = min(w * 0.18, 95 * sc)
        d.line([(w * 0.5 - 34 * sc - wing, 38 * sc), (w * 0.5 - 34 * sc, 38 * sc)], fill=(*gold, 245), width=max(2, int(4 * sc)))
        d.line([(w * 0.5 + 34 * sc, 38 * sc), (w * 0.5 + 34 * sc + wing, 38 * sc)], fill=(*gold, 245), width=max(2, int(4 * sc)))
        _star5(d, 44 * sc, h * 0.5, 16 * sc, (*gold, 250), (*gold_edge, 220), max(1, int(2 * sc)))
        _star5(d, w - 44 * sc, h * 0.5, 16 * sc, (*gold, 250), (*gold_edge, 220), max(1, int(2 * sc)))

    # -------- 11 NEW crisp everyday & VIP vector icons --------
    elif fx == "sold_stamp":
        cx, cy, rr = w - 60 * sc, h * 0.5, 26 * sc
        d.ellipse((cx - rr - 4 * sc, cy - rr - 4 * sc, cx + rr + 4 * sc, cy + rr + 4 * sc), fill=(255, 255, 255, 240))
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(220, 38, 38, 255))
        lw = max(3, int(6.5 * sc))
        d.line([(cx - rr * 0.42, cy - rr * 0.42), (cx + rr * 0.42, cy + rr * 0.42)], fill=(255, 255, 255, 255), width=lw)
        d.line([(cx + rr * 0.42, cy - rr * 0.42), (cx - rr * 0.42, cy + rr * 0.42)], fill=(255, 255, 255, 255), width=lw)

    elif fx == "check_circle":
        cx, cy, rr = 60 * sc, h * 0.5, 26 * sc
        d.ellipse((cx - rr - 4 * sc, cy - rr - 4 * sc, cx + rr + 4 * sc, cy + rr + 4 * sc), fill=(255, 255, 255, 255))
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(16, 185, 129, 255))
        lw = max(3, int(6.5 * sc))
        d.line([(cx - rr * 0.44, cy + rr * 0.04), (cx - rr * 0.12, cy + rr * 0.36), (cx + rr * 0.46, cy - rr * 0.30)], fill=(255, 255, 255, 255), width=lw, joint="curve")

    elif fx == "closed_sign":
        cx, cy, rr = 58 * sc, h * 0.5, 24 * sc
        lw = max(3, int(6 * sc))
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(255, 255, 255, 245), width=lw)
        d.ellipse((cx - rr + 2 * sc, cy - rr + 2 * sc, cx + rr - 2 * sc, cy + rr - 2 * sc), outline=(239, 68, 68, 255), width=max(2, int(4 * sc)))
        d.line([(cx - rr * 0.65, cy + rr * 0.65), (cx + rr * 0.65, cy - rr * 0.65)], fill=(239, 68, 68, 255), width=lw)

    elif fx == "wifi_signal":
        wx, wy = w - 60 * sc, h * 0.5 + 16 * sc
        lw = max(3, int(5.5 * sc))
        for rr in (16 * sc, 30 * sc, 44 * sc):
            d.arc((wx - rr, wy - rr, wx + rr, wy + rr), start=220, end=320, fill=(255, 255, 255, 250), width=lw)
        d.ellipse((wx - 7 * sc, wy - 7 * sc, wx + 7 * sc, wy + 7 * sc), fill=(255, 255, 255, 255))

    elif fx == "plus_badge":
        cx, cy, rr = 60 * sc, h * 0.5, 26 * sc
        d.ellipse((cx - rr - 3 * sc, cy - rr - 3 * sc, cx + rr + 3 * sc, cy + rr + 3 * sc), fill=(255, 255, 255, 235))
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(*hi, 255))
        lw = max(3, int(6.5 * sc))
        d.line([(cx - rr * 0.45, cy), (cx + rr * 0.45, cy)], fill=(*dark, 245), width=lw)
        d.line([(cx, cy - rr * 0.45), (cx, cy + rr * 0.45)], fill=(*dark, 245), width=lw)

    elif fx == "bell_ring":
        bx, by, bs = w - 60 * sc, h * 0.5, 24 * sc
        d.pieslice((bx - bs * 0.85, by - bs * 0.95, bx + bs * 0.85, by + bs * 0.65), start=180, end=360, fill=(*gold, 255), outline=(*gold_edge, 240), width=max(2, int(3 * sc)))
        d.polygon([(bx - bs * 0.85, by - bs * 0.15), (bx + bs * 0.85, by - bs * 0.15), (bx + bs * 1.10, by + bs * 0.62), (bx - bs * 1.10, by + bs * 0.62)], fill=(*gold, 255), outline=(*gold_edge, 240), width=max(2, int(3 * sc)))
        d.ellipse((bx - 6 * sc, by + bs * 0.58, bx + 6 * sc, by + bs * 1.05), fill=(*gold, 255), outline=(*gold_edge, 240), width=2)
        d.ellipse((bx - 4 * sc, by - bs * 1.20, bx + 4 * sc, by - bs * 0.88), fill=(*gold, 255))
        lw = max(2, int(3.5 * sc))
        d.arc((bx - bs * 1.45, by - bs * 0.8, bx - bs * 0.65, by + bs * 0.2), start=140, end=220, fill=(255, 255, 255, 240), width=lw)
        d.arc((bx + bs * 0.65, by - bs * 0.8, bx + bs * 1.45, by + bs * 0.2), start=-40, end=40, fill=(255, 255, 255, 240), width=lw)

    elif fx == "share_arrow":
        sx, sy, ss = w - 60 * sc, h * 0.5, 24 * sc
        pts = [
            (sx + ss * 0.95, sy - ss * 0.15),
            (sx + ss * 0.05, sy - ss * 0.95),
            (sx + ss * 0.05, sy - ss * 0.42),
            (sx - ss * 0.85, sy - ss * 0.25),
            (sx - ss * 0.95, sy + ss * 0.72),
            (sx - ss * 0.25, sy + ss * 0.15),
            (sx + ss * 0.05, sy + ss * 0.15),
            (sx + ss * 0.05, sy + ss * 0.65),
        ]
        d.polygon(pts, fill=(255, 255, 255, 255))

    elif fx == "gear_chip":
        cx, cy, s = w - 60 * sc, h * 0.5, 20 * sc
        lw = max(2, int(4 * sc))
        for off in (-10 * sc, 0.0, 10 * sc):
            d.line([(cx + off, cy - s - 9 * sc), (cx + off, cy + s + 9 * sc)], fill=(125, 211, 252, 245), width=lw)
            d.line([(cx - s - 9 * sc, cy + off), (cx + s + 9 * sc, cy + off)], fill=(125, 211, 252, 245), width=lw)
        d.rounded_rectangle((cx - s, cy - s, cx + s, cy + s), radius=max(4, int(6 * sc)), fill=(15, 23, 42, 255), outline=(255, 255, 255, 250), width=max(2, int(3.5 * sc)))
        d.rounded_rectangle((cx - s * 0.46, cy - s * 0.46, cx + s * 0.46, cy + s * 0.46), radius=3, fill=(56, 189, 248, 255))

    elif fx == "shield_badge":
        sx, sy, ss = 60 * sc, h * 0.5, 26 * sc
        sh = [
            (sx, sy - ss),
            (sx + ss * 0.85, sy - ss * 0.62),
            (sx + ss * 0.72, sy + ss * 0.25),
            (sx, sy + ss),
            (sx - ss * 0.72, sy + ss * 0.25),
            (sx - ss * 0.85, sy - ss * 0.62),
        ]
        d.polygon(sh, fill=(59, 130, 246, 255), outline=(*gold, 255), width=max(2, int(4.5 * sc)))
        _star5(d, sx, sy - 2 * sc, 11 * sc, (*gold, 255))

    elif fx == "megaphone_fx":
        mx, my, ms = 66 * sc, h * 0.5, 25 * sc
        d.polygon([(mx - ms * 0.9, my - ms * 0.28), (mx + ms * 0.55, my - ms * 0.88), (mx + ms * 0.55, my + ms * 0.78), (mx - ms * 0.9, my + ms * 0.22)], fill=(255, 255, 255, 255), outline=(15, 23, 42, 200), width=2)
        d.rectangle((mx - ms * 0.45, my + ms * 0.25, mx - ms * 0.10, my + ms * 0.95), fill=(*gold, 255), outline=(*gold_edge, 230), width=2)
        d.arc((mx + ms * 0.55, my - ms * 0.62, mx + ms * 1.15, my + ms * 0.52), start=-55, end=55, fill=(*gold, 250), width=max(2, int(4.5 * sc)))

    elif fx == "heart_glow":
        hx, hy, hs = w - 60 * sc, h * 0.5 - 2 * sc, 21 * sc
        d.ellipse((hx - hs * 1.12, hy - hs * 0.95, hx + hs * 0.14, hy + hs * 0.35), fill=(255, 255, 255, 255))
        d.ellipse((hx - hs * 0.14, hy - hs * 0.95, hx + hs * 1.12, hy + hs * 0.35), fill=(255, 255, 255, 255))
        d.polygon([(hx - hs * 1.06, hy - hs * 0.05), (hx + hs * 1.06, hy - hs * 0.05), (hx, hy + hs * 1.25)], fill=(255, 255, 255, 255))
        s2 = hs * 0.78
        d.ellipse((hx - s2 * 1.12, hy - s2 * 0.95, hx + s2 * 0.14, hy + s2 * 0.35), fill=(244, 63, 94, 255))
        d.ellipse((hx - s2 * 0.14, hy - s2 * 0.95, hx + s2 * 1.12, hy + s2 * 0.35), fill=(244, 63, 94, 255))
        d.polygon([(hx - s2 * 1.06, hy - s2 * 0.05), (hx + s2 * 1.06, hy - s2 * 0.05), (hx, hy + s2 * 1.25)], fill=(244, 63, 94, 255))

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
    op: int = 180,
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


def _path_layer(
    ind: int,
    nm: str,
    pts: list[list[float]],
    stroke_rgb: tuple[int, int, int],
    stroke_w: float,
    p_ks: dict[str, Any],
    s_ks: dict[str, Any],
    r_ks: dict[str, Any],
    o_ks: dict[str, Any],
    op: int = 180,
    closed: bool = False,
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
                    {
                        "ty": "sh",
                        "d": 1,
                        "ks": {"a": 0, "k": {"c": closed, "v": pts, "i": [[0, 0]] * len(pts), "o": [[0, 0]] * len(pts)}},
                        "nm": "p",
                        "hd": False,
                    },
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
                    },
                    {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                ],
            }
        ],
        "ip": 0,
        "op": op,
        "st": 0,
        "bm": 0,
    }


def _rect_layer(
    ind: int,
    nm: str,
    pos: list[float],
    size: list[float],
    radius: float,
    fill_rgb: tuple[int, int, int] | None,
    p_ks: dict[str, Any],
    s_ks: dict[str, Any],
    r_ks: dict[str, Any],
    o_ks: dict[str, Any],
    op: int = 180,
    stroke_rgb: tuple[int, int, int] | None = None,
    stroke_w: float = 0.0,
) -> dict[str, Any]:
    it: list[dict[str, Any]] = [
        {"ty": "rc", "d": 1, "s": {"a": 0, "k": size}, "p": {"a": 0, "k": pos}, "r": {"a": 0, "k": radius}, "nm": "rc", "hd": False}
    ]
    if fill_rgb is not None:
        it.append({"ty": "fl", "c": {"a": 0, "k": _rgba(fill_rgb)}, "o": {"a": 0, "k": 100}, "r": 1, "bm": 0, "nm": "fl", "hd": False})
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


def _arc_pts(cx: float, cy: float, r: float, deg_start: float, deg_end: float, steps: int = 8) -> list[list[float]]:
    pts: list[list[float]] = []
    for k in range(steps + 1):
        ang = math.radians(deg_start + (deg_end - deg_start) * (k / steps))
        pts.append([round(cx + math.cos(ang) * r, 1), round(cy + math.sin(ang) * r, 1)])
    return pts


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
    op: int = 180,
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
    op: int = 180,
    half_w: float = 225.0,
) -> list[dict[str, Any]]:
    """Return compact vector Lottie layers for ALL template FX (rendered cleanly above badge_bg)."""
    if not fx:
        return []
    gold = (255, 214, 68)
    gold_edge = (118, 68, 8)
    glow = hex_to_rgb(palette.glow)
    hi = _mix(glow, (255, 255, 255), 0.58)
    layers: list[dict[str, Any]] = []
    ind = ind_start
    lx = -half_w + 54.0
    rx = half_w - 54.0

    def _star_pts(cx: float, cy: float, r: float) -> list[list[float]]:
        inn = round(r * 0.28, 1)
        return [
            [cx, cy - r], [cx + inn, cy - inn], [cx + r, cy], [cx + inn, cy + inn],
            [cx, cy + r], [cx - inn, cy + inn], [cx - r, cy], [cx - inn, cy - inn],
        ]

    if fx in ("vip_crown", "king_tiara"):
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
        layers.append(_circle_layer(ind, "live_core", [lx, 0], 20, (255, 36, 40), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_circle_layer(ind, "live_ring", [lx, 0], 38, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_circle_layer(ind, "live_r", [rx, 0], 18, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
    elif fx in ("bolt_flash", "pro_circuit"):
        b1 = [[lx, -34], [lx - 18, 4], [lx - 2, 4], [lx - 8, 34], [lx + 16, -4], [lx, -4]]
        layers.append(_poly_layer(ind, "bolt_l", b1, (34, 211, 238) if fx == "pro_circuit" else gold, p_ks, s_ks, r_ks, o_ks, op))
        if fx == "bolt_flash":
            ind += 1
            b2 = [[rx, -34], [rx - 18, 4], [rx - 2, 4], [rx - 8, 34], [rx + 16, -4], [rx, -4]]
            layers.append(_poly_layer(ind, "bolt_r", b2, gold, p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "verified_seal":
        vx, vy = half_w - 40.0, -112.0
        chk = [[vx - 15, vy], [vx - 5, vy + 10], [vx + 16, vy - 12], [vx + 12, vy - 16], [vx - 5, vy + 2], [vx - 11, vy - 4]]
        layers.append(_poly_layer(ind, "v_chk", chk, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_circle_layer(ind, "v_bg", [vx, vy], 52, (29, 155, 240), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_circle_layer(ind, "v_rim", [vx, vy], 64, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
    elif fx in ("diamond_crest", "aurora_ribbon", "limited_seal", "special_star"):
        col = gold if fx in ("limited_seal", "special_star") else hi
        dm = [[0, -176], [28, -146], [0, -116], [-28, -146]]
        layers.append(_poly_layer(ind, "crest", dm, col, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=(255, 255, 255), stroke_w=4))
    elif fx in ("breaking_bars", "urgent_alert"):
        layers.append(_poly_layer(ind, "bar_top", [[-half_w + 26, -138], [half_w - 26, -138], [half_w - 26, -124], [-half_w + 26, -124]], (255, 200, 10), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "bar_bot", [[-half_w + 26, 124], [half_w - 26, 124], [half_w - 26, 138], [-half_w + 26, 138]], (255, 200, 10), p_ks, s_ks, r_ks, o_ks, op))
        if fx == "urgent_alert":
            ind += 1
            layers.append(_poly_layer(ind, "tri", [[lx, -34], [lx + 30, 26], [lx - 30, 26]], (255, 214, 10), p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=(20, 20, 20), stroke_w=5))
    elif fx == "hot_flame":
        fl_l = [[lx, 44], [lx - 26, 10], [lx - 10, -40], [lx + 8, -12], [lx + 24, 16]]
        fl_r = [[rx, 44], [rx - 24, 16], [rx - 8, -12], [rx + 10, -40], [rx + 26, 10]]
        layers.append(_poly_layer(ind, "flame_l", fl_l, (255, 90, 10), p_ks, s_ks, r_ks, o_ks, op))
        ind += 1
        layers.append(_poly_layer(ind, "flame_r", fl_r, (255, 90, 10), p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "join_arrow":
        plane = [[lx - 24, 0], [lx + 26, -24], [lx + 10, 24], [lx - 2, 8]]
        layers.append(_poly_layer(ind, "plane", plane, (255, 255, 255), p_ks, s_ks, r_ks, o_ks, op))
    elif fx in ("best_trophy", "official_crest"):
        layers.append(_circle_layer(ind, "medal", [lx, 0] if fx == "best_trophy" else [0, -142], 46 if fx == "best_trophy" else 28, gold, p_ks, s_ks, r_ks, o_ks, op))
    elif fx == "open_marquee":
        for bx in (-half_w + 80, 0.0, half_w - 80):
            layers.append(_circle_layer(ind, f"bt_{ind}", [bx, -126], 16, (255, 248, 195), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, f"bb_{ind}", [bx, 126], 16, (255, 248, 195), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
    elif fx in ("gift_bow", "price_tag", "discount_pct", "dm_bubbles", "news_desk", "sold_stamp", "check_circle", "closed_sign", "wifi_signal", "plus_badge", "bell_ring", "share_arrow", "gear_chip", "shield_badge", "megaphone_fx", "heart_glow"):
        cx_i = lx if fx in ("news_desk", "check_circle", "closed_sign", "plus_badge", "shield_badge", "megaphone_fx") else rx
        white = (255, 255, 255)
        slate = (15, 23, 42)
        ink_mid = (51, 65, 85)
        # Note: in Lottie, earlier layers render ON TOP of later layers.
        if fx == "check_circle":
            layers.append(_path_layer(ind, "chk", [[cx_i - 12, 1], [cx_i - 3, 10], [cx_i + 13, -8]], white, 6.5, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "chk_bg", [cx_i, 0], 50, (16, 185, 129), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "chk_rim", [cx_i, 0], 58, white, p_ks, s_ks, r_ks, o_ks, op))
        elif fx == "sold_stamp":
            layers.append(_path_layer(ind, "x1", [[cx_i - 11, -11], [cx_i + 11, 11]], white, 6.5, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_path_layer(ind, "x2", [[cx_i + 11, -11], [cx_i - 11, 11]], white, 6.5, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "sold_bg", [cx_i, 0], 50, (220, 38, 38), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "sold_rim", [cx_i, 0], 58, white, p_ks, s_ks, r_ks, o_ks, op))
        elif fx == "closed_sign":
            layers.append(_path_layer(ind, "slash", [[cx_i - 16, 16], [cx_i + 16, -16]], (239, 68, 68), 6.0, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_path_layer(ind, "ring_r", _arc_pts(cx_i, 0, 22, 0, 360, 16), (239, 68, 68), 4.5, p_ks, s_ks, r_ks, o_ks, op, closed=True))
            ind += 1
            layers.append(_path_layer(ind, "ring_w", _arc_pts(cx_i, 0, 24, 0, 360, 16), white, 7.5, p_ks, s_ks, r_ks, o_ks, op, closed=True))
        elif fx == "plus_badge":
            layers.append(_path_layer(ind, "pl_h", [[cx_i - 12, 0], [cx_i + 12, 0]], slate, 6.5, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_path_layer(ind, "pl_v", [[cx_i, -12], [cx_i, 12]], slate, 6.5, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "pl_bg", [cx_i, 0], 50, hi, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "pl_rim", [cx_i, 0], 58, white, p_ks, s_ks, r_ks, o_ks, op))
        elif fx == "discount_pct":
            layers.append(_circle_layer(ind, "pct_d1", [cx_i - 10, -10], 11, white, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "pct_d2", [cx_i + 10, 10], 11, white, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_path_layer(ind, "pct_s", [[cx_i - 12, 12], [cx_i + 12, -12]], white, 6.0, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "pct_bg", [cx_i, 0], 54, (236, 72, 153), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "pct_rim", [cx_i, 0], 62, white, p_ks, s_ks, r_ks, o_ks, op))
        elif fx == "wifi_signal":
            wy = 18.0
            for idx_a, rr_w in enumerate((16.0, 29.0, 42.0)):
                layers.append(_path_layer(ind, f"wf_{idx_a}", _arc_pts(cx_i, wy, rr_w, 222, 318, 7), white, 5.5, p_ks, s_ks, r_ks, o_ks, op))
                ind += 1
            layers.append(_circle_layer(ind, "wf_dot", [cx_i, wy], 14, white, p_ks, s_ks, r_ks, o_ks, op))
        elif fx == "price_tag":
            layers.append(_path_layer(ind, "pt_l1", [[cx_i + 3, -7], [cx_i + 16, -7]], gold_edge, 3.5, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_path_layer(ind, "pt_l2", [[cx_i + 3, 6], [cx_i + 13, 6]], gold_edge, 3.5, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "pt_hole", [cx_i - 9, 0], 9.5, slate, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            tag = [[cx_i - 24, 0], [cx_i - 4, -21], [cx_i + 24, -21], [cx_i + 24, 21], [cx_i - 4, 21]]
            layers.append(_poly_layer(ind, "pt_body", tag, gold, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=gold_edge, stroke_w=3.5))
        elif fx == "gift_bow":
            layers.append(_rect_layer(ind, "gf_rib", [cx_i, 3], [11, 48], 0, gold, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_rect_layer(ind, "gf_lid", [cx_i, -16], [56, 13], 4, (248, 113, 113), p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=(127, 29, 29), stroke_w=2.5))
            ind += 1
            layers.append(_rect_layer(ind, "gf_box", [cx_i, 7], [50, 39], 5, (239, 68, 68), p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=(127, 29, 29), stroke_w=3.0))
            ind += 1
            layers.append(_path_layer(ind, "gf_bl", _arc_pts(cx_i - 10, -29, 8.5, 0, 360, 10), gold, 4.5, p_ks, s_ks, r_ks, o_ks, op, closed=True))
            ind += 1
            layers.append(_path_layer(ind, "gf_br", _arc_pts(cx_i + 10, -29, 8.5, 0, 360, 10), gold, 4.5, p_ks, s_ks, r_ks, o_ks, op, closed=True))
        elif fx == "dm_bubbles":
            bg_c = hex_to_rgb(palette.bg_start)
            for idx_d, dx in enumerate((-8.0, 0.0, 8.0)):
                layers.append(_circle_layer(ind, f"dm_d{idx_d}", [cx_i - 7 + dx, 0], 6, bg_c, p_ks, s_ks, r_ks, o_ks, op))
                ind += 1
            layers.append(_poly_layer(ind, "dm_tail", [[cx_i - 17, 10], [cx_i - 9, 10], [cx_i - 20, 22]], white, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_rect_layer(ind, "dm_fg", [cx_i - 7, 0], [42, 29], 9, white, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=bg_c, stroke_w=2.0))
            ind += 1
            layers.append(_rect_layer(ind, "dm_bg", [cx_i + 9, -15], [30, 21], 7, (210, 255, 240), p_ks, s_ks, r_ks, o_ks, op))
        elif fx == "news_desk":
            for idx_n, ry in enumerate((2.0, 10.0, 18.0)):
                layers.append(_path_layer(ind, f"nw_l{idx_n}", [[cx_i - 16, ry], [cx_i + 16, ry]], ink_mid, 3.5, p_ks, s_ks, r_ks, o_ks, op))
                ind += 1
            layers.append(_rect_layer(ind, "nw_hd", [cx_i, -13], [32, 12], 2, (29, 78, 216), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_rect_layer(ind, "nw_card", [cx_i, 0], [48, 52], 6, white, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=slate, stroke_w=3.0))
        elif fx == "bell_ring":
            layers.append(_path_layer(ind, "bl_wl", _arc_pts(cx_i - 26, -6, 10, 138, 222, 6), white, 3.5, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_path_layer(ind, "bl_wr", _arc_pts(cx_i + 26, -6, 10, -42, 42, 6), white, 3.5, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            bell = [
                [cx_i - 25, 14], [cx_i - 18, -5], [cx_i - 15, -16], [cx_i - 8, -22],
                [cx_i + 8, -22], [cx_i + 15, -16], [cx_i + 18, -5], [cx_i + 25, 14],
            ]
            layers.append(_poly_layer(ind, "bl_body", bell, gold, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=gold_edge, stroke_w=3.0))
            ind += 1
            layers.append(_circle_layer(ind, "bl_clap", [cx_i, 19], 12, gold, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_circle_layer(ind, "bl_top", [cx_i, -25], 8, gold, p_ks, s_ks, r_ks, o_ks, op))
        elif fx == "share_arrow":
            arrow = [
                [cx_i + 23, -4], [cx_i + 2, -23], [cx_i + 2, -10],
                [cx_i - 20, -6], [cx_i - 23, 18], [cx_i - 6, 4],
                [cx_i + 2, 4], [cx_i + 2, 16],
            ]
            layers.append(_poly_layer(ind, "sh_arr", arrow, white, p_ks, s_ks, r_ks, o_ks, op))
        elif fx == "gear_chip":
            layers.append(_rect_layer(ind, "gc_core", [cx_i, 0], [18, 18], 3, (56, 189, 248), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_rect_layer(ind, "gc_body", [cx_i, 0], [40, 40], 6, slate, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=white, stroke_w=3.5))
            ind += 1
            for idx_p, off in enumerate((-10.0, 0.0, 10.0)):
                layers.append(_path_layer(ind, f"gc_pv{idx_p}", [[cx_i + off, -29], [cx_i + off, 29]], (125, 211, 252), 4.0, p_ks, s_ks, r_ks, o_ks, op))
                ind += 1
                layers.append(_path_layer(ind, f"gc_ph{idx_p}", [[cx_i - 29, off], [cx_i + 29, off]], (125, 211, 252), 4.0, p_ks, s_ks, r_ks, o_ks, op))
                ind += 1
        elif fx == "shield_badge":
            st5: list[list[float]] = []
            for k in range(10):
                ang = -math.pi * 0.5 + k * math.pi / 5.0
                rr_s = 11.5 if k % 2 == 0 else 5.2
                st5.append([round(cx_i + math.cos(ang) * rr_s, 1), round(-2.0 + math.sin(ang) * rr_s, 1)])
            layers.append(_poly_layer(ind, "sd_star", st5, gold, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            sh_pts = [
                [cx_i, -26], [cx_i + 22, -16], [cx_i + 19, 6],
                [cx_i, 26], [cx_i - 19, 6], [cx_i - 22, -16],
            ]
            layers.append(_poly_layer(ind, "sd_body", sh_pts, (59, 130, 246), p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=gold, stroke_w=4.5))
        elif fx == "megaphone_fx":
            layers.append(_path_layer(ind, "mg_wav", _arc_pts(cx_i + 14, -1, 14, -55, 55, 6), gold, 4.5, p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            cone = [[cx_i - 22, -7], [cx_i + 14, -22], [cx_i + 14, 19], [cx_i - 22, 6]]
            layers.append(_poly_layer(ind, "mg_cone", cone, white, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=slate, stroke_w=2.5))
            ind += 1
            layers.append(_rect_layer(ind, "mg_hnd", [cx_i - 7, 15], [9, 17], 2, gold, p_ks, s_ks, r_ks, o_ks, op, stroke_rgb=gold_edge, stroke_w=2.0))
        elif fx == "heart_glow":
            def _heart_poly(scale_h: float) -> list[list[float]]:
                pts_h: list[list[float]] = []
                for k in range(16):
                    t = (2.0 * math.pi * k) / 16.0
                    hx = 16.0 * (math.sin(t) ** 3)
                    hy = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
                    pts_h.append([round(cx_i + hx * scale_h, 1), round(-2.0 + hy * scale_h, 1)])
                return pts_h

            layers.append(_poly_layer(ind, "ht_in", _heart_poly(1.08), (244, 63, 94), p_ks, s_ks, r_ks, o_ks, op))
            ind += 1
            layers.append(_poly_layer(ind, "ht_out", _heart_poly(1.38), white, p_ks, s_ks, r_ks, o_ks, op))
    elif fx in ("sale_slash", "welcome_sparkles", "new_burst", "soon_clock", "update_sync", "drop_splash"):
        layers.append(_poly_layer(ind, "sp1", _star_pts(half_w - 46, -108, 18), gold if fx != "drop_splash" else hi, p_ks, s_ks, r_ks, o_ks, op))
    return layers
