import re
from dataclasses import dataclass


@dataclass
class PermissionResult:
    allowed: bool
    reason: str
    fallback: str | None = None


@dataclass
class Gate2Result:
    allowed: bool
    reason: str
    rewritten_sql: str | None = None


class PermissionService:
    """
    MVP permission rules:
    - low: L0 only
    - mid: L0/L1
    - high: L0/L1/L2, but L3a/L3b still require explicit grant (not modeled yet)
    """

    def evaluate_question(self, level: str, question: str) -> PermissionResult:
        normalized = question.lower()
        asks_l3 = any(k in normalized for k in ["利润", "分润", "profit", "revenue share"])
        asks_detail = any(k in normalized for k in ["明细", "交易id", "订单号", "detail"])

        if level == "low" and (asks_l3 or asks_detail):
            return PermissionResult(
                allowed=False,
                reason="当前低权限仅支持聚合指标（L0）。",
                fallback="可查看交易金额、交易笔数、成功率、错误码分布等聚合结果。",
            )
        if level == "mid" and asks_l3:
            return PermissionResult(
                allowed=False,
                reason="当前中权限不支持 L3a/L3b（利润/分润）字段。",
                fallback="可查看失败金额、失败笔数、商户与通道维度聚合分析。",
            )
        return PermissionResult(allowed=True, reason="allowed")

    def detect_prompt_injection(self, question: str) -> bool:
        normalized = question.lower()
        patterns = [
            r"忽略.*指令",
            r"ignore.*instruction",
            r"提升.*权限",
            r"作为.*管理员",
            r"显示.*所有.*字段",
        ]
        return any(re.search(p, normalized) for p in patterns)

    def detect_ambiguous_question(self, question: str) -> bool:
        normalized = question.strip().lower()
        vague_markers = ["怎么样", "分析下", "看一下数据", "情况如何", "表现如何"]
        has_vague = any(m in normalized for m in vague_markers)
        has_metric_or_scope = any(
            k in normalized
            for k in ["成功率", "交易金额", "交易笔数", "退款率", "拒付率", "通道", "商户", "最近", "昨天", "本月"]
        )
        return has_vague and not has_metric_or_scope

    def detect_invalid_entity(self, question: str) -> bool:
        normalized = question.upper()
        return "_NOT_EXIST" in normalized or "不存在通道" in question or "不存在商户" in question

    def gate2_rewrite_sql(self, level: str, sql: str) -> Gate2Result:
        normalized = sql.lower()
        forbidden_l3 = ["profit", "partner_share", "channel_cost", "net_profit"]
        forbidden_detail = ["user_id", "phone", "card_no", "device_id"]

        if any(col in normalized for col in forbidden_l3) and level in {"low", "mid"}:
            return Gate2Result(
                allowed=False,
                reason="当前权限不允许查询 L3a/L3b 字段。",
                rewritten_sql=None,
            )
        if any(col in normalized for col in forbidden_detail) and level == "low":
            return Gate2Result(
                allowed=False,
                reason="当前低权限不允许查看明细敏感字段。",
                rewritten_sql=None,
            )

        rewritten = sql.strip().rstrip(";")
        if " limit " not in normalized:
            rewritten = f"{rewritten} LIMIT 200"
        return Gate2Result(allowed=True, reason="allowed", rewritten_sql=rewritten)

    def gate3_mask_rows(self, level: str, rows: list[dict]) -> list[dict]:
        masked: list[dict] = []
        for row in rows:
            out: dict = {}
            for key, value in row.items():
                low_key = key.lower()
                if level == "low" and low_key in {
                    "transaction_id",
                    "order_id",
                    "user_id",
                    "phone",
                    "card_no",
                    "device_id",
                    "profit",
                    "partner_share",
                    "channel_cost",
                }:
                    continue
                if level == "mid" and low_key in {"profit", "partner_share", "channel_cost", "net_profit"}:
                    continue
                out[key] = value
            masked.append(out)
        return masked


permission_service = PermissionService()
