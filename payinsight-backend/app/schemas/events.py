from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


class StreamEnvelope(BaseModel):
    event: Literal["sensor", "plan", "tool_result", "chart", "explain", "turn_completed"]
    stage: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    trace_id: str
    session_id: str
    seq: int
    ts: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
