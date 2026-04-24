from typing import Literal

from pydantic import BaseModel, Field


class AnalysisPlan(BaseModel):
    intent: Literal["metric_query", "sql_query", "anomaly", "report", "unknown"] = "unknown"
    metric_hint: str | None = None
    need_detail: bool = False
    sensitivity_probe: list[str] = Field(default_factory=list)
    sql_hint: str | None = None
    confidence: float = 0.0
