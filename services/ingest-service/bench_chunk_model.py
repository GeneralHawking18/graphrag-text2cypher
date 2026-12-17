"""Đo hai thứ về tầng trích xuất, không cần ground truth soạn tay và không cần Neo4j.

CHẾ ĐỘ `--sweep` (mặc định) — tìm cỡ cửa sổ phù hợp cho MỘT model cụ thể.

Ý tưởng: lượt trích với cửa sổ đủ lớn để chứa cả tài liệu KHÔNG THỂ mất quan hệ vì
biên — theo định nghĩa. Nó là mốc để đo phần mất do biên của các cấu hình nhỏ hơn.
Chiều ngược lại cũng đo được: quan hệ mà chỉ bản cửa sổ nhỏ tìm ra là phần mà bản
một-cửa-sổ bỏ sót do loãng chú ý.

CHẾ ĐỘ `--extract` + `--resolve` — đo cạnh rơi im lặng (EXP-002, bất biến I1/I3/I7 của
spec ingest-01 — đặc tả này không kèm repo; tóm tắt ở docs/experiments/EXP-002-entity-id-exact-match.md).

Vì sao phải thêm chế độ mới thay vì dùng `orphan_pct` của `--sweep`: §8.3 của spec chỉ
định dùng lại script này và không viết code đo mới, nhưng `orphan_pct` KHÔNG mang ngữ
nghĩa production, sai theo hai hướng ngược nhau —

  - nó đối chiếu đầu mút với các node khai báo TRONG CÙNG CHUNK, trong khi
    `nodes.py:58-96` gom node của CẢ LƯỢT NẠP rồi `neo4j_repository.py:98` ghi hết node
    trước, cạnh sau. Đầu mút khai báo ở chunk khác vẫn `MATCH` được. -> thổi phồng.
  - nó so bằng `norm()` (hạ chữ thường, gộp khoảng trắng), trong khi mapper `MERGE`
    và `MATCH` bằng chuỗi THÔ. -> giấu đúng cái sai đang cần tìm.

Nên chế độ mới đối chiếu chuỗi THÔ với tập node của CẢ LƯỢT. Trích một lần rồi lưu cache
JSON; mọi chiến lược phân giải sau đó chấm trên cache, không tốn thêm lượt gọi nào — nhờ
vậy cặp số trước–sau có thật mà chỉ trả tiền LLM đúng một lần.

Chạy:
    uv run python bench_chunk_model.py --extract --out bench_out/EXP-002-extract.json
    uv run python bench_chunk_model.py --resolve bench_out/EXP-002-extract.json \\
        --out bench_out/EXP-002-resolve.json
"""
import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from typing import Any, Dict, List, Set, Tuple

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

# Import để `src.core.config` đẩy GOOGLE_API_KEY từ `.env` vào `os.environ` — cùng cơ
# chế mà service dùng khi chạy local.
from src.core.config import settings
from src.features.knowledge_graph.ai.providers.gemini_chunk_extractor import (
    GeminiChunkExtractor,
)
from src.features.knowledge_graph.domain.entities.graph_entity import DocumentChunk
from src.features.knowledge_graph.infrastructure.document_loaders.markdown_loader import (
    LocalMarkdownLoader,
)

# Corpus nằm ngoài repo (`CORPUS_PATH`); bỏ trống thì dùng `bench/corpus_v4/` (23 file lõi,
# dựng bằng `bench/build_corpus_v4.py`).
CORPUS = os.environ.get("CORPUS_PATH") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "bench", "corpus_v4"
)
DOC = os.environ.get("BENCH_DOC") or os.path.join(CORPUS, "01-design", "01-product-design.md")
MODEL = os.environ.get("BENCH_MODEL", "google_genai:gemma-4-31b-it")

# Số chunk hỏng liên tiếp đủ để kết luận là hết hạn mức chứ không phải lỗi lẻ.
_MAX_CONSECUTIVE_FAILURES = 5

CLOSED_VOCAB = {
    "USES", "PART_OF", "BUILT_ON", "PROVIDES", "CREATED_BY", "USED_FOR", "SUPPORTS",
    "REQUIRES", "INTEGRATES_WITH", "ALTERNATIVE_TO", "IS_A", "MEASURES", "PRODUCES",
    "RUNS_ON", "STORES",
}

HEADERS = [("#", "H1"), ("##", "H2"), ("###", "H3")]


def norm(s: str) -> str:
    return " ".join(s.split()).lower()


def make_windows(text: str, ceiling: int, floor: int, overlap: int) -> List[str]:
    """Chia theo đúng chiến lược của loader: header -> trần -> gộp tới sàn."""
    md = MarkdownHeaderTextSplitter(headers_to_split_on=HEADERS, strip_headers=False)
    ts = RecursiveCharacterTextSplitter(chunk_size=ceiling, chunk_overlap=overlap)
    docs = ts.split_documents(md.split_text(text))

    merged: List[Document] = []
    buf = None
    for d in docs:
        if buf is None:
            buf = d
            continue
        fits = len(buf.page_content) + len(d.page_content) + 1 <= ceiling
        if len(buf.page_content) < floor and fits:
            buf = Document(page_content=f"{buf.page_content}\n{d.page_content}", metadata=buf.metadata)
        else:
            merged.append(buf)
            buf = d
    if buf is not None:
        if merged and len(buf.page_content) < floor and \
                len(merged[-1].page_content) + len(buf.page_content) + 1 <= ceiling:
            merged[-1] = Document(
                page_content=f"{merged[-1].page_content}\n{buf.page_content}",
                metadata=merged[-1].metadata,
            )
        else:
            merged.append(buf)
    return [m.page_content for m in merged]


async def run_config(
    extractor: GeminiChunkExtractor, text: str, ceiling: int, floor: int, overlap: int
) -> Dict:
    windows = make_windows(text, ceiling, floor, overlap)
    t0 = time.perf_counter()
    ids: Set[str] = set()
    pairs: Set[frozenset] = set()
    rels: List[str] = []
    orphans = 0
    edges = 0
    failed = 0

    for w in windows:
        try:
            g = await extractor.extract(DocumentChunk(content=w, metadata={"source_file": DOC}))
        except Exception:
            failed += 1
            continue
        declared = {norm(n.id) for n in g.nodes}
        ids |= declared
        for e in g.edges:
            edges += 1
            s, t = norm(e.source_id), norm(e.target_id)
            rels.append(e.type)
            if s not in declared or t not in declared:
                orphans += 1
                continue
            pairs.add(frozenset((s, t)))

    off_vocab = [r for r in rels if r not in CLOSED_VOCAB]
    near_dup = len(ids) - len({i.replace(" ", "") for i in ids})
    return {
        "windows": len(windows),
        "seconds": time.perf_counter() - t0,
        "failed": failed,
        "ids": ids,
        "pairs": pairs,
        "edges": edges,
        "orphan_pct": (orphans / edges * 100) if edges else 0.0,
        "off_vocab_pct": (len(off_vocab) / len(rels) * 100) if rels else 0.0,
        "near_dup": near_dup,
    }


async def run_sweep() -> None:
    text = open(DOC, encoding="utf-8").read()
    extractor = GeminiChunkExtractor(model_name=MODEL)
    print(f"Tài liệu: {os.path.basename(DOC)} — {len(text)} ký tự")
    print(f"Model:    {MODEL}\n")

    # Trần lớn hơn tài liệu -> đúng một cửa sổ -> không thể mất quan hệ vì biên.
    configs: List[Tuple[str, int, int, int]] = [
        ("trần  1000, sàn    0, ovl 100", 1000, 0, 100),
        ("trần  2000, sàn  600, ovl 200", 2000, 600, 200),
        ("trần  4000, sàn 1500, ovl 200", 4000, 1500, 200),
        ("trần  4000, sàn 1500, ovl 1000", 4000, 1500, 1000),
        ("trần 12000, sàn 1500, ovl 200", 12000, 1500, 200),
    ]

    results = {}
    for label, ceiling, floor, overlap in configs:
        r = await run_config(extractor, text, ceiling, floor, overlap)
        results[label] = r
        print(
            f"{label}  {r['windows']:2d} cửa sổ  {r['seconds']:6.1f}s  "
            f"thực thể {len(r['ids']):3d}  cặp {len(r['pairs']):3d}  "
            f"mồ côi {r['orphan_pct']:4.0f}%  ngoài từ vựng {r['off_vocab_pct']:4.0f}%  "
            f"id gần trùng {r['near_dup']}  lỗi {r['failed']}"
        )

    ref_label = configs[-1][0]
    ref = results[ref_label]["pairs"]
    print(f"\nMốc = {ref_label} (một cửa sổ, không mất quan hệ vì biên)")
    print("cấu hình                          phủ được mốc   tìm thêm ngoài mốc")
    for label in results:
        p = results[label]["pairs"]
        covered = len(p & ref) / len(ref) * 100 if ref else 0
        extra = len(p - ref)
        print(f"  {label:32s} {covered:5.0f}%          {extra:3d}")

    union = set().union(*(r["pairs"] for r in results.values()))
    print(f"\nHợp của mọi cấu hình: {len(union)} cặp")
    for label in results:
        p = results[label]["pairs"]
        print(f"  {label:32s} phủ {len(p) / len(union) * 100:5.0f}% hợp")


# ---------------------------------------------------------------------------
# EXP-002 — cạnh rơi im lặng, đo theo đúng ngữ nghĩa production
# ---------------------------------------------------------------------------


def canonical_key(raw: str) -> str:
    """Khoá danh tính của một `id`, theo mục 6.1 của spec ingest-01.

    NFC -> hạ chữ thường -> bỏ khoảng trắng, `-`, `_`, `.`

    Bước NFC đứng trước và không được bỏ: `ế` lưu được theo hai cách (dựng sẵn hoặc
    tổ hợp), nhìn giống hệt nhau trên màn hình nhưng máy coi là hai chuỗi khác nhau.
    Corpus có tiếng Việt nên đây là rủi ro thật. `bench_gazetteer.canonical_key` thiếu
    bước này, nên con số "38 nhóm" trong spec là ĐẾM THIẾU nếu corpus có dạng tổ hợp —
    chính chỗ spec ghi "chưa kiểm chứng" và giao cho lượt nạp mốc kiểm lại.

    Dấu `_` được GIỮ khi chuỗi toàn chữ hoa, để `MODEL_REGISTRY` (biến cấu hình) không
    gộp vào `Model Registry` (hệ thống). Đây là quy tắc SINH KHOÁ chứ không phải quy
    tắc SO SÁNH, vì Normalize chạy theo từng chunk nên không thể nhìn thấy cả hai dạng
    cùng lúc.

    Args:
        raw (str): `id` thô do LLM sinh ra.

    Returns:
        str: Khoá danh tính.
    """
    s = unicodedata.normalize("NFC", raw)
    if "_" in s and s.upper() == s:
        return re.sub(r"[\s\-.]+", "", s).lower()
    return re.sub(r"[\s\-_.]+", "", s).lower()


def _naive_key(raw: str) -> str:
    """Khoá KHÔNG có luật giữ `_`, chỉ dùng để đếm `blocked_code_identifier`."""
    return re.sub(r"[\s\-_.]+", "", unicodedata.normalize("NFC", raw)).lower()


def corpus_fingerprint(paths: List[str], root: str) -> str:
    """Vân tay của bộ tài liệu, để số đo truy được về đúng phiên bản corpus.

    Corpus nằm NGOÀI repo (`CORPUS_PATH`), nên không có commit nào ghim nó. Không có
    vân tay thì hai lần đo trên hai phiên bản corpus khác nhau trông giống hệt nhau.

    Args:
        paths (List[str]): Đường dẫn tuyệt đối các file.
        root (str): Thư mục gốc, để băm theo đường dẫn tương đối.

    Returns:
        str: 16 ký tự đầu của SHA-256.
    """
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(os.path.relpath(p, root).encode())
        h.update(open(p, "rb").read())
    return h.hexdigest()[:16]


async def run_extract(corpus: str, model: str, out: str) -> None:
    """Trích cả corpus MỘT LẦN bằng đúng loader và extractor của production, lưu cache.

    Dùng `LocalMarkdownLoader` chứ không phải `make_windows` của chế độ `--sweep`: đây
    là phép đo về production, nên mọi tham số băm phải đến từ `settings`, không đặt lại
    trong script.

    Cache giữ `id` THÔ. Mọi chuẩn hoá đều để dành cho `--resolve` chấm trên cache, nên
    thêm một chiến lược phân giải mới không tốn lượt gọi LLM nào.

    Args:
        corpus (str): Thư mục tài liệu.
        model (str): Tên model trích xuất.
        out (str): File JSON để ghi cache.
    """
    loader = LocalMarkdownLoader()
    chunks = await loader.load_and_split(corpus)
    files = sorted({c.metadata.get("source_file") for c in chunks if c.metadata.get("source_file")})

    print(f"Corpus: {corpus}")
    print(f"        {len(files)} file, {len(chunks)} chunk, vân tay {corpus_fingerprint(files, corpus)}")
    print(f"Model:  {model}")
    print(f"Băm:    trần {settings.CHUNK_SIZE}, sàn {settings.CHUNK_MIN_SIZE}, "
          f"chồng {settings.CHUNK_OVERLAP}\n")

    extractor = GeminiChunkExtractor(model_name=model)
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    failed = 0
    t0 = time.perf_counter()

    # Tuần tự, đúng như `extract_knowledge_node`. Chạy song song sẽ nhanh hơn nhưng dễ
    # chạm hạn mức, và một chunk hỏng vì hạn mức làm sai luôn con số cần đo.
    #
    # Cầu dao: hết hạn mức thì mọi chunk còn lại đều hỏng, nên chạy tiếp chỉ tốn thời
    # gian để sinh ra một cache thủng. Đo thật: `gemini-3.6-flash` free tier cho 20
    # lượt/ngày, lượt trích 115 chunk hỏng từ chunk 21 và chạy thêm 35 chunk vô ích
    # trước khi bị dừng tay.
    consecutive_failures = 0
    for i, chunk in enumerate(chunks):
        try:
            g = await extractor.extract(chunk)
            consecutive_failures = 0
        except Exception as e:
            failed += 1
            consecutive_failures += 1
            print(f"  chunk {i + 1}/{len(chunks)} LỖI: {e}", file=sys.stderr)
            if consecutive_failures >= _MAX_CONSECUTIVE_FAILURES:
                print(
                    f"\nDỪNG: {consecutive_failures} chunk hỏng liên tiếp — gần như chắc "
                    f"chắn là hết hạn mức, không phải lỗi của từng chunk.\n"
                    f"Đã trích {i + 1 - failed}/{len(chunks)} chunk. Cache vẫn được ghi "
                    f"để xem hình dạng dữ liệu, nhưng `--resolve` sẽ TỪ CHỐI chấm nó.",
                    file=sys.stderr,
                )
                failed += len(chunks) - i - 1
                break
            continue
        for n in g.nodes:
            nodes.append({"id": n.id, "type": n.type, "chunk": i,
                          "source_file": n.source_file})
        for e in g.edges:
            edges.append({"source_id": e.source_id, "target_id": e.target_id,
                          "type": e.type, "chunk": i, "source_file": e.source_file})
        if (i + 1) % 10 == 0 or i + 1 == len(chunks):
            print(f"  {i + 1}/{len(chunks)} chunk — {len(nodes)} node, {len(edges)} cạnh")

    doc = {
        "corpus": corpus,
        "corpus_files": len(files),
        "corpus_fingerprint": corpus_fingerprint(files, corpus),
        "model": model,
        "chunking": {"size": settings.CHUNK_SIZE, "min_size": settings.CHUNK_MIN_SIZE,
                     "overlap": settings.CHUNK_OVERLAP},
        "chunks": len(chunks),
        "failed_chunks": failed,
        "seconds": round(time.perf_counter() - t0, 1),
        "nodes": nodes,
        "edges": edges,
    }
    _write(out, doc)
    print(f"\n{len(nodes)} node, {len(edges)} cạnh, {failed} chunk lỗi, "
          f"{doc['seconds']}s -> {out}")


def cache_defect(cache: Dict[str, Any]) -> str:
    """Lý do một cache không được phép đưa vào sổ thí nghiệm, rỗng nếu nó lành.

    Chunk lỗi không chỉ làm mất cạnh của chính nó — nó rút luôn phần khai báo node của
    nó khỏi tập đối chiếu, nên những cạnh HOÀN TOÀN LÀNH ở chunk khác bỗng bị đếm thành
    cạnh rơi. Con số sai theo hướng nguy hiểm nhất: nó khẳng định có vấn đề ở đúng chỗ
    không có vấn đề gì, và khẳng định đó lại trùng khớp với giả thuyết đang muốn tin.

    Ca thật đã gặp: `gemini-3.6-flash` hết hạn mức free tier (20 lượt/ngày) giữa chừng,
    39/115 chunk hỏng. Không có chốt này thì cache đó vẫn chấm ra một bảng số đẹp đẽ và
    đi thẳng vào sổ.

    Args:
        cache (Dict[str, Any]): Tài liệu do `run_extract` ghi ra.

    Returns:
        str: Thông điệp lỗi, hoặc chuỗi rỗng nếu cache dùng được.
    """
    failed = cache.get("failed_chunks", 0)
    if not failed:
        return ""
    return (
        f"cache thủng {failed}/{cache.get('chunks', '?')} chunk — không chấm.\n"
        "Chunk lỗi rút luôn phần khai báo node của nó khỏi tập đối chiếu, nên cạnh "
        "lành ở chunk khác sẽ bị đếm nhầm thành cạnh rơi.\n"
        "Chạy lại lượt trích, hoặc --force-partial nếu chỉ cần xem hình dạng dữ liệu "
        "(con số KHÔNG được đưa vào sổ thí nghiệm)."
    )


def evaluate_resolution(cache: Dict[str, Any]) -> Dict[str, Any]:
    """Chấm các chiến lược phân giải đầu mút trên cache đã trích.

    Hai chiến lược, cùng một tập cạnh:

      `exact`      — hành vi HEAD. `_EDGE_MERGE` dùng `MATCH (:Entity {id: $source_id})`
                     với chuỗi thô, nên cạnh vào được DB KHI VÀ CHỈ KHI cả hai đầu mút
                     khớp đúng từng ký tự một `id` node nào đó của cùng lượt nạp.
      `canonical`  — đối chiếu bằng `canonical_key`.

    Chênh lệch giữa hai cột là biên cải thiện mà chuẩn hoá id có thể lấy được. Phần
    `hallucinated` là sàn: đầu mút không khớp kể cả sau chuẩn hoá, không phép chuẩn hoá
    nào cứu được, và `MERGE` nó thành node mới chỉ sinh ra node không nhãn.

    Args:
        cache (Dict[str, Any]): Tài liệu do `run_extract` ghi ra.

    Returns:
        Dict[str, Any]: Báo cáo, dùng đúng tên chỉ số của spec ingest-01.
    """
    nodes, edges = cache["nodes"], cache["edges"]
    raw_ids = [n["id"] for n in nodes]
    pool_exact: Set[str] = set(raw_ids)
    pool_canon: Set[str] = {canonical_key(i) for i in raw_ids}

    written_exact = 0
    recoverable = 0
    hallucinated = 0
    hallucinated_endpoints: Counter = Counter()
    recoverable_examples: List[Dict[str, str]] = []

    for e in edges:
        s, t = e["source_id"], e["target_id"]
        if s in pool_exact and t in pool_exact:
            written_exact += 1
            continue
        if canonical_key(s) in pool_canon and canonical_key(t) in pool_canon:
            recoverable += 1
            if len(recoverable_examples) < 20:
                recoverable_examples.append({
                    "source_id": s, "target_id": t, "type": e["type"],
                    "thiếu": s if s not in pool_exact else t,
                })
            continue
        hallucinated += 1
        for endpoint in (s, t):
            if canonical_key(endpoint) not in pool_canon:
                hallucinated_endpoints[endpoint] += 1

    # I1 — nhóm id thô cùng khoá danh tính. `merged_by_canonical` là số node thô sẽ
    # biến mất khi gộp: tổng cỡ nhóm trừ số nhóm.
    by_canon: Dict[str, Set[str]] = defaultdict(set)
    for i in raw_ids:
        by_canon[canonical_key(i)].add(i)
    groups = {k: sorted(v) for k, v in by_canon.items() if len(v) > 1}
    merged_by_canonical = sum(len(v) - 1 for v in groups.values())

    # `blocked_code_identifier` — nhóm mà luật giữ `_` đã TÁCH ra. Đếm bằng cách so khoá
    # ngây thơ (luôn bỏ `_`) với khoá thật: một nhóm ngây thơ vỡ thành nhiều khoá thật
    # nghĩa là luật đã chặn đúng một ca kiểu `MODEL_REGISTRY` / `Model Registry`.
    by_naive: Dict[str, Set[str]] = defaultdict(set)
    for i in raw_ids:
        by_naive[_naive_key(i)].add(i)
    blocked = {
        k: sorted(v) for k, v in by_naive.items()
        if len({canonical_key(x) for x in v}) > 1
    }

    canon_set = set(by_canon)
    plural = sorted((k, k + "s") for k in canon_set if k + "s" in canon_set)

    rel_types = Counter(e["type"] for e in edges)
    off_vocab = {r: c for r, c in rel_types.items() if r not in CLOSED_VOCAB}

    total = len(edges)
    pct = (lambda n: round(n / total * 100, 1) if total else 0.0)
    return {
        "edges_extracted": total,
        "unique_raw_ids": len(pool_exact),
        "unique_canonical_keys": len(pool_canon),
        # I3 + I7 — cặp số trước–sau của thí nghiệm này.
        "dropped_edges_exact": total - written_exact,
        "dropped_edges_exact_pct": pct(total - written_exact),
        "dropped_edges_canonical": hallucinated,
        "dropped_edges_canonical_pct": pct(hallucinated),
        "recoverable_by_canonical": recoverable,
        "recoverable_by_canonical_pct": pct(recoverable),
        # I1 — biên gộp danh tính, và rủi ro gộp oan.
        "canonical_groups": len(groups),
        "merged_by_canonical": merged_by_canonical,
        "blocked_code_identifier": len(blocked),
        "plural_candidates": len(plural),
        # I2 — để thay đổi về id không âm thầm làm hỏng từ vựng quan hệ.
        "relation_types": len(rel_types),
        "off_vocab_relations": sum(off_vocab.values()),
        "chi_tiết": {
            "nhóm_gộp": dict(sorted(groups.items())[:40]),
            "nhóm_bị_chặn": blocked,
            "ứng_viên_số_nhiều": plural[:40],
            "cạnh_cứu_được": recoverable_examples,
            "đầu_mút_bịa_nhiều_nhất": hallucinated_endpoints.most_common(20),
            "quan_hệ_ngoài_từ_vựng": off_vocab,
        },
    }


def print_resolution(rep: Dict[str, Any]) -> None:
    """In báo cáo phân giải dưới dạng bảng trước–sau."""
    print(f"Cạnh trích được: {rep['edges_extracted']}   "
          f"id thô: {rep['unique_raw_ids']}   khoá danh tính: {rep['unique_canonical_keys']}\n")
    print("chỉ số                              exact (HEAD)   canonical      Δ")
    rows = [
        ("cạnh rơi im lặng (I3)", rep["dropped_edges_exact"], rep["dropped_edges_canonical"]),
    ]
    for name, a, b in rows:
        print(f"  {name:33s} {a:6d}        {b:6d}   {b - a:+6d}")
    print(f"  {'tỉ lệ rơi':33s} {rep['dropped_edges_exact_pct']:5.1f}%        "
          f"{rep['dropped_edges_canonical_pct']:5.1f}%   "
          f"{rep['dropped_edges_canonical_pct'] - rep['dropped_edges_exact_pct']:+6.1f}")
    print(f"\n  cứu được nhờ chuẩn hoá:  {rep['recoverable_by_canonical']} cạnh "
          f"({rep['recoverable_by_canonical_pct']}%)")
    print(f"  sàn không cứu được:      {rep['dropped_edges_canonical']} cạnh "
          f"(đầu mút không khớp kể cả sau chuẩn hoá)")
    print(f"\n  I1  nhóm id cùng khoá:        {rep['canonical_groups']} nhóm, "
          f"gộp bớt {rep['merged_by_canonical']} node")
    print(f"      nhóm bị chặn (định danh mã): {rep['blocked_code_identifier']}")
    print(f"      ứng viên số nhiều:           {rep['plural_candidates']} cặp")
    print(f"  I2  loại quan hệ: {rep['relation_types']}   "
          f"ngoài từ vựng: {rep['off_vocab_relations']}")


def _write(path: str, doc: Dict[str, Any]) -> None:
    """Ghi JSON, tạo thư mục cha nếu thiếu."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sweep", action="store_true",
                    help="quét cỡ cửa sổ trên MỘT file (chế độ mặc định)")
    ap.add_argument("--extract", action="store_true",
                    help="trích cả corpus bằng loader production, lưu cache JSON")
    ap.add_argument("--resolve", metavar="CACHE",
                    help="chấm chiến lược phân giải đầu mút trên cache, không gọi LLM")
    ap.add_argument("--corpus", default=CORPUS, help="thư mục tài liệu cho --extract")
    ap.add_argument("--model", default=settings.LLM_MODEL, help="model cho --extract")
    ap.add_argument("--out", metavar="FILE", help="file JSON để ghi kết quả")
    ap.add_argument("--force-partial", action="store_true",
                    help="chấm cả cache có chunk lỗi — chỉ để xem hình dạng dữ liệu")
    args = ap.parse_args()

    if args.resolve:
        with open(args.resolve, encoding="utf-8") as f:
            cache = json.load(f)
        loi = cache_defect(cache)
        if loi and not args.force_partial:
            ap.error(loi)
        rep = evaluate_resolution(cache)
        if loi:
            rep["cache_thủng"] = cache.get("failed_chunks", 0)
            print(f"⚠️  {loi}\n")
        print_resolution(rep)
        if args.out:
            _write(args.out, {
                "exp": "EXP-002-entity-id-exact-match",
                "nguồn": args.resolve,
                "corpus_fingerprint": cache.get("corpus_fingerprint"),
                "model": cache.get("model"),
                "chunking": cache.get("chunking"),
                "chunks": cache.get("chunks"),
                "failed_chunks": cache.get("failed_chunks"),
                **rep,
            })
            print(f"\n-> {args.out}")
        return

    if args.extract:
        if not args.out:
            ap.error("--extract cần --out để cache không bay mất theo terminal")
        await run_extract(args.corpus, args.model, args.out)
        return

    await run_sweep()


if __name__ == "__main__":
    asyncio.run(main())
