"""Separate Admin Control Panel Bot (runs alongside main bot in the same lightweight loop).

Features:
- Strict admin_ids guard (only owner IDs allowed).
- Live Supabase stats + per-language breakdown (🇪🇹 AM, 🇸🇦 AR, 🇨🇳 ZH…).
- Top Referrers leaderboard & reward tiers.
- Broadcast announcements to all users (optional natural AI auto-translation per user language!).
- Receives instant 🚨 escalated AI Support alerts whenever the main bot flags a serious issue.
"""
from __future__ import annotations

import asyncio
import html
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from .config import Settings
from .db import Database
from .languages import LANG_META, lang_label
from .support_ai import translate_text_ai
from .templates import referral_badge

logger = logging.getLogger(__name__)


def _admin_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Stats & Languages", callback_data="adm:stats"),
                InlineKeyboardButton(text="🏆 Top Referrers", callback_data="adm:refs"),
            ],
            [
                InlineKeyboardButton(text="📢 Broadcast (Original)", callback_data="adm:bc:raw"),
                InlineKeyboardButton(text="🌍 Broadcast (AI Translate)", callback_data="adm:bc:ai"),
            ],
        ]
    )


def _back_admin_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Admin Menu", callback_data="adm:menu")]]
    )


def _is_admin(settings: Settings, uid: int) -> bool:
    return bool(settings.admin_ids) and uid in settings.admin_ids


async def forward_escalation_to_admins(
    admin_bot: Bot | None,
    db: Database,
    settings: Settings,
    *,
    user_id: int,
    username: str,
    full_name: str,
    lang: str,
    user_message: str,
    ai_reply: str,
) -> None:
    """Push a clean alert card to every admin via the Admin Bot when AI Support escalates."""
    if admin_bot is None:
        return
    targets = set(settings.admin_ids)
    try:
        targets.update(await db.get_admin_chat_ids())
    except Exception:
        pass
    if not targets:
        return

    uname = f"@{html.escape(username)}" if username else "—"
    alert = (
        "🚨 <b>AI Support Escalation</b>\n\n"
        f"👤 User: <b>{html.escape(full_name or 'Unknown')}</b> ({uname})\n"
        f"🆔 ID: <code>{user_id}</code> | 🌐 Lang: <b>{lang_label(lang)}</b>\n\n"
        f"💬 <b>Message:</b>\n<blockquote>{html.escape(user_message[:900])}</blockquote>\n\n"
        f"🤖 <b>AI Reply:</b>\n<blockquote>{html.escape(ai_reply[:600])}</blockquote>"
    )
    for aid in targets:
        try:
            await admin_bot.send_message(aid, alert, parse_mode="HTML", disable_web_page_preview=True)
        except Exception as exc:
            logger.warning("Could not deliver escalation alert to admin %d: %s", aid, exc)


async def _format_stats_text(db: Database, main_bot_username: str) -> str:
    users, packs, emojis = await db.stats()
    breakdown = await db.lang_breakdown()
    top_refs = await db.top_referrers(limit=50)
    total_refs = sum(c for _, c in top_refs)

    lang_lines = "\n".join(
        f"• {lang_label(lg)}: <b>{cnt}</b>" for lg, cnt in breakdown
    ) or "• —"
    return (
        f"👑 <b>Admin Panel — @{html.escape(main_bot_username)}</b>\n\n"
        f"👥 Total Users: <b>{users}</b>\n"
        f"📦 Total Packs: <b>{packs}</b>\n"
        f"🧩 Total Emojis: <b>{emojis}</b>\n"
        f"🎁 Total Referrals: <b>{total_refs}</b>\n\n"
        f"<b>🌍 Users by Language:</b>\n{lang_lines}"
    )


def build_admin_router(
    db: Database,
    main_bot: Bot,
    settings: Settings,
    main_bot_username: str,
) -> Router:
    router = Router(name="admin_panel_bot")
    # admin_id -> "raw" | "ai"
    bc_state: dict[int, str] = {}

    async def guard(uid: int, reply_fn) -> bool:
        if not _is_admin(settings, uid):
            await reply_fn(f"⛔ Unauthorized.\nYour Telegram ID: <code>{uid}</code>")
            return False
        return True

    @router.message(CommandStart())
    @router.message(Command("admin"))
    async def cmd_admin(message: Message) -> None:
        if not message.from_user:
            return
        uid = message.from_user.id
        if not await guard(uid, lambda t: message.answer(t)):
            return
        bc_state.pop(uid, None)
        try:
            await db.add_admin_chat_id(uid)
        except Exception:
            pass
        txt = await _format_stats_text(db, main_bot_username)
        await message.answer(txt, reply_markup=_admin_menu_kb(), disable_web_page_preview=True)

    @router.callback_query(F.data == "adm:menu")
    async def cb_menu(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        bc_state.pop(callback.from_user.id, None)
        await callback.answer()
        txt = await _format_stats_text(db, main_bot_username)
        try:
            await callback.message.edit_text(txt, reply_markup=_admin_menu_kb(), disable_web_page_preview=True)
        except TelegramBadRequest:
            await callback.message.answer(txt, reply_markup=_admin_menu_kb(), disable_web_page_preview=True)

    @router.callback_query(F.data == "adm:stats")
    async def cb_stats(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        await callback.answer("🔄")
        txt = await _format_stats_text(db, main_bot_username)
        try:
            await callback.message.edit_text(txt, reply_markup=_admin_menu_kb(), disable_web_page_preview=True)
        except TelegramBadRequest:
            pass

    @router.callback_query(F.data == "adm:refs")
    async def cb_refs(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        await callback.answer()
        top = await db.top_referrers(limit=15)
        if not top:
            txt = "🏆 <b>Top Referrers</b>\n\n<i>No referrals recorded yet.</i>"
        else:
            lines = [
                f"{idx}. <code>{uid}</code> — <b>{cnt}</b> ({referral_badge(cnt, 'en')})"
                for idx, (uid, cnt) in enumerate(top, start=1)
            ]
            txt = "🏆 <b>Top Referrers</b>\n\n" + "\n".join(lines)
        try:
            await callback.message.edit_text(txt, reply_markup=_back_admin_kb())
        except TelegramBadRequest:
            await callback.message.answer(txt, reply_markup=_back_admin_kb())

    @router.callback_query(F.data.startswith("adm:bc:"))
    async def cb_bc_start(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        mode = callback.data.split(":")[2]
        bc_state[callback.from_user.id] = mode
        await callback.answer()
        mode_lbl = "🌍 AI Auto-Translate per User Language" if mode == "ai" else "📢 Original Text As-Is"
        await callback.message.answer(
            f"<b>Broadcast Mode:</b> {mode_lbl}\n\n"
            "Send the text message you want to broadcast to all users.\n"
            "<i>Send /cancel to abort.</i>",
            reply_markup=_back_admin_kb(),
        )

    @router.message(Command("cancel"))
    async def cmd_cancel(message: Message) -> None:
        if message.from_user:
            bc_state.pop(message.from_user.id, None)
        await message.answer("Cancelled.", reply_markup=_admin_menu_kb())

    @router.message(F.text & ~F.text.startswith("/"))
    async def on_bc_text(message: Message) -> None:
        if not message.from_user:
            return
        uid = message.from_user.id
        if not await guard(uid, lambda t: message.answer(t)):
            return
        mode = bc_state.pop(uid, None)
        if not mode:
            await message.answer("Use /admin to open the control panel.", reply_markup=_admin_menu_kb())
            return

        raw_text = (message.text or "").strip()
        if not raw_text:
            await message.answer("Empty message — cancelled.", reply_markup=_admin_menu_kb())
            return

        users = await db.list_all_users()
        status = await message.answer(f"⏳ Broadcasting to <b>{len(users)}</b> users ({mode})…")

        # Cache 1 AI translation per language so broadcasts stay fast & cheap!
        translations: dict[str, str] = {"en": raw_text}
        if mode == "ai" and settings.gemini_api_key:
            unique_langs = {lg for _, lg in users if lg not in translations}
            for lg in unique_langs:
                _, native_name = LANG_META.get(lg, ("", lg))
                translations[lg] = await translate_text_ai(settings.gemini_api_key, raw_text, native_name)

        sent = 0
        failed = 0
        for target_uid, lg in users:
            body = translations.get(lg, raw_text) if mode == "ai" else raw_text
            try:
                await main_bot.send_message(target_uid, body, parse_mode=None, disable_web_page_preview=False)
                sent += 1
            except TelegramRetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after) + 0.5)
                try:
                    await main_bot.send_message(target_uid, body, parse_mode=None, disable_web_page_preview=False)
                    sent += 1
                except Exception:
                    failed += 1
            except (TelegramForbiddenError, TelegramBadRequest):
                failed += 1
            except Exception as exc:
                logger.debug("Broadcast error to %d: %s", target_uid, exc)
                failed += 1
            await asyncio.sleep(0.05)  # ~20 msgs/sec, well under Telegram broadcast limits

        await status.edit_text(
            f"✅ <b>Broadcast Finished!</b>\n\n"
            f"📨 Delivered: <b>{sent}</b>\n"
            f"⚠️ Failed / Blocked: <b>{failed}</b>\n"
            f"🌍 Languages translated: <b>{len(translations) if mode == 'ai' else 0}</b>",
            reply_markup=_admin_menu_kb(),
        )

    return router
