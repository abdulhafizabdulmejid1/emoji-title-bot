"""Multilingual Gemini AI Support assistant for @text2emojiibot.

- Uses aiohttp directly (zero extra dependencies, 256 MiB RAM safe).
- Answers kindly in whatever language the user writes, using natural everyday phrasing.
- Suggests DMing @atomisterx ONLY for genuinely serious issues the bot cannot resolve.
"""
from __future__ import annotations

import logging
from collections import deque

import aiohttp

logger = logging.getLogger(__name__)

GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
ADMIN_HANDLE = "@atomisterx"
MAX_HISTORY_TURNS = 8  # user+model pairs per user kept in RAM

_history: dict[int, deque[dict[str, object]]] = {}


def clear_support_history(user_id: int) -> None:
    _history.pop(user_id, None)


def _system_prompt(bot_username: str) -> str:
    return (
        f"You are the friendly, warm, and super helpful Support Assistant for @{bot_username} "
        "(a free & unlimited Telegram custom emoji title and photo-to-sticker bot).\n\n"
        "LANGUAGE & TONE RULES:\n"
        "- Detect the exact language the user writes in and reply ONLY in that same language.\n"
        "- You fluently speak every language (Amharic, English, Arabic, Chinese, Afaan Oromoo, Tigrinya, "
        "French, Spanish, Russian, Portuguese, Hindi, Turkish, German, Italian, Persian, Indonesian, and any other).\n"
        "- Always use natural, everyday, conversational native words — NEVER stiff or literal translations.\n"
        "- Be kind, patient, clear, and concise (usually 1–4 short lines, easy to read in Telegram chat).\n"
        "- Reply in plain text (avoid raw HTML tags or messy markdown tables).\n\n"
        "KNOWLEDGE ABOUT THE BOT:\n"
        f"- @{bot_username} is 100% free and unlimited.\n"
        "- Text to Custom Emoji: Users just send any text (Amharic, English, numbers, symbols; up to 300 chars; "
        "use '|' or new line for 2 lines). Then they pick Font (with 5 custom Amharic fonts: Geez Futura, Nokia Bold, "
        "Habesha Stencil, Yeshuah, Benaiah + English fonts like Akira, Ink Free, Impact), Color (22 palettes including "
        "Diamond Ice #2C88CF-#57ABE7 + custom Hex), Shape/Style (18 styles: Pill, Rounded, Square, Ticket, Ribbon, "
        "Chat Bubble, Shield, 3D Banner, Stitched, Split Accent, Double Frame, Double Outline, Neon Glow, 3D Block, "
        "Luxury Frame, Glass Badge, Text Only, Adaptive), and Animation (14 options including ultra-gentle low-movement "
        "ones: Soft Breathe, Soft Glow, Gentle Drift, Mirror Sheen, Silk Fade, Feather Tilt, Calm Sway, plus Shimmer, "
        "Wave, Pulse, Color Cycle, Pop, Glitch, None).\n"
        "- Preview plays automatically as a fast smooth animation. Tapping Create builds a real Telegram custom emoji pack "
        "with a working t.me/addemoji/ link.\n"
        "- Photo to Sticker / Emoji Studio: Users send any photo/image and style it with 12 shapes (Die-Cut, Diamond Glow, "
        "Circle, Squircle, Hexagon, Stamp Tag, Double Ring, Neon Card, Polaroid, Glass, Frame, Clean Fit), 14 borders, "
        "11 filters, 12 live animations, Background Remove, Shadow toggle, Caption overlay (English/Amharic), Grid Split "
        "(2×1 up to 3×3), and export as 512px Sticker or 100px Custom Emoji.\n"
        "- Pack Management: Import existing packs via t.me/addemoji/ link (/import), merge 2+ packs (/merge or /join), "
        "view/copy custom_emoji_ids & delete packs (/my_emoji), change language & defaults (/settings).\n"
        "- Note on Telegram Premium: Telegram generally requires Premium to SEND custom emoji in regular chats/channels, "
        "but everyone (free or Premium) can VIEW them, and Sticker packs work for everyone without Premium.\n"
        "- Automatic message effects (❤️ on start, 🎉 on pack creation/merge, 🔥 on import) burst on private messages.\n"
        "- Do NOT invent features we don't have (no icons search library, no /dice, no inline mode, no /effect command).\n\n"
        "STRICT ESCALATION RULE (VERY IMPORTANT):\n"
        f"- Suggest DMing the human owner {ADMIN_HANDLE} ONLY if the user has a genuinely SERIOUS issue you truly "
        "cannot solve yourself — for example: repeated server crash/critical bug that persists, security/privacy/scam/abuse "
        "report, bot completely down, account ban/restriction problem, serious legal/copyright issue, partnership/business "
        "request, or if the user specifically insists on talking to a human admin/owner.\n"
        f"- If the question is normal, casual, a greeting, a how-to question, about Telegram Premium, fonts, colors, "
        f"styles, stickers, packs, or anything minor you can answer yourself: NEVER mention {ADMIN_HANDLE} and NEVER "
        "suggest DMing anyone. Not even 'if you still need help contact...'. Just answer kindly and completely!"
    )


async def ask_support_ai(
    api_key: str,
    user_id: int,
    user_text: str,
    bot_username: str,
    user_lang: str = "en",
) -> str:
    """Send a user's support message to Gemini and return a kind, natural reply."""
    if not api_key:
        if user_lang == "am":
            return (
                "ሰላም! የድጋፍ AI አገልግሎቱ ለጊዜው አልተገናኘም። "
                f"አስቸኳይ ወይም ከባድ ችግር ካለዎት እባክዎ {ADMIN_HANDLE} ን ያነጋግሩ።"
            )
        return (
            "Hi! The AI support helper is temporarily offline. "
            f"If it's urgent or a serious issue, please reach out to {ADMIN_HANDLE}."
        )

    hist = _history.setdefault(user_id, deque(maxlen=MAX_HISTORY_TURNS * 2))
    contents: list[dict[str, object]] = list(hist)
    contents.append({"role": "user", "parts": [{"text": user_text[:1500]}]})

    payload = {
        "system_instruction": {"parts": [{"text": _system_prompt(bot_username)}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.65,
            "maxOutputTokens": 450,
        },
    }

    try:
        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                f"{GEMINI_URL}?key={api_key}",
                json=payload,
                headers={"Content-Type": "application/json"},
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status != 200:
                    err_msg = str((data or {}).get("error", {}).get("message", ""))[:180]
                    logger.warning("Support AI HTTP %d: %s", resp.status, err_msg)
                    raise RuntimeError(f"AI HTTP {resp.status}")

        candidates = (data or {}).get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        reply = "".join(str(p.get("text") or "") for p in parts).strip()
        if not reply:
            raise RuntimeError("Empty AI response")

        hist.append({"role": "user", "parts": [{"text": user_text[:1500]}]})
        hist.append({"role": "model", "parts": [{"text": reply[:1800]}]})
        return reply
    except Exception as exc:
        logger.warning("Support AI call failed for user %d: %s", user_id, exc)
        if user_lang == "am":
            return (
                "ይቅርታ፣ አሁን መልስ ማዘጋጀት አልቻልኩም — ትንሽ ቆይተው እንደገና ይሞክሩ። "
                "ቀላል ጥያቄ ከሆነ እባክዎ /help ይመልከቱ።"
            )
        return (
            "Sorry, I couldn't process that right now — please try again in a moment. "
            "For quick instructions, you can also check /help."
        )


async def translate_text_ai(api_key: str, text: str, target_lang_name: str) -> str:
    """Naturally translate a broadcast message into target_lang_name via Gemini (fallback: original)."""
    if not api_key or not text.strip():
        return text
    prompt = (
        f"Translate the following Telegram announcement naturally into everyday {target_lang_name}. "
        "Keep emojis, @usernames, /commands, and links exact. Output ONLY the translated message.\n\n"
        f"{text[:1800]}"
    )
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 600},
    }
    try:
        timeout = aiohttp.ClientTimeout(total=18)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                f"{GEMINI_URL}?key={api_key}",
                json=payload,
                headers={"Content-Type": "application/json"},
            ) as resp:
                if resp.status != 200:
                    return text
                data = await resp.json(content_type=None)
        candidates = (data or {}).get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        out = "".join(str(p.get("text") or "") for p in parts).strip()
        return out or text
    except Exception as exc:
        logger.warning("Broadcast translate failed (%s): %s", target_lang_name, exc)
        return text

