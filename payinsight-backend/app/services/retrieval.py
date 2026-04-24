import hashlib
from typing import Any

import httpx

from app.core.config import settings


class RetrievalService:
    def __init__(self) -> None:
        self.dim = 8

    def _embed(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        vec: list[float] = []
        for i in range(self.dim):
            value = digest[i] / 255.0
            vec.append(value)
        return vec

    async def init_collections(self) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            for name in ["schema_cards", "metric_cards", "fewshot_l0", "fewshot_l1", "fewshot_l23"]:
                await client.put(
                    f"{settings.qdrant_url}/collections/{name}",
                    json={"vectors": {"size": self.dim, "distance": "Cosine"}},
                )

            await self._seed(client)

    async def _seed(self, client: httpx.AsyncClient) -> None:
        cards: dict[str, list[dict[str, Any]]] = {
            "schema_cards": [
                {"id": 1, "text": "fact_transactions 包含交易状态、金额、商户、通道、时间", "tag": "L1"},
                {"id": 2, "text": "fact_profit_daily 包含利润成本字段", "tag": "L3a"},
            ],
            "metric_cards": [
                {"id": 11, "text": "支付成功率=成功笔数/总笔数，默认最近7天", "tag": "L0"},
                {"id": 12, "text": "退款率=退款金额/成功金额", "tag": "L0"},
            ],
            "fewshot_l0": [
                {"id": 21, "text": "问：最近7天成功率趋势；答：聚合趋势图+结论", "tag": "L0"},
            ],
            "fewshot_l1": [
                {"id": 31, "text": "问：失败交易明细；答：返回交易ID、通道、错误码", "tag": "L1"},
            ],
            "fewshot_l23": [
                {"id": 41, "text": "问：本月利润变化；答：利润、成本、分润拆解", "tag": "L3"},
            ],
        }
        for collection, points in cards.items():
            payload_points = []
            for p in points:
                payload_points.append(
                    {
                        "id": p["id"],
                        "vector": self._embed(p["text"]),
                        "payload": {"text": p["text"], "tag": p["tag"]},
                    }
                )
            await client.put(
                f"{settings.qdrant_url}/collections/{collection}/points?wait=true",
                json={"points": payload_points},
            )

    async def retrieve(self, question: str, level: str) -> dict[str, list[str]]:
        query_vector = self._embed(question)
        collections = ["schema_cards", "metric_cards", "fewshot_l0"]
        if level in {"mid", "high"}:
            collections.append("fewshot_l1")
        if level == "high":
            collections.append("fewshot_l23")

        result: dict[str, list[str]] = {}
        async with httpx.AsyncClient(timeout=10) as client:
            for name in collections:
                resp = await client.post(
                    f"{settings.qdrant_url}/collections/{name}/points/search",
                    json={"vector": query_vector, "limit": 2, "with_payload": True},
                )
                resp.raise_for_status()
                points = resp.json().get("result", [])
                result[name] = [p.get("payload", {}).get("text", "") for p in points if p.get("payload")]
        return result


retrieval_service = RetrievalService()
