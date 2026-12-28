from __future__ import annotations

import asyncio
import io
import logging
import re
import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.types import BufferedInputFile, InputSticker, MessageEntity

from .renderer import RenderedEmoji

logger = logging.getLogger(__name__)

TELEGRAM_MAX_PACK_SIZE = 200
TELEGRAM_INITIAL_BATCH = 50
_MIN_CREATE_GAP_SEC = 5.0
_MAX_AUTO_WAIT_SEC = 25
_ADD_TILE_GAP_SEC = 0.15

# Bot-wide FloodWait coordinator — prevents thundering herds from extending Telegram's 300s ban!
_create_pack_lock = asyncio.Lock()
_create_cooldown_until: float = 0.0
_last_create_ts: float = 0.0
_add_cooldown_until: float = 0.0


class PackRateLimitError(RuntimeError):
    """Raised when Telegram enforces a long (>25s) FloodWait so callers respond cleanly without hanging."""

    def __init__(
        self,
        retry_after: int,
        phase: str = "create",
        *,
        short_name: str = "",
        uploaded: int = 0,
    ) -> None:
        self.retry_after = max(1, int(retry_after))
        self.phase = phase
        self.short_name = short_name
        self.uploaded = max(0, int(uploaded))
        super().__init__(f"Rate limited ({phase}): retry in {self.retry_after}s")


def get_create_cooldown_remaining() -> int:
    return max(0, int(round(_create_cooldown_until - time.monotonic())))


def get_add_cooldown_remaining() -> int:
    return max(0, int(round(_add_cooldown_until - time.monotonic())))


def reset_rate_limit_state() -> None:
    """Clear in-memory cooldowns (for tests)."""
    global _create_cooldown_until, _last_create_ts, _add_cooldown_until
    _create_cooldown_until = 0.0
    _last_create_ts = 0.0
    _add_cooldown_until = 0.0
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

    # Avoid repeating the bot username inside the URL prefix (it's already in _by_<bot_username>)
    raw = label.lower()
    if bot_username:
        raw = re.sub(rf"@?{re.escape(bot_username.lower())}", "", raw)
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", raw)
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

    By default shows `Created in 👉🏻 @bot_username` so the bot username is never truncated
    in Telegram's "Sets of used emoji" popup; pass `allow_empty=True` with empty `suffix`
    for users spending a referral No-Watermark credit (or `• @channel` for custom branding).
    """
    title = " ".join(label.replace("|", " ").split()).strip() or "Emoji Title"
    if not allow_empty and not suffix.strip() and bot_username:
        return f"Created in 👉🏻 @{bot_username}"[:64]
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
    max_retries: int = 3,
    *,
    phase: str = "read",
    max_auto_wait: int = _MAX_AUTO_WAIT_SEC,
) -> object:
    global _create_cooldown_until, _add_cooldown_until
    last_wait = max_auto_wait
    for attempt in range(max_retries):
        if phase == "add":
            while True:
                add_rem = get_add_cooldown_remaining()
                if add_rem <= 0:
                    break
                if add_rem > max_auto_wait:
                    raise PackRateLimitError(add_rem, "add")
                if on_flood:
                    await on_flood(add_rem)
                await asyncio.sleep(add_rem)
        try:
            return await coro_factory()
        except TelegramRetryAfter as exc:
            wait = max(1, int(exc.retry_after) + 1)
            last_wait = wait
            now = time.monotonic()
            if phase == "create":
                _create_cooldown_until = max(_create_cooldown_until, now + wait)
            elif phase == "add":
                _add_cooldown_until = max(_add_cooldown_until, now + wait)
            logger.warning(
                "Telegram FloodWait %ds (phase=%s attempt %d/%d)",
                wait,
                phase,
                attempt + 1,
                max_retries,
            )
            # Fail fast on long cooldowns so we NEVER hang 25 minutes or trigger cascading 300s bans!
            if wait > max_auto_wait or attempt == max_retries - 1:
                raise PackRateLimitError(wait, phase) from exc
            if on_flood:
                await on_flood(wait)
            await asyncio.sleep(wait)
    raise PackRateLimitError(last_wait, phase)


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
    on_created: Callable[[str], None] | None = None,
) -> tuple[str, int, list[CustomEmojiInfo]]:
    """Create a Telegram custom_emoji or regular sticker set, upload all tiles, and confirm via getStickerSet."""
    global _last_create_ts
    if not tiles:
        raise ValueError("Cannot create an empty emoji/sticker pack.")
    max_cap = 120 if sticker_type == "regular" else TELEGRAM_MAX_PACK_SIZE
    if len(tiles) > max_cap:
        tiles = tiles[:max_cap]

    # Fast-reject before waiting on lock if bot-wide create cooldown is long
    pre_rem = get_create_cooldown_remaining()
    if pre_rem > _MAX_AUTO_WAIT_SEC:
        raise PackRateLimitError(pre_rem, "create")

    short_name = build_pack_short_name(title, bot_username)
    first_batch = [_to_input_sticker(t) for t in tiles[:TELEGRAM_INITIAL_BATCH]]

    # Serialize createNewStickerSet calls FIFO with gentle spacing so concurrent users never collide!
    async with _create_pack_lock:
        rem = get_create_cooldown_remaining()
        if rem > _MAX_AUTO_WAIT_SEC:
            raise PackRateLimitError(rem, "create")
        if rem > 0:
            if on_flood:
                await on_flood(rem)
            await asyncio.sleep(rem)
        if _last_create_ts > 0:
            gap = _MIN_CREATE_GAP_SEC - (time.monotonic() - _last_create_ts)
            if gap > 0:
                await asyncio.sleep(gap)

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
            max_retries=2,
            phase="create",
        )
        if not created:
            raise RuntimeError("Telegram did not confirm createNewStickerSet success.")
        _last_create_ts = time.monotonic()

    if on_created:
        on_created(short_name)

    uploaded = len(first_batch)
    if on_progress:
        await on_progress(uploaded, len(tiles))

    for tile in tiles[TELEGRAM_INITIAL_BATCH:]:
        if _ADD_TILE_GAP_SEC > 0:
            await asyncio.sleep(_ADD_TILE_GAP_SEC)
        sticker = _to_input_sticker(tile)
        try:
            ok = await _retry_on_flood(
                lambda s=sticker: bot.add_sticker_to_set(
                    user_id=user_id,
                    name=short_name,
                    sticker=s,
                ),
                on_flood=on_flood,
                max_retries=2,
                phase="add",
            )
        except PackRateLimitError as exc:
            raise PackRateLimitError(exc.retry_after, exc.phase, short_name=short_name, uploaded=uploaded) from exc
        if not ok:
            raise RuntimeError(f"Telegram rejected item #{uploaded + 1} during addStickerToSet.")
        uploaded += 1
        if on_progress and (uploaded % 5 == 0 or uploaded == len(tiles)):
            await on_progress(uploaded, len(tiles))

    # Confirm after upload succeeded without losing the created pack if the read briefly fails.
    # Return [] rather than placeholder items with empty IDs so callers don't cache bogus entries.
    if sticker_type == "custom_emoji":
        try:
            confirmed = await fetch_custom_emoji_pack(bot, short_name)
            return confirmed.short_name, len(confirmed.items), confirmed.items
        except Exception as exc:
            logger.warning("Post-upload confirmation failed for %s (keeping pack record): %s", short_name, exc)
            return short_name, uploaded, []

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
    sticker_type: str = "custom_emoji",
) -> tuple[int, int, bool, list[CustomEmojiInfo]]:
    """
    Append tiles to an existing custom emoji or regular sticker pack and confirm via getStickerSet.
    Returns (added_count, confirmed_total_count, pack_full_or_missing, all_confirmed_items).
    """
    add_rem = get_add_cooldown_remaining()
    if add_rem > _MAX_AUTO_WAIT_SEC:
        raise PackRateLimitError(add_rem, "add")

    max_cap = 120 if sticker_type == "regular" else TELEGRAM_MAX_PACK_SIZE
    try:
        ss = await _retry_on_flood(lambda: bot.get_sticker_set(short_name), on_flood=on_flood, max_retries=2, phase="read")
    except TelegramBadRequest:
        return 0, 0, True, []

    current_count = len(ss.stickers)
    remaining = max_cap - current_count
    if remaining < len(tiles):
        return 0, current_count, True, []

    added = 0
    for tile in tiles:
        if _ADD_TILE_GAP_SEC > 0 and added > 0:
            await asyncio.sleep(_ADD_TILE_GAP_SEC)
        sticker = _to_input_sticker(tile)
        try:
            await _retry_on_flood(
                lambda s=sticker: bot.add_sticker_to_set(
                    user_id=user_id,
                    name=short_name,
                    sticker=s,
                ),
                on_flood=on_flood,
                max_retries=2,
                phase="add",
            )
        except PackRateLimitError as exc:
            raise PackRateLimitError(exc.retry_after, exc.phase, short_name=short_name, uploaded=added) from exc
        added += 1
        if on_progress and (added % 5 == 0 or added == len(tiles)):
            await on_progress(added, len(tiles))

    if sticker_type == "custom_emoji":
        try:
            confirmed = await fetch_custom_emoji_pack(bot, short_name)
            return added, len(confirmed.items), False, confirmed.items
        except Exception as exc:
            logger.warning("Post-append confirmation failed for %s (keeping updated count): %s", short_name, exc)
            return added, current_count + added, False, []

    try:
        ss2 = await _retry_on_flood(lambda: bot.get_sticker_set(short_name), max_retries=2, phase="read")
        items = [
            CustomEmojiInfo(
                custom_emoji_id="",
                file_id=str(getattr(st, "file_id", "")),
                file_unique_id=str(getattr(st, "file_unique_id", "")),
                emoji=str(getattr(st, "emoji", None) or "💎"),
                sticker_format=_sticker_format_of(st),
                needs_repainting=False,
                source_pack=ss2.name,
            )
            for st in (getattr(ss2, "stickers", []) or [])
        ]
        return added, len(items), False, items
    except Exception as exc:
        logger.warning("Post-append sticker confirmation failed for %s: %s", short_name, exc)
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
    on_created: Callable[[str], None] | None = None,
) -> MergeReport:
    """
    Merge 2+ existing Telegram custom_emoji packs into a new custom emoji pack.

    Preserves exact original artwork bytes (.tgs / .webm / .webp / .png) and fallback emojis.
    Note: Telegram's Bot API mints NEW custom_emoji_id values inside a new pack;
    original source_emoji_ids remain valid in their untouched source packs and are returned in the report.
    """
    if len(source_short_names) < 2:
        raise ValueError("Select or provide at least 2 custom emoji packs to merge.")

    pre_rem = get_create_cooldown_remaining()
    if pre_rem > _MAX_AUTO_WAIT_SEC:
        raise PackRateLimitError(pre_rem, "create")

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
        on_created=on_created,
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
