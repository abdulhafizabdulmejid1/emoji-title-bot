from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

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
    source: str = "created"           # "created" | "imported" | "merged"
    needs_repainting: bool = False
    emoji_items: list[dict[str, Any]] = field(default_factory=list)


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
                default_color TEXT NOT NULL DEFAULT 'diamond',
                default_font TEXT NOT NULL DEFAULT 'impact',
                default_fmt TEXT NOT NULL DEFAULT 'tgs',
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
                source TEXT NOT NULL DEFAULT 'created',
                needs_repainting INTEGER NOT NULL DEFAULT 0,
                emoji_items_json TEXT,
                created_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            );

            CREATE INDEX IF NOT EXISTS idx_packs_user ON packs (user_id, created_at DESC);
            """
        )
        cur = await self._conn.execute("PRAGMA table_info(packs)")
        cols = {row["name"] for row in await cur.fetchall()}
        if "source" not in cols:
            await self._conn.execute("ALTER TABLE packs ADD COLUMN source TEXT NOT NULL DEFAULT 'created'")
        if "needs_repainting" not in cols:
            await self._conn.execute("ALTER TABLE packs ADD COLUMN needs_repainting INTEGER NOT NULL DEFAULT 0")
        if "emoji_items_json" not in cols:
            await self._conn.execute("ALTER TABLE packs ADD COLUMN emoji_items_json TEXT")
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

    @staticmethod
    def _row_to_pack(r: aiosqlite.Row) -> PackRecord:
        items_raw = r["emoji_items_json"] if "emoji_items_json" in r.keys() else None
        try:
            items = json.loads(items_raw) if items_raw else []
        except json.JSONDecodeError:
            items = []
        return PackRecord(
            id=r["id"],
            user_id=r["user_id"],
            short_name=r["short_name"],
            title=r["title"],
            sticker_format=r["sticker_format"],
            emoji_count=r["emoji_count"],
            created_at=r["created_at"],
            source=r["source"] if "source" in r.keys() else "created",
            needs_repainting=bool(r["needs_repainting"]) if "needs_repainting" in r.keys() else False,
            emoji_items=items if isinstance(items, list) else [],
        )

    async def ensure_user(self, user_id: int) -> UserPrefs:
        now = int(time.time())
        await self.conn.execute(
            "INSERT OR IGNORE INTO users (user_id, lang, created_at) VALUES (?, ?, ?)",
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
        await self.conn.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))
        await self.conn.commit()

    async def set_pending_action(self, user_id: int, action: str | None) -> None:
        await self.ensure_user(user_id)
        await self.conn.execute("UPDATE users SET pending_action = ? WHERE user_id = ?", (action, user_id))
        await self.conn.commit()

    async def get_pending_action(self, user_id: int) -> str | None:
        await self.ensure_user(user_id)
        cur = await self.conn.execute("SELECT pending_action FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        return row["pending_action"] if row else None

    async def save_draft(self, user_id: int, opts: RenderOptions) -> None:
        await self.ensure_user(user_id)
        payload = json.dumps(opts.__dict__, ensure_ascii=False)
        await self.conn.execute("UPDATE users SET draft_json = ? WHERE user_id = ?", (payload, user_id))
        await self.conn.commit()

    async def get_draft(self, user_id: int) -> RenderOptions | None:
        await self.ensure_user(user_id)
        cur = await self.conn.execute("SELECT draft_json FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if not row or not row["draft_json"]:
            return None
        data = json.loads(row["draft_json"])
        valid = set(RenderOptions.__dataclass_fields__.keys())
        return RenderOptions(**{k: v for k, v in data.items() if k in valid})

    async def record_pack(
        self,
        user_id: int,
        short_name: str,
        title: str,
        sticker_format: str,
        emoji_count: int,
        source: str = "created",
        needs_repainting: bool = False,
        emoji_items: list[dict[str, Any]] | None = None,
    ) -> None:
        await self.ensure_user(user_id)
        items_json = json.dumps(emoji_items or [], ensure_ascii=False)
        await self.conn.execute(
            """
            INSERT INTO packs (user_id, short_name, title, sticker_format, emoji_count, source, needs_repainting, emoji_items_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(short_name) DO UPDATE SET
                user_id = excluded.user_id,
                emoji_count = excluded.emoji_count,
                title = excluded.title,
                sticker_format = excluded.sticker_format,
                source = excluded.source,
                needs_repainting = excluded.needs_repainting,
                emoji_items_json = excluded.emoji_items_json
            """,
            (
                user_id,
                short_name,
                title,
                sticker_format,
                emoji_count,
                source,
                1 if needs_repainting else 0,
                items_json,
                int(time.time()),
            ),
        )
        await self.conn.commit()

    async def update_pack_count(
        self,
        short_name: str,
        emoji_count: int,
        emoji_items: list[dict[str, Any]] | None = None,
    ) -> None:
        if emoji_items is not None:
            await self.conn.execute(
                "UPDATE packs SET emoji_count = ?, emoji_items_json = ? WHERE short_name = ?",
                (emoji_count, json.dumps(emoji_items, ensure_ascii=False), short_name),
            )
        else:
            await self.conn.execute(
                "UPDATE packs SET emoji_count = ? WHERE short_name = ?",
                (emoji_count, short_name),
            )
        await self.conn.commit()

    async def list_packs(self, user_id: int, limit: int = 30) -> list[PackRecord]:
        cur = await self.conn.execute(
            "SELECT * FROM packs WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        )
        return [self._row_to_pack(r) for r in await cur.fetchall()]

    async def get_pack_by_id(self, user_id: int, pack_id: int) -> PackRecord | None:
        cur = await self.conn.execute("SELECT * FROM packs WHERE id = ? AND user_id = ?", (pack_id, user_id))
        r = await cur.fetchone()
        return self._row_to_pack(r) if r else None

    async def get_pack_by_short_name(self, user_id: int, short_name: str) -> PackRecord | None:
        cur = await self.conn.execute(
            "SELECT * FROM packs WHERE short_name = ? AND user_id = ?",
            (short_name, user_id),
        )
        r = await cur.fetchone()
        return self._row_to_pack(r) if r else None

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
