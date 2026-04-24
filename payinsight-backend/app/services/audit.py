import json
from datetime import datetime, timezone
from typing import Any

import psycopg

from app.core.config import settings


class AuditService:
    """Audit sink with PostgreSQL persistence + memory fallback."""

    def __init__(self) -> None:
        self._events: list[dict[str, Any]] = []
        self._db_ready = False

    def init_db(self) -> None:
        with psycopg.connect(settings.postgres_dsn) as conn, conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_log (
                    id BIGSERIAL PRIMARY KEY,
                    ts TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    action TEXT NOT NULL,
                    payload JSONB NOT NULL
                );
                """
            )
            conn.commit()
        self._db_ready = True

    def log(self, action: str, payload: dict[str, Any]) -> None:
        event = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "action": action,
            "payload": payload,
        }
        self._events.append(event)
        if not self._db_ready:
            return
        try:
            with psycopg.connect(settings.postgres_dsn) as conn, conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO audit_log(action, payload) VALUES (%s, %s::jsonb)",
                    (action, json.dumps(payload, ensure_ascii=False)),
                )
                conn.commit()
        except Exception:
            # Preserve API path even when DB is unavailable.
            return

    def latest(self, limit: int = 50) -> list[dict[str, Any]]:
        if self._db_ready:
            try:
                with psycopg.connect(settings.postgres_dsn) as conn, conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT ts, action, payload
                        FROM audit_log
                        ORDER BY id DESC
                        LIMIT %s
                        """,
                        (limit,),
                    )
                    rows = cur.fetchall()
                    return [
                        {"ts": row[0].isoformat(), "action": row[1], "payload": row[2]}
                        for row in rows
                    ]
            except Exception:
                pass
        return list(reversed(self._events[-limit:]))


audit_service = AuditService()
