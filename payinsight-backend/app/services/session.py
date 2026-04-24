import json
from datetime import datetime, timezone
from typing import Any

import psycopg

from app.core.config import settings


class SessionService:
    def __init__(self) -> None:
        self._db_ready = False

    def init_db(self) -> None:
        with psycopg.connect(settings.postgres_dsn) as conn, conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '新对话',
                    messages JSONB NOT NULL DEFAULT '[]'::jsonb,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_user_updated
                    ON chat_sessions (user_id, updated_at DESC);
                """
            )
            conn.commit()
        self._db_ready = True

    def list(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        if not self._db_ready:
            return []
        with psycopg.connect(settings.postgres_dsn) as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, title, messages, created_at, updated_at
                FROM chat_sessions
                WHERE user_id = %s
                ORDER BY updated_at DESC
                LIMIT %s
                """,
                (user_id, limit),
            )
            return [
                {
                    "id": row[0],
                    "title": row[1],
                    "messages": row[2],
                    "createdAt": row[3].isoformat(),
                    "updatedAt": row[4].isoformat(),
                }
                for row in cur.fetchall()
            ]

    def get(self, session_id: str) -> dict[str, Any] | None:
        if not self._db_ready:
            return None
        with psycopg.connect(settings.postgres_dsn) as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, user_id, title, messages, created_at, updated_at FROM chat_sessions WHERE id = %s",
                (session_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "id": row[0],
                "userId": row[1],
                "title": row[2],
                "messages": row[3],
                "createdAt": row[4].isoformat(),
                "updatedAt": row[5].isoformat(),
            }

    def create(self, session_id: str, user_id: str, title: str = "新对话") -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        if not self._db_ready:
            return {"id": session_id, "title": title, "messages": [], "createdAt": now.isoformat(), "updatedAt": now.isoformat()}
        with psycopg.connect(settings.postgres_dsn) as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO chat_sessions (id, user_id, title, messages, created_at, updated_at)
                VALUES (%s, %s, %s, '[]'::jsonb, %s, %s)
                RETURNING id, title, messages, created_at, updated_at
                """,
                (session_id, user_id, title, now, now),
            )
            row = cur.fetchone()
            conn.commit()
            return {
                "id": row[0],
                "title": row[1],
                "messages": row[2],
                "createdAt": row[3].isoformat(),
                "updatedAt": row[4].isoformat(),
            }

    def update(self, session_id: str, title: str, messages: list[dict]) -> dict[str, Any] | None:
        if not self._db_ready:
            return None
        now = datetime.now(timezone.utc)
        with psycopg.connect(settings.postgres_dsn) as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE chat_sessions
                SET title = %s, messages = %s::jsonb, updated_at = %s
                WHERE id = %s
                RETURNING id, title, messages, created_at, updated_at
                """,
                (title, json.dumps(messages, ensure_ascii=False), now, session_id),
            )
            row = cur.fetchone()
            conn.commit()
            if not row:
                return None
            return {
                "id": row[0],
                "title": row[1],
                "messages": row[2],
                "createdAt": row[3].isoformat(),
                "updatedAt": row[4].isoformat(),
            }

    def delete(self, session_id: str) -> bool:
        if not self._db_ready:
            return False
        with psycopg.connect(settings.postgres_dsn) as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM chat_sessions WHERE id = %s", (session_id,))
            conn.commit()
            return cur.rowcount > 0


session_service = SessionService()
