"""Đưa `bench/` vào sys.path và dựng dữ liệu kết quả giả cho test.

Test ở đây chỉ chạm các hàm THUẦN của runner — không gọi API, không cần Docker.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))


def make_run(
    run_id: str = "20260816-100000-graphrag-aaaaaaa",
    single: float = 60.0,
    multi: float = 40.0,
    overview: float = 50.0,
    abstention: float = 80.0,
    recall: float = 50.0,
    passed: dict[str, bool] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Dựng một tài liệu kết quả tối thiểu, đúng hình dạng `summarize()` sinh ra."""
    def grp(pct: float) -> dict[str, Any]:
        return {"pass": 0, "total": 10, "pct": pct}

    passed = passed if passed is not None else {"S01": True, "S02": False}
    doc: dict[str, Any] = {
        "run_id": run_id,
        "system": "graphrag",
        "questions_version": 1,
        "git": run_id.split("-")[-1],
        "summary": {
            "answer_recall": recall,
            "single_hop": grp(single),
            "multi_hop": grp(multi),
            "overview": grp(overview),
            "abstention": grp(abstention),
            "hallucination_rate": 0.0,
            "latency_ms": {"p50": 1000, "p95": 2000, "max": 3000},
        },
        "results": [
            {"id": qid, "group": "single_hop", "passed": ok, "reason": "", "latency_ms": 1000}
            for qid, ok in passed.items()
        ],
    }
    doc.update(extra)
    return doc
