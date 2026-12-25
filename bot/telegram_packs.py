from __future__ import annotations

import asyncio
import logging
import re
import secrets
from typing import Awaitable, Callable

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.types import BufferedInputFile, InputSticker

from .renderer import RenderedEmoji

logger = logging.getLogger(__name__)

TELEGRAM_MAX_PACK_SIZE = 200
TELEGRAM_INITIAL_BATCH = 50


def build_pack_short_name(label: str, bot_username: str) -> str:
    """Build a valid Telegram custom emoji pack short name ending with _by_<bot_username>."""
    suffix = f"_by_{bot_username}"
    max_prefix = max(4, 64 - len(suffix))

    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", label.lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"et_{cleaned}" if cleaned else "et"

    rand = secrets.token_hex(3)  # 6 hex chars
    base_max = max(1, max_prefix - len(rand) - 1)
    base = cleaned[:base_max].rstrip("_")
    if not base or not base[0].isalpha():
        base = "et"

    name = f"{base}_{rand}{suffix}"
    name = re.sub(r"_+", "_", name)
    if len(name) > 64:
        name = f"et_{rand}{suffix}"
    return name


def build_pack_title(label: str, suffix: str = "") -> str:
    title = " ".join(label.replace("|", " ").split()).strip() or "Emoji Title"
    if suffix:
        joined = f"{title} {suffix}".strip()
        if len(joined) <= 64:
            return joined
    return title[:64]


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
        format="video" if tile.is_video else "static",
        emoji_list=[tile.alt or "✨"],
    )


async def upload_new_emoji_pack(
    bot: Bot,
    user_id: int,
    bot_username: str,
    title: str,
    tiles: list[RenderedEmoji],
    needs_repainting: bool = False,
    on_progress: Callable[[int, int], Awaitable[None]] | None = None,
    on_flood: Callable[[int], Awaitable[None]] | None = None,
) -> tuple[str, int]:
    """Create a Telegram custom emoji set and upload all tiles (handles >50 overflow & FloodWait)."""
    if not tiles:
        raise ValueError("Cannot create an empty emoji pack.")
    if len(tiles) > TELEGRAM_MAX_PACK_SIZE:
        tiles = tiles[:TELEGRAM_MAX_PACK_SIZE]

    short_name = build_pack_short_name(title, bot_username)
    first_batch = [_to_input_sticker(t) for t in tiles[:TELEGRAM_INITIAL_BATCH]]

    await _retry_on_flood(
        lambda: bot.create_new_sticker_set(
            user_id=user_id,
            name=short_name,
            title=title[:64],
            stickers=first_batch,
            sticker_type="custom_emoji",
            needs_repainting=True if needs_repainting else None,
        ),
        on_flood=on_flood,
    )
    uploaded = len(first_batch)
    if on_progress:
        await on_progress(uploaded, len(tiles))

    for tile in tiles[TELEGRAM_INITIAL_BATCH:]:
        sticker = _to_input_sticker(tile)
        await _retry_on_flood(
            lambda s=sticker: bot.add_sticker_to_set(
                user_id=user_id,
                name=short_name,
                sticker=s,
            ),
            on_flood=on_flood,
        )
        uploaded += 1
        if on_progress and (uploaded % 5 == 0 or uploaded == len(tiles)):
            await on_progress(uploaded, len(tiles))

    return short_name, uploaded


async def append_tiles_to_pack(
    bot: Bot,
    user_id: int,
    short_name: str,
    tiles: list[RenderedEmoji],
    on_progress: Callable[[int, int], Awaitable[None]] | None = None,
    on_flood: Callable[[int], Awaitable[None]] | None = None,
) -> tuple[int, int, bool]:
    """
    Append tiles to an existing custom emoji pack.
    Returns (added_count, new_total_count, pack_full_or_missing).
    """
    try:
        ss = await bot.get_sticker_set(short_name)
    except TelegramBadRequest:
        return 0, 0, True

    current_count = len(ss.stickers)
    remaining = TELEGRAM_MAX_PACK_SIZE - current_count
    if remaining < len(tiles):
        return 0, current_count, True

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

    return added, current_count + added, False


async def delete_telegram_pack(bot: Bot, short_name: str) -> bool:
    try:
        return bool(await bot.delete_sticker_set(short_name))
    except TelegramBadRequest as exc:
        logger.warning("Failed deleting Telegram pack %s: %s", short_name, exc)
        return False
