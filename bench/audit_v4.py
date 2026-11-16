"""Rà nguồn thay thế của đề v4: dữ kiện có nguyên văn ở nhiều file.

Một câu một-nguồn mà file KHÁC cũng chứa đáp án thì hệ dẫn file đó vẫn đúng, nhưng
đề chỉ nhận file khai trong `source`. Script này liệt kê ứng viên để người rà
quyết định có khai `source_any` hay không. Máy chỉ gợi ý: chứa chuỗi chưa đủ.

Chạy: CORPUS_PATH=bench/corpus_v4 uv run --project services/chat-service python bench/audit_v4.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import yaml

BENCH_DIR = Path(__file__).resolve().parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from run_bench import loc_retired, norm  # noqa: E402


def nguon_thay_the(questions: list[dict[str, Any]], corpus_root: Path) -> list[dict]:
    """Với mỗi câu một-nguồn: các file khác chứa đáp án (so bằng norm() của runner).

    Chỉ xét câu có đáp án (không expect_abstain), không phải biến thể, có `source`
    thật và không có `sources`. File đã nằm trong `source_any` thì bỏ qua. Có
    `expect_all`: file phải chứa mọi chuỗi đó, và nếu có cả `expect_any` thì thêm
    ít nhất một chuỗi `expect_any`. Chỉ có `expect_any`: ít nhất một chuỗi.

    Chuỗi `multi_turn`: mỗi lượt xét như một câu riêng, id lượt dạng `H01.2`.
    """
    files = {f.relative_to(corpus_root).as_posix(): norm(f.read_text(encoding="utf-8"))
             for f in sorted(corpus_root.rglob("*.md"))}
    cac_cau: list[dict[str, Any]] = []
    for q in questions:
        cac_cau.append(q)
        for n, turn in enumerate(q.get("turns") or [], start=1):
            cac_cau.append({**turn, "id": f"{q['id']}.{n}"})
    rows: list[dict] = []
    for q in cac_cau:
        src = q.get("source")
        if (q.get("expect_abstain") or q.get("variant_of") or q.get("sources")
                or not src or src.startswith("(")):
            continue
        alls = [norm(w) for w in q.get("expect_all", [])]
        anys = [norm(w) for w in q.get("expect_any", [])]
        if not alls and not anys:
            continue
        da_khai = set(q.get("source_any") or [])
        ung_vien = [
            rel for rel, t in files.items()
            if rel != src and rel not in da_khai
            and all(w in t for w in alls)
            and (not anys or any(w in t for w in anys))
        ]
        if ung_vien:
            rows.append({"id": q["id"], "source": src, "ung_vien": ung_vien})
    return rows


def main() -> int:
    corpus = Path(os.environ.get("CORPUS_PATH") or BENCH_DIR / "corpus_v4")
    if not corpus.is_dir():
        raise SystemExit(f"Chưa có {corpus} — chạy build_corpus_v4.py trước.")
    doc = yaml.safe_load((BENCH_DIR / "questions.yaml").read_text(encoding="utf-8"))
    questions = loc_retired(doc["questions"], doc["meta"]["version"])

    rows = nguon_thay_the(questions, corpus)
    print(f"## Ứng viên nguồn thay thế — {len(rows)} câu\n")
    print("| Câu | Nguồn khai | File khác cũng chứa đáp án |")
    print("|---|---|---|")
    for r in rows:
        print(f"| {r['id']} | {r['source']} | {', '.join(r['ung_vien'])} |")
    print("\nChứa chuỗi chưa đủ: người rà phải mở file và chỉ khai `source_any` "
          "khi file đó tự nó trả lời trọn câu hỏi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
