"""EXP-007 mức A — mẩu cần thiết đứng hạng mấy? Độ phủ truy xuất theo k.

EXP-006 đo được vector top-5 trượt 6 câu, và mọi câu trượt đều vì mẩu chứa đáp án
không lọt top-5. Script này KHÔNG gọi LLM trả lời — nó chỉ xếp hạng toàn bộ mẩu theo
cosine cho từng câu hỏi rồi đếm: cần lấy bao nhiêu mẩu (k) thì ngữ cảnh mới ĐỦ để
trả lời. Hai tầng "đủ":

  - fact: mọi chuỗi expect_all (và ≥1 chuỗi expect_any) xuất hiện trong văn bản
    của top-k — điều kiện cần để answer_recall đạt;
  - file: top-k có mẩu từ ĐỦ mọi file nguồn khai trong đề — điều kiện cần để
    grounded đạt (câu cross_doc phải dẫn đủ mọi file).

Phép đếm này tất định (embedding cố định, không LLM) nên không có biên nhiễu; nó
trả lời "tăng k có đáng thử ở mức B không" với giá gần bằng 0. Nó KHÔNG thấy được
tác hại phía sinh: k lớn nhét thêm mẩu nhiễu vào prompt có thể làm LLM trả lời tệ
đi — kết luận đó chỉ mức B đưa ra được.

Chạy:  set -a && source .env && set +a && \
       uv run --project services/chat-service python bench/bench_k_sweep.py

Embedding được cache tại bench/.embed_cache.json (đã gitignore) — chạy lại miễn phí.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

import yaml

BENCH_DIR = Path(__file__).resolve().parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from adapters import _retry_429, chunk_corpus, embed_lo  # noqa: E402
from run_bench import norm  # noqa: E402

MODEL = "models/gemini-embedding-001"
K_XET = [5, 10, 15, 20, 30]
# 6 câu trượt của EXP-006 (mốc 20260824-214529-vector-0a32cdc) — luôn in chi tiết
TRUOT_EXP006 = ["C02", "C03", "C04", "F06", "P01", "P02"]
CACHE_PATH = BENCH_DIR / ".embed_cache.json"


def _key(loai: str, text: str) -> str:
    return hashlib.sha1(f"{MODEL}|{loai}|{text}".encode()).hexdigest()


def embed_with_cache(embedder: Any, docs: list[str], queries: list[str]
                     ) -> tuple[list[list[float]], list[list[float]]]:
    """Embed mẩu (embed_documents) và câu hỏi (embed_query) — hai task type KHÁC nhau
    của gemini, phải giữ đúng như VectorRagAdapter để hạng ở đây tái hiện đúng hạng
    mà EXP-006 đã dùng. Cache theo sha1(model|loại|text)."""
    cache: dict[str, list[float]] = {}
    if CACHE_PATH.exists():
        cache = json.loads(CACHE_PATH.read_text())

    thieu_doc = [t for t in docs if _key("doc", t) not in cache]
    if thieu_doc:
        for t, v in zip(thieu_doc, embed_lo(embedder, thieu_doc)):
            cache[_key("doc", t)] = v
    for q in queries:
        if _key("query", q) not in cache:
            cache[_key("query", q)] = _retry_429(lambda q=q: embedder.embed_query(q))

    CACHE_PATH.write_text(json.dumps(cache))
    return ([cache[_key("doc", t)] for t in docs],
            [cache[_key("query", q)] for q in queries])


def rank_all(qvec: list[float], vecs: list[list[float]]) -> list[int]:
    """Thứ tự TOÀN BỘ mẩu theo cosine giảm dần (top_k của adapters nhưng không cắt)."""
    import numpy as np
    m = np.asarray(vecs, dtype=float)
    q = np.asarray(qvec, dtype=float)
    sim = (m @ q) / (np.linalg.norm(m, axis=1) * np.linalg.norm(q) + 1e-12)
    return [int(i) for i in np.argsort(-sim)]


def needed_k_fact(q: dict[str, Any], order: list[int], texts_norm: list[str]) -> int | None:
    """k nhỏ nhất để văn bản top-k chứa đủ chuỗi đáp án; None = cả kho cũng không đủ
    (chuỗi không nằm nguyên văn trong mẩu nào — ví dụ đáp án bị cắt ngang biên mẩu)."""
    can_all = [norm(w) for w in q.get("expect_all", [])]
    can_any = [norm(w) for w in q.get("expect_any", [])]
    du_all: set[str] = set()
    du_any = not can_any
    for hang, idx in enumerate(order, start=1):
        t = texts_norm[idx]
        du_all.update(w for w in can_all if w in t)
        du_any = du_any or any(w in t for w in can_any)
        if len(du_all) == len(can_all) and du_any:
            return hang
    return None


def needed_k_file(q: dict[str, Any], order: list[int], rels: list[str]) -> int | None:
    """k nhỏ nhất để top-k có mẩu từ đủ mọi file nguồn; None = câu không khai file
    thật (nguồn dạng "(...)"), không áp dụng — cùng quy ước với grounded_of."""
    can = q.get("sources") or ([q["source"]] if q.get("source") else [])
    can = [s for s in can if not s.startswith("(")]
    if not can:
        return None
    con_thieu = set(can)
    for hang, idx in enumerate(order, start=1):
        con_thieu.discard(rels[idx])
        if not con_thieu:
            return hang
    return None  # không tới được: mọi file nguồn đều có mẩu trong kho


def pct(tu: int, mau: int) -> str:
    return f"{100 * tu / mau:5.1f}%" if mau else "    —"


def main() -> int:
    corpus = Path(os.environ["CORPUS_PATH"])
    chunks = chunk_corpus(corpus)
    rels = [rel for rel, _ in chunks]
    texts_norm = [norm(t) for _, t in chunks]

    de = yaml.safe_load((BENCH_DIR / "questions.yaml").read_text())
    cau_hoi = [q for q in de["questions"] if not q.get("expect_abstain")]
    print(f"Corpus: {len(chunks)} mẩu / {len(set(rels))} file · "
          f"đề v{de['meta']['version']}: {len(cau_hoi)} câu có đáp án")

    from langchain_google_genai import GoogleGenerativeAIEmbeddings
    embedder = GoogleGenerativeAIEmbeddings(model=MODEL)
    doc_vecs, q_vecs = embed_with_cache(
        embedder, [t for _, t in chunks], [q["question"] for q in cau_hoi])

    ket_qua = []
    for q, qvec in zip(cau_hoi, q_vecs):
        order = rank_all(qvec, doc_vecs)
        ket_qua.append({
            "id": q["id"], "group": q["group"],
            "k_fact": needed_k_fact(q, order, texts_norm),
            "k_file": needed_k_file(q, order, rels),
        })

    # ── Bảng độ phủ theo k ──────────────────────────────────────────────────
    co_file = [r for r in ket_qua if r["k_file"] is not None]
    print(f"\nĐộ phủ theo k (fact: n={len(ket_qua)} · file: n={len(co_file)}):")
    print(f"{'k':>4}  {'fact đủ':>8}  {'file đủ':>8}")
    for k in K_XET + [len(chunks)]:
        f_ok = sum(1 for r in ket_qua if r["k_fact"] is not None and r["k_fact"] <= k)
        s_ok = sum(1 for r in co_file if r["k_file"] <= k)
        print(f"{k:>4}  {pct(f_ok, len(ket_qua)):>8}  {pct(s_ok, len(co_file)):>8}")

    # ── Theo nhóm, tại k=5 và k=10 ─────────────────────────────────────────
    print("\nFact đủ theo nhóm:")
    print(f"{'nhóm':<14}{'n':>4}{'k=5':>8}{'k=10':>8}")
    for g in sorted({r["group"] for r in ket_qua}):
        nhom = [r for r in ket_qua if r["group"] == g]
        for_k = lambda k: sum(1 for r in nhom if r["k_fact"] is not None and r["k_fact"] <= k)  # noqa: E731
        print(f"{g:<14}{len(nhom):>4}{pct(for_k(5), len(nhom)):>8}{pct(for_k(10), len(nhom)):>8}")

    # ── Chi tiết: 6 câu trượt EXP-006 + mọi câu chưa đủ ở k=5 ──────────────
    print("\nChi tiết (6 câu trượt EXP-006 đánh ★; k_fact/k_file = cần k bằng này mới đủ):")
    dang_chu_y = [r for r in ket_qua
                  if r["id"] in TRUOT_EXP006 or r["k_fact"] is None or r["k_fact"] > 5
                  or (r["k_file"] is not None and r["k_file"] > 5)]
    for r in sorted(dang_chu_y, key=lambda r: (r["k_fact"] is None, r["k_fact"] or 0), reverse=True):
        sao = "★" if r["id"] in TRUOT_EXP006 else " "
        kf = "∞ (không mẩu nào chứa đủ chuỗi)" if r["k_fact"] is None else str(r["k_fact"])
        ks = "—" if r["k_file"] is None else str(r["k_file"])
        print(f"  {sao} {r['id']:<4} {r['group']:<12} k_fact={kf:<4} k_file={ks}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
