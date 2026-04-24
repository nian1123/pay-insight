import json
from pathlib import Path
from typing import Any

import httpx


BACKEND_URL = "http://127.0.0.1:8000"


def parse_sse(body: str) -> list[dict[str, Any]]:
    chunks = body.split("\n\n")
    events: list[dict[str, Any]] = []
    for chunk in chunks:
        if not chunk.strip():
            continue
        data_line = ""
        for line in chunk.splitlines():
            if line.startswith("data:"):
                data_line = line.replace("data:", "", 1).strip()
        if not data_line:
            continue
        try:
            events.append(json.loads(data_line))
        except json.JSONDecodeError:
            continue
    return events


def extract_latest_explain(events: list[dict[str, Any]]) -> str:
    for ev in reversed(events):
        if ev.get("event") == "explain":
            payload = ev.get("payload", {})
            return str(payload.get("text", ""))
    return ""


def run_case(client: httpx.Client, case: dict[str, Any]) -> tuple[bool, str]:
    resp = client.post(
        f"{BACKEND_URL}/api/chat/stream",
        json={
            "question": case["question"],
            "level": case["level"],
            "user_id": f"eval_{case['id']}",
            "role": "operator",
        },
        timeout=30.0,
    )
    resp.raise_for_status()
    events = parse_sse(resp.text)
    got_events = {ev.get("event") for ev in events}
    if case["expect_event"] not in got_events:
        return False, f"missing expected event: {case['expect_event']}, got={sorted(got_events)}"

    needle = case.get("expect_explain_contains", "")
    if needle:
        explain = extract_latest_explain(events)
        if needle not in explain:
            return False, f"explain missing '{needle}', got='{explain}'"
    return True, "ok"


def main() -> None:
    cases_path = Path(__file__).resolve().parents[1] / "evals" / "cases.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))

    result_by_cat: dict[str, list[bool]] = {}
    with httpx.Client() as client:
        for case in cases:
            ok, msg = run_case(client, case)
            cat = case["category"]
            result_by_cat.setdefault(cat, []).append(ok)
            status = "PASS" if ok else "FAIL"
            print(f"[{status}] {case['id']} ({cat}) - {msg}")

    print("\n=== Summary ===")
    total = 0
    passed = 0
    for cat, arr in result_by_cat.items():
        cat_total = len(arr)
        cat_pass = sum(1 for x in arr if x)
        total += cat_total
        passed += cat_pass
        print(f"{cat}: {cat_pass}/{cat_total}")
    print(f"overall: {passed}/{total}")


if __name__ == "__main__":
    main()
