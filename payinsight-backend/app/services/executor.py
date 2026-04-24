from dataclasses import dataclass
from typing import Any

from app.schemas.execution import ChartSpec
from app.services.data import data_service
from app.services.permissions import permission_service
from app.services.sql_guard import sql_guard_service


@dataclass
class ExecuteOutcome:
    ok: bool
    tool_meta: dict[str, Any]
    rows: list[dict[str, Any]]
    chart_spec: ChartSpec
    context_for_llm: str
    denied_reason: str | None = None
    error_reason: str | None = None
    masked_columns: list[str] | None = None
    rewritten_sql: str | None = None


def _infer_chart(rows: list[dict[str, Any]], question: str = "") -> ChartSpec:
    """Infer the best chart type from query result shape and question context."""
    if not rows:
        return ChartSpec(type="table", payload={"rows": []})

    cols = list(rows[0].keys())
    num_rows = len(rows)

    date_cols = [c for c in cols if any(k in c.lower() for k in ["date", "day", "dt", "time", "month", "week"])]
    num_cols = []
    cat_cols = []
    for c in cols:
        sample = rows[0].get(c)
        if isinstance(sample, (int, float)):
            num_cols.append(c)
        elif isinstance(sample, str):
            try:
                float(sample)
                num_cols.append(c)
            except (ValueError, TypeError):
                cat_cols.append(c)
        else:
            cat_cols.append(c)

    q_lower = question.lower()

    if date_cols and num_cols:
        x_key = date_cols[0]
        y_keys = [c for c in num_cols if c != x_key]
        if not y_keys:
            y_keys = num_cols[:1]
        return ChartSpec(
            type="line",
            payload={
                "data": rows,
                "xKey": x_key,
                "yKeys": y_keys,
                "title": _infer_title(question, "趋势"),
            },
        )

    if num_rows <= 8 and len(cat_cols) == 1 and len(num_cols) == 1:
        if any(k in q_lower for k in ["占比", "分布", "比例", "构成", "pie"]):
            return ChartSpec(
                type="pie",
                payload={
                    "data": rows,
                    "nameKey": cat_cols[0],
                    "valueKey": num_cols[0],
                    "title": _infer_title(question, "分布"),
                },
            )
        return ChartSpec(
            type="bar",
            payload={
                "data": rows,
                "xKey": cat_cols[0],
                "yKeys": num_cols,
                "title": _infer_title(question, "对比"),
            },
        )

    if cat_cols and num_cols and num_rows <= 20:
        return ChartSpec(
            type="bar",
            payload={
                "data": rows,
                "xKey": cat_cols[0],
                "yKeys": num_cols[:3],
                "title": _infer_title(question, "统计"),
            },
        )

    return ChartSpec(type="table", payload={"rows": rows[:50]})


def _infer_title(question: str, fallback: str) -> str:
    q = question.strip()
    if len(q) > 30:
        return q[:30] + "…"
    return q or fallback


class ExecutorService:
    async def execute_metric(self, level: str) -> ExecuteOutcome:
        try:
            metric_data = await data_service.query_cube_success_rate()
            rows = [metric_data]
            tool_meta = {"tool": "cubejs", "rows": 1, "metric": "transactions.successRate"}
        except Exception:
            try:
                metric_data = await data_service.fallback_success_rate_from_clickhouse()
                rows = [metric_data]
                tool_meta = {"tool": "clickhouse_fallback", "rows": 1, "metric": "success_rate"}
            except Exception:
                metric_data = {"success_rate": 0, "count": 0, "source": "degraded_fallback"}
                rows = [metric_data]
                tool_meta = {"tool": "degraded_fallback", "rows": 1, "metric": "success_rate"}

        masked_rows = permission_service.gate3_mask_rows(level, rows)
        success_rate = float(masked_rows[0].get("success_rate", 0)) if masked_rows else 0.0
        chart = ChartSpec(
            type="metric_card",
            payload={
                "title": "支付成功率",
                "value": f"{success_rate * 100:.2f}%",
                "source": rows[0].get("source"),
            },
        )
        return ExecuteOutcome(
            ok=True,
            tool_meta=tool_meta,
            rows=masked_rows,
            chart_spec=chart,
            context_for_llm=f"支付成功率={success_rate:.4f}, 样本笔数={rows[0].get('count', 0)}",
            masked_columns=[],
        )

    async def execute_sql(self, level: str, sql: str, question: str = "") -> ExecuteOutcome:
        gate2 = sql_guard_service.guard(level, sql)
        if not gate2.allowed:
            return ExecuteOutcome(
                ok=False,
                tool_meta={},
                rows=[],
                chart_spec=ChartSpec(type="table", payload={"rows": []}),
                context_for_llm="",
                denied_reason=gate2.reason,
            )
        assert gate2.rewritten_sql is not None
        try:
            rows = await data_service.query_clickhouse_sql(gate2.rewritten_sql)
        except Exception as exc:  # noqa: BLE001
            return ExecuteOutcome(
                ok=False,
                tool_meta={},
                rows=[],
                chart_spec=ChartSpec(type="table", payload={"rows": []}),
                context_for_llm="",
                error_reason=f"ClickHouse 查询失败: {exc}",
                rewritten_sql=gate2.rewritten_sql,
            )

        masked_rows = permission_service.gate3_mask_rows(level, rows)
        masked_columns: list[str] = []
        if rows and masked_rows:
            masked_columns = list(rows[0].keys() - masked_rows[0].keys())

        chart_spec = _infer_chart(masked_rows[:20], question)

        return ExecuteOutcome(
            ok=True,
            tool_meta={"tool": "clickhouse", "rows": len(masked_rows), "sql": gate2.rewritten_sql},
            rows=masked_rows,
            chart_spec=chart_spec,
            context_for_llm=f"查询行数={len(masked_rows)}",
            masked_columns=masked_columns,
            rewritten_sql=gate2.rewritten_sql,
        )


executor_service = ExecutorService()
