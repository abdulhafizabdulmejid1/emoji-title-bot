from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_int_set(raw: str) -> frozenset[int]:
    out: set[int] = set()
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part.isdigit():
            out.add(int(part))
    return frozenset(out)


@dataclass(frozen=True)
class Settings:
    bot_token: str
    db_path: Path
    fonts_dir: Path
    default_lang: str
    max_text_len: int
    max_tiles_banner: int
    max_pack_size: int
    admin_ids: frozenset[int]
    allowed_user_ids: frozenset[int]
    health_port: int
    watermark_suffix: str
    supabase_url: str = ""
    supabase_service_key: str = ""
    gemini_api_key: str = ""
    admin_bot_token: str = ""


def load_settings(require_token: bool = True) -> Settings:
    token = os.getenv("BOT_TOKEN", "").strip()
    if require_token and not token:
        raise RuntimeError(
            "BOT_TOKEN is missing. Copy .env.example to .env and set your token from @BotFather."
        )

    db_raw = os.getenv("DB_PATH", str(BASE_DIR / "data" / "emoji_bot.db")).strip()
    db_path = Path(db_raw)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    fonts_dir = Path(os.getenv("FONTS_DIR", str(BASE_DIR / "fonts")).strip())
    if not fonts_dir.is_absolute():
        fonts_dir = BASE_DIR / fonts_dir

    from .languages import ALL_LANGS

    default_lang = os.getenv("DEFAULT_LANG", "en").strip().lower()
    if default_lang not in ALL_LANGS:
        default_lang = "en"

    health_port_raw = os.getenv("PORT", os.getenv("HEALTH_PORT", "0")).strip()
    health_port = int(health_port_raw) if health_port_raw.isdigit() else 0

    return Settings(
        bot_token=token,
        db_path=db_path,
        fonts_dir=fonts_dir,
        default_lang=default_lang,
        max_text_len=min(max(int(os.getenv("MAX_TEXT_LEN", "300")), 1), 500),
        max_tiles_banner=min(max(int(os.getenv("MAX_TILES_BANNER", "16")), 1), 20),
        max_pack_size=200,  # Telegram platform limit for custom_emoji packs
        admin_ids=_parse_int_set(os.getenv("ADMIN_IDS", "")),
        allowed_user_ids=_parse_int_set(os.getenv("ALLOWED_USER_IDS", "")),
        health_port=health_port,
        watermark_suffix=os.getenv("PACK_TITLE_SUFFIX", "").strip(),
        supabase_url=os.getenv("SUPABASE_URL", "").strip().rstrip("/"),
        supabase_service_key=(
            os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
            or os.getenv("SUPABASE_SECRET_KEY", "").strip()
        ),
        gemini_api_key=(
            os.getenv("GEMINI_API_KEY", "").strip()
            or os.getenv("SUPPORT_AI_KEY", "").strip()
        ),
        admin_bot_token=os.getenv("ADMIN_BOT_TOKEN", "").strip(),
    )
