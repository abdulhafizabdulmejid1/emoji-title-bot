from __future__ import annotations

import asyncio
import io
import re
import sys
import tempfile
import time
from pathlib import Path

import av
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot.db import Database
from bot.fonts import FontManager
from bot.presets import PALETTES, STYLES, RenderOptions, parse_custom_color
from bot.renderer import MAX_WEBM_BYTES, TILE_SIZE, EmojiRenderer
from bot.telegram_packs import build_pack_short_name, build_pack_title


def _verify_png_tile(data: bytes) -> None:
    im = Image.open(io.BytesIO(data))
    assert im.format == "PNG", f"Expected PNG, got {im.format}"
    assert im.size == (TILE_SIZE, TILE_SIZE), f"Expected 100x100, got {im.size}"
    assert im.mode == "RGBA", f"Expected RGBA, got {im.mode}"
    assert len(data) <= 512 * 1024, f"PNG too large: {len(data)}"


def _verify_webm_tile(data: bytes) -> None:
    assert len(data) <= MAX_WEBM_BYTES, f"WebM too large: {len(data)} > {MAX_WEBM_BYTES}"
    assert b"\x53\xc0" in data, "Missing Matroska AlphaMode element (0x53c0)"
    codec = av.CodecContext.create("libvpx-vp9", "r")
    c = av.open(io.BytesIO(data), format="webm")
    assert len(c.streams.audio) == 0, "WebM must have no audio stream"
    vs = c.streams.video[0]
    assert vs.width == TILE_SIZE and vs.height == TILE_SIZE, f"Bad size: {vs.width}x{vs.height}"
    frames = 0
    saw_alpha = False
    for pkt in c.demux(video=0):
        if pkt.size == 0:
            continue
        for f in codec.decode(pkt):
            frames += 1
            if frames == 1:
                assert f.format.name == "yuva420p", f"Expected yuva420p, got {f.format.name}"
                rgba = f.to_ndarray(format="rgba")
                saw_alpha = int(rgba[:, :, 3].min()) == 0
    for f in codec.decode():
        frames += 1
    c.close()
    assert frames == 60, f"Expected 60 frames (2.0s @ 30fps), got {frames}"
    assert saw_alpha, "Expected transparent background pixel (alpha=0)"


def test_slug_and_title() -> None:
    bot_user = "MyEmojiTitleBot"
    pat = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]*_by_MyEmojiTitleBot$")
    for sample in ["CASH BA CASH", "ሰላም ኢትዮጵያ", "123__VIP!!!", "a" * 100, ""]:
        slug = build_pack_short_name(sample, bot_user)
        assert len(slug) <= 64, f"Slug > 64: {slug}"
        assert "__" not in slug, f"Double underscore in slug: {slug}"
        assert pat.match(slug), f"Invalid Telegram slug: {slug}"
    assert len(build_pack_title("x" * 120, "• Emoji")) <= 64
    print("[PASS] slug & title builder")


def test_custom_hex() -> None:
    p1 = parse_custom_color("#10B981")
    p2 = parse_custom_color("#FF5500-#FFD700")
    p_bad = parse_custom_color("not-a-color")
    assert p1 is not None and p1.glow == "#10B981"
    assert p2 is not None and p2.bg_end == "#FFD700"
    assert p_bad is None
    print("[PASS] custom hex color parser")


def test_static_styles_and_scripts(out_dir: Path) -> None:
    fonts = FontManager(ROOT / "fonts")
    renderer = EmojiRenderer(fonts)

    samples = [
        ("CASH BA CASH", "pill", "emerald", "impact", 1, "banner"),
        ("CASH BA CASH", "luxury", "gold", "serif", 1, "banner"),
        ("VIP LIVE", "neon", "cyan", "impact", 1, "banner"),
        ("SALE 50%", "block3d", "fire", "impact", 1, "banner"),
        ("ሰላም ኢትዮጵያ", "pill", "gold", "ebrima", 1, "banner"),
        ("CASH ገንዘብ", "outline", "purple", "bold", 1, "banner"),
        ("HELLO|WORLD", "glass", "pink", "geo", 2, "banner"),
        ("ADAPTIVE", "adaptive", "white", "impact", 1, "banner"),
        ("ET", "pill", "emerald", "impact", 1, "badge"),
        ("ABCD", "pill", "blue", "impact", 1, "letters"),
    ]

    # Build a combined contact sheet to visually inspect ALL styles at once!
    previews: list[Image.Image] = []
    for idx, (text, style, color, font, lines, mode) in enumerate(samples):
        opts = RenderOptions(text=text, style=style, color=color, font=font, lines=lines, mode=mode, fmt="static")
        res = renderer.render_pack_assets(opts)
        assert res.tiles, f"No tiles rendered for {text} / {style}"
        assert res.needs_repainting == (style == "adaptive")
        for t in res.tiles:
            _verify_png_tile(t.data)
        prev_im = Image.open(io.BytesIO(res.preview_bytes)).convert("RGB")
        previews.append(prev_im)
        print(f"  [{idx+1:02d}] {text!r} ({style}/{color}/{mode}): {res.tile_count} tiles, avg {sum(len(t.data) for t in res.tiles)//len(res.tiles)}B")

    max_w = max(p.width for p in previews)
    total_h = sum(p.height + 12 for p in previews) + 12
    sheet = Image.new("RGB", (max_w + 24, total_h), (11, 15, 25))
    y = 12
    for p in previews:
        sheet.paste(p, ((sheet.width - p.width) // 2, y))
        y += p.height + 12
    sheet_path = out_dir / "contact_sheet.png"
    sheet.save(sheet_path)
    print(f"[PASS] static styles & Amharic/English/mixed -> saved {sheet_path}")


def test_animated_webm(out_dir: Path) -> None:
    fonts = FontManager(ROOT / "fonts")
    renderer = EmojiRenderer(fonts)
    t0 = time.perf_counter()
    opts = RenderOptions(
        text="CASH BA CASH",
        style="pill",
        color="emerald",
        font="impact",
        fmt="video",
        animation="shimmer",
    )
    res = renderer.render_pack_assets(opts)
    dt = time.perf_counter() - t0
    assert res.preview_is_gif
    for tile in res.tiles:
        _verify_webm_tile(tile.data)
    sizes = [len(t.data) for t in res.tiles]
    gif_path = out_dir / "preview_shimmer.gif"
    gif_path.write_bytes(res.preview_bytes)
    print(f"[PASS] animated VP9 alpha WebM (shimmer): {res.tile_count} tiles in {dt:.2f}s, sizes={sizes}B -> {gif_path}")

    # Quick check of every other animation mode via preview frames
    for anim in ("pulse", "wave", "rgb", "reveal", "glitch"):
        a_opts = RenderOptions(text="VIP", style="neon", color="cyan", font="impact", fmt="video", animation=anim, tiles=2)
        p = renderer.render_preview(a_opts)
        assert p.preview_is_gif and len(p.preview_bytes) > 500
    print("[PASS] all 6 animation presets render GIF previews")


def test_image_split() -> None:
    fonts = FontManager(ROOT / "fonts")
    renderer = EmojiRenderer(fonts)
    img = Image.new("RGB", (600, 300), (16, 185, 129))
    d = ImageDraw.Draw(img)
    d.rectangle((20, 20, 580, 280), outline=(255, 255, 255), width=12)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    res = renderer.split_image_to_tiles(buf.getvalue(), cols=3, rows=2)
    assert res.tile_count == 6
    for t in res.tiles:
        _verify_png_tile(t.data)
    print("[PASS] image grid splitter 3x2")


async def test_db() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db", default_lang="am")
        await db.connect()
        prefs = await db.ensure_user(12345)
        assert prefs.lang == "am"
        await db.update_pref(12345, "lang", "en")
        assert (await db.ensure_user(12345)).lang == "en"
        opts = RenderOptions(text="CASH BA CASH", style="gold" if False else "luxury", color="gold")
        await db.save_draft(12345, opts)
        loaded = await db.get_draft(12345)
        assert loaded is not None and loaded.text == "CASH BA CASH" and loaded.style == "luxury"
        await db.record_pack(12345, "cash_a1b2c3_by_TestBot", "CASH BA CASH", "static", 5)
        packs = await db.list_packs(12345)
        assert len(packs) == 1 and packs[0].emoji_count == 5
        await db.update_pack_count("cash_a1b2c3_by_TestBot", 9)
        assert (await db.get_pack_by_id(12345, packs[0].id)).emoji_count == 9
        u, p, e = await db.stats()
        assert (u, p, e) == (1, 1, 9)
        await db.delete_pack(12345, packs[0].id)
        assert len(await db.list_packs(12345)) == 0
        await db.close()
    print("[PASS] SQLite database round-trip")


def main() -> None:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tests" / "_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    test_slug_and_title()
    test_custom_hex()
    test_static_styles_and_scripts(out_dir)
    test_animated_webm(out_dir)
    test_image_split()
    asyncio.run(test_db())
    print("\nALL TESTS PASSED!")


if __name__ == "__main__":
    main()
