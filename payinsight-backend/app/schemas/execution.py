from typing import Any, Literal

from pydantic import BaseModel, Field


class SqlPlan(BaseModel):
    sql: str | None = None
    dialect: Literal["clickhouse"] = "clickhouse"
    source: Literal["llm", "fallback"] = "fallback"
    confidence: float = 0.0


class ChartSpec(BaseModel):
    type: Literal["metric_card", "table", "line", "bar", "pie"] = "table"
    payload: dict[str, Any] = Field(default_factory=dict)
