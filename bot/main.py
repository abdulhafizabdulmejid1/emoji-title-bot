from __future__ import annotations

import asyncio
import html
import logging

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from .config import load_settings
from .db import create_database
from .fonts import FontManager
from .handlers import build_router
from .renderer import EmojiRenderer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


async def _start_health_server(port: int, bot_info: dict[str, str]) -> web.AppRunner:
    app = web.Application()

    async def index(_request: web.Request) -> web.Response:
        username = bot_info.get("username") or "starting"
        safe_username = html.escape(username)
        link_html = (
            f"<p><a href='https://t.me/{safe_username}'>Open @{safe_username} on Telegram →</a></p>"
            if username != "starting"
            else "<p>Connecting to Telegram…</p>"
        )
        html_page = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>EmojiTitle Studio Bot</title>"
            "<style>body{margin:0;min-height:100vh;display:grid;place-items:center;"
            "background:#0b0f19;color:#f8fafc;font-family:system-ui,sans-serif}"
            ".card{padding:28px 34px;border-radius:16px;background:#111827;"
            "border:1px solid #10b98155;text-align:center;max-width:420px}"
            "a{color:#34d399;text-decoration:none;font-weight:600}</style></head>"
            f"<body><div class='card'><h2>✨ EmojiTitle Studio Bot</h2>"
            f"<p>Status: <b style='color:#34d399'>Online</b></p>"
            f"{link_html}"
            "</div></body></html>"
        )
        return web.Response(text=html_page, content_type="text/html")

    async def health(_request: web.Request) -> web.Response:
        from .mp4_preview import MP4_AVAILABLE

        return web.json_response(
            {
                "ok": True,
                "service": "emoji-title-bot",
                "bot": bot_info.get("username") or "starting",
                "db": bot_info.get("db") or "sqlite",
                "mp4_preview": MP4_AVAILABLE,
            }
        )

    app.router.add_get("/", index)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info("Health server listening on port %d", port)
    return runner


async def run_bot() -> None:
    settings = load_settings(require_token=True)
    db = create_database(
        settings.db_path,
        default_lang=settings.default_lang,
        supabase_url=settings.supabase_url,
        supabase_service_key=settings.supabase_service_key,
    )
    db_mode = getattr(db, "backend", "sqlite")
    bot_info: dict[str, str] = {"username": "starting", "db": db_mode}
    health_runner: web.AppRunner | None = None
    if settings.health_port > 0:
        health_runner = await _start_health_server(settings.health_port, bot_info)

    await db.connect()

    fonts = FontManager(settings.fonts_dir)
    await asyncio.to_thread(fonts.ensure_cloud_fonts)
    renderer = EmojiRenderer(fonts, max_tiles_banner=settings.max_tiles_banner)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    me = None
    for attempt in range(1, 7):
        try:
            me = await bot.get_me()
            break
        except Exception as exc:
            wait = min(30, 2**attempt)
            logger.warning("get_me attempt %d failed (%s); retrying in %ds", attempt, exc, wait)
            await asyncio.sleep(wait)
    if me is None:
        raise RuntimeError("Could not connect to Telegram API after 6 attempts.")

    bot_username = me.username or "EmojiTitleBot"
    bot_info["username"] = bot_username
    logger.info("Starting @%s (%s) — free & unlimited mode", bot_username, me.full_name)

    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Start bot & choose language"),
                BotCommand(command="create", description="Create custom emoji"),
                BotCommand(command="templates", description="1-tap ready templates"),
                BotCommand(command="invite", description="Invite friends & unlock VIP"),
                BotCommand(command="import", description="Import emoji pack"),
                BotCommand(command="merge", description="Merge emoji packs"),
                BotCommand(command="my_emoji", description="My packs & IDs"),
                BotCommand(command="support", description="AI Support"),
                BotCommand(command="settings", description="Language & settings"),
                BotCommand(command="help", description="How to use"),
            ]
        )
    except Exception as exc:
        logger.warning("set_my_commands warning (continuing): %s", exc)

    admin_bot: Bot | None = None
    admin_dp: Dispatcher | None = None
    if settings.admin_bot_token:
        from .admin_bot import build_admin_router

        admin_bot = Bot(
            token=settings.admin_bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        admin_dp = Dispatcher()
        admin_dp.include_router(build_admin_router(db, bot, settings, bot_username))
        adm_me = None
        for attempt in range(1, 7):
            try:
                adm_me = await admin_bot.get_me()
                break
            except Exception as exc:
                wait = min(20, 2**attempt)
                logger.warning("Admin bot get_me attempt %d failed (%s); retrying in %ds", attempt, exc, wait)
                await asyncio.sleep(wait)
        if adm_me is not None:
            logger.info("Admin panel bot ready: @%s (id=%d)", adm_me.username, adm_me.id)
            try:
                await admin_bot.delete_webhook(drop_pending_updates=True)
            except Exception as exc:
                logger.warning("Admin bot delete_webhook warning: %s", exc)
        else:
            logger.warning("Admin bot unavailable after retries (continuing with main bot only)")
            await admin_bot.session.close()
            admin_bot = None
            admin_dp = None

    dp = Dispatcher()
    dp.include_router(build_router(db, renderer, settings, bot_username, admin_bot=admin_bot))

    try:
        try:
            await bot.delete_webhook(drop_pending_updates=True)
        except Exception as exc:
            logger.warning("delete_webhook warning (continuing): %s", exc)
        if admin_dp is not None and admin_bot is not None:
            async def _run_both() -> None:
                adm_task = asyncio.create_task(admin_dp.start_polling(admin_bot, handle_signals=False))
                try:
                    await dp.start_polling(bot, handle_signals=True)
                finally:
                    try:
                        await admin_dp.stop_polling()
                    except Exception:
                        pass
                    adm_task.cancel()
                    try:
                        await adm_task
                    except asyncio.CancelledError:
                        pass

            await _run_both()
        else:
            await dp.start_polling(bot)
    finally:
        if health_runner is not None:
            await health_runner.cleanup()
        if admin_bot is not None:
            await admin_bot.session.close()
        await db.close()
        await bot.session.close()


def main() -> None:
    try:
        asyncio.run(run_bot())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped cleanly.")


if __name__ == "__main__":
    main()
