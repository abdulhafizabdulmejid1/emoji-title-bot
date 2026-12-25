from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

import aiosqlite

from .presets import RenderOptions


@dataclass
class UserPrefs:
    user_id: int
    lang: str
    default_style: str
    default_color: str
    default_font: str
    default_fmt: str
    default_anim: str


@dataclass
class PackRecord:
    id: int
    user_id: int
    short_name: str
    title: str
    sticker_format: str
    emoji_count: int
    created_at: int


class Database:
    def __init__(self, path: Path, default_lang: str = "am") -> None:
        self.path = path
        self.default_lang = default_lang
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(str(self.path))
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                lang TEXT NOT NULL DEFAULT 'am',
                default_style TEXT NOT NULL DEFAULT 'pill',
                default_color TEXT NOT NULL DEFAULT 'emerald',
                default_font TEXT NOT NULL DEFAULT 'impact',
                default_fmt TEXT NOT NULL DEFAULT 'static',
                default_anim TEXT NOT NULL DEFAULT 'shimmer',
                draft_json TEXT,
                pending_action TEXT,
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS packs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                short_name TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                sticker_format TEXT NOT NULL,
                emoji_count INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            );

            CREATE INDEX IF NOT EXISTS idx_packs_user ON packs (user_id, created_at DESC);
            """
        )
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database not connected")
        return self._conn

    async def ensure_user(self, user_id: int) -> UserPrefs:
        now = int(time.time())
        await self.conn.execute(
            """
            INSERT OR IGNORE INTO users (user_id, lang, created_at)
            VALUES (?, ?, ?)
            """,
            (user_id, self.default_lang, now),
        )
        await self.conn.commit()
        cur = await self.conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        assert row is not None
        return UserPrefs(
            user_id=row["user_id"],
            lang=row["lang"],
            default_style=row["default_style"],
            default_color=row["default_color"],
            default_font=row["default_font"],
            default_fmt=row["default_fmt"],
            default_anim=row["default_anim"],
        )

    async def update_pref(self, user_id: int, field: str, value: str) -> None:
        allowed = {"lang", "default_style", "default_color", "default_font", "default_fmt", "default_anim"}
        if field not in allowed:
            raise ValueError(f"Disallowed preference field: {field}")
        await self.ensure_user(user_id)
        await self.conn.execute(
            f"UPDATE users SET {field} = ? WHERE user_id = ?",
            (value, user_id),
        )
        await self.conn.commit()

    async def set_pending_action(self, user_id: int, action: str | None) -> None:
        await self.ensure_user(user_id)
        await self.conn.execute(
            "UPDATE users SET pending_action = ? WHERE user_id = ?",
            (action, user_id),
        )
        await self.conn.commit()

    async def get_pending_action(self, user_id: int) -> str | None:
        await self.ensure_user(user_id)
        cur = await self.conn.execute("SELECT pending_action FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        return row["pending_action"] if row else None

    async def save_draft(self, user_id: int, opts: RenderOptions) -> None:
        await self.ensure_user(user_id)
        payload = json.dumps(opts.__dict__, ensure_ascii=False)
        await self.conn.execute(
            "UPDATE users SET draft_json = ? WHERE user_id = ?",
            (payload, user_id),
        )
        await self.conn.commit()

    async def get_draft(self, user_id: int) -> RenderOptions | None:
        await self.ensure_user(user_id)
        cur = await self.conn.execute("SELECT draft_json FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if not row or not row["draft_json"]:
            return None
        data = json.loads(row["draft_json"])
        valid = set(RenderOptions.__dataclass_fields__.keys())
        filtered = {k: v for k, v in data.items() if k in valid}
        return RenderOptions(**filtered)

    async def record_pack(
        self,
        user_id: int,
        short_name: str,
        title: str,
        sticker_format: str,
        emoji_count: int,
    ) -> None:
        await self.ensure_user(user_id)
        await self.conn.execute(
            """
            INSERT INTO packs (user_id, short_name, title, sticker_format, emoji_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(short_name) DO UPDATE SET
                emoji_count = excluded.emoji_count,
                title = excluded.title
            """,
            (user_id, short_name, title, sticker_format, emoji_count, int(time.time())),
        )
        await self.conn.commit()

    async def update_pack_count(self, short_name: str, emoji_count: int) -> None:
        await self.conn.execute(
            "UPDATE packs SET emoji_count = ? WHERE short_name = ?",
            (emoji_count, short_name),
        )
        await self.conn.commit()

    async def list_packs(self, user_id: int, limit: int = 20) -> list[PackRecord]:
        cur = await self.conn.execute(
            """
            SELECT * FROM packs
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        )
        rows = await cur.fetchall()
        return [
            PackRecord(
                id=r["id"],
                user_id=r["user_id"],
                short_name=r["short_name"],
                title=r["title"],
                sticker_format=r["sticker_format"],
                emoji_count=r["emoji_count"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    async def get_pack_by_id(self, user_id: int, pack_id: int) -> PackRecord | None:
        cur = await self.conn.execute(
            "SELECT * FROM packs WHERE id = ? AND user_id = ?",
            (pack_id, user_id),
        )
        r = await cur.fetchone()
        if not r:
            return None
        return PackRecord(
            id=r["id"],
            user_id=r["user_id"],
            short_name=r["short_name"],
            title=r["title"],
            sticker_format=r["sticker_format"],
            emoji_count=r["emoji_count"],
            created_at=r["created_at"],
        )

    async def get_pack_by_short_name(self, user_id: int, short_name: str) -> PackRecord | None:
        cur = await self.conn.execute(
            "SELECT * FROM packs WHERE short_name = ? AND user_id = ?",
            (short_name, user_id),
        )
        r = await cur.fetchone()
        if not r:
            return None
        return PackRecord(
            id=r["id"],
            user_id=r["user_id"],
            short_name=r["short_name"],
            title=r["title"],
            sticker_format=r["sticker_format"],
            emoji_count=r["emoji_count"],
            created_at=r["created_at"],
        )

    async def delete_pack(self, user_id: int, pack_id: int) -> PackRecord | None:
        pack = await self.get_pack_by_id(user_id, pack_id)
        if not pack:
            return None
        await self.conn.execute("DELETE FROM packs WHERE id = ? AND user_id = ?", (pack_id, user_id))
        await self.conn.commit()
        return pack

    async def stats(self) -> tuple[int, int, int]:
        c1 = await self.conn.execute("SELECT COUNT(*) FROM users")
        users = (await c1.fetchone())[0]
        c2 = await self.conn.execute("SELECT COUNT(*), COALESCE(SUM(emoji_count), 0) FROM packs")
        packs, emojis = await c2.fetchone()
        return int(users), int(packs), int(emojis)
