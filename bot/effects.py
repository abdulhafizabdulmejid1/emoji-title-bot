"""Telegram free Message Effects (`message_effect_id`) & Animated Dice helpers."""
from __future__ import annotations

import logging

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Message

logger = logging.getLogger(__name__)

# Official free Telegram Bot API message_effect_id values (no Premium required in private chats)
EFFECT_HEART = "5044134455711629726"        # ❤️
EFFECT_CONFETTI = "5046509860389126442"     # 🎉
EFFECT_THUMBS_UP = "5107584321108051014"    # 👍
EFFECT_THUMBS_DOWN = "5104858069142078462"  # 👎
EFFECT_FIRE = "5104841245755180586"         # 🔥
EFFECT_POOP = "5046589136895476101"         # 💩

DICE_GAMES: dict[str, tuple[str, str, str]] = {
    "dice": ("🎲", "Dice", "ዳይስ"),
    "dart": ("🎯", "Darts", "ዳርት"),
    "slot": ("🎰", "Slot", "ስሎት"),
    "football": ("⚽", "Football", "እግር ኳስ"),
    "bowling": ("🎳", "Bowling", "ቦውሊንግ"),
    "basketball": ("🏀", "Basketball", "ቅርጫት ኳስ"),
}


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
            return await target_message.answer(
                text,
                reply_markup=reply_markup,
                disable_web_page_preview=disable_web_page_preview,
                message_effect_id=effect_id,
            )
        except TelegramBadRequest as exc:
            logger.debug("message_effect_id fallback (%s): %s", effect_id, exc)
    return await target_message.answer(
        text,
        reply_markup=reply_markup,
        disable_web_page_preview=disable_web_page_preview,
    )
