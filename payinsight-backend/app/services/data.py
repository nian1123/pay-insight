import time
import json
from typing import Any

import httpx
import jwt

from app.core.config import settings


class DataService:
    def is_metric_hit(self, question: str) -> bool:
        normalized = question.lower()
        return any(k in normalized for k in ["成功率", "success rate", "交易金额", "交易笔数"])

    async def query_cube_success_rate(self) -> dict[str, Any]:
        token = jwt.encode({"iat": int(time.time())}, settings.cube_api_secret, algorithm="HS256")
        payload = {
            "query": {
                "measures": ["transactions.successRate", "transactions.count"],
                "timeDimensions": [{"dimension": "transactions.createdAt", "dateRange": "Last 7 days"}],
            }
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{settings.cube_api_url}/load",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json().get("data", [])
            if not data:
                return {"success_rate": 0, "count": 0, "source": "cubejs"}
            row = data[0]
            return {
                "success_rate": float(row.get("transactions.successRate", 0)),
                "count": int(float(row.get("transactions.count", 0))),
                "source": "cubejs",
            }

    async def query_clickhouse_sql(self, sql: str) -> list[dict[str, Any]]:
        params = {
            "query": sql,
            "database": settings.clickhouse_database,
            "default_format": "JSONEachRow",
        }
        auth = (settings.clickhouse_user, settings.clickhouse_password or "")
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"http://{settings.clickhouse_host}:{settings.clickhouse_port}/",
                params=params,
                auth=auth,
            )
            resp.raise_for_status()
            lines = [line for line in resp.text.splitlines() if line.strip()]
            return [json.loads(line) for line in lines]

    async def fallback_success_rate_from_clickhouse(self) -> dict[str, Any]:
        sql = """
        SELECT
          if(count() = 0, 0, countIf(status = 'success') / count()) AS success_rate,
          count() AS tx_count
        FROM fact_transactions
        WHERE tx_create_time >= now() - INTERVAL 7 DAY
        """
        rows = await self.query_clickhouse_sql(sql)
        if not rows:
            return {"success_rate": 0, "count": 0, "source": "clickhouse_fallback"}
        first = rows[0]
        return {
            "success_rate": float(first.get("success_rate", 0)),
            "count": int(first.get("tx_count", 0)),
            "source": "clickhouse_fallback",
        }

    def build_sql_for_question(self, question: str) -> str:
        if "通道" in question and "失败" in question:
            return """
            SELECT channel_code, count() AS failed_count
            FROM fact_transactions
            WHERE status = 'failed' AND tx_create_time >= now() - INTERVAL 7 DAY
            GROUP BY channel_code
            ORDER BY failed_count DESC
            """
        if "商户" in question and ("下滑" in question or "下降" in question):
            return """
            SELECT merchant_id, sum(amount) AS amount_7d
            FROM fact_transactions
            WHERE tx_create_time >= now() - INTERVAL 7 DAY
            GROUP BY merchant_id
            ORDER BY amount_7d ASC
            """
        if "明细" in question:
            return """
            SELECT transaction_id, merchant_id, channel_code, amount, status, tx_create_time
            FROM fact_transactions
            WHERE tx_create_time >= now() - INTERVAL 3 DAY
            ORDER BY tx_create_time DESC
            """
        return """
        SELECT status, count() AS cnt
        FROM fact_transactions
        WHERE tx_create_time >= now() - INTERVAL 7 DAY
        GROUP BY status
        ORDER BY cnt DESC
        """


data_service = DataService()
