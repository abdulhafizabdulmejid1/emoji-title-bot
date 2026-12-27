from __future__ import annotations

import asyncio
import io
import logging
import re
import secrets
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.types import BufferedInputFile, InputSticker, MessageEntity

from .renderer import RenderedEmoji

logger = logging.getLogger(__name__)

TELEGRAM_MAX_PACK_SIZE = 200
TELEGRAM_INITIAL_BATCH = 50
LINK_RE = re.compile(
    r"(?:https?://)?(?:t\.me/(?:addemoji|addstickers)/|tg://addemoji\?set=)([a-zA-Z0-9_]{1,64})",
    re.IGNORECASE,
)
SHORT_NAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{2,63}$")


@dataclass
class CustomEmojiInfo:
    custom_emoji_id: str
    file_id: str
    file_unique_id: str
    emoji: str
    sticker_format: str  # "static" | "animated" | "video"
    needs_repainting: bool = False
    source_pack: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "custom_emoji_id": self.custom_emoji_id,
            "file_id": self.file_id,
            "file_unique_id": self.file_unique_id,
            "emoji": self.emoji,
            "format": self.sticker_format,
            "needs_repainting": self.needs_repainting,
            "source_pack": self.source_pack,
        }


@dataclass
class FetchedPackInfo:
    short_name: str
    title: str
    sticker_type: str
    sticker_format: str  # "static" | "animated" | "video" | "mixed"
    needs_repainting: bool
    items: list[CustomEmojiInfo] = field(default_factory=list)


@dataclass
class MergeReport:
    short_name: str
    title: str
    sticker_format: str
    total_count: int
    skipped_duplicates: int
    truncated_over_200: int
    source_packs: list[str]
    source_emoji_ids: list[str]
    new_items: list[CustomEmojiInfo]


def parse_pack_short_name(raw: str) -> str | None:
    """Extract Telegram pack short_name from t.me/addemoji/, addstickers/, tg:// link, or raw slug."""
    text = (raw or "").strip()
    m = LINK_RE.search(text)
    if m:
        return m.group(1)
    if any(ch.isspace() for ch in text):
        return None
    token = text.strip(".,;!?<>\"'")
    if SHORT_NAME_RE.match(token):
        return token
    return None


def parse_multiple_pack_short_names(raw: str) -> list[str]:
    """Extract ordered unique pack short names from multi-line or space/comma-separated input."""
    found: list[str] = []
    seen: set[str] = set()
    for part in re.split(r"[\s,;]+", raw.strip()):
        if not part:
            continue
        slug = parse_pack_short_name(part)
        if slug and slug.lower() not in seen:
            seen.add(slug.lower())
            found.append(slug)
    return found


def build_pack_short_name(label: str, bot_username: str) -> str:
    """Build a valid Telegram custom emoji pack short name ending with _by_<bot_username>."""
    suffix = f"_by_{bot_username}"
    max_prefix = max(4, 64 - len(suffix))

    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", label.lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"et_{cleaned}" if cleaned else "et"

    rand = secrets.token_hex(3)
    base_max = max(1, max_prefix - len(rand) - 1)
    base = cleaned[:base_max].rstrip("_")
    if not base or not base[0].isalpha():
        base = "et"

    name = f"{base}_{rand}{suffix}"
    name = re.sub(r"_+", "_", name)
    if len(name) > 64:
        name = f"et_{rand}{suffix}"
    return name


def build_pack_title(
    label: str,
    suffix: str = "",
    bot_username: str = "",
    *,
    allow_empty: bool = False,
) -> str:
    """Build a Telegram pack title (<= 64 chars).

    By default carries `• @bot_username`; pass `allow_empty=True` with empty `suffix`
    for users spending a referral No-Watermark credit.
    """
    title = " ".join(label.replace("|", " ").split()).strip() or "Emoji Title"
    brand = (suffix if allow_empty else (suffix or (f"• @{bot_username}" if bot_username else ""))).strip()
    if brand:
        max_label = max(8, 64 - len(brand) - 1)
        trimmed = title[:max_label].rstrip()
        if not trimmed:
            return brand[:64]
        return f"{trimmed} {brand}"[:64]
    return title[:64]


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def build_custom_emoji_entities(
    items: list[dict[str, Any]],
    header: str = "",
    separator: str = "",
    max_items: int = 50,
) -> tuple[str, list[MessageEntity]]:
    """Build exact UTF-16 Telegram custom_emoji MessageEntity payloads (never fakes missing IDs)."""
    valid = [it for it in items if it.get("custom_emoji_id")]
    if not valid:
        raise ValueError("No valid custom_emoji_id values available.")

    parts: list[str] = []
    entities: list[MessageEntity] = []
    offset = 0
    if header:
        parts.append(header)
        offset += _utf16_len(header)

    for idx, it in enumerate(valid[:max_items]):
        if idx > 0 and separator:
            parts.append(separator)
            offset += _utf16_len(separator)
        fallback = it.get("emoji") or "💎"
        length = _utf16_len(fallback)
        parts.append(fallback)
        entities.append(
            MessageEntity(
                type="custom_emoji",
                offset=offset,
                length=length,
                custom_emoji_id=str(it["custom_emoji_id"]),
            )
        )
        offset += length

    return "".join(parts), entities


def _sticker_format_of(sticker: Any) -> str:
    if getattr(sticker, "is_animated", False):
        return "animated"
    if getattr(sticker, "is_video", False):
        return "video"
    return "static"


def _ext_for_format(fmt: str) -> str:
    if fmt == "animated":
        return ".tgs"
    if fmt == "video":
        return ".webm"
    return ".webp"


async def _retry_on_flood(
    coro_factory: Callable[[], Awaitable[object]],
    on_flood: Callable[[int], Awaitable[None]] | None = None,
    max_retries: int = 5,
) -> object:
    for attempt in range(max_retries):
        try:
            return await coro_factory()
        except TelegramRetryAfter as exc:
            wait = int(exc.retry_after) + 1
            logger.warning("Telegram FloodWait %ds (attempt %d/%d)", wait, attempt + 1, max_retries)
            if on_flood:
                await on_flood(wait)
            await asyncio.sleep(wait)
    raise RuntimeError("Telegram rate limit persisted after multiple retries.")


def _to_input_sticker(tile: RenderedEmoji) -> InputSticker:
    return InputSticker(
        sticker=BufferedInputFile(tile.data, filename=tile.filename),
        format=tile.sticker_format,
        emoji_list=[tile.alt or "💎"],
    )


def _summarize_formats(formats: set[str]) -> str:
    if not formats:
        return "static"
    return next(iter(formats)) if len(formats) == 1 else "mixed"


async def fetch_custom_emoji_pack(bot: Bot, raw_name_or_link: str) -> FetchedPackInfo:
    """Fetch a Telegram custom emoji pack using getStickerSet + getCustomEmojiStickers."""
    short_name = parse_pack_short_name(raw_name_or_link)
    if not short_name:
        raise ValueError("Invalid Telegram emoji pack link or short name. Use https://t.me/addemoji/<name>.")

    ss = await _retry_on_flood(lambda: bot.get_sticker_set(short_name))
    sticker_type = getattr(ss, "sticker_type", "regular")
    if sticker_type != "custom_emoji":
        raise ValueError(
            f"'{short_name}' is a '{sticker_type}' sticker pack, not a Telegram custom_emoji pack."
        )

    stickers = list(getattr(ss, "stickers", []) or [])
    if not stickers:
        raise ValueError(f"Pack '{short_name}' contains no custom emojis.")

    ce_ids = [str(s.custom_emoji_id) for s in stickers if getattr(s, "custom_emoji_id", None)]
    authoritative: dict[str, Any] = {}
    for start in range(0, len(ce_ids), 200):
        batch = ce_ids[start : start + 200]
        try:
            fetched = await _retry_on_flood(lambda b=batch: bot.get_custom_emoji_stickers(b))
            for st in fetched:  # type: ignore[union-attr]
                cid = str(getattr(st, "custom_emoji_id", ""))
                if cid:
                    authoritative[cid] = st
        except TelegramBadRequest as exc:
            logger.warning("getCustomEmojiStickers batch warning for %s: %s", short_name, exc)

    items: list[CustomEmojiInfo] = []
    formats: set[str] = set()
    any_repaint = False

    for st in stickers:
        cid = str(getattr(st, "custom_emoji_id", "") or "")
        st_full = authoritative.get(cid, st)
        fmt = _sticker_format_of(st_full)
        formats.add(fmt)
        repaint = bool(getattr(st_full, "needs_repainting", False))
        if repaint:
            any_repaint = True
        items.append(
            CustomEmojiInfo(
                custom_emoji_id=cid,
                file_id=str(getattr(st_full, "file_id", "")),
                file_unique_id=str(getattr(st_full, "file_unique_id", "")),
                emoji=str(getattr(st_full, "emoji", None) or "💎"),
                sticker_format=fmt,
                needs_repainting=repaint,
                source_pack=short_name,
            )
        )

    return FetchedPackInfo(
        short_name=ss.name,
        title=ss.title,
        sticker_type=sticker_type,
        sticker_format=_summarize_formats(formats),
        needs_repainting=any_repaint,
        items=items,
    )


async def upload_new_emoji_pack(
    bot: Bot,
    user_id: int,
    bot_username: str,
    title: str,
    tiles: list[RenderedEmoji],
    needs_repainting: bool = False,
    sticker_type: str = "custom_emoji",
    on_progress: Callable[[int, int], Awaitable[None]] | None = None,
    on_flood: Callable[[int], Awaitable[None]] | None = None,
) -> tuple[str, int, list[CustomEmojiInfo]]:
    """Create a Telegram custom_emoji or regular sticker set, upload all tiles, and confirm via getStickerSet."""
    if not tiles:
        raise ValueError("Cannot create an empty emoji/sticker pack.")
    max_cap = 120 if sticker_type == "regular" else TELEGRAM_MAX_PACK_SIZE
    if len(tiles) > max_cap:
        tiles = tiles[:max_cap]

    short_name = build_pack_short_name(title, bot_username)
    first_batch = [_to_input_sticker(t) for t in tiles[:TELEGRAM_INITIAL_BATCH]]

    created = await _retry_on_flood(
        lambda: bot.create_new_sticker_set(
            user_id=user_id,
            name=short_name,
            title=title[:64],
            stickers=first_batch,
            sticker_type=sticker_type,
            needs_repainting=True if (needs_repainting and sticker_type == "custom_emoji") else None,
        ),
        on_flood=on_flood,
    )
    if not created:
        raise RuntimeError("Telegram did not confirm createNewStickerSet success.")

    uploaded = len(first_batch)
    if on_progress:
        await on_progress(uploaded, len(tiles))

    for tile in tiles[TELEGRAM_INITIAL_BATCH:]:
        sticker = _to_input_sticker(tile)
        ok = await _retry_on_flood(
            lambda s=sticker: bot.add_sticker_to_set(
                user_id=user_id,
                name=short_name,
                sticker=s,
            ),
            on_flood=on_flood,
        )
        if not ok:
            raise RuntimeError(f"Telegram rejected item #{uploaded + 1} during addStickerToSet.")
        uploaded += 1
        if on_progress and (uploaded % 5 == 0 or uploaded == len(tiles)):
            await on_progress(uploaded, len(tiles))

    # Confirm after upload succeeded without losing the created pack if the read briefly fails
    if sticker_type == "custom_emoji":
        try:
            confirmed = await fetch_custom_emoji_pack(bot, short_name)
            return confirmed.short_name, len(confirmed.items), confirmed.items
        except Exception as exc:
            logger.warning("Post-upload confirmation failed for %s (keeping pack record): %s", short_name, exc)
            fallback_items = [
                CustomEmojiInfo(
                    custom_emoji_id="",
                    file_id="",
                    file_unique_id="",
                    emoji=t.alt or "💎",
                    sticker_format=t.sticker_format,
                    needs_repainting=needs_repainting,
                    source_pack=short_name,
                )
                for t in tiles[:uploaded]
            ]
            return short_name, uploaded, fallback_items

    try:
        ss = await _retry_on_flood(lambda: bot.get_sticker_set(short_name))
        items = [
            CustomEmojiInfo(
                custom_emoji_id="",
                file_id=str(getattr(st, "file_id", "")),
                file_unique_id=str(getattr(st, "file_unique_id", "")),
                emoji=str(getattr(st, "emoji", None) or "💎"),
                sticker_format=_sticker_format_of(st),
                needs_repainting=False,
                source_pack=ss.name,
            )
            for st in (getattr(ss, "stickers", []) or [])
        ]
        return ss.name, len(items), items
    except Exception as exc:
        logger.warning("Post-upload sticker confirmation failed for %s (keeping pack record): %s", short_name, exc)
        return short_name, uploaded, []


async def append_tiles_to_pack(
    bot: Bot,
    user_id: int,
    short_name: str,
    tiles: list[RenderedEmoji],
    on_progress: Callable[[int, int], Awaitable[None]] | None = None,
    on_flood: Callable[[int], Awaitable[None]] | None = None,
) -> tuple[int, int, bool, list[CustomEmojiInfo]]:
    """
    Append tiles to an existing custom emoji pack and confirm via getStickerSet.
    Returns (added_count, confirmed_total_count, pack_full_or_missing, all_confirmed_items).
    """
    try:
        ss = await bot.get_sticker_set(short_name)
    except TelegramBadRequest:
        return 0, 0, True, []

    current_count = len(ss.stickers)
    remaining = TELEGRAM_MAX_PACK_SIZE - current_count
    if remaining < len(tiles):
        return 0, current_count, True, []

    added = 0
    for tile in tiles:
        sticker = _to_input_sticker(tile)
        await _retry_on_flood(
            lambda s=sticker: bot.add_sticker_to_set(
                user_id=user_id,
                name=short_name,
                sticker=s,
            ),
            on_flood=on_flood,
        )
        added += 1
        if on_progress and (added % 3 == 0 or added == len(tiles)):
            await on_progress(added, len(tiles))

    try:
        confirmed = await fetch_custom_emoji_pack(bot, short_name)
        return added, len(confirmed.items), False, confirmed.items
    except Exception as exc:
        logger.warning("Post-append confirmation failed for %s (keeping updated count): %s", short_name, exc)
        return added, current_count + added, False, []


async def merge_emoji_packs(
    bot: Bot,
    user_id: int,
    bot_username: str,
    title: str,
    source_short_names: list[str],
    dedupe: bool = True,
    on_progress: Callable[[int, int, str], Awaitable[None]] | None = None,
    on_flood: Callable[[int], Awaitable[None]] | None = None,
) -> MergeReport:
    """
    Merge 2+ existing Telegram custom_emoji packs into a new custom emoji pack.

    Preserves exact original artwork bytes (.tgs / .webm / .webp / .png) and fallback emojis.
    Note: Telegram's Bot API mints NEW custom_emoji_id values inside a new pack;
    original source_emoji_ids remain valid in their untouched source packs and are returned in the report.
    """
    if len(source_short_names) < 2:
        raise ValueError("Select or provide at least 2 custom emoji packs to merge.")

    fetched_packs: list[FetchedPackInfo] = []
    for name in source_short_names:
        fetched_packs.append(await fetch_custom_emoji_pack(bot, name))

    seen_unique: set[str] = set()
    chosen: list[CustomEmojiInfo] = []
    skipped_dupes = 0
    for p in fetched_packs:
        for item in p.items:
            if dedupe and item.file_unique_id and item.file_unique_id in seen_unique:
                skipped_dupes += 1
                continue
            if item.file_unique_id:
                seen_unique.add(item.file_unique_id)
            chosen.append(item)

    truncated = max(0, len(chosen) - TELEGRAM_MAX_PACK_SIZE)
    chosen = chosen[:TELEGRAM_MAX_PACK_SIZE]
    if not chosen:
        raise ValueError("No custom emojis found to merge.")

    repaint_modes = {bool(it.needs_repainting) for it in chosen}
    if len(repaint_modes) > 1:
        raise ValueError(
            "Cannot merge adaptive-color (needs_repainting) emojis with fixed-color emojis in one pack. "
            "Merge adaptive packs separately so their dynamic color behavior is preserved."
        )
    all_repaint = next(iter(repaint_modes))

    tiles: list[RenderedEmoji] = []
    total = len(chosen)
    for idx, item in enumerate(chosen):
        tg_file = await _retry_on_flood(lambda fid=item.file_id: bot.get_file(fid), on_flood=on_flood)
        buf = io.BytesIO()
        await bot.download_file(tg_file.file_path, destination=buf)  # type: ignore[union-attr]
        ext = _ext_for_format(item.sticker_format)
        tiles.append(
            RenderedEmoji(
                filename=f"merge_{idx + 1:03d}{ext}",
                data=buf.getvalue(),
                sticker_format=item.sticker_format,
                alt=item.emoji or "💎",
                label=item.custom_emoji_id,
            )
        )
        if on_progress and ((idx + 1) % 5 == 0 or idx + 1 == total):
            await on_progress(idx + 1, total, "downloading")

    merged_short_name, confirmed_count, new_items = await upload_new_emoji_pack(
        bot=bot,
        user_id=user_id,
        bot_username=bot_username,
        title=title,
        tiles=tiles,
        needs_repainting=all_repaint,
        on_progress=(lambda d, t: on_progress(d, t, "uploading")) if on_progress else None,
        on_flood=on_flood,
    )
    fmt_summary = _summarize_formats({it.sticker_format for it in new_items})
    return MergeReport(
        short_name=merged_short_name,
        title=title[:64],
        sticker_format=fmt_summary,
        total_count=confirmed_count,
        skipped_duplicates=skipped_dupes,
        truncated_over_200=truncated,
        source_packs=[p.short_name for p in fetched_packs],
        source_emoji_ids=[it.custom_emoji_id for it in chosen if it.custom_emoji_id],
        new_items=new_items,
    )


async def delete_telegram_pack(bot: Bot, short_name: str) -> bool:
    try:
        return bool(await bot.delete_sticker_set(short_name))
    except TelegramBadRequest as exc:
        logger.warning("Failed deleting Telegram pack %s: %s", short_name, exc)
        return False
