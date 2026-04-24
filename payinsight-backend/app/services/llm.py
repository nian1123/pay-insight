import json
import re

import httpx
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.execution import SqlPlan
from app.schemas.plan import AnalysisPlan


class LLMService:
    async def _chat(self, messages: list[dict], max_tokens: int = 200, temperature: float = 0.2) -> str:
        payload: dict = {
            "model": settings.llm_model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "enable_thinking": False,
        }
        headers = {
            "Authorization": f"Bearer {settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            resp = await client.post(
                f"{settings.llm_base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()

    def _extract_json(self, text: str) -> dict:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.S)
            if match:
                cleaned = match.group(1)
        return json.loads(cleaned)

    async def build_plan(self, question: str, level: str) -> AnalysisPlan:
        system_prompt = (
            "你是支付公司 Chat BI 的 Planner。"
            "请只输出 JSON，不要解释文字。"
            "JSON字段: intent, metric_hint, need_detail, sensitivity_probe, sql_hint, confidence。"
            "intent 只能是 metric_query/sql_query/anomaly/report/unknown。"
        )
        user_prompt = (
            f"用户权限等级: {level}\n"
            f"问题: {question}\n"
            "请根据问题生成 AnalysisPlan。"
        )
        try:
            raw = await self._chat(
                [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=220,
                temperature=0.1,
            )
            data = self._extract_json(raw)
            return AnalysisPlan.model_validate(data)
        except (json.JSONDecodeError, ValidationError, KeyError, httpx.HTTPError):
            # deterministic fallback
            normalized = question.lower()
            metric_intent = any(k in normalized for k in ["成功率", "交易金额", "交易笔数", "退款率"])
            return AnalysisPlan(
                intent="metric_query" if metric_intent else "sql_query",
                metric_hint="pay_success_rate" if "成功率" in normalized else None,
                need_detail=any(k in normalized for k in ["明细", "detail", "订单"]),
                sensitivity_probe=["L3"] if any(k in normalized for k in ["利润", "分润", "profit"]) else [],
                sql_hint=None,
                confidence=0.5,
            )

    async def build_sql_plan(self, question: str, level: str, hint: str | None = None) -> SqlPlan:
        system_prompt = (
            "你是支付 Chat BI 的 SQL Planner。"
            "仅输出 JSON，字段: sql,dialect,source,confidence。"
            "sql 必须是 ClickHouse 单条 SELECT，不允许写操作，不允许 SELECT *。"
        )
        user_prompt = (
            f"用户权限等级: {level}\n"
            f"问题: {question}\n"
            f"SQL提示: {hint or '无'}\n"
            "请生成最小可执行 SQL。"
        )
        try:
            raw = await self._chat(
                [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=260,
                temperature=0.1,
            )
            data = self._extract_json(raw)
            plan = SqlPlan.model_validate(data)
            return plan
        except (json.JSONDecodeError, ValidationError, KeyError, httpx.HTTPError):
            return SqlPlan(sql=None, dialect="clickhouse", source="fallback", confidence=0.0)

    async def summarize(self, question: str, level: str, context: str | None = None) -> str:
        return await self._chat(
            [
                {
                    "role": "system",
                    "content": (
                        "你是支付公司内部的 Chat BI 分析助手。"
                        "请基于用户问题输出简洁结论（1-2句），禁止编造明细数据，"
                        "并在必要时给出下一步追问建议。"
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"用户权限等级: {level}\n"
                        f"用户问题: {question}\n"
                        f"已知数据: {context or '无'}\n"
                        "请返回中文结论，不超过80字。"
                    ),
                },
            ],
            max_tokens=160,
            temperature=0.2,
        )


llm_service = LLMService()
