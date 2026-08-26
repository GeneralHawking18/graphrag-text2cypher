"""Audit đề v3 trước khi đóng băng — hai việc:

1. RÒ ĐÁP ÁN (máy làm được): chuỗi `expect_*` nào của câu-có-đáp-án xuất hiện
   trong kho NHIỄU. Rò không tự động là lỗi — model dẫn file nhiễu chứa cùng
   chuỗi thì recall vẫn đạt nhưng grounded trượt, nên bảng này là chú thích bắt
   buộc khi đọc cột grounded (ghi vào phụ lục sổ EXP-008). Câu MỚI (since 3) mà
   MỌI chuỗi đáp án đều rò thì phải thay trước khi đóng băng.

2. RÀ NHÓM X (máy chỉ gợi ý được): in từng câu out_of_scope/trap để người rà
   đối chiếu với kho nhiễu — câu X nào giờ CÓ đáp án trong nhiễu thì đánh dấu
   `retired: 3` và soạn câu thay. Phán quyết cuối là việc đọc, không phải grep.

Chạy: uv run --project services/chat-service python bench/audit_v3.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import yaml

BENCH_DIR = Path(__file__).resolve().parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from run_bench import loc_retired, norm  # noqa: E402

NHIEU_DIR = BENCH_DIR / "corpus_v3" / "nhieu"


def ro_dap_an(questions: list[dict[str, Any]], nhieu_dir: Path) -> list[dict]:
    """Chuỗi expect nào của câu-có-đáp-án nằm trong file nhiễu nào. So bằng norm()
    — đúng phép so mà grade() dùng, lệch phép so là audit vô nghĩa."""
    files = {f"nhieu/{f.relative_to(nhieu_dir)}": norm(f.read_text(encoding="utf-8"))
             for f in sorted(nhieu_dir.rglob("*.md"))}
    rows: list[dict] = []
    for q in questions:
        if q.get("expect_abstain"):
            continue
        for w in list(q.get("expect_all", [])) + list(q.get("expect_any", [])):
            hits = [rel for rel, t in files.items() if norm(w) in t]
            if hits:
                rows.append({"id": q["id"], "chuoi": w, "files": hits})
    return rows


def main() -> int:
    doc = yaml.safe_load((BENCH_DIR / "questions.yaml").read_text(encoding="utf-8"))
    questions = loc_retired(doc["questions"], doc["meta"]["version"])
    if not NHIEU_DIR.is_dir():
        raise SystemExit(f"Chưa có {NHIEU_DIR} — chạy build_corpus_v3.py trước.")

    rows = ro_dap_an(questions, NHIEU_DIR)
    print(f"## Rò đáp án vào kho nhiễu — {len(rows)} chuỗi\n")
    print("| Câu | Chuỗi | File nhiễu chứa nó |")
    print("|---|---|---|")
    for r in rows:
        ds = ", ".join(r["files"][:3]) + (f" (+{len(r['files']) - 3})" if len(r["files"]) > 3 else "")
        print(f"| {r['id']} | `{r['chuoi']}` | {ds} |")

    print("\n## Nhóm X/trap cần rà tay với kho nhiễu\n")
    for q in questions:
        if q.get("expect_abstain"):
            print(f"- **{q['id']}** ({q['group']}): {q['question']}")
    print("\nVới từng câu trên: tìm trong bench/corpus_v3/nhieu/ (grep theo chủ đề "
          "của câu); nhiễu CÓ đáp án → retired: 3 + soạn câu thay (Task 4).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
