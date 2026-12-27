from __future__ import annotations

import asyncio
import hashlib
import io
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiosqlite
from aiogram.exceptions import TelegramRetryAfter
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot.db import Database
from bot.fonts import FontManager
from bot.presets import PALETTES, RenderOptions
from bot.renderer import TILE_SIZE, EmojiRenderer
from bot.telegram_packs import (
    build_custom_emoji_entities,
    fetch_custom_emoji_pack,
    merge_emoji_packs,
    parse_multiple_pack_short_names,
    parse_pack_short_name,
    upload_new_emoji_pack,
)


class FakeTelegramBot:
    """In-memory mock of official Telegram Bot API sticker/custom_emoji endpoints."""

    def __init__(self) -> None:
        self.sets: dict[str, dict] = {}
        self.files: dict[str, bytes] = {}
        self._seq = 1000
        self.flood_once = True
        self.create_should_fail = False
        self.last_create_kwargs: dict = {}
        self.add_sticker_calls = 0

    def seed_pack(
        self,
        short_name: str,
        title: str,
        sticker_type: str,
        entries: list[tuple[str, str, bytes, str, bool]],
    ) -> None:
        """entries: [(custom_emoji_id, emoji, raw_bytes, format, needs_repainting)]"""
        stickers = []
        for idx, (cid, emoji, raw, fmt, repaint) in enumerate(entries):
            fid = f"fid_{short_name}_{idx}"
            fuid = f"fuid_{hashlib.sha256(raw).hexdigest()[:16]}"
            self.files[fid] = raw
            stickers.append(
                SimpleNamespace(
                    custom_emoji_id=cid,
                    file_id=fid,
                    file_unique_id=fuid,
                    emoji=emoji,
                    is_animated=(fmt == "animated"),
                    is_video=(fmt == "video"),
                    needs_repainting=repaint,
                )
            )
        self.sets[short_name] = {
            "name": short_name,
            "title": title,
            "sticker_type": sticker_type,
            "stickers": stickers,
        }

    async def create_new_sticker_set(self, **kwargs) -> bool:
        self.last_create_kwargs = kwargs
        if self.create_should_fail:
            return False
        if self.flood_once:
            self.flood_once = False
            raise TelegramRetryAfter(method=AsyncMock(), message="Flood", retry_after=0)
        name = kwargs["name"]
        stickers = []
        for st in kwargs["stickers"]:
            self._seq += 1
            cid = f"5300000000{self._seq}"
            fid = f"new_fid_{self._seq}"
            raw = st.sticker.data
            self.files[fid] = raw
            stickers.append(
                SimpleNamespace(
                    custom_emoji_id=cid,
                    file_id=fid,
                    file_unique_id=f"fuid_{hashlib.sha256(raw).hexdigest()[:16]}",
                    emoji=st.emoji_list[0],
                    is_animated=(st.format == "animated"),
                    is_video=(st.format == "video"),
                    needs_repainting=bool(kwargs.get("needs_repainting")),
                )
            )
        self.sets[name] = {
            "name": name,
            "title": kwargs["title"],
            "sticker_type": kwargs["sticker_type"],
            "stickers": stickers,
        }
        return True

    async def add_sticker_to_set(self, user_id: int, name: str, sticker) -> bool:
        self.add_sticker_calls += 1
        self._seq += 1
        cid = f"5300000000{self._seq}"
        fid = f"new_fid_{self._seq}"
        raw = sticker.sticker.data
        self.files[fid] = raw
        self.sets[name]["stickers"].append(
            SimpleNamespace(
                custom_emoji_id=cid,
                file_id=fid,
                file_unique_id=f"fuid_{raw[:12].hex()}_{len(raw)}",
                emoji=sticker.emoji_list[0],
                is_animated=(sticker.format == "animated"),
                is_video=(sticker.format == "video"),
                needs_repainting=False,
            )
        )
        return True

    async def get_sticker_set(self, name: str):
        if name not in self.sets:
            raise ValueError(f"StickerSet {name} not found")
        s = self.sets[name]
        return SimpleNamespace(**s)

    async def get_custom_emoji_stickers(self, custom_emoji_ids: list[str]):
        id_map = {}
        for s in self.sets.values():
            for st in s["stickers"]:
                id_map[st.custom_emoji_id] = st
        return [id_map[cid] for cid in custom_emoji_ids if cid in id_map]

    async def get_file(self, file_id: str):
        return SimpleNamespace(file_path=file_id)

    async def download_file(self, file_path: str, destination: io.BytesIO) -> None:
        destination.write(self.files[file_path])


def test_diamond_palette_and_case_visuals(out_dir: Path) -> None:
    assert "diamond" in PALETTES and PALETTES["diamond"].emoji == "💎"
    fonts = FontManager(ROOT / "fonts")
    ren = EmojiRenderer(fonts)

    samples = [
        RenderOptions(text="AbCd12!@", mode="letters", style="pill", color="diamond", fmt="static"),
        RenderOptions(text="DIAMOND", mode="banner", style="luxury", color="diamond", font="serif", fmt="static"),
        RenderOptions(text="💎VIP", mode="banner", style="neon", color="diamond", font="impact", fmt="static"),
        RenderOptions(text="ሰላም 2026!", mode="banner", style="glass", color="diamond", font="ebrima", fmt="static"),
        RenderOptions(text="AaBb", mode="letters", style="adaptive", color="diamond", fmt="static"),
    ]
    previews: list[Image.Image] = []
    for opts in samples:
        res = ren.render_pack_assets(opts)
        assert res.tiles
        assert res.needs_repainting == (opts.style == "adaptive")
        for t in res.tiles:
            im = Image.open(io.BytesIO(t.data))
            assert im.size == (TILE_SIZE, TILE_SIZE) and im.mode == "RGBA"
        previews.append(Image.open(io.BytesIO(res.preview_bytes)).convert("RGB"))

    # Case handling check
    assert ren.estimate_count(RenderOptions(text="AaAa", mode="letters", unique_letters=False)) == 4
    assert ren.estimate_count(RenderOptions(text="AaAa", mode="letters", unique_letters=True)) == 2
    assert ren.estimate_count(RenderOptions(text="AaAa", mode="letters", uppercase=True, unique_letters=True)) == 1

    # Animated preview GIF works in pure-Pillow mode without PyAV
    prev = ren.render_preview(RenderOptions(text="Diamond", mode="letters", style="pill", color="diamond", fmt="tgs", animation="shimmer"))
    assert prev.preview_is_gif and len(prev.preview_bytes) > 500

    max_w = max(p.width for p in previews)
    sheet = Image.new("RGB", (max_w + 24, sum(p.height + 12 for p in previews) + 12), (8, 12, 24))
    y = 12
    for p in previews:
        sheet.paste(p, ((sheet.width - p.width) // 2, y))
        y += p.height + 12
    out = out_dir / "diamond_upgrade_sheet.png"
    sheet.save(out)
    print(f"[PASS] Diamond Ice palette, Upper/lower/digits/symbols/Amharic, previews -> {out}")


def test_link_parsers_and_entities() -> None:
    assert parse_pack_short_name("https://t.me/addemoji/New_ie3e31_by_EmojiTitleBot") == "New_ie3e31_by_EmojiTitleBot"
    assert parse_pack_short_name("tg://addemoji?set=My_Pack_123") == "My_Pack_123"
    assert parse_pack_short_name("https://t.me/addstickers/cash_ba_cash_by_EmojiTitleBot") == "cash_ba_cash_by_EmojiTitleBot"
    assert parse_pack_short_name("not valid!!") is None
    multi = parse_multiple_pack_short_names(
        "https://t.me/addemoji/pack_one\nhttps://t.me/addemoji/pack_two, pack_one"
    )
    assert multi == ["pack_one", "pack_two"]

    # Exact UTF-16 entity offsets with non-BMP emoji (💎 = 2 UTF-16 code units)
    txt, ents = build_custom_emoji_entities(
        [
            {"custom_emoji_id": "111", "emoji": "💎"},
            {"custom_emoji_id": "222", "emoji": "🔥"},
        ],
        header="💎 ",
        separator=" ",
    )
    assert ents[0].offset == 3 and ents[0].length == 2 and ents[0].custom_emoji_id == "111"
    assert ents[1].offset == 6 and ents[1].length == 2 and ents[1].custom_emoji_id == "222"
    assert txt == "💎 💎 🔥"

    # Never silently fake missing IDs
    try:
        build_custom_emoji_entities([{"emoji": "💎"}])
        raise AssertionError("Expected ValueError for missing custom_emoji_id")
    except ValueError:
        pass
    print("[PASS] link parsers & exact UTF-16 custom_emoji entities")


async def test_pack_create_import_merge_workflows() -> None:
    bot = FakeTelegramBot()
    # Seed 2 source packs (1 animated TGS, 1 static WEBP, with 1 duplicate artwork byte blob)
    art_tgs_1 = b"FAKE_TGS_ARTWORK_0001"
    art_tgs_2 = b"FAKE_TGS_ARTWORK_0002"
    art_webp_1 = b"FAKE_WEBP_ARTWORK_0003"
    bot.seed_pack(
        "New_ie3e31_by_EmojiTitleBot",
        "Diamond Letters",
        "custom_emoji",
        [
            ("9001", "💎", art_tgs_1, "animated", False),
            ("9002", "✨", art_tgs_2, "animated", False),
        ],
    )
    bot.seed_pack(
        "second_pack_by_TestBot",
        "Static Mix",
        "custom_emoji",
        [
            ("9003", "💎", art_tgs_1, "animated", False),  # duplicate artwork!
            ("9004", "🔥", art_webp_1, "static", False),
        ],
    )
    bot.seed_pack("regular_stickers", "Not Emoji", "regular", [("0", "😀", b"REG_ART", "static", False)])

    # 1) Import valid custom_emoji pack
    imp = await fetch_custom_emoji_pack(bot, "https://t.me/addemoji/New_ie3e31_by_EmojiTitleBot")
    assert imp.short_name == "New_ie3e31_by_EmojiTitleBot"
    assert len(imp.items) == 2 and imp.items[0].custom_emoji_id == "9001" and imp.sticker_format == "animated"

    # 2) Reject non-custom_emoji regular sticker pack
    try:
        await fetch_custom_emoji_pack(bot, "https://t.me/addstickers/regular_stickers")
        raise AssertionError("Should reject regular sticker pack")
    except ValueError:
        pass

    # 3) Create pack >50 tiles (verifies initial batch 50 + addStickerToSet overflow + FloodWait retry + confirmation!)
    from bot.renderer import RenderedEmoji

    tiles_55 = [RenderedEmoji(f"t_{i}.png", f"PNG_{i:03d}".encode(), "static", "💎", str(i)) for i in range(55)]
    short_name, count, items = await upload_new_emoji_pack(
        bot, 42, "TestBot", "Big Pack", tiles_55, needs_repainting=True
    )
    assert short_name.endswith("_by_TestBot") and count == 55 and len(items) == 55
    assert len(bot.last_create_kwargs["stickers"]) == 50
    assert bot.add_sticker_calls == 5
    assert bot.last_create_kwargs["sticker_type"] == "custom_emoji"
    assert bot.last_create_kwargs["needs_repainting"] is True
    assert all(it.custom_emoji_id.startswith("530000") for it in items)

    # 4) Refuse to report success if Telegram returns False
    bot.create_should_fail = True
    try:
        await upload_new_emoji_pack(bot, 42, "TestBot", "Fail Pack", tiles_55[:1])
        raise AssertionError("Expected RuntimeError when Telegram returns False")
    except RuntimeError:
        pass
    bot.create_should_fail = False

    # 5) Merge mixed animated + static packs (lossless artwork bytes + duplicate skipped + original IDs preserved!)
    rep = await merge_emoji_packs(
        bot,
        42,
        "TestBot",
        "Merged Diamond Mix",
        ["https://t.me/addemoji/New_ie3e31_by_EmojiTitleBot", "https://t.me/addemoji/second_pack_by_TestBot"],
        dedupe=True,
    )
    assert rep.total_count == 3 and rep.skipped_duplicates == 1
    assert rep.sticker_format == "mixed"
    assert rep.source_emoji_ids == ["9001", "9002", "9004"]
    merged_bytes = [bot.files[it.file_id] for it in rep.new_items]
    assert merged_bytes == [art_tgs_1, art_tgs_2, art_webp_1]
    print("[PASS] create (>50 + FloodWait + repainting + confirm), import, reject regular, merge (lossless mixed)")


async def test_db_migration_and_emoji_ids() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "legacy.db"
        # Create old v1 schema without source / needs_repainting / emoji_items_json
        async with aiosqlite.connect(str(db_path)) as conn:
            await conn.executescript(
                """
                CREATE TABLE users (
                    user_id INTEGER PRIMARY KEY, lang TEXT NOT NULL DEFAULT 'am',
                    default_style TEXT NOT NULL DEFAULT 'pill', default_color TEXT NOT NULL DEFAULT 'emerald',
                    default_font TEXT NOT NULL DEFAULT 'impact', default_fmt TEXT NOT NULL DEFAULT 'static',
                    default_anim TEXT NOT NULL DEFAULT 'shimmer', draft_json TEXT, pending_action TEXT,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE packs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
                    short_name TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
                    sticker_format TEXT NOT NULL, emoji_count INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL
                );
                INSERT INTO users (user_id, created_at) VALUES (7, 100);
                INSERT INTO packs (user_id, short_name, title, sticker_format, emoji_count, created_at)
                VALUES (7, 'old_pack_by_Bot', 'Old Pack', 'static', 3, 101);
                """
            )
            await conn.commit()

        db = Database(db_path)
        try:
            await db.connect()
            packs = await db.list_packs(7)
            assert len(packs) == 1 and packs[0].source == "created" and packs[0].emoji_items == []
            await db.record_pack(
                7, "imp_by_Bot", "Imported", "animated", 2, source="imported", needs_repainting=True,
                emoji_items=[{"custom_emoji_id": "999", "emoji": "💎", "format": "animated"}],
            )
            imp = await db.get_pack_by_short_name(7, "imp_by_Bot")
            assert imp is not None and imp.source == "imported" and imp.needs_repainting and imp.emoji_items[0]["custom_emoji_id"] == "999"
        finally:
            await db.close()
    print("[PASS] DB v1->v2 migration & custom_emoji_id persistence")


def main() -> None:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tests" / "_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    test_diamond_palette_and_case_visuals(out_dir)
    test_link_parsers_and_entities()
    asyncio.run(test_pack_create_import_merge_workflows())
    asyncio.run(test_db_migration_and_emoji_ids())
    print("\nALL UPGRADE TESTS PASSED!")


if __name__ == "__main__":
    main()
