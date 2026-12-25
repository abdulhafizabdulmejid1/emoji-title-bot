from __future__ import annotations

import asyncio
import logging

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from .config import load_settings
from .db import Database
from .fonts import FontManager
from .handlers import build_router
from .renderer import EmojiRenderer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


async def _start_health_server(port: int) -> web.AppRunner:
    app = web.Application()

    async def health(_request: web.Request) -> web.Response:
        return web.json_response({"ok": True, "service": "emoji-title-bot"})

    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info("Health server listening on port %d", port)
    return runner


async def run_bot() -> None:
    settings = load_settings(require_token=True)
    db = Database(settings.db_path, default_lang=settings.default_lang)
    await db.connect()

    fonts = FontManager(settings.fonts_dir)
    await asyncio.to_thread(fonts.ensure_cloud_fonts)
    renderer = EmojiRenderer(fonts, max_tiles_banner=settings.max_tiles_banner)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    me = await bot.get_me()
    bot_username = me.username or "EmojiTitleBot"
    logger.info("Starting @%s (%s) — free & unlimited mode", bot_username, me.full_name)

    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Main menu / ዋና ማውጫ"),
            BotCommand(command="create", description="Create emoji banner / ኢሞጂ ፍጠር"),
            BotCommand(command="my_emoji", description="My emoji packs / የኔ ፓኮች"),
            BotCommand(command="styles", description="Styles & colors / ቅጦች & ቀለሞች"),
            BotCommand(command="settings", description="Language & defaults / ቅንብሮች"),
            BotCommand(command="help", description="Usage guide / እርዳታ"),
        ]
    )

    dp = Dispatcher()
    dp.include_router(build_router(db, renderer, settings, bot_username))

    health_runner: web.AppRunner | None = None
    if settings.health_port > 0:
        health_runner = await _start_health_server(settings.health_port)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        if health_runner is not None:
            await health_runner.cleanup()
        await db.close()
        await bot.session.close()


def main() -> None:
    try:
        asyncio.run(run_bot())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped cleanly.")


if __name__ == "__main__":
    main()
