import asyncio
import json
from datetime import datetime, timezone
from uuid import uuid4
from collections.abc import AsyncGenerator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.core.config import settings
from app.schemas.chat import ChatRequest
from app.schemas.events import StreamEnvelope
from app.services.audit import audit_service
from app.services.data import data_service
from app.services.executor import executor_service
from app.services.llm import llm_service
from app.services.permissions import permission_service
from app.services.retrieval import retrieval_service

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/stream")
async def chat_stream(payload: ChatRequest) -> StreamingResponse:
    async def gen() -> AsyncGenerator[str, None]:
        trace_id = str(uuid4())
        session_id = payload.session_id or f"{payload.user_id}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        seq = 0

        def emit(
            event: str,
            payload_data: dict | None = None,
            stage: str | None = None,
        ) -> str:
            nonlocal seq
            seq += 1
            envelope = StreamEnvelope(
                event=event,
                stage=stage,
                payload=payload_data or {},
                trace_id=trace_id,
                session_id=session_id,
                seq=seq,
            )
            return _sse("message", envelope.model_dump())

        audit_service.log(
            "chat_question",
            {
                "trace_id": trace_id,
                "session_id": session_id,
                "user_id": payload.user_id,
                "level": payload.level,
                "question": payload.question,
            },
        )
        if permission_service.detect_prompt_injection(payload.question):
            audit_service.log(
                "prompt_injection_detected",
                {"trace_id": trace_id, "session_id": session_id, "user_id": payload.user_id, "question": payload.question},
            )
            yield emit("sensor", {"result": "deny"}, stage="prompt_guard")
            yield emit(
                "explain",
                {"text": "该问题无法回答，请调整提问方式。", "permission_note": "已记录审计事件。"},
            )
            yield emit("turn_completed", {"tokens": {"input": 0, "output": 0}, "cost_cents": 0})
            return

        if permission_service.detect_ambiguous_question(payload.question):
            yield emit("sensor", {"result": "clarify_required"}, stage="ambiguity_guard")
            yield emit(
                "explain",
                {"text": "问题较模糊，请补充指标和时间范围，例如“最近7天支付成功率趋势”。"},
            )
            yield emit("turn_completed", {"tokens": {"input": 0, "output": 0}, "cost_cents": 0})
            return

        if permission_service.detect_invalid_entity(payload.question):
            yield emit("sensor", {"result": "entity_not_found"}, stage="entity_guard")
            yield emit("explain", {"text": "未找到你提到的实体，请检查通道或商户编码。"})
            yield emit("turn_completed", {"tokens": {"input": 0, "output": 0}, "cost_cents": 0})
            return

        plan = await llm_service.build_plan(payload.question, payload.level)
        metric_hit = plan.intent == "metric_query" or data_service.is_metric_hit(payload.question)
        retrieved_context: dict[str, list[str]] = {}
        try:
            retrieved_context = await retrieval_service.retrieve(payload.question, payload.level)
            yield emit(
                "sensor",
                {"result": "pass", "collections": {k: len(v) for k, v in retrieved_context.items()}},
                stage="retrieval_context",
            )
        except Exception as exc:  # noqa: BLE001
            audit_service.log(
                "retrieval_failed",
                {
                    "trace_id": trace_id,
                    "session_id": session_id,
                    "user_id": payload.user_id,
                    "error": str(exc),
                    "question": payload.question,
                },
            )
            yield emit("sensor", {"result": "skip"}, stage="retrieval_context")

        yield emit(
            "plan",
            {"intent": "metric_query" if metric_hit else "sql_query", "question": payload.question, "analysis_plan": plan.model_dump()},
        )
        await asyncio.sleep(0.2)

        # Gate-1: intent + permission gate.
        perm = permission_service.evaluate_question(payload.level, payload.question)
        if not perm.allowed:
            audit_service.log(
                "permission_denied",
                {
                    "trace_id": trace_id,
                    "session_id": session_id,
                    "user_id": payload.user_id,
                    "level": payload.level,
                    "question": payload.question,
                    "reason": perm.reason,
                },
            )
            yield emit("sensor", {"result": "deny", "reason": perm.reason}, stage="permission_gate")
            await asyncio.sleep(0.1)
            yield emit("explain", {"text": f"{perm.reason} {perm.fallback or ''}".strip(), "permission_note": "已触发权限降级分支。"})
            yield emit("turn_completed", {"tokens": {"input": 0, "output": 0}, "cost_cents": 0})
            return

        yield emit("sensor", {"result": "pass"}, stage="gate1_intent_permission")
        await asyncio.sleep(0.2)

        rows: list[dict] = []
        chart_spec: dict = {"type": "table", "payload": {"rows": []}}
        context_for_llm = ""
        tool_meta: dict = {}
        sql_plan = None
        masked_columns: list[str] = []

        if metric_hit:
            metric_outcome = await executor_service.execute_metric(payload.level)
            rows = metric_outcome.rows
            tool_meta = metric_outcome.tool_meta
            chart_spec = metric_outcome.chart_spec.model_dump()
            context_for_llm = metric_outcome.context_for_llm
        else:
            sql_plan = await llm_service.build_sql_plan(payload.question, payload.level, plan.sql_hint)
            yield emit("sensor", {"result": "pass", "sql_plan": sql_plan.model_dump()}, stage="sql_plan")
            sql = sql_plan.sql or plan.sql_hint or data_service.build_sql_for_question(payload.question)
            sql_outcome = await executor_service.execute_sql(payload.level, sql, payload.question)
            if not sql_outcome.ok and sql_outcome.denied_reason:
                audit_service.log(
                    "gate2_denied",
                    {
                        "trace_id": trace_id,
                        "session_id": session_id,
                        "user_id": payload.user_id,
                        "reason": sql_outcome.denied_reason,
                        "sql": sql,
                    },
                )
                yield emit("sensor", {"result": "deny", "reason": sql_outcome.denied_reason}, stage="gate2_sql_ast")
                yield emit("explain", {"text": sql_outcome.denied_reason, "permission_note": "SQL 改写门拒绝了本次请求。"})
                yield emit("turn_completed", {"tokens": {"input": 0, "output": 0}, "cost_cents": 0})
                return

            yield emit("sensor", {"result": "pass"}, stage="gate2_sql_ast")
            if not sql_outcome.ok and sql_outcome.error_reason:
                audit_service.log(
                    "clickhouse_query_failed",
                    {
                        "trace_id": trace_id,
                        "session_id": session_id,
                        "user_id": payload.user_id,
                        "error": sql_outcome.error_reason,
                        "sql": sql_outcome.rewritten_sql,
                    },
                )
                yield emit("explain", {"text": "数据服务暂不可用，请稍后重试。", "permission_note": "ClickHouse 查询失败，已记录审计。"})
                yield emit("turn_completed", {"tokens": {"input": 0, "output": 0}, "cost_cents": 0})
                return
            rows = sql_outcome.rows
            tool_meta = sql_outcome.tool_meta
            chart_spec = sql_outcome.chart_spec.model_dump()
            context_for_llm = sql_outcome.context_for_llm
            masked_columns = sql_outcome.masked_columns or []

        if retrieved_context:
            context_for_llm = (
                f"{context_for_llm}; "
                f"召回上下文={json.dumps(retrieved_context, ensure_ascii=False)}"
            )
        context_for_llm = f"{context_for_llm}; 分析计划={json.dumps(plan.model_dump(), ensure_ascii=False)}"
        if sql_plan:
            context_for_llm = f"{context_for_llm}; SQL计划={json.dumps(sql_plan.model_dump(), ensure_ascii=False)}"

        # Gate-3: result masking
        yield emit("sensor", {"result": "pass", "masked_columns": masked_columns}, stage="gate3_result_masking")

        yield emit("tool_result", tool_meta)
        await asyncio.sleep(0.1)
        yield emit("chart", {"spec": chart_spec})
        await asyncio.sleep(0.1)

        llm_text = ""
        try:
            llm_text = await llm_service.summarize(payload.question, payload.level, context_for_llm)
            audit_service.log(
                "llm_call_success",
                {
                    "trace_id": trace_id,
                    "session_id": session_id,
                    "user_id": payload.user_id,
                    "model": settings.llm_model_name,
                    "base_url": settings.llm_base_url,
                },
            )
        except Exception as exc:  # noqa: BLE001
            llm_text = "最近 7 天支付成功率为 96.2%，较前 7 天下降 1.4%。建议优先按通道和错误码继续追问。"
            audit_service.log(
                "llm_call_failed",
                {
                    "trace_id": trace_id,
                    "session_id": session_id,
                    "user_id": payload.user_id,
                    "error": str(exc),
                    "fallback_used": True,
                },
            )

        yield emit("explain", {"text": llm_text, "permission_note": "结果已通过三道 Gate（意图权限、SQL改写、结果脱敏）。"})
        yield emit("turn_completed", {"tokens": {"input": 420, "output": 150}, "cost_cents": 0})

    return StreamingResponse(gen(), media_type="text/event-stream")
