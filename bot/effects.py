"""Telegram free Message Effects (`message_effect_id`) helper."""
from __future__ import annotations

import asyncio
import logging

from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.types import Message

logger = logging.getLogger(__name__)

# Official free Telegram Bot API message_effect_id values (no Premium required in private chats)
EFFECT_HEART = "5159385139981059251"        # ❤️
EFFECT_CONFETTI = "5046509860389126442"     # 🎉
EFFECT_THUMBS_UP = "5107584321108051014"    # 👍
EFFECT_THUMBS_DOWN = "5104858069142078462"  # 👎
EFFECT_FIRE = "5104841245755180586"         # 🔥
EFFECT_POOP = "5046589136895476101"         # 💩

EFFECT_OPTIONS: dict[str, tuple[str, str]] = {
    "confetti": ("🎉", EFFECT_CONFETTI),
    "fire": ("🔥", EFFECT_FIRE),
    "heart": ("❤️", EFFECT_HEART),
    "like": ("👍", EFFECT_THUMBS_UP),
    "dislike": ("👎", EFFECT_THUMBS_DOWN),
    "poop": ("💩", EFFECT_POOP),
}


async def _answer_with_retry(
    target_message: Message,
    text: str,
    *,
    reply_markup=None,
    disable_web_page_preview: bool = True,
    message_effect_id: str | None = None,
) -> Message:
    kwargs = {
        "reply_markup": reply_markup,
        "disable_web_page_preview": disable_web_page_preview,
    }
    if message_effect_id:
        kwargs["message_effect_id"] = message_effect_id
    try:
        return await target_message.answer(text, **kwargs)
    except TelegramNetworkError as exc:
        logger.warning("sendMessage network error (%s); retrying once", exc)
        await asyncio.sleep(1.0)
        return await target_message.answer(text, **kwargs)


async def send_with_effect(
    target_message: Message,
    text: str,
    effect_id: str | None = None,
    reply_markup=None,
    disable_web_page_preview: bool = True,
) -> Message:
    """Send a message with a Telegram full-screen effect in private chats, with safe fallback.

    Note: `message_effect_id` only works on newly sent messages in private chats (not edit_text).
    """
    use_effect = bool(effect_id and target_message.chat and target_message.chat.type == "private")
    if use_effect:
        try:
            sent = await _answer_with_retry(
                target_message,
                text,
                reply_markup=reply_markup,
                disable_web_page_preview=disable_web_page_preview,
                message_effect_id=effect_id,
            )
            logger.info("Sent message with effect_id=%s chat_id=%s", effect_id, target_message.chat.id)
            return sent
        except TelegramBadRequest as exc:
            logger.warning("message_effect_id rejected (%s): %s", effect_id, exc)
    else:
        logger.info("Skipping effect_id=%s (chat_type=%s)", effect_id, target_message.chat.type if target_message.chat else None)
    return await _answer_with_retry(
        target_message,
        text,
        reply_markup=reply_markup,
        disable_web_page_preview=disable_web_page_preview,
    )
