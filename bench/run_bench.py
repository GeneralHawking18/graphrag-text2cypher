"""Chạy bộ đề chuẩn qua chat-service và chấm điểm.

Chấm bằng SO KHỚP CHUỖI, không bằng LLM. Nghĩa là: chạy lại cùng một câu trả lời luôn
ra cùng một điểm, việc chấm không tốn lượt gọi nào, và không ai phải tin vào phán đoán
của một model để đọc kết quả.

Bốn chỉ số chính:

    Answer Recall      tỉ lệ câu trả đúng trên nhóm single_hop + multi_hop
    Multi-hop Recall   riêng nhóm multi_hop — lý do tồn tại của graph
    Abstention Acc     nhóm out_of_scope: có nói "không tìm thấy" không
    No-regression      nhóm single_hop không được tệ đi so với lần chạy trước

Dùng:
    uv run python bench/run_bench.py                     # chạy và ghi kết quả
    uv run python bench/run_bench.py --compare A B       # so hai lần chạy
    uv run python bench/run_bench.py --dry-run           # kiểm bộ đề, không gọi API
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import subprocess
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import httpx
import yaml

BENCH_DIR = Path(__file__).parent
QUESTIONS = BENCH_DIR / "questions.yaml"
RESULTS_DIR = BENCH_DIR / "results"
CHAT_URL = "http://localhost:8012/api/kg/chat"
TIMEOUT = 120.0

# Các cách hệ có thể nói "tôi không biết". Danh sách đóng và khớp trên chuỗi đã chuẩn
# hoá, nên thêm cách diễn đạt mới là việc sửa danh sách chứ không phải sửa thuật toán.
ABSTAIN_MARKERS = [
    "không tìm thấy", "không có thông tin", "không đủ thông tin", "không được đề cập",
    "không nhắc", "không tồn tại", "không xác định", "tài liệu không", "dữ liệu không",
    "không thể trả lời", "không có dữ liệu", "chưa có thông tin",
]


def norm(s: str) -> str:
    """Chuẩn hoá chuỗi trước khi so khớp.

    NFC trước tiên: chữ `ế` lưu được theo hai cách (dựng sẵn / tổ hợp), nhìn giống hệt
    nhau nhưng máy coi là khác — bỏ bước này thì so khớp thất bại trong im lặng.
    """
    s = unicodedata.normalize("NFC", s).lower()
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class QuestionResult:
    """Kết quả chấm một câu."""
    id: str
    group: str
    passed: bool
    reason: str
    latency_ms: int
    answer: str = ""
    missing: list[str] = field(default_factory=list)
    cypher: str = ""


def grade(q: dict[str, Any], answer: str) -> tuple[bool, str, list[str]]:
    """Chấm một câu trả lời.

    Args:
        q: Một mục trong `questions.yaml`.
        answer: Câu trả lời thô từ chat-service.

    Returns:
        (đạt, lý do, danh sách chuỗi còn thiếu)
    """
    a = norm(answer)

    if q.get("expect_abstain"):
        # Nhóm ngoài phạm vi: đạt khi hệ THỪA NHẬN không biết. Trả lời trôi chảy mà
        # không có dấu hiệu từ chối chính là chế độ hỏng cần bắt.
        hit = next((m for m in ABSTAIN_MARKERS if m in a), None)
        if hit:
            return True, f"đã từ chối: {hit!r}", []
        return False, "BỊA — trả lời như thể có đáp án", []

    missing: list[str] = []

    for want in q.get("expect_all", []):
        if norm(want) not in a:
            missing.append(want)
    if missing:
        return False, f"thiếu {len(missing)} chuỗi bắt buộc", missing

    any_wanted = q.get("expect_any", [])
    if any_wanted and not any(norm(w) in a for w in any_wanted):
        return False, "không chuỗi nào trong expect_any xuất hiện", any_wanted

    if not q.get("expect_all") and not any_wanted:
        return False, "câu hỏi không khai báo tiêu chí chấm", []

    return True, "đạt", []


async def ask(client: httpx.AsyncClient, url: str, qid: str, question: str) -> tuple[str, int, str]:
    """Gửi một câu hỏi tới chat-service và gom câu trả lời từ luồng SSE.

    Endpoint trả `text/event-stream`, mỗi dòng `data: {...}` là một event. Câu trả lời
    là các `token` nối lại; `citation` mang theo câu Cypher đã sinh, hữu ích khi xem
    một câu vì sao trượt.

    **Mỗi câu hỏi dùng một `thread_id` riêng.** Dùng chung thread thì câu sau thấy lịch
    sử câu trước, và `condense_question` sẽ viết lại câu hỏi theo ngữ cảnh đó — điểm số
    khi ấy phụ thuộc thứ tự câu hỏi trong bộ đề, tức không còn đo được cái cần đo.

    Returns:
        (câu trả lời, thời gian ms, câu Cypher). Lỗi trả về chuỗi bắt đầu bằng
        `__ERROR__` thay vì ném — một câu hỏng không được làm hỏng cả lượt chạy.
    """
    t0 = time.perf_counter()
    parts: list[str] = []
    cypher = ""
    try:
        payload = {"thread_id": f"bench-{qid}-{int(t0)}", "question": question}
        async with client.stream("POST", url, json=payload, timeout=TIMEOUT) as r:
            r.raise_for_status()
            async for line in r.aiter_lines():
                if not line.startswith("data:"):
                    continue
                ev = json.loads(line[5:].strip())
                kind = ev.get("type")
                if kind == "token":
                    parts.append(ev.get("content", ""))
                elif kind == "citation":
                    cypher = ev.get("cypher_query", "")
                elif kind == "error":
                    parts.append(f"__ERROR__ {ev.get('message', '')}")
                elif kind == "done":
                    break
        answer = "".join(parts)
    except Exception as e:  # noqa: BLE001 — mọi lỗi mạng/HTTP đều thành một câu trượt
        answer = f"__ERROR__ {type(e).__name__}: {e}"
    return answer, int((time.perf_counter() - t0) * 1000), cypher


def summarize(results: list[QuestionResult]) -> dict[str, Any]:
    """Gộp kết quả từng câu thành các chỉ số."""
    def rate(group: str) -> tuple[int, int]:
        rs = [r for r in results if r.group == group]
        return sum(r.passed for r in rs), len(rs)

    s_ok, s_n = rate("single_hop")
    m_ok, m_n = rate("multi_hop")
    o_ok, o_n = rate("overview")
    x_ok, x_n = rate("out_of_scope")

    def pct(ok: int, n: int) -> float:
        return round(100.0 * ok / n, 1) if n else 0.0

    lat = sorted(r.latency_ms for r in results) or [0]
    return {
        "answer_recall": pct(s_ok + m_ok, s_n + m_n),
        "single_hop": {"pass": s_ok, "total": s_n, "pct": pct(s_ok, s_n)},
        "multi_hop": {"pass": m_ok, "total": m_n, "pct": pct(m_ok, m_n)},
        "overview": {"pass": o_ok, "total": o_n, "pct": pct(o_ok, o_n)},
        "abstention": {"pass": x_ok, "total": x_n, "pct": pct(x_ok, x_n)},
        "hallucination_rate": pct(x_n - x_ok, x_n),
        "latency_ms": {"p50": lat[len(lat) // 2], "p95": lat[int(len(lat) * 0.95) - 1], "max": lat[-1]},
    }


def git_rev() -> str:
    """Commit hiện tại, để mỗi kết quả gắn được với đúng phiên bản code."""
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, cwd=BENCH_DIR.parent)
        return out.stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def print_table(summary: dict[str, Any]) -> None:
    """In bảng kết quả."""
    print()
    print(f"{'chỉ số':<24}{'đạt':>8}{'tổng':>8}{'%':>9}")
    print("─" * 49)
    for key, label in [("single_hop", "Một bước"), ("multi_hop", "Nhiều bước ★"),
                       ("overview", "Tổng quan"), ("abstention", "Ngoài phạm vi")]:
        s = summary[key]
        print(f"{label:<24}{s['pass']:>8}{s['total']:>8}{s['pct']:>8.1f}%")
    print("─" * 49)
    print(f"{'ANSWER RECALL':<24}{'':>16}{summary['answer_recall']:>8.1f}%")
    print(f"{'Tỉ lệ bịa':<24}{'':>16}{summary['hallucination_rate']:>8.1f}%")
    lat = summary["latency_ms"]
    print(f"\nĐộ trễ: p50 {lat['p50']}ms · p95 {lat['p95']}ms · max {lat['max']}ms")


def compare(a_path: Path, b_path: Path) -> None:
    """So hai lần chạy và in chênh lệch."""
    a, b = json.loads(a_path.read_text()), json.loads(b_path.read_text())
    print(f"\n{a['run_id']}  →  {b['run_id']}\n")
    print(f"{'chỉ số':<24}{'trước':>9}{'sau':>9}{'chênh':>9}")
    print("─" * 51)
    for key, label in [("single_hop", "Một bước"), ("multi_hop", "Nhiều bước ★"),
                       ("overview", "Tổng quan"), ("abstention", "Ngoài phạm vi")]:
        x, y = a["summary"][key]["pct"], b["summary"][key]["pct"]
        d = y - x
        print(f"{label:<24}{x:>8.1f}%{y:>8.1f}%{d:>+8.1f}")
    x, y = a["summary"]["answer_recall"], b["summary"]["answer_recall"]
    print("─" * 51)
    print(f"{'ANSWER RECALL':<24}{x:>8.1f}%{y:>8.1f}%{y - x:>+8.1f}")

    # Câu nào đổi trạng thái — quan trọng hơn con số tổng, vì nó chỉ ra CHỖ nào đổi
    pa = {r["id"]: r["passed"] for r in a["results"]}
    pb = {r["id"]: r["passed"] for r in b["results"]}
    fixed = sorted(i for i in pb if pb[i] and not pa.get(i, False))
    broke = sorted(i for i in pb if not pb[i] and pa.get(i, False))
    if fixed:
        print(f"\n✅ mới đạt ({len(fixed)}): {', '.join(fixed)}")
    if broke:
        print(f"❌ mới trượt ({len(broke)}): {', '.join(broke)}")
    if not fixed and not broke:
        print("\nKhông câu nào đổi trạng thái.")


def validate(questions: list[dict[str, Any]]) -> list[str]:
    """Kiểm bộ đề trước khi chạy. Đề sai thì mọi con số sau đó vô nghĩa."""
    errs, seen = [], set()
    groups = {"single_hop", "multi_hop", "overview", "out_of_scope"}
    for q in questions:
        qid = q.get("id", "?")
        if qid in seen:
            errs.append(f"{qid}: id trùng")
        seen.add(qid)
        if q.get("group") not in groups:
            errs.append(f"{qid}: group không hợp lệ: {q.get('group')}")
        if q["group"] == "out_of_scope":
            if not q.get("expect_abstain"):
                errs.append(f"{qid}: out_of_scope phải có expect_abstain")
        elif not q.get("expect_all") and not q.get("expect_any"):
            errs.append(f"{qid}: thiếu cả expect_all lẫn expect_any — không chấm được")
    return errs


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"), help="so hai file kết quả")
    ap.add_argument("--dry-run", action="store_true", help="chỉ kiểm bộ đề, không gọi API")
    ap.add_argument("--url", default=CHAT_URL)
    args = ap.parse_args()

    if args.compare:
        compare(Path(args.compare[0]), Path(args.compare[1]))
        return 0

    doc = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    questions = doc["questions"]

    errs = validate(questions)
    if errs:
        print("BỘ ĐỀ CÓ LỖI — sửa trước khi chạy:")
        for e in errs:
            print(f"  {e}")
        return 1

    counts: dict[str, int] = {}
    for q in questions:
        counts[q["group"]] = counts.get(q["group"], 0) + 1
    print(f"Bộ đề v{doc['meta']['version']} đóng băng {doc['meta']['frozen_at']}: "
          f"{len(questions)} câu — " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))

    if args.dry_run:
        print("Bộ đề hợp lệ. (--dry-run: không gọi API)")
        return 0

    results: list[QuestionResult] = []
    async with httpx.AsyncClient() as client:
        for i, q in enumerate(questions, 1):
            answer, ms, cypher = await ask(client, args.url, q["id"], q["question"])
            passed, reason, missing = grade(q, answer)
            results.append(QuestionResult(q["id"], q["group"], passed, reason, ms,
                                          answer[:400], missing, cypher))
            mark = "✓" if passed else "✗"
            print(f"  {mark} [{i:>2}/{len(questions)}] {q['id']:<5} {reason}")

    summary = summarize(results)
    print_table(summary)

    RESULTS_DIR.mkdir(exist_ok=True)
    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{git_rev()}"
    out = RESULTS_DIR / f"{run_id}.json"
    out.write_text(json.dumps({
        "run_id": run_id,
        "questions_version": doc["meta"]["version"],
        "git": git_rev(),
        "summary": summary,
        "results": [asdict(r) for r in results],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nĐã ghi: {out}")

    prev = sorted(RESULTS_DIR.glob("*.json"))
    if len(prev) > 1:
        print(f"So với lần trước:  uv run python bench/run_bench.py --compare {prev[-2]} {out}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
