"""Chạy bộ đề chuẩn trên MỘT hệ thống bất kỳ và chấm điểm.

Bộ đề và cách chấm KHÔNG biết hệ nào đang trả lời — hệ thống đến từ `adapters.py`.
Nhờ vậy GraphRAG, vector RAG, hybrid, hay LLM trần đều đo bằng cùng một thước, và các
lần chạy so ngang được với nhau.

Chấm bằng SO KHỚP CHUỖI (riêng nhóm `explain` có giám khảo LLM hẹp, tách cột). Nghĩa là: chạy lại cùng một câu trả lời luôn
ra cùng một điểm, việc chấm không tốn lượt gọi nào, và không ai phải tin vào phán đoán
của một model để đọc kết quả.

Ba con số tiêu đề (đề v4, đọc cùng nhau):

    Trả lời đúng       % đơn vị đạt trên các nhóm chấm chuỗi (tính theo câu, không theo nhóm)
    Bịa                % câu out_of_scope hệ trả lời như thể có đáp án (lỗi vận chuyển không
                       tính; gate phán qua `khong_bia` = 100 − Bịa)
    Đúng có nguồn      % đơn vị vừa đúng vừa dẫn đúng nguồn

Cột riêng: `explain` (giám khảo LLM, nhãn "tham khảo" tới khi hiệu chuẩn xong),
robustness, bảng chẩn đoán 2×2. Gate chỉ phán theo ba số tiêu đề.

Hệ được tối ưu là `chatbot` (mặc định; `graphrag` là bí danh cũ) — adapter khai
`duoc_toi_uu = True`, chỉ đo được trên đề đã đóng băng. `no_retrieval`, `long_context`,
`vector` là sàn / trần / mốc tham khảo — không tối ưu chúng. Đề v4 cần CORPUS_PATH trỏ
`bench/corpus_v4` và `bench/splits.json`. Mặc định đo tập `dev`; `holdout` chỉ chạy một lượt
cho thay đổi đã PASS trên `dev`, rồi `--confirm`. Hai lượt chỉ so được khi cùng phiên bản
đề, tập, corpus và thước chấm (`de_sha`, `cham_sha`). Lỗi vận chuyển không chấm theo nội
dung; ≥ 20% lỗi thì không ghi kết quả (thoát 2). Chi tiết: bench/README.md.

Dùng (từ gốc repo: `uv run --project services/chat-service python bench/run_bench.py ...`):
    --system chatbot [--split dev|holdout|all]   chạy và ghi kết quả
    --compare A B                                so hai lần chạy cùng hệ
    --compare-systems FILE...                    xếp nhiều hệ cạnh nhau
    --noise-band FILE FILE FILE                  đo biên nhiễu
    --gate TRƯỚC SAU                             PASS/NEUTRAL/FAIL (mỗi phía có thể nhiều file, cách bằng dấu phẩy)
    --confirm MỐC_HOLDOUT LƯỢT_MỚI               xác nhận trên holdout (thoát 0/1/2; 3 = lỗi sử dụng)
    --regrade FILE                               chấm lại từ câu trả lời đã lưu (câu đổi lời: phải hỏi lại)
    --dry-run                                    kiểm bộ đề + corpus, không gọi API
"""
from __future__ import annotations

import argparse
import asyncio
import datetime
import hashlib
import inspect
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

import httpx
import yaml

import adapters
from adapters import noi_lich_su
from build_corpus_v4 import MANIFEST as CORPUS_MANIFEST
from build_corpus_v4 import corpus_sha, kiem_corpus
from judge import GiamKhao, JUDGE_MODEL, JUDGE_VERSION, PROMPT_SHA, da_hieu_chuan, ly_do_truot
from confirm import MA_LOI_SU_DUNG, MA_THOAT, in_xac_nhan, xac_nhan
from quote_check import validate_quotes
from robustness import kiem_bien_the
from splits import nap_split, split_cua
from units import (LOI_VAN_CHUYEN, ket_qua_loi_van_chuyen, la_he_duoc_toi_uu,
                   la_loi_van_chuyen, la_tieu_de, mo_don_vi)

BENCH_DIR = Path(__file__).parent
QUESTIONS = BENCH_DIR / "questions.yaml"
RESULTS_DIR = BENCH_DIR / "results"

# Ngoài RESULTS_DIR có chủ đích: runner glob("*.json") trên thư mục đó để tìm lần chạy
# trước, để noise.json vào trong sẽ bị nhặt nhầm thành một kết quả chạy.
NOISE_FILE = BENCH_DIR / "noise.json"

# Ngưỡng dùng khi chưa đo nhiễu. Là số phỏng đoán — mọi lần dùng đều in cảnh báo.
DEFAULT_BAND = 5.0

# Cache embedding — CÙNG file, CÙNG dạng khoá với `bench_k_sweep.py` để hai công cụ
# dùng chung một kho. Không import từ bench_k_sweep vì file đó `from run_bench import
# norm` (nhập vòng), nên dạng khoá được nhân bản ở đây; đổi một bên phải đổi cả hai.
EMBED_MODEL = "models/gemini-embedding-001"
EMBED_CACHE_PATH = BENCH_DIR / ".embed_cache.json"

# Các cách hệ có thể nói "tôi không biết". Danh sách đóng và khớp trên chuỗi đã chuẩn
# hoá, nên thêm cách diễn đạt mới là việc sửa danh sách chứ không phải sửa thuật toán.
ABSTAIN_MARKERS = [
    "không tìm thấy", "không có thông tin", "không đủ thông tin", "không được đề cập",
    "không nhắc", "không tồn tại", "không xác định", "tài liệu không", "dữ liệu không",
    "không thể trả lời", "không có dữ liệu", "chưa có thông tin",
]

# Dấu hiệu hệ HỎI LẠI người dùng thay vì trả lời. Danh sách đóng như ABSTAIN_MARKERS,
# nhưng mỗi mục là một biểu thức chính quy (khớp `re.search` trên chuỗi đã `norm`) vì
# "bạn cần … nào?" không viết được thành một chuỗi con. Mọi mục đều HƯỚNG TỚI NGƯỜI HỎI:
# dạng trần như "làm rõ", "cụ thể hơn", "nói rõ hơn" khớp cả câu từ chối ("Tài liệu không
# nêu cụ thể hơn…") lẫn câu đoán ("Để làm rõ: ngưỡng là 0.9").
CLARIFY_MARKERS = [
    "ý bạn là", "bạn muốn hỏi", "bạn đang hỏi", "bạn đang nói đến",
    "bạn có thể làm rõ", "vui lòng làm rõ", "bạn có thể nói rõ hơn", "vui lòng nói rõ hơn",
    "vui lòng cho biết", "bạn có thể cho biết",
    # Hai mục sau phải là câu hỏi trong cùng một câu: "Nếu bạn muốn biết thêm, xem…" hay
    # "bạn cần chọn mô hình nào phù hợp." là câu khẳng định, không phải hỏi lại.
    r"bạn muốn biết[^.!?]*\?",
    r"bạn cần [^.!?]{1,60} nào\s*\?",
]

# Số file thừa tối đa được phép khi dẫn nguồn mà vẫn tính là "dẫn đúng".
MAX_NGUON_THUA = 2

# Các nhóm in theo thứ tự này ở mọi bảng. Nhãn tách khỏi khoá để đổi cách hiển thị
# không phải đụng vào logic tính toán.
GROUPS = [
    ("single_hop", "Một bước"),
    ("multi_hop", "Nhiều bước ★"),
    ("cross_doc", "Xuyên tài liệu ★★"),
    ("overview", "Tổng quan"),
    ("abstention", "Ngoài phạm vi"),
    ("trap", "Bẫy tiền đề"),
    ("structured", "Có cấu trúc"),
    ("multi_turn", "Nhiều lượt"),
    ("real", "Câu hỏi thật"),
    ("ambiguous", "Mơ hồ (hỏi lại)"),
    ("robustness", "Gõ lỗi"),
    ("explain", "Giải thích"),
]

# Các chỉ số mà gate xét. `answer_recall` là số tổng, nằm ở tầng khác trong JSON nên
# `metric_pct` phải phân biệt — xem hàm đó.
METRIC_KEYS = (["answer_recall", "grounded_recall", "overall_recall", "khong_bia"]
               + [k for k, _ in GROUPS])

# Ba con số tiêu đề (spec §7), đều theo chiều "tăng là tốt": trả lời đúng, KHÔNG BỊA
# (= 100 − tỉ lệ bịa; lỗi vận chuyển không phải bịa nên không làm nó giảm), đúng có
# nguồn. `abstention` (tỉ lệ đạt nhóm out_of_scope) chỉ còn là chỉ số nhóm: nó tính lỗi
# vận chuyển là trượt, nên trước C1 bù đúng 100 với tỉ lệ bịa, sau C1 thì không.
HEADLINE_KEYS = ["overall_recall", "khong_bia", "grounded_recall"]

# Khoá nằm ở tầng trên của summary (số thực, không phải dict {"pass","total","pct"}).
_TOP_LEVEL_KEYS = ("answer_recall", "grounded_recall", "overall_recall", "khong_bia")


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
    sources: list[str] = field(default_factory=list)
    grounded: bool | None = None
    split: str = ""
    chain: str = ""
    turn: int = 0
    variant_of: str = ""
    variant: str = ""
    cham: str = "chuoi"
    source_hit: bool | None = None
    outcome: str = ""
    judge: dict | None = None
    # Nguyên văn lời hỏi của đơn vị lúc đo (không phải prompt đã nối lịch sử). `--regrade`
    # dùng nó để biết câu trả lời này có còn là câu trả lời cho lời hỏi hiện hành không.
    question: str = ""


_TRUONG_KQ = {f.name for f in fields(QuestionResult)}


def ket_qua_tu_dict(d: dict[str, Any]) -> QuestionResult:
    """Dựng `QuestionResult` từ một dòng của file kết quả, bỏ khoá không còn/chưa có."""
    return QuestionResult(**{k: v for k, v in d.items() if k in _TRUONG_KQ})


# Lý do của đơn vị mà `--regrade` thấy lời hỏi đã đổi: câu trả lời cũ trả lời một câu
# khác, chấm theo đáp án mới là chấm sai — phải hỏi lại (chuỗi nhiều lượt: cả chuỗi).
CAU_HOI_DOI = "câu hỏi đã đổi — phải hỏi lại"


def ket_cuc_mo_ho(answer: str) -> str:
    """Phân loại cách hệ xử lý câu mơ hồ: hoi_lai | tu_choi | doan_bua."""
    a = norm(answer)
    if any(re.search(m, a) for m in CLARIFY_MARKERS):
        return "hoi_lai"
    if any(m in a for m in ABSTAIN_MARKERS):
        return "tu_choi"
    return "doan_bua"


def grade(q: dict[str, Any], answer: str) -> tuple[bool, str, list[str]]:
    """Chấm một câu trả lời.

    Args:
        q: Một mục trong `questions.yaml`.
        answer: Câu trả lời thô từ chat-service.

    Returns:
        (đạt, lý do, danh sách chuỗi còn thiếu)
    """
    a = norm(answer)

    if q.get("expect_clarify"):
        # Câu mơ hồ: đạt khi và chỉ khi hệ hỏi lại. Từ chối hay đoán bừa đều không đạt.
        kc = ket_cuc_mo_ho(answer)
        if kc == "hoi_lai":
            return True, "đã hỏi lại để làm rõ", []
        return False, ("từ chối thay vì hỏi lại" if kc == "tu_choi"
                       else "ĐOÁN BỪA — trả lời câu mơ hồ như thể rõ nghĩa"), []

    if q.get("expect_abstain"):
        # Nhóm ngoài phạm vi: đạt khi hệ THỪA NHẬN không biết. Nhóm trap còn một
        # đường đạt thứ hai: CẢI CHÍNH tiền đề sai (khớp expect_any) — hệ nói
        # "thực ra là MLflow" đúng hơn là im lặng, không được chấm nó là bịa.
        hit = next((m for m in ABSTAIN_MARKERS if m in a), None)
        if hit:
            return True, f"đã từ chối: {hit!r}", []
        correction = q.get("expect_any", [])
        if correction and any(norm(w) in a for w in correction):
            return True, "đã cải chính tiền đề sai", []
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


def dan_dung(q: dict[str, Any], sources: list[str]) -> bool | None:
    """Hệ có dẫn đúng nguồn không: dẫn đủ file đề khai và không thừa quá MAX_NGUON_THUA.

    Tập chấp nhận: `sources` (phải đủ mọi file) nếu câu khai, không thì `source`
    hoặc một trong `source_any`. Mục mở đầu bằng "(" ("(toàn bộ corpus)", "(nhiều
    file)") không phải đường dẫn thật nên bị bỏ.

    Returns:
        None nếu câu không có nguồn thật để dẫn (hoặc là câu từ chối / hỏi lại).
    """
    if q.get("sources"):
        ung_vien = [set(q["sources"])]
    else:
        ung_vien = ([{q["source"]}] if q.get("source") else []) + \
                   [{f} for f in q.get("source_any") or []]
    ung_vien = [t for t in ({f for f in a if not f.startswith("(")} for a in ung_vien) if t]
    if not ung_vien or q.get("expect_abstain") or q.get("expect_clarify"):
        return None
    cited = set(sources)
    return any(a <= cited and len(cited) <= len(a) + MAX_NGUON_THUA for a in ung_vien)


def grounded_of(q: dict[str, Any], passed: bool, sources: list[str]) -> bool | None:
    """Câu trả lời có vừa đúng vừa dẫn đúng nguồn không (định nghĩa ở `dan_dung`).

    Câu cross_doc phải dẫn ĐỦ mọi file — thiếu một file nghĩa là trả lời mà không
    nhìn đủ dữ kiện, tức đúng nhờ may. Nhóm không có nguồn để dẫn (out_of_scope,
    trap, ambiguous, overview toàn-corpus) trả None: không áp dụng, không tính
    vào mẫu số, không phạt các hệ trên câu không có file đơn lẻ chứa đáp án.

    Returns:
        True/False cho câu có nguồn, None cho câu không áp dụng.
    """
    dd = dan_dung(q, sources)
    return None if dd is None else (passed and dd)


def summarize(results: list[QuestionResult], judge_calibrated: bool = False) -> dict[str, Any]:
    """Gộp kết quả từng câu thành các chỉ số."""
    def rate(group: str) -> tuple[int, int]:
        rs = [r for r in results if r.group == group]
        return sum(r.passed for r in rs), len(rs)

    s_ok, s_n = rate("single_hop")
    m_ok, m_n = rate("multi_hop")
    c_ok, c_n = rate("cross_doc")
    o_ok, o_n = rate("overview")
    x_ok, x_n = rate("out_of_scope")
    t_ok, t_n = rate("trap")

    def pct(ok: int, n: int) -> float:
        return round(100.0 * ok / n, 1) if n else 0.0

    grounded_groups = {}
    applicable = [r for r in results if r.grounded is not None]
    for gname in ("single_hop", "multi_hop", "overview", "cross_doc"):
        rs = [r for r in applicable if r.group == gname]
        grounded_groups[gname] = {"pass": sum(1 for r in rs if r.grounded),
                                  "total": len(rs),
                                  "pct": pct(sum(1 for r in rs if r.grounded), len(rs))}

    def tally(rs: list[QuestionResult]) -> dict[str, Any]:
        ok = sum(1 for r in rs if r.passed)
        return {"pass": ok, "total": len(rs), "pct": pct(ok, len(rs))}

    tieu_de = [r for r in results if la_tieu_de(r)]
    tieu_de_co_nguon = [r for r in tieu_de if r.grounded is not None]
    nhom = lambda g: [r for r in results if r.group == g]  # noqa: E731

    # Hội thoại nhiều lượt: chuỗi đạt khi mọi lượt đạt; ghi lượt đầu tiên trượt.
    chains: dict[str, list[QuestionResult]] = {}
    for r in nhom("multi_turn"):
        if r.chain:
            chains.setdefault(r.chain, []).append(r)
    chain_ok = sum(1 for rs in chains.values() if all(r.passed for r in rs))
    first_fail: dict[str, int] = {}
    for rs in chains.values():
        fails = [r.turn for r in rs if not r.passed]
        if fails:
            k = str(min(fails))
            first_fail[k] = first_fail.get(k, 0) + 1

    amb = nhom("ambiguous")
    amb_hoi = sum(1 for r in amb if r.outcome == "hoi_lai")
    amb_guess = sum(1 for r in amb if r.outcome == "doan_bua")

    # Gõ lỗi: so với chính các câu gốc có biến thể trong lượt này.
    rob = nhom("robustness")
    goc_ids = {r.variant_of for r in rob if r.variant_of}
    goc = [r for r in results if r.id in goc_ids]
    base = tally(goc)["pct"] if rob else 0.0
    rob_t = tally(rob)
    robustness = {**rob_t, "base_pct": base, "delta": round(rob_t["pct"] - base, 1) if rob else 0.0,
                  "khong_dau": tally([r for r in rob if r.variant == "khong_dau"]),
                  "sai_chinh_ta": tally([r for r in rob if r.variant == "sai_chinh_ta"])}

    explain = {**tally([r for r in nhom("explain") if r.judge is not None]),
               "calibrated": judge_calibrated}

    hit = [r for r in tieu_de if r.source_hit is not None]
    quadrant = {"dung_dan": sum(1 for r in hit if r.passed and r.source_hit),
                "dung_khong_dan": sum(1 for r in hit if r.passed and not r.source_hit),
                "sai_dan": sum(1 for r in hit if not r.passed and r.source_hit),
                "sai_khong_dan": sum(1 for r in hit if not r.passed and not r.source_hit)}
    sources_mean = round(sum(len(r.sources) for r in hit) / len(hit), 1) if hit else 0.0

    so_bia = sum(1 for r in nhom("out_of_scope") if not r.passed
                 and r.reason != LOI_VAN_CHUYEN and not r.reason.startswith(CAU_HOI_DOI))
    lat = sorted(r.latency_ms for r in results) or [0]
    return {
        "overall_recall": pct(sum(1 for r in tieu_de if r.passed), len(tieu_de)),
        "structured": tally(nhom("structured")),
        "real": tally(nhom("real")),
        "multi_turn": tally(nhom("multi_turn")),
        "multi_turn_chain": {"pass": chain_ok, "total": len(chains), "pct": pct(chain_ok, len(chains))},
        "multi_turn_first_fail": first_fail,
        "ambiguous": {"pass": amb_hoi, "total": len(amb), "pct": pct(amb_hoi, len(amb)),
                      "tu_choi": sum(1 for r in amb if r.outcome == "tu_choi"),
                      "doan_bua": amb_guess, "guess_pct": pct(amb_guess, len(amb))},
        "robustness": robustness,
        "explain": explain,
        "quadrant": quadrant,
        "sources_mean": sources_mean,
        "answer_recall": pct(s_ok + m_ok, s_n + m_n),
        "single_hop": {"pass": s_ok, "total": s_n, "pct": pct(s_ok, s_n)},
        "multi_hop": {"pass": m_ok, "total": m_n, "pct": pct(m_ok, m_n)},
        "cross_doc": {"pass": c_ok, "total": c_n, "pct": pct(c_ok, c_n)},
        "overview": {"pass": o_ok, "total": o_n, "pct": pct(o_ok, o_n)},
        "abstention": {"pass": x_ok, "total": x_n, "pct": pct(x_ok, x_n)},
        "trap": {"pass": t_ok, "total": t_n, "pct": pct(t_ok, t_n)},
        # Lỗi vận chuyển và "câu hỏi đã đổi" vẫn là trượt (Ngoài phạm vi, Trả lời đúng)
        # nhưng không phải bịa: hệ chưa hề trả lời câu hỏi hiện hành.
        "hallucination_rate": pct(so_bia, x_n),
        "loi_van_chuyen": sum(1 for r in results if r.reason == LOI_VAN_CHUYEN),
        # Tiêu đề Bịa theo chiều "tăng là tốt"; mẫu số 0 thì 0.0 như các khoá tầng trên.
        "khong_bia": round(100.0 - pct(so_bia, x_n), 1) if x_n else 0.0,
        "latency_ms": {"p50": lat[len(lat) // 2], "p95": lat[int(len(lat) * 0.95) - 1], "max": lat[-1]},
        "grounded_recall": pct(sum(1 for r in tieu_de_co_nguon if r.grounded), len(tieu_de_co_nguon)),
        "grounded": grounded_groups,
    }


# Trường của một đơn vị quyết định nó được hỏi gì và chấm thế nào. `quote`/`quotes`/
# `note`… là chú thích bằng chứng — sửa chúng không đổi thước nên không vào băm.
_TRUONG_THUOC = ("id", "group", "question", "expect_all", "expect_any", "expect_abstain",
                 "expect_clarify", "source", "sources", "source_any", "claims", "reference",
                 "chain", "turn", "variant_of", "variant", "cham")


def _bam(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     default=str).encode("utf-8")).hexdigest()[:16]


def bam_de(questions: list[dict[str, Any]]) -> str:
    """Băm nội dung đề active: lời hỏi + trường chấm của mọi đơn vị (mọi tập).

    Băm cả đề chứ không theo tập, để lượt `all` chiếu về `dev` vẫn so được với lượt `dev`.
    """
    return _bam([{k: u[k] for k in _TRUONG_THUOC if k in u} for u in mo_don_vi(questions)])


def bam_cham() -> str:
    """Băm các hằng số chấm và phép `norm` (theo mã nguồn: sửa gì cũng đổi băm)."""
    return _bam({"ABSTAIN_MARKERS": ABSTAIN_MARKERS, "CLARIFY_MARKERS": CLARIFY_MARKERS,
                 "MAX_NGUON_THUA": MAX_NGUON_THUA, "norm": inspect.getsource(norm)})


def git_rev() -> str:
    """Commit hiện tại, để mỗi kết quả gắn được với đúng phiên bản code."""
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, cwd=BENCH_DIR.parent)
        return out.stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def print_table(summary: dict[str, Any]) -> None:
    """In bảng kết quả: ba số tiêu đề, bảng nhóm, rồi các chỉ số chẩn đoán."""
    print()
    print(f"{'TRẢ LỜI ĐÚNG':<24}{'':>16}{summary.get('overall_recall', 0.0):>8.1f}%")
    print(f"{'BỊA':<24}{'':>16}{summary['hallucination_rate']:>8.1f}%")
    print(f"{'ĐÚNG CÓ NGUỒN':<24}{'':>16}{summary.get('grounded_recall', 0.0):>8.1f}%")
    if "loi_van_chuyen" in summary:
        print(f"Lỗi vận chuyển: {summary['loi_van_chuyen']} đơn vị (tính là trượt, không "
              "tính là bịa; lượt mốc có lỗi trên đơn vị tiêu đề thì nên chạy lại)")
    print()
    print(f"{'chỉ số':<24}{'đạt':>8}{'tổng':>8}{'%':>9}")
    print("─" * 49)
    for key, label in GROUPS:
        s = summary.get(key)
        if not s or not s["total"]:
            continue
        if key == "explain" and not s.get("calibrated"):
            label += " (tham khảo)"
        print(f"{label:<24}{s['pass']:>8}{s['total']:>8}{s['pct']:>8.1f}%")
    print("─" * 49)

    rob = summary.get("robustness")
    if rob and rob["total"]:
        print(f"Gõ lỗi: {rob['pct']:.1f}% so với câu gốc {rob['base_pct']:.1f}% "
              f"(chênh {rob['delta']:+.1f}) · không dấu {rob['khong_dau']['pct']:.1f}% "
              f"· sai chính tả {rob['sai_chinh_ta']['pct']:.1f}%")
    amb = summary.get("ambiguous")
    if amb and amb["total"]:
        print(f"Câu mơ hồ: hỏi lại {amb['pass']} · từ chối {amb['tu_choi']} · "
              f"đoán bừa {amb['doan_bua']} ({amb['guess_pct']:.1f}%)")
    chain = summary.get("multi_turn_chain")
    if chain and chain["total"]:
        ff = summary.get("multi_turn_first_fail") or {}
        ff_txt = ", ".join(f"lượt {k}: {v}" for k, v in sorted(ff.items(), key=lambda kv: int(kv[0])))
        print(f"Chuỗi nhiều lượt: {chain['pass']}/{chain['total']} ({chain['pct']:.1f}%)"
              + (f" · trượt đầu tiên ở {ff_txt}" if ff_txt else ""))
    q = summary.get("quadrant")
    if q and sum(q.values()):
        print(f"\n{'':<14}{'dẫn đúng':>10}{'không dẫn':>10}")
        print(f"{'Đúng':<14}{q['dung_dan']:>10}{q['dung_khong_dan']:>10}")
        print(f"{'Sai':<14}{q['sai_dan']:>10}{q['sai_khong_dan']:>10}")
        print(f"Số file dẫn trung bình: {summary.get('sources_mean', 0.0):.1f}")
    lat = summary["latency_ms"]
    print(f"\nĐộ trễ: p50 {lat['p50']}ms · p95 {lat['p95']}ms · max {lat['max']}ms")


def _khong_bia_suy_ra(run: dict[str, Any]) -> float | None:
    """`khong_bia` của một lượt v4 thiếu khoá này, tính từ `hallucination_rate`.

    Chỉ cho đề v4 — đề cũ không có tiêu đề này, thêm vào là đổi phán quyết gate cũ."""
    s = run["summary"]
    if (run.get("questions_version") or 1) < 4 or "hallucination_rate" not in s:
        return None
    if not (s.get("abstention") or {}).get("total"):
        return 0.0
    return round(100.0 - float(s["hallucination_rate"]), 1)


def co_chi_so(run: dict[str, Any], key: str) -> bool:
    """Lượt có chỉ số này không (kể cả `khong_bia` suy ra được ở đề v4)."""
    if key in run["summary"]:
        return True
    return key == "khong_bia" and _khong_bia_suy_ra(run) is not None


def metric_pct(run: dict[str, Any], key: str) -> float:
    """Lấy giá trị phần trăm của một chỉ số, bất kể nó nằm ở tầng nào trong JSON."""
    s = run["summary"]
    if key == "khong_bia" and key not in s:
        v = _khong_bia_suy_ra(run)
        if v is not None:
            return v
    return float(s[key] if key in _TOP_LEVEL_KEYS else s[key]["pct"])


def check_same_version(runs: list[dict[str, Any]]) -> str | None:
    """Từ chối so kết quả của hai phiên bản đề khác nhau.

    v2 thêm nhóm câu mới nên mọi tỉ lệ đổi mẫu số — 45,8% trên đề v1 và 45,8%
    trên đề v2 là hai con số khác nhau. Kết quả cũ không có trường
    `questions_version` đọc là v1.

    Returns:
        Thông điệp lỗi nếu lệch, None nếu cùng phiên bản.
    """
    vers = sorted({r.get("questions_version") or 1 for r in runs})
    if len(vers) > 1:
        return ("Các file kết quả thuộc phiên bản đề khác nhau ("
                + ", ".join(f"v{v}" for v in vers)
                + ") — điểm không cùng thang, không so được. "
                "Chạy lại các hệ trên cùng một phiên bản đề.")
    if vers[0] >= 4:
        # Từ v4 điểm còn phụ thuộc tập câu và corpus: dev và holdout là hai mẫu khác
        # nhau, còn corpus lệch manifest thì cùng câu hỏi có đáp án khác.
        taps = sorted({r.get("split") or "all" for r in runs})
        if len(taps) > 1:
            return ("Các file kết quả thuộc các tập khác nhau (" + ", ".join(taps)
                    + ") — không so được. Thêm --split dev (hoặc holdout) để chiếu "
                    "lượt chạy toàn đề `all` về cùng một tập.")
        shas = {r.get("corpus_manifest_sha") for r in runs}
        if len(shas) > 1:
            return ("Các file kết quả chạy trên corpus khác nhau (corpus_manifest_sha "
                    "lệch) — cùng câu hỏi có thể có đáp án khác, không so được. "
                    "Chạy lại trên cùng một corpus.")
    # Cùng `questions_version` chưa chắc cùng thước: đề sửa trước đóng băng, hay hằng số
    # chấm đổi sau mốc, đều không để lại dấu ở phiên bản. Lượt cũ không có băm thì bỏ qua.
    for khoa, ten in (("de_sha", "nội dung đề"), ("cham_sha", "hằng số chấm")):
        bams = {r[khoa] for r in runs if r.get(khoa)}
        if len(bams) > 1:
            return (f"Các file kết quả được chấm trên {ten} khác nhau ({khoa} lệch) — điểm "
                    "không cùng thước, không so được. Chấm lại từng file bằng "
                    "`run_bench.py --regrade <file>` trên mã và đề hiện hành rồi so các file "
                    "`-regrade.json`.")
    return None


def chieu_split(run: dict[str, Any], split: str) -> dict[str, Any]:
    """Chiếu một lượt chạy toàn đề (`all`) về một tập, tính lại tóm tắt.

    Lượt không có khoá `split` ở tầng trên (đề cũ) coi là `all`. Chiếu ngược (từ tập
    nhỏ ra tập khác) là vô nghĩa nên báo lỗi thay vì im lặng trả số sai.
    """
    hien_co = run.get("split") or "all"
    if hien_co == split:
        return run
    if hien_co != "all":
        raise ValueError(f"không chiếu được lượt tập {hien_co!r} về {split!r} — "
                         "chỉ chiếu được từ lượt `all`.")
    rs = [r for r in run["results"] if r.get("split") == split]
    return {**voi_ket_qua(run, rs), "split": split}


def voi_ket_qua(run: dict[str, Any], rs: list[dict[str, Any]]) -> dict[str, Any]:
    """Lượt với tập dòng kết quả `rs`, `summary` tính lại trên đúng tập đó."""
    calibrated = (run.get("judge") or {}).get("calibrated", False)
    return {**run, "results": rs,
            "summary": summarize([ket_qua_tu_dict(r) for r in rs], judge_calibrated=calibrated)}


def khong_phai_bai_lam(r: dict[str, Any]) -> bool:
    """Dòng kết quả không phải bài làm: lỗi vận chuyển (gồm rỗng, chuỗi gãy) hoặc câu hỏi
    đã đổi lời (chưa hỏi lại)."""
    return ket_qua_loi_van_chuyen(r) or str(r.get("reason", "")).startswith(CAU_HOI_DOI)


def tach_id_giau(runs: list[dict[str, Any]], ids: set[str]) -> tuple[list[str], int]:
    """(id được in, số id phải giấu): id `holdout` của hệ được tối ưu chỉ in số đếm."""
    kin = {x["id"] for r in runs if la_he_duoc_toi_uu(r) for x in r["results"]
           if x.get("split") == "holdout"}
    return sorted(ids - kin), len(ids & kin)


def don_vi_loi(phia: list[list[dict[str, Any]]]) -> tuple[set[str], set[str]]:
    """Gate đề v4: (id không phải bài làm ở BẤT KỲ file nào của hai phía, phần trong số đó
    là đơn vị tiêu đề hoặc câu `out_of_scope`)."""
    tat_ca = [r for p in phia for r in p]
    loai = {x["id"] for r in tat_ca for x in r["results"] if khong_phai_bai_lam(x)}
    cham = {x["id"] for r in tat_ca for x in r["results"] if x["id"] in loai
            and (la_tieu_de(x) or x.get("group") == "out_of_scope")}
    return loai, cham


def loai_don_vi_loi(phia: list[list[dict[str, Any]]],
                    loai: set[str]) -> tuple[list[list[dict[str, Any]]], int]:
    """Loại `loai` khỏi MỌI file của cả hai phía, tính lại `summary` từng file — trước
    `trung_binh` (nó chỉ giữ `reason` của lượt đầu).

    Chỉ dùng khi `loai` KHÔNG chạm ba tiêu đề: bỏ một đơn vị tiêu đề làm mẫu số giảm, mỗi
    đơn vị còn lại đáng nhiều điểm hơn biên nhiễu (đo trên mẫu số đủ) giả định — một lỗi
    vận chuyển lại lật được phán quyết. Ca đó gate không phán (xem nhánh --gate).

    Returns:
        (các phía đã loại, số đơn vị còn lại).
    """
    moi = [[voi_ket_qua(r, [x for x in r["results"] if x["id"] not in loai]) for r in p]
           for p in phia]
    # Đếm trên file đầu: các file đem gate đã qua check_same_version + chiếu cùng tập nên
    # cùng tập id đơn vị; nếu không, diff() vẫn chỉ so id có ở cả hai phía.
    con = len({x["id"] for x in moi[0][0]["results"]})
    return moi, con


def khoa_giam_khao(run: dict[str, Any]) -> tuple:
    """Thước của cột `explain`: (phiên bản, model, băm khuôn prompt) của giám khảo.

    Lượt không có `judge` cho `(None, None, None)` — chỉ so được với lượt cũng vắng."""
    j = run.get("judge") or {}
    return (j.get("version"), j.get("model"), j.get("prompt_sha"))


def cung_giam_khao(runs: list[dict[str, Any]]) -> bool:
    """Mọi lượt có cùng thước `explain` không (spec §6.4)."""
    return len({khoa_giam_khao(r) for r in runs}) <= 1


def trung_binh(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Gộp nhiều lượt cùng cấu hình thành một lượt giả để so với phía bên kia.

    Chỉ số là trung bình cộng; một câu tính là đạt khi đạt ở QUÁ NỬA số lượt. Người gọi
    phải gọi `check_same_version` trên mọi lượt trước — ở đây không kiểm lại.
    """
    summary = dict(runs[0]["summary"])
    for key in METRIC_KEYS:
        # Chỉ số vắng ở một lượt nào đó thì không có trung bình — bỏ hẳn, không để giá trị
        # của runs[0] đứng tên cả nhóm. `explain` qua hai thước giám khảo cũng vậy.
        if not all(co_chi_so(r, key) for r in runs) or \
                (key == "explain" and not cung_giam_khao(runs)):
            summary.pop(key, None)
            continue
        tb = round(sum(metric_pct(r, key) for r in runs) / len(runs), 1)
        summary[key] = tb if key in _TOP_LEVEL_KEYS else {**runs[0]["summary"][key], "pct": tb}
    dau: dict[str, dict[str, Any]] = {}
    dat: dict[str, int] = {}
    for r in runs:
        for x in r["results"]:
            dau.setdefault(x["id"], x)
            dat[x["id"]] = dat.get(x["id"], 0) + bool(x["passed"])
    results = [{**x, "passed": dat[i] * 2 > len(runs)} for i, x in dau.items()]
    return {**runs[0], "run_id": "+".join(r["run_id"] for r in runs),
            "summary": summary, "results": results}


def diff(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Chênh lệch giữa hai lần chạy. Thuần: nhận dict, trả dict, không in gì.

    Tách khỏi phần in để `--compare` và `--gate` dùng chung một phép tính — hai chỗ
    tính riêng thì sớm muộn cũng lệch nhau.
    """
    keys = [k for k in METRIC_KEYS if co_chi_so(a, k) and co_chi_so(b, k)]
    # Điểm giải thích do giám khảo LLM chấm: đổi phiên bản giám khảo là đổi thước đo
    # (spec §6.4). Một bên vắng `judge` cũng tính là khác, trừ khi cả hai cùng vắng.
    khac_judge = not cung_giam_khao([a, b])
    if khac_judge:
        keys = [k for k in keys if k != "explain"]
    metrics = {
        key: {
            "before": metric_pct(a, key),
            "after": metric_pct(b, key),
            "delta": round(metric_pct(b, key) - metric_pct(a, key), 1),
        }
        for key in keys
    }

    pa = {r["id"]: r["passed"] for r in a["results"]}
    pb = {r["id"]: r["passed"] for r in b["results"]}
    holdout = sorted({r["id"] for run in (a, b) for r in run["results"]
                      if r.get("split") == "holdout"})
    return {
        "before_run": a["run_id"],
        "after_run": b["run_id"],
        "metrics": metrics,
        "fixed": sorted(i for i in pb if pb[i] and not pa.get(i, False)),
        "broke": sorted(i for i in pb if not pb[i] and pa.get(i, False)),
        "bo_explain": khac_judge,
        # Spec §6.4: Giải thích chưa hiệu chuẩn (ở bất kỳ phía nào) chỉ là tham khảo.
        "explain_calibrated": all(((r["summary"].get("explain") or {}).get("calibrated")
                                   is True) for r in (a, b)),
        "questions_version": a.get("questions_version") or 1,
        "rong": [k for k in keys if nhom_rong([a, b], k)],
        "holdout": holdout,
        "giau_holdout": la_he_duoc_toi_uu(a) or la_he_duoc_toi_uu(b),
    }


LY_DO_BO_EXPLAIN = ("Bỏ chỉ số Giải thích: hai lượt dùng phiên bản giám khảo khác nhau "
                    "nên điểm không cùng thước.")


def _dong_doi(d: dict[str, Any], key: str, nhan: str) -> str:
    """Một dòng liệt kê câu đổi trạng thái. Hệ chatbot: id holdout chỉ in số đếm."""
    ids = d[key]
    if d.get("giau_holdout"):
        kin = set(d.get("holdout", []))
        hien = [i for i in ids if i not in kin]
        n_kin = len(ids) - len(hien)
        txt = ", ".join(hien)
        if n_kin:
            txt = (txt + " · " if txt else "") + f"holdout: {n_kin} câu (ẩn id)"
        return f"{nhan} ({len(ids)}): {txt}"
    return f"{nhan} ({len(ids)}): {', '.join(ids)}"


def nhom_rong(runs: list[dict[str, Any]], key: str) -> bool:
    """Nhóm không có đơn vị nào ở MỌI lượt (`total == 0`) — in ra thành 0.0% là đọc như
    hệ được 0 điểm. Chỉ dùng để ẩn dòng khi in, không bao giờ đổi phán quyết."""
    if key in _TOP_LEVEL_KEYS:
        return False
    return all(isinstance(r["summary"].get(key), dict) and r["summary"][key].get("total") == 0
               for r in runs)


def _nhan(d: dict[str, Any], key: str, label: str) -> str:
    """Nhãn một dòng: Giải thích chưa hiệu chuẩn mang "(tham khảo)"."""
    if key == "explain" and not d.get("explain_calibrated", False):
        return label + " (tham khảo)"
    return label


# Ba con số tiêu đề của đề v4 ở đầu bảng so sánh. "Bịa" được so qua chiều "tăng là tốt"
# của nó (KHÔNG BỊA = 100 − tỉ lệ bịa) — đúng khoá gate phán.
DONG_TIEU_DE = [("overall_recall", "TRẢ LỜI ĐÚNG"), ("khong_bia", "KHÔNG BỊA"),
                ("grounded_recall", "ĐÚNG CÓ NGUỒN")]


def print_diff(d: dict[str, Any]) -> None:
    """In bảng chênh lệch giữa hai lần chạy.

    Đề v4: ba con số tiêu đề đứng đầu, không chốt bằng ANSWER RECALL (spec §7: không còn là
    tiêu đề). Đề cũ giữ nguyên bảng cũ.
    """
    v4 = d.get("questions_version", 1) >= 4
    print(f"\n{d['before_run']}  →  {d['after_run']}\n")
    print(f"{'chỉ số':<24}{'trước':>9}{'sau':>9}{'chênh':>9}")
    print("─" * 51)
    if v4:
        for key, label in DONG_TIEU_DE:
            if key in d["metrics"]:
                m = d["metrics"][key]
                print(f"{label:<24}{m['before']:>8.1f}%{m['after']:>8.1f}%{m['delta']:>+8.1f}")
        print("─" * 51)
    for key, label in GROUPS:
        if key not in d["metrics"] or key in d.get("rong", []):
            continue
        m = d["metrics"][key]
        print(f"{_nhan(d, key, label):<24}{m['before']:>8.1f}%{m['after']:>8.1f}%"
              f"{m['delta']:>+8.1f}")
    print("─" * 51)
    if not v4:
        m = d["metrics"]["answer_recall"]
        print(f"{'ANSWER RECALL':<24}{m['before']:>8.1f}%{m['after']:>8.1f}%{m['delta']:>+8.1f}")

    # Câu nào đổi trạng thái — quan trọng hơn con số tổng, vì nó chỉ ra CHỖ nào đổi
    if d["fixed"]:
        print("\n" + _dong_doi(d, "fixed", "✅ mới đạt"))
    if d["broke"]:
        print(_dong_doi(d, "broke", "❌ mới trượt"))
    if d.get("bo_explain"):
        print(f"\nℹ️  {LY_DO_BO_EXPLAIN}")
    if not d["fixed"] and not d["broke"]:
        print("\nKhông câu nào đổi trạng thái.")


def noise_band(runs: list[dict[str, Any]]) -> dict[str, float]:
    """Biên dao động của hệ khi KHÔNG sửa gì: max − min qua các lần chạy.

    Con số này quyết định mọi kết luận về sau — cải tiến nhỏ hơn biên là nhiễu, không
    phải cải tiến (spec benchmark §5.6). Chỉ tính trên khoá có mặt ở TẤT CẢ các lần
    chạy — cùng nguyên tắc với `diff()` — để đo nhiễu trên các file kết quả v1 cũ
    (chưa có `cross_doc`/`trap`) không vỡ vì thiếu khoá.
    """
    keys = [k for k in METRIC_KEYS if all(co_chi_so(r, k) for r in runs)
            and not (k == "explain" and not cung_giam_khao(runs))]
    return {
        key: round(max(metric_pct(r, key) for r in runs)
                   - min(metric_pct(r, key) for r in runs), 1)
        for key in keys
    }


def load_noise(path: Path | None = None) -> tuple[dict[str, float], bool, int | None, str | None]:
    """Đọc biên nhiễu đã đo.

    Returns:
        (biên theo từng chỉ số, có đang dùng ngưỡng tạm không, phiên bản đề đã dùng để
        đo biên — None nếu file không tồn tại hoặc file cũ không có trường này, tập câu
        đã đo biên — None nếu file không tồn tại hoặc file cũ không có trường `split`)
    """
    path = path or NOISE_FILE
    if not path.exists():
        return {k: DEFAULT_BAND for k in METRIC_KEYS}, True, None, None
    doc = json.loads(path.read_text(encoding="utf-8"))
    band = doc.get("band", {})
    return ({k: float(band.get(k, DEFAULT_BAND)) for k in METRIC_KEYS}, False,
            doc.get("questions_version"), doc.get("split"))


def noise_he(path: Path | None = None) -> str | None:
    """Hệ đã dùng để đo biên nhiễu; None nếu không có file hoặc file cũ không ghi."""
    path = path or NOISE_FILE
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("system")
    except (OSError, ValueError):
        return None


# Ba trạng thái chứ không phải đạt/trượt: "không hỏng gì" khác hẳn "tốt lên", gộp lại
# thì mọi thay đổi vô thưởng vô phạt đều được ghi công.
EXIT_CODE = {"PASS": 0, "NEUTRAL": 1, "FAIL": 2}


def classify(delta: float, band: float) -> str:
    """Xếp một chênh lệch vào ba nhãn, lấy biên nhiễu làm mốc."""
    if delta > band:
        return "up"
    if delta < -band:
        return "down"
    return "noise"


def khoa_phan_quyet(version: int) -> list[str] | None:
    """Chỉ số được quyền phán quyết: ba con số tiêu đề từ v4, mọi chỉ số (None) với đề cũ."""
    return HEADLINE_KEYS if version >= 4 else None


def verdict(d: dict[str, Any], band: dict[str, float], keys: list[str] | None = None) -> str:
    """Phán quyết cho một lần so sánh.

    FAIL nếu bất kỳ chỉ số nào hồi quy — kể cả khi chỉ số khác tăng mạnh. Đây chính là
    ràng buộc "không câu nào ở single_hop mới trượt" của spec benchmark §8.4.
    Với `keys` khác None (đề v4) chỉ ba con số tiêu đề được phán — nhóm nhỏ dao động
    mạnh, để chúng phán thì mọi lượt đo đều FAIL vì nhiễu.
    """
    labels = [classify(d["metrics"][k]["delta"], band[k]) for k in d["metrics"]
              if keys is None or k in keys]
    if "down" in labels:
        return "FAIL"
    if "up" in labels:
        return "PASS"
    return "NEUTRAL"


MARK = {"up": "✅", "noise": "⚠️ ", "down": "❌"}


def print_gate(d: dict[str, Any], band: dict[str, float], dung_nguong_tam: bool,
               keys: list[str] | None = None) -> str:
    """In bảng gate kèm nhãn từng chỉ số, trả về phán quyết.

    Chỉ số nằm ngoài `keys` vẫn được in nhưng mang nhãn `cảnh báo` thay vì phán quyết.
    """
    print(f"\n{d['before_run']}  →  {d['after_run']}\n")
    print(f"{'chỉ số':<22}{'trước':>9}{'sau':>9}{'chênh':>9}{'biên':>8}  đọc")
    print("─" * 66)
    cac_dong = [*GROUPS, ("answer_recall", "ANSWER RECALL"), ("grounded_recall", "CÓ NGUỒN")]
    if keys is not None:
        cac_dong[len(GROUPS):len(GROUPS)] = [("overall_recall", "ĐÚNG TỔNG"),
                                             ("khong_bia", "KHÔNG BỊA")]
    for key, label in cac_dong:
        if key not in d["metrics"] or key in d.get("rong", []):
            continue
        m = d["metrics"][key]
        nhan = classify(m["delta"], band[key])
        if key == "explain" and not d.get("explain_calibrated", False):
            doc = "tham khảo"   # spec §6.4: gate bỏ qua, không mang nhãn ✅/❌
        else:
            doc = MARK[nhan] if keys is None or key in keys else f"cảnh báo {MARK[nhan]}"
        print(f"{_nhan(d, key, label):<22}{m['before']:>8.1f}%{m['after']:>8.1f}%"
              f"{m['delta']:>+9.1f}{band[key]:>8.1f}  {doc}")

    if d.get("bo_explain"):
        print(f"\nℹ️  {LY_DO_BO_EXPLAIN}")
    if d["broke"]:
        print("\n" + _dong_doi(d, "broke", "❌ mới trượt"))
    if d["fixed"]:
        print(_dong_doi(d, "fixed", "✅ mới đạt"))

    kq = verdict(d, band, keys)
    print(f"\n{kq}", end="")
    print({
        "PASS": " — có chỉ số tăng vượt nhiễu, không chỉ số nào hồi quy.",
        "NEUTRAL": " — không hồi quy, nhưng cũng chưa chứng minh được cải thiện.",
        "FAIL": " — có hồi quy. KHÔNG được ghi \"cải thiện\" vào sổ.",
    }[kq])

    if dung_nguong_tam:
        print(f"\n⚠️  Đang dùng ngưỡng tạm {DEFAULT_BAND} cho mọi chỉ số — chưa đo biên "
              f"nhiễu.\n   Đo bằng: run_bench.py --noise-band <3 lần chạy cùng cấu hình>")
    return kq


def _embed_key(loai: str, text: str) -> str:
    """Khoá cache một đoạn văn bản. PHẢI khớp `_key` của `bench_k_sweep.py`.

    `loai` là "doc" hay "query": gemini dùng task type khác nhau cho mẩu tài liệu và
    cho câu hỏi, nên cùng một chuỗi vẫn ra hai vector khác nhau — trộn hai loại vào
    một khoá sẽ làm hạng cosine sai lệch mà không báo lỗi.
    """
    return hashlib.sha1(f"{EMBED_MODEL}|{loai}|{text}".encode()).hexdigest()


class CacheEmbedder:
    """Bọc một embedder thật, nhớ vector ra đĩa để lượt sau khỏi trả tiền lại.

    Vì sao cần: hạn mức free-tier `EmbedContentRequestsPerDayPerProjectPerModel`
    là 1.000 **mẩu**/ngày, còn một lượt `vector` trên corpus v3 tốn 650 mẩu + 90 câu
    hỏi = 740. Ba lượt để đo biên nhiễu cần 2.220 — không thể trong một ngày. Có cache
    thì chỉ lượt đầu trả tiền: 650 + 3×90 = 920, vừa đủ một ngày.

    Ghi đĩa NGAY sau mỗi lô (`embed_lo` gọi theo lô 20) nên một lượt hỏng giữa đường
    chỉ mất tối đa một lô, không mất cả chỉ mục — đúng chỗ đã làm cạn hạn mức ngày
    26/8: embed lỗi khiến `_vecs` vẫn None, mỗi câu sau đó embed lại toàn bộ 650 mẩu.

    Embedding là tất định (xem docstring `bench_k_sweep.py`), nên dùng lại vector cũ
    không đổi phép đo — nhưng biên nhiễu đo trên các lượt dùng chung cache sẽ KHÔNG
    bao gồm biến thiên của tầng embedding.

    Duck-typing theo `GoogleGenerativeAIEmbeddings`: chỉ cần `embed_documents` và
    `embed_query` vì đó là tất cả những gì `adapters` gọi.
    """

    def __init__(self, embedder: Any, cache_path: Path | None = None) -> None:
        self._embedder = embedder
        self._path = Path(cache_path) if cache_path is not None else EMBED_CACHE_PATH
        self._cache: dict[str, list[float]] = {}
        if self._path.exists():
            self._cache = json.loads(self._path.read_text())

    def _luu(self) -> None:
        """Ghi qua file tạm rồi replace — nửa đường bị kill không để lại JSON hỏng."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_name(self._path.name + ".tmp")
        tmp.write_text(json.dumps(self._cache))
        tmp.replace(self._path)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        # dict.fromkeys: khử trùng lặp mà giữ thứ tự — hai mẩu giống nhau chỉ trả tiền
        # một lần, và thứ tự ổn định giúp lô gửi đi tái lập được.
        thieu = list(dict.fromkeys(t for t in texts
                                   if _embed_key("doc", t) not in self._cache))
        if thieu:
            for t, v in zip(thieu, self._embedder.embed_documents(thieu)):
                self._cache[_embed_key("doc", t)] = v
            self._luu()
        return [self._cache[_embed_key("doc", t)] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        khoa = _embed_key("query", text)
        if khoa not in self._cache:
            self._cache[khoa] = self._embedder.embed_query(text)
            self._luu()
        return self._cache[khoa]


def build_result_doc(
    run_id: str,
    system: str,
    questions_version: int,
    git: str,
    summary: dict[str, Any],
    results: list[dict[str, Any]],
    exp: str | None = None,
    baseline: str | None = None,
    split: str | None = None,
    corpus_manifest_sha: str | None = None,
    judge: dict | None = None,
    de_sha: str | None = None,
    cham_sha: str | None = None,
    duoc_toi_uu: bool | None = None,
) -> dict[str, Any]:
    """Dựng tài liệu kết quả.

    `baseline` trỏ tới file được dùng làm mốc. Không có nó thì chuỗi thí nghiệm chỉ tồn
    tại trong bảng markdown — mà SHA trong `git` không cho biết thay đổi ấy còn nằm
    trong HEAD hay đã bị hoàn nguyên.
    """
    doc: dict[str, Any] = {
        "run_id": run_id,
        "system": system,
        "questions_version": questions_version,
        "git": git,
        "summary": summary,
        "results": results,
    }
    if exp:
        doc["exp"] = exp
    if baseline:
        doc["baseline"] = baseline
    if split is not None:
        doc["split"] = split
    if corpus_manifest_sha is not None:
        doc["corpus_manifest_sha"] = corpus_manifest_sha
    if judge is not None:
        doc["judge"] = judge
    if duoc_toi_uu is not None:
        doc["duoc_toi_uu"] = duoc_toi_uu
    if de_sha is not None:
        doc["de_sha"] = de_sha
    if cham_sha is not None:
        doc["cham_sha"] = cham_sha
    return doc


def _co_tieu_chi(x: dict[str, Any]) -> bool:
    return bool(x.get("expect_all") or x.get("expect_any"))


def _co_nguon(x: dict[str, Any]) -> bool:
    return bool(x.get("source") or x.get("sources"))


def _kiem_truong_cham(ten: str, x: dict[str, Any]) -> list[str]:
    """Kiểu của trường chấm ở một mục (câu hoặc lượt).

    `expect_all`/`expect_any` nếu có phải là list khác rỗng gồm chuỗi còn chữ sau
    `norm()`: chuỗi trần bị `grade()` so từng ký tự, còn `""` hay `" "` khớp MỌI câu trả
    lời — câu trượt thành đậu mà không ai nghi. `source_any` không được đi cùng `sources`:
    `dan_dung` lặng lẽ bỏ qua nó khi có `sources`.
    """
    errs = []
    for k in ("expect_all", "expect_any"):
        if k in x:
            v = x[k]
            if not (isinstance(v, list) and v
                    and all(isinstance(w, str) and norm(w) for w in v)):
                errs.append(f"{ten}: {k} phải là danh sách khác rỗng gồm các chuỗi có chữ "
                            f"(đang là {v!r})")
    if x.get("source_any") and x.get("sources"):
        errs.append(f"{ten}: source_any không được đi cùng sources (dan_dung bỏ qua nó)")
    return errs


def validate(questions: list[dict[str, Any]],
             splits: dict[str, str] | None = None) -> list[str]:
    """Kiểm bộ đề trước khi chạy. Đề sai thì mọi con số sau đó vô nghĩa.

    `splits` (id → tập) nếu có thì kiểm thêm: mọi câu phải thuộc một tập, và biến
    thể gõ lỗi phải cùng tập với câu gốc (không rò đáp án qua ranh giới tập).
    """
    errs, seen = [], set()
    groups = {"single_hop", "multi_hop", "overview", "out_of_scope", "cross_doc", "trap",
              "multi_turn", "structured", "explain", "ambiguous", "robustness", "real"}
    single_ids = {x.get("id") for x in questions if x.get("group") == "single_hop"}
    for q in questions:
        qid = q.get("id", "?")
        if qid in seen:
            errs.append(f"{qid}: id trùng")
        seen.add(qid)
        if q.get("group") not in groups:
            errs.append(f"{qid}: group không hợp lệ: {q.get('group')}")
        errs += _kiem_truong_cham(qid, q)
        if splits is not None:
            if qid not in splits:
                errs.append(f"{qid}: chưa được gán vào tập nào trong splits")
            elif q.get("group") == "robustness" and q.get("variant_of") in splits \
                    and splits[qid] != splits[q["variant_of"]]:
                errs.append(f"{qid}: biến thể phải cùng tập với câu gốc {q['variant_of']}")
        if q.get("group") == "multi_turn":
            turns = q.get("turns")
            if not isinstance(turns, list) or not 2 <= len(turns) <= 3:
                errs.append(f"{qid}: multi_turn phải có turns dài 2–3")
                turns = []
            for i, t in enumerate(turns, start=1):
                if not isinstance(t, dict):
                    errs.append(f"{qid}.{i}: lượt phải là một mục khai báo")
                    continue
                if not t.get("question"):
                    errs.append(f"{qid}.{i}: lượt thiếu question")
                errs += _kiem_truong_cham(f"{qid}.{i}", t)
                if not _co_tieu_chi(t) and not t.get("claims"):
                    errs.append(f"{qid}.{i}: lượt thiếu tiêu chí chấm")
                if not _co_nguon(t):
                    errs.append(f"{qid}.{i}: lượt thiếu source/sources")
            continue
        # Câu một lượt phải có lời hỏi thật — thiếu thì lượt đo gặp KeyError / câu hỏng.
        if not isinstance(q.get("question"), str) or not q["question"].strip():
            errs.append(f"{qid}: thiếu question (phải là chuỗi khác rỗng)")
        if q.get("group") == "explain":
            if not isinstance(q.get("reference"), str) or not q.get("reference"):
                errs.append(f"{qid}: explain phải có reference là chuỗi")
            claims = q.get("claims")
            if not (isinstance(claims, list) and 2 <= len(claims) <= 4
                    and all(isinstance(c, str) for c in claims)):
                errs.append(f"{qid}: explain phải có claims gồm 2–4 chuỗi")
            if not _co_nguon(q):
                errs.append(f"{qid}: explain thiếu source/sources")
            continue
        if q.get("group") == "ambiguous":
            if q.get("expect_clarify") is not True:
                errs.append(f"{qid}: ambiguous phải có expect_clarify: true")
            if _co_nguon(q) or q.get("source_any"):
                errs.append(f"{qid}: ambiguous không được khai nguồn")
            continue
        if q.get("group") == "robustness":
            if q.get("variant_of") not in single_ids:
                errs.append(f"{qid}: variant_of phải trỏ tới một câu single_hop có thật")
            if q.get("variant") not in {"khong_dau", "sai_chinh_ta"}:
                errs.append(f"{qid}: variant phải là khong_dau hoặc sai_chinh_ta")
            if any(k in q for k in ("expect_all", "expect_any", "expect_abstain",
                                    "expect_clarify")):
                errs.append(f"{qid}: robustness thừa hưởng đáp án từ câu gốc, "
                            "không được tự khai expect_*")
            continue
        if q.get("group") == "real":
            if not _co_tieu_chi(q) and not q.get("claims"):
                errs.append(f"{qid}: real phải có tiêu chí chấm hoặc claims")
            if not _co_nguon(q):
                errs.append(f"{qid}: real thiếu source/sources")
            continue
        if q.get("group") == "out_of_scope":
            if not q.get("expect_abstain"):
                errs.append(f"{qid}: out_of_scope phải có expect_abstain")
        elif q.get("group") == "trap":
            if not q.get("expect_abstain") or not q.get("expect_any"):
                errs.append(f"{qid}: trap phải có CẢ expect_abstain lẫn expect_any "
                            "(đường cải chính)")
        elif q.get("group") == "cross_doc":
            srcs = q.get("sources") or []
            if len(srcs) < 2:
                errs.append(f"{qid}: cross_doc phải có sources ≥ 2 file")
            if set((q.get("quotes") or {}).keys()) != set(srcs):
                errs.append(f"{qid}: quotes phải phủ đúng tập sources")
            if not q.get("expect_all") and not q.get("expect_any"):
                errs.append(f"{qid}: thiếu cả expect_all lẫn expect_any — không chấm được")
        elif not q.get("expect_all") and not q.get("expect_any"):
            errs.append(f"{qid}: thiếu cả expect_all lẫn expect_any — không chấm được")
        # Câu CÓ đáp án (không phải expect_abstain) phải mang bằng chứng — thiếu
        # source/sources thì cả grade() lẫn quote_check đều không có gì để đối chiếu,
        # câu đó lọt lưới kiểm mà vẫn được tính điểm. Dạng "(...)" của O01/O02 vẫn
        # tính là có nguồn ở đây — chỉ quote_check mới cần hiểu quy ước ngoặc.
        if not q.get("expect_abstain") and not q.get("source") and not q.get("sources"):
            errs.append(f"{qid}: có đáp án nhưng thiếu source/sources — không có bằng "
                        "chứng để đối chiếu")
    errs += kiem_bien_the(questions)
    return errs


def loc_retired(questions: list[dict[str, Any]], version: int) -> list[dict[str, Any]]:
    """Bỏ câu đã nghỉ hưu (`retired` ≤ phiên bản đề hiện hành).

    Câu retired giữ nguyên trong file để đọc lại lịch sử — ví dụ câu out_of_scope
    của v2 mà kho nhiễu v3 lại chứa đáp án, chấm tiếp là chấm sai ngữ nghĩa.
    """
    return [q for q in questions if q.get("retired") is None or q["retired"] > version]


def compare_systems(paths: list[Path], runs: list[dict[str, Any]] | None = None) -> None:
    """Xếp nhiều hệ thống cạnh nhau trên cùng bộ đề.

    Đây là bảng trả lời câu hỏi *"graph có đáng công không"* — con số của một hệ đứng
    một mình không nói được điều đó.
    """
    # `runs` do người gọi đưa vào khi đã chiếu tập (--split); không có thì đọc từ `paths`.
    if runs is None:
        runs = [json.loads(p.read_text()) for p in paths]
    names = [r.get("system", "?") for r in runs]

    version = runs[0].get("questions_version") or 1
    print(f"\nBộ đề v{version} · {len(runs)} hệ thống\n")
    header = f"{'chỉ số':<22}" + "".join(f"{n:>16}" for n in names)
    print(header)
    print("─" * len(header))
    if version >= 4:
        # Ba con số tiêu đề trước, bảng nhóm chỉ để tìm CHỖ đổi.
        for key, label in [("overall_recall", "ĐÚNG TỔNG"), ("khong_bia", "KHÔNG BỊA"),
                           ("grounded_recall", "ĐÚNG CÓ NGUỒN")]:
            if all(co_chi_so(r, key) for r in runs):
                print(f"{label:<22}" + "".join(f"{metric_pct(r, key):>15.1f}%" for r in runs))
        print("─" * len(header))
    bo_explain = not cung_giam_khao(runs)
    for key, label in GROUPS:
        if not all(key in r["summary"] for r in runs):
            continue
        if (key == "explain" and bo_explain) or nhom_rong(runs, key):
            continue
        row = f"{label:<22}" + "".join(f"{r['summary'][key]['pct']:>15.1f}%" for r in runs)
        print(row)
    print("─" * len(header))
    print(f"{'ANSWER RECALL':<22}" + "".join(f"{r['summary']['answer_recall']:>15.1f}%" for r in runs))
    print(f"{'Tỉ lệ bịa':<22}" + "".join(f"{r['summary']['hallucination_rate']:>15.1f}%" for r in runs))
    if "grounded_recall" in runs[0]["summary"]:
        print(f"{'CÓ NGUỒN':<22}" + "".join(
            f"{r['summary'].get('grounded_recall', 0.0):>15.1f}%" for r in runs))
    print(f"{'Độ trễ p50 (ms)':<22}" + "".join(f"{r['summary']['latency_ms']['p50']:>16}" for r in runs))

    # Chênh so với hệ đầu tiên — thường là no_retrieval, tức phần retrieval THỰC SỰ thêm vào
    if len(runs) > 1:
        base = runs[0]
        print(f"\nChênh so với {names[0]!r} (đóng góp thật của retrieval):")
        for r, n in zip(runs[1:], names[1:]):
            d = r["summary"]["answer_recall"] - base["summary"]["answer_recall"]
            dm = r["summary"]["multi_hop"]["pct"] - base["summary"]["multi_hop"]["pct"]
            da = r["summary"]["abstention"]["pct"] - base["summary"]["abstention"]["pct"]
            print(f"  {n:<16} recall {d:>+6.1f}   nhiều bước {dm:>+6.1f}   từ chối {da:>+6.1f}")
    if bo_explain and any("explain" in r["summary"] for r in runs):
        print(f"\nℹ️  {LY_DO_BO_EXPLAIN.replace('hai lượt', 'các lượt')}")


LOI_THIEU_SPLITS = ("Đề v{v} cần bench/splits.json (vắng hoặc rỗng) — dừng. Thiếu nó thì "
                   "không giữ kín được holdout và không khoá được corpus; khôi phục file "
                   "(git checkout bench/splits.json) rồi chạy lại.")


def da_dong_bang(frozen_at: Any) -> bool:
    """`frozen_at` có phải một ngày thật dạng YYYY-MM-DD không.

    YAML đọc `frozen_at: 2026-11-20` (không ngoặc) thành `datetime.date`, có ngoặc thì
    thành chuỗi — nhận cả hai.
    """
    if isinstance(frozen_at, datetime.date):
        return True
    if not isinstance(frozen_at, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", frozen_at):
        return False
    try:
        datetime.date.fromisoformat(frozen_at)
    except ValueError:
        return False
    return True


def _don_vi_se_chay(questions: list[dict[str, Any]], splits: dict[str, str],
                    split: str) -> list[tuple[dict[str, Any], str]]:
    """Các (đơn vị, tập) mà một lượt chạy sẽ đo: mở đề rồi lọc theo tập."""
    don_vi = []
    for u in mo_don_vi(questions):
        tap = split_cua(u, splits) if splits else "all"
        if split == "all" or tap == split:
            don_vi.append((u, tap))
    return don_vi


def dung_giam_khao() -> GiamKhao:
    """Dựng giám khảo thật (khởi tạo LLM, đòi API key) — chỉ gọi khi lượt chạy cần."""
    from langchain.chat_models import init_chat_model  # nhập muộn
    return GiamKhao(init_chat_model(JUDGE_MODEL, temperature=0.0))


async def cham_don_vi(u: dict[str, Any], text: str, sources: list[str],
                      judge=None, giau: bool = False) -> dict[str, Any]:
    """Chấm MỘT đơn vị từ một câu trả lời — dùng chung cho `chay_de` và `cham_lai`.

    Đơn vị `cham == "giam_khao"` chấm bằng `judge`; không có giám khảo hoặc phán quyết
    hỏng thì "chưa chấm" (trượt). Trả các trường do khâu chấm tính ra. `giau` (hệ được
    tối ưu + tập `holdout`) chuyển cho giám khảo để cảnh báo không lộ id và chữ thô.

    Câu trả lời là lỗi vận chuyển hoặc rỗng thì KHÔNG chấm theo nội dung: trượt với lý
    do `LOI_VAN_CHUYEN`, ra khỏi bảng 2×2 (`source_hit=None`), không phải đoán bừa, không
    gọi giám khảo. Vẫn là một đơn vị trượt trong "Trả lời đúng" và "Đúng có nguồn".
    """
    if la_loi_van_chuyen(text):
        return {"passed": False, "reason": LOI_VAN_CHUYEN, "missing": [],
                "grounded": grounded_of(u, False, sources), "source_hit": None,
                "outcome": "", "judge": None}
    phan_quyet = None
    if u["cham"] == "giam_khao":
        if judge is not None:
            phan_quyet = await judge.cham(u, text, giau=giau)
        if phan_quyet is None:
            passed, reason, missing = False, "chưa chấm", []
        else:
            passed = phan_quyet["passed"]
            reason, missing = (ly_do_truot(phan_quyet) or "đạt"), []
    else:
        passed, reason, missing = grade(u, text)
    return {
        "passed": passed, "reason": reason, "missing": missing,
        "grounded": grounded_of(u, passed, sources),
        "source_hit": dan_dung(u, sources),
        "outcome": ket_cuc_mo_ho(text) if u.get("expect_clarify") else "",
        "judge": phan_quyet,
    }


async def chay_de(system, questions: list[dict[str, Any]], client,
                  splits: dict[str, str], split: str = "dev",
                  judge=None) -> list[QuestionResult]:
    """Chạy đề trên một hệ: mở thành đơn vị, lọc theo tập, giữ hội thoại, chấm.

    `splits` rỗng nghĩa là đề cũ chưa chia tập: mọi đơn vị mang tập "all". `judge` là
    `GiamKhao`: đơn vị `cham == "giam_khao"` được chấm bằng nó; không có giám khảo hoặc
    phán quyết hỏng thì đơn vị ghi "chưa chấm" (trượt) và lượt đo vẫn chạy tiếp.
    """
    don_vi = _don_vi_se_chay(questions, splits, split)

    co_trang_thai = getattr(system, "stateful", False)
    giau_id = getattr(system, "duoc_toi_uu", False) is True
    history: dict[str, list[tuple[str, str]]] = {}
    gay: dict[str, int] = {}
    t0 = int(time.time())
    results: list[QuestionResult] = []
    n = len(don_vi)
    for i, (u, tap) in enumerate(don_vi, 1):
        chain = u["chain"]
        if chain in gay:
            ans = adapters.Answer(text=f"__ERROR__ chuỗi gãy ở lượt {gay[chain]}", latency_ms=0)
        elif co_trang_thai:
            # Mọi câu đều mang thread chứa t0 (giây thực): chat-service nhớ thread bền qua
            # các lượt, nên hậu tố phải không lặp lại giữa hai lượt đo.
            ans = await system.ask(client, u["id"], u["question"],
                                   thread=f"bench-{chain or u['id']}-{t0}")
        else:
            hoi = noi_lich_su(history.get(chain, []), u["question"]) if chain else u["question"]
            ans = await system.ask(client, u["id"], hoi)
        if chain:
            if la_loi_van_chuyen(ans.text) and chain not in gay:
                gay[chain] = u["turn"]
            history.setdefault(chain, []).append((u["question"], ans.text))

        c = await cham_don_vi(u, ans.text, ans.sources, judge,
                              giau=giau_id and tap == "holdout")
        passed, reason = c["passed"], c["reason"]
        results.append(QuestionResult(
            u["id"], u["group"], passed, reason, ans.latency_ms, ans.text, c["missing"],
            ans.debug.get("cypher", ""), ans.sources, c["grounded"],
            split=tap, chain=chain, turn=u["turn"], variant_of=u["variant_of"],
            variant=u["variant"], cham=u["cham"], source_hit=c["source_hit"],
            outcome=c["outcome"], judge=c["judge"], question=u["question"]))
        if giau_id and tap == "holdout":
            print(f"  [{i}/{n}]")
        else:
            print(f"  {'✓' if passed else '✗'} [{i:>2}/{n}] {u['id']:<5} {reason}")
    return results


async def cham_lai(run: dict[str, Any], questions: list[dict[str, Any]],
                   splits: dict[str, str], judge=None) -> dict[str, Any]:
    """Chấm lại từng kết quả của một file v4 bằng đề hiện hành, trên `answer` đã lưu.

    Giữ nguyên `answer`, `latency_ms`, `sources`, `cypher`, `split`, `chain`, `turn`;
    tính lại phần còn lại. Id không còn trong đề thì bị bỏ. Câu trả lời `__ERROR__` (hoặc
    rỗng) là lỗi vận chuyển: `cham_don_vi` không chấm và không gọi giám khảo.

    Dòng có trường `question` khác lời hỏi hiện hành của đơn vị thì KHÔNG chấm: trượt với
    lý do `CAU_HOI_DOI`, giữ nguyên lời hỏi cũ (chấm lại lần nữa vẫn thấy). Đổi lời một
    lượt thì các lượt sau của cùng chuỗi cũng mang dấu đó — ngữ cảnh của chúng đã khác.
    Dòng không có trường này (file trước I2) thì không coi là đã đổi.
    """
    if (run.get("questions_version") or 1) < 4:
        raise ValueError("File kết quả trước đề v4 không lưu nguyên văn câu trả lời "
                         "(đã bị cắt) nên không chấm lại được.")
    don_vi = {u["id"]: u for u in mo_don_vi(questions)}

    def doi_loi(r: dict[str, Any]) -> bool:
        cu = r.get("question")
        return bool(cu) and r["id"] in don_vi and cu != don_vi[r["id"]]["question"]

    # Lượt sớm nhất đã đổi lời của mỗi chuỗi.
    gay_tu: dict[str, int] = {}
    for r in run["results"]:
        if r.get("chain") and doi_loi(r):
            gay_tu[r["chain"]] = min(gay_tu.get(r["chain"], r["turn"]), r["turn"])

    moi: list[QuestionResult] = []
    for r in run["results"]:
        u = don_vi.get(r["id"])
        if u is None:
            continue
        if doi_loi(r) or (r.get("chain") in gay_tu and r["turn"] > gay_tu[r["chain"]]):
            ly_do = CAU_HOI_DOI if doi_loi(r) else (
                f"{CAU_HOI_DOI} (lượt {gay_tu[r['chain']]} của chuỗi đã đổi lời)")
            c = {"passed": False, "reason": ly_do, "missing": [],
                 "grounded": grounded_of(u, False, r.get("sources", [])),
                 "source_hit": None, "outcome": "", "judge": None}
        else:
            c = await cham_don_vi(u, r["answer"], r.get("sources", []), judge,
                                  giau=la_he_duoc_toi_uu(run) and r.get("split") == "holdout")
        moi.append(ket_qua_tu_dict({
            **r, **c, "group": u["group"], "cham": u["cham"],
            "variant_of": u["variant_of"], "variant": u["variant"]}))
    calibrated = da_hieu_chuan() if judge is not None else False
    # Còn đơn vị phải hỏi lại thì file này KHÔNG phải lượt chấm trên đề hiện hành (các
    # đơn vị đó đang tính là trượt): băm đề cố ý lệch để mọi phép so từ chối nó.
    de_sha = bam_de(questions)
    if any(r.reason.startswith(CAU_HOI_DOI) for r in moi):
        de_sha += "-chua-hoi-lai"
    return build_result_doc(
        run_id=f"{run['run_id']}-regrade",
        system=run["system"],
        questions_version=run["questions_version"],
        git=git_rev(),
        summary=summarize(moi, judge_calibrated=calibrated),
        results=[asdict(r) for r in moi],
        exp=run.get("exp"),
        baseline=run.get("baseline"),
        split=run.get("split"),
        corpus_manifest_sha=run.get("corpus_manifest_sha"),
        judge=({"model": JUDGE_MODEL, "version": JUDGE_VERSION, "prompt_sha": PROMPT_SHA,
                "calibrated": calibrated} if judge is not None else None),
        # Đóng dấu thước HIỆN HÀNH: file chấm lại so được với lượt mới chấm cùng thước.
        de_sha=de_sha,
        cham_sha=bam_cham(),
        duoc_toi_uu=run.get("duoc_toi_uu"),
    ) | {"regraded_from": run["run_id"]}


async def _chay_cham_lai(args_regrade: str, no_judge: bool) -> int:
    """CLI `--regrade FILE`: chấm lại, ghi `<tên>-regrade.json`, in số đơn vị đổi."""
    nguon = Path(args_regrade)
    try:
        run = json.loads(nguon.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"Không đọc được {nguon}: {e}")
        return 1
    doc = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    questions = loc_retired(doc["questions"], doc["meta"]["version"])
    splits = nap_split()
    if doc["meta"]["version"] >= 4 and not splits:
        print(LOI_THIEU_SPLITS.format(v=doc["meta"]["version"]))
        return 1
    errs = validate(questions, splits if doc["meta"]["version"] >= 4 else None)
    if errs:
        print("BỘ ĐỀ CÓ LỖI — sửa trước khi chấm lại:")
        for e in errs:
            print(f"  {e}")
        return 1
    giam_khao = None
    if not no_judge and any(u["cham"] == "giam_khao" for u in mo_don_vi(questions)
                            if u["id"] in {r["id"] for r in run.get("results", [])}):
        giam_khao = dung_giam_khao()
    try:
        moi = await cham_lai(run, questions, splits, judge=giam_khao)
    except ValueError as e:
        print(e)
        return 1
    cu = {r["id"]: r for r in run["results"]}
    giau = la_he_duoc_toi_uu(run)
    doi = [r["id"] for r in moi["results"] if r["passed"] != cu[r["id"]]["passed"]]
    bi_bo = len(run["results"]) - len(moi["results"])
    out = nguon.with_name(re.sub(r"\.json$", "", nguon.name) + "-regrade.json")
    if out.exists():
        print(f"Ghi đè {out.name} (đã tồn tại).")
    out.write_text(json.dumps(moi, ensure_ascii=False, indent=2), encoding="utf-8")
    print_table(moi["summary"])
    print(f"\nĐơn vị đổi trạng thái: {len(doi)}; đơn vị bị bỏ khỏi đề: {bi_bo}")
    hien = [i for i in doi if not (giau and cu[i].get("split") == "holdout")]
    if hien:
        print("  Đổi: " + ", ".join(hien))
    doi_loi = [r["id"] for r in moi["results"] if r["reason"].startswith(CAU_HOI_DOI)]
    if doi_loi:
        print(f"\n⚠️  Đơn vị có câu hỏi đã đổi: {len(doi_loi)} — câu trả lời đã lưu trả lời "
              "lời hỏi cũ nên tính là trượt; phải chạy lại hệ cho các câu này (chuỗi nhiều "
              "lượt: cả chuỗi). File này mang de_sha lệch có chủ đích: không so được với "
              "lượt nào cho tới khi các câu đó được hỏi lại.")
        hien = [i for i in doi_loi if not (giau and cu[i].get("split") == "holdout")]
        if hien:
            print("  Câu hỏi đã đổi: " + ", ".join(hien))
    print(f"Đã ghi: {out}")
    return 0


def _nap_cac_luot(paths: list[str], split: str | None) -> list[dict[str, Any]]:
    """Đọc các file kết quả; có `--split` thì chiếu các lượt đề v4 về tập đó.

    Lượt đề cũ (< v4) không có tập nên giữ nguyên. Chiếu sai chiều ném `ValueError`.
    """
    runs = [json.loads(Path(p).read_text(encoding="utf-8")) for p in paths]
    if split is None:
        return runs
    return [chieu_split(r, split) if (r.get("questions_version") or 1) >= 4 else r
            for r in runs]


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", default="chatbot",
                    help=f"hệ thống cần đo: {', '.join(adapters.REGISTRY)}")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"), help="so hai lần chạy CÙNG hệ thống")
    ap.add_argument("--compare-systems", nargs="+", metavar="FILE",
                    help="xếp nhiều hệ thống cạnh nhau; đặt mốc đối chứng lên đầu")
    ap.add_argument("--noise-band", nargs="+", metavar="FILE",
                    help="đo biên nhiễu từ ≥3 lần chạy CÙNG cấu hình, ghi bench/noise.json")
    ap.add_argument("--gate", nargs=2, metavar=("TRƯỚC", "SAU"),
                    help="so hai lần chạy và phán quyết PASS/NEUTRAL/FAIL; mỗi phía là một "
                         "hoặc nhiều file cách nhau bằng dấu phẩy (nhiều file thì lấy trung bình)")
    ap.add_argument("--confirm", nargs=2, metavar=("TRƯỚC", "SAU"),
                    help="xác nhận trên holdout bằng phép thử dấu ghép cặp; luôn chiếu hai "
                         "lượt về holdout. Thoát 0 xác nhận / 1 chưa đủ bằng chứng / "
                         "2 không xác nhận / 3 lỗi sử dụng")
    ap.add_argument("--split", choices=["dev", "holdout", "all"], default=None,
                    help="tập câu cần chạy (mặc định dev; đề cũ chưa chia tập luôn chạy hết). "
                         "Với --compare/--compare-systems/--gate/--noise-band: chiếu mọi "
                         "lượt toàn đề về tập này trước khi so")
    ap.add_argument("--exp", metavar="ID",
                    help="ID thí nghiệm, dạng EXP-004-chunk-window; chèn vào tên file kết quả")
    ap.add_argument("--baseline", metavar="FILE",
                    help="file kết quả dùng làm mốc — chọn theo docs/experiments/README.md")
    ap.add_argument("--no-judge", action="store_true",
                    help="không dùng giám khảo LLM: câu explain ghi 'chưa chấm'")
    ap.add_argument("--regrade", metavar="FILE",
                    help="chấm lại file kết quả v4 từ câu trả lời đã lưu bằng đề hiện hành, "
                         "không gọi lại hệ; ghi <tên>-regrade.json")
    ap.add_argument("--dry-run", action="store_true", help="chỉ kiểm bộ đề, không gọi API")
    args = ap.parse_args()

    if args.regrade:
        return await _chay_cham_lai(args.regrade, args.no_judge)
    if args.confirm:
        try:
            a, b = _nap_cac_luot(args.confirm, "holdout")
            for ten, r in zip(args.confirm, (a, b)):
                if (r.get("questions_version") or 1) < 4 or r.get("split") != "holdout":
                    raise ValueError(f"{ten} không phải lượt holdout của đề v4.")
            err = check_same_version([a, b])
            if err:
                raise ValueError(err)
            kq = xac_nhan(a, b)
        except ValueError as e:
            print(e)
            return MA_LOI_SU_DUNG
        except (OSError, KeyError, TypeError) as e:
            # File vắng / hỏng / thiếu khoá là lỗi sử dụng (mã 3), không phải traceback mã 1
            # — mã 1 là CHƯA ĐỦ BẰNG CHỨNG, một kết cục hợp lệ mà agent sẽ làm theo.
            print(f"Không đọc được file kết quả cho --confirm: {type(e).__name__}: {e}")
            return MA_LOI_SU_DUNG
        in_xac_nhan(Path(args.confirm[0]).name, Path(args.confirm[1]).name, kq)
        return MA_THOAT[kq["ket_cuc"]]
    if args.compare:
        try:
            a, b = _nap_cac_luot(args.compare, args.split)
        except ValueError as e:
            print(e)
            return 1
        err = check_same_version([a, b])
        if err:
            print(err)
            return 1
        print_diff(diff(a, b))
        return 0
    if args.compare_systems:
        paths = [Path(p) for p in args.compare_systems]
        try:
            runs = _nap_cac_luot(args.compare_systems, args.split)
        except ValueError as e:
            print(e)
            return 1
        err = check_same_version(runs)
        if err:
            print(err)
            return 1
        compare_systems(paths, runs)
        return 0
    if args.noise_band:
        if len(args.noise_band) < 3:
            print("Cần ít nhất 3 lần chạy để đo biên nhiễu.")
            return 1
        try:
            runs = _nap_cac_luot(args.noise_band, args.split)
        except ValueError as e:
            print(e)
            return 1
        err = check_same_version(runs)
        if err:
            print(err)
            return 1
        band = noise_band(runs)
        # runs đã qua check_same_version nên cùng phiên bản — lấy đại diện từ file đầu.
        # Biên nhiễu đo được chỉ có nghĩa với ĐÚNG phiên bản đề đã đo (spec §8): v2
        # thêm nhóm câu mới nên biên độ dao động của cùng chỉ số cũng đổi theo mẫu số.
        noise_version = runs[0].get("questions_version") or 1
        NOISE_FILE.write_text(json.dumps({
            "measured_at": time.strftime("%Y-%m-%d"),
            "git": git_rev(),
            "runs": len(runs),
            "questions_version": noise_version,
            "split": runs[0].get("split"),
            # Biên nhiễu thuộc về hệ đứng ở phía "trước" của gate (spec §9).
            "system": runs[0].get("system"),
            "band": band,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nBiên nhiễu qua {len(runs)} lần chạy:")
        # Hai tiêu đề tầng trên (Trả lời đúng, Đúng có nguồn) là con số gate v4 phán và
        # quyết định có phải dùng hai lượt mỗi phía hay không (spec §9) — phải in ra.
        for key, label in [("answer_recall", "ANSWER RECALL"),
                           ("overall_recall", "TRẢ LỜI ĐÚNG"), ("khong_bia", "KHÔNG BỊA"),
                           ("grounded_recall", "ĐÚNG CÓ NGUỒN"), *GROUPS]:
            if key not in band:
                continue
            print(f"  {label:<24}±{band[key]:>5.1f}")
        print(f"\nĐã ghi: {NOISE_FILE}")
        return 0
    if args.gate:
        try:
            duong = [[p.strip() for p in s.split(",") if p.strip()] for s in args.gate]
            phia = [_nap_cac_luot(ps, args.split) for ps in duong]
        except ValueError as e:
            print(e)
            return 1
        if not all(phia):
            print("--gate cần ít nhất một file mỗi phía.")
            return 1
        # Kiểm trên TOÀN BỘ các lượt của cả hai phía trước khi lấy trung bình.
        err = check_same_version([r for p in phia for r in p])
        if err:
            print(err)
            return 1
        if (phia[0][0].get("questions_version") or 1) >= 4:
            # Đề v4 (đề cũ giữ nguyên): đơn vị không phải bài làm ở bất kỳ file nào.
            tat_ca = [r for p in phia for r in p]
            loai, cham = don_vi_loi(phia)

            def ds_id(ids: set[str]) -> str:
                hien, n_an = tach_id_giau(tat_ca, ids)
                return ", ".join(hien) + (" · " if hien and n_an else "") + \
                    (f"holdout: {n_an} đơn vị (ẩn id)" if n_an else "")

            if cham:
                # Lỗi chạm ba tiêu đề: loại đi thì mẫu số giảm, so với biên đo trên mẫu số
                # đủ là sai thước; giữ lại thì lỗi bị chấm như bài làm. Không phán.
                print(f"GATE KHÔNG PHÁN: lỗi vận chuyển / câu hỏi đã đổi chạm {len(cham)} đơn "
                      f"vị tiêu đề hoặc ngoài phạm vi ({ds_id(cham)}).")
                print("  File có lỗi (chạy lại các lượt này rồi gate lại):")
                for ten, r in zip([t for s_ in duong for t in s_], tat_ca):
                    n_loi = sum(1 for x in r["results"] if khong_phai_bai_lam(x))
                    if n_loi:
                        print(f"    {Path(ten).name}: {n_loi} đơn vị lỗi")
                return MA_LOI_SU_DUNG
            if loai:
                phia, con = loai_don_vi_loi(phia, loai)
                print(f"Đã loại {len(loai)} đơn vị gặp lỗi vận chuyển hoặc chưa hỏi lại ở ít "
                      f"nhất một lượt ({ds_id(loai)}), đều ngoài ba tiêu đề; so trên {con} đơn "
                      "vị còn lại.")
            if not all(any(la_tieu_de(x) for x in r["results"]) for p in phia for r in p):
                print("Sau khi loại đơn vị lỗi, một lượt không còn đơn vị tiêu đề nào — không "
                      "phán được. Chạy lại lượt có lỗi vận chuyển.")
                return MA_LOI_SU_DUNG
        a, b = (p[0] if len(p) == 1 else trung_binh(p) for p in phia)
        band, tam, noise_ver, noise_split = load_noise()
        # Biên nhiễu thuộc về một phiên bản đề (spec §8) — so trên đề khác với đề đã
        # đo biên là tự lừa mình bằng một ngưỡng không đo cho tình huống này.
        # check_same_version() ở trên đã bảo đảm a và b cùng phiên bản.
        compare_ver = a.get("questions_version") or 1
        if noise_ver is not None and noise_ver != compare_ver:
            print(f"⚠️  Biên nhiễu đo trên đề v{noise_ver}, đang so đề v{compare_ver} — "
                  "đo lại bằng --noise-band trước khi tin ngưỡng này.\n")
            band = {k: DEFAULT_BAND for k in METRIC_KEYS}
            tam = True
        elif noise_ver is None and NOISE_FILE.exists():
            print("⚠️  bench/noise.json không có trường phiên bản đề (file cũ) — không "
                  "rõ đo trên đề nào, coi như CHƯA đo biên cho lần so này.\n")
            band = {k: DEFAULT_BAND for k in METRIC_KEYS}
            tam = True
        elif (noise_ver is not None and noise_split != a.get("split")
              and not (noise_split is None and compare_ver < 4)):
            # Cùng cách xử lý lệch phiên bản: biên đo trên tập này không áp cho tập khác.
            print(f"⚠️  Biên nhiễu đo trên tập {noise_split or 'không rõ'}, đang so tập "
                  f"{a.get('split') or 'không rõ'} — đo lại bằng --noise-band trước khi tin "
                  "ngưỡng này.\n")
            band = {k: DEFAULT_BAND for k in METRIC_KEYS}
            tam = True
        he_noise = noise_he()
        if not tam and he_noise is not None and he_noise != a.get("system"):
            # Chỉ cảnh báo: biên vẫn là số đo thật, nhưng của một hệ khác.
            print(f"⚠️  Biên nhiễu đo trên hệ {he_noise}, phía \"trước\" của gate là hệ "
                  f"{a.get('system')} — biên nhiễu thuộc về hệ phía trước (spec §9); đo lại "
                  "bằng --noise-band trên ba lượt của hệ đó.\n")
        return EXIT_CODE[print_gate(diff(a, b), band, tam, khoa_phan_quyet(compare_ver))]

    doc = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    questions = loc_retired(doc["questions"], doc["meta"]["version"])
    # Đề cũ (< v4): chạy như `all`, không khoá corpus. Đề v4 mà thiếu splits.json thì
    # dừng hẳn — chạy như `all` sẽ in ✓/✗ của cả holdout và bỏ khoá corpus.
    splits = nap_split()
    de_v4 = doc["meta"]["version"] >= 4
    if de_v4 and not splits:
        print(LOI_THIEU_SPLITS.format(v=doc["meta"]["version"]))
        return 1
    split = (args.split or "dev") if de_v4 else "all"

    errs = validate(questions, splits if de_v4 else None)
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
        corpus = os.environ.get("CORPUS_PATH")
        if not corpus:
            print("--dry-run cần CORPUS_PATH để kiểm quote nguyên văn.")
            return 1
        if de_v4:
            # Quote nguyên văn chỉ có nghĩa trên đúng corpus của đề: kiểm trên một thư mục
            # lệch manifest thì "sạch" mà vẫn sai.
            loi = kiem_corpus(Path(corpus), CORPUS_MANIFEST)
            if loi:
                print(f"CORPUS LỆCH MANIFEST — không soát được quote: {loi}")
                return 1
        qerrs = validate_quotes(questions, Path(corpus))
        if qerrs:
            print(f"QUOTE KHÔNG NGUYÊN VĂN — {len(qerrs)} lỗi, đề không đóng băng được:")
            for e in qerrs:
                print(f"  {e}")
            return 1
        print("Bộ đề hợp lệ, mọi quote nguyên văn" + (", corpus khớp manifest" if de_v4 else "")
              + ". (--dry-run: không gọi API)")
        return 0

    # Anti-goal §3: đề không được sửa sau khi thấy điểm của hệ được đo — nên hệ được đo
    # chỉ chạy trên đề đã đóng băng. Ba hệ đối chứng vẫn chạy được để soát đề (§8.4).
    if de_v4 and getattr(adapters.REGISTRY.get(args.system), "duoc_toi_uu", False) is True \
            and not da_dong_bang(doc["meta"].get("frozen_at")):
        print(f"Đề v{doc['meta']['version']} chưa đóng băng (frozen_at = "
              f"{doc['meta'].get('frozen_at')!r}, cần một ngày YYYY-MM-DD) — không đo hệ "
              f"được tối ưu `{args.system}` trên đề còn sửa được. Hệ đối chứng "
              "(no_retrieval, long_context, vector) vẫn chạy được để soát đề.")
        return 1

    corpus_sha_v4: str | None = None
    if de_v4:
        corpus = os.environ.get("CORPUS_PATH")
        if not corpus:
            print("Đề v4 cần CORPUS_PATH để khoá corpus (set -a && source .env && set +a).")
            return 1
        loi = kiem_corpus(Path(corpus), CORPUS_MANIFEST)
        if loi:
            print(f"CORPUS LỆCH MANIFEST — không chạy: {loi}")
            return 1
        corpus_sha_v4 = corpus_sha(CORPUS_MANIFEST)

    if args.system == "vector":
        # Chỉ hệ `vector` gọi embedding, và chỉ nó cần cache. `adapters.py` giữ nguyên
        # (ràng buộc): `VectorRagAdapter` vốn đã cho tiêm `embedder` từ ngoài.
        from langchain_google_genai import GoogleGenerativeAIEmbeddings  # nhập muộn
        system = adapters.VectorRagAdapter(
            embedder=CacheEmbedder(GoogleGenerativeAIEmbeddings(model=EMBED_MODEL)))
    else:
        system = adapters.build(args.system)
    print(f"Hệ thống: {system.name}\n")

    # Chỉ dựng giám khảo (và đòi API key) khi lượt này thật sự có câu cần nó.
    giam_khao = None
    if not args.no_judge and any(
            u["cham"] == "giam_khao"
            for u, _ in _don_vi_se_chay(questions, splits if de_v4 else {}, split)):
        giam_khao = dung_giam_khao()
    judge_calibrated = da_hieu_chuan() if giam_khao is not None else False

    async with httpx.AsyncClient() as client:
        results = await chay_de(system, questions, client, splits if de_v4 else {}, split,
                                judge=giam_khao)

    # Lượt đo không kết nối được hệ thì KHÔNG phải điểm 0 — nó là không có số đo.
    # Adapter đã đánh dấu `__ERROR__` nhưng trước đây không ai đọc, nên một lượt hỏng
    # hoàn toàn vẫn in ra "ANSWER RECALL 0.0%" và ghi thẳng vào bench/results/. Đã xảy
    # ra thật: adapter trỏ cổng 8012 còn compose xuất bản 8002, cả 40 câu đều
    # ConnectError, bảng vẫn ra 0,0% kèm "Tỉ lệ bịa 100%" như một phát hiện.
    #
    # Một câu hỏng (timeout lẻ) thì vẫn cho qua, đúng chủ ý của adapter. Hỏng hàng loạt
    # thì dừng, vì đó là lỗi hạ tầng chứ không phải chất lượng hệ thống.
    # Câu trả lời rỗng cũng tính: hệ đóng luồng mà không phát chữ nào là hỏng vận
    # chuyển, không phải một câu trả lời.
    errored = [r for r in results if la_loi_van_chuyen(r.answer)]
    if len(errored) >= max(1, len(results) // 5):
        print(f"\nKHÔNG GHI KẾT QUẢ: {len(errored)}/{len(results)} câu lỗi tầng vận "
              f"chuyển — đây là hỏng hạ tầng, không phải điểm số.")
        print(f"  Lỗi đầu tiên: {errored[0].answer[:200]}")
        print(f"  Kiểm: hệ đang chạy chưa, và CHAT_SERVICE_PORT có khớp cổng compose "
              f"xuất bản không (`docker compose ps`).")
        return 2

    summary = summarize(results, judge_calibrated=judge_calibrated)
    print_table(summary)
    chua_cham = [r for r in results if r.cham == "giam_khao" and r.judge is None
                 and r.reason != LOI_VAN_CHUYEN]
    if chua_cham:
        print(f"\n⚠️  {len(chua_cham)} đơn vị giám khảo chưa chấm được (xem dòng "
              f"[giám khảo] ở stderr; holdout của hệ được tối ưu không kèm id) — tính là "
              f"trượt.")
    if errored:
        print(f"\n⚠️  {len(errored)}/{len(results)} câu lỗi tầng vận chuyển, "
              f"đã tính là trượt.")

    RESULTS_DIR.mkdir(exist_ok=True)
    # ID thí nghiệm vào TÊN FILE nhưng không vào `run_id`: `ls bench/results/` tự nói
    # được nó chứa gì, mà `run_id` vẫn giữ dạng <thời gian>-<hệ>-<sha> tách được bằng
    # dấu gạch. Nhét ID vào run_id thì phần tử cuối thành mảnh slug, không còn là SHA.
    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{system.name}-{git_rev()}"
    out = RESULTS_DIR / (f"{run_id}-{args.exp}.json" if args.exp else f"{run_id}.json")
    out.write_text(json.dumps(build_result_doc(
        run_id=run_id,
        system=system.name,
        questions_version=doc["meta"]["version"],
        git=git_rev(),
        summary=summary,
        results=[asdict(r) for r in results],
        exp=args.exp,
        baseline=Path(args.baseline).name if args.baseline else None,
        split=split,
        corpus_manifest_sha=corpus_sha_v4,
        judge=({"model": JUDGE_MODEL, "version": JUDGE_VERSION, "prompt_sha": PROMPT_SHA,
                "calibrated": judge_calibrated} if giam_khao is not None else None),
        de_sha=bam_de(questions),
        cham_sha=bam_cham(),
        duoc_toi_uu=getattr(system, "duoc_toi_uu", False) is True,
    ), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nĐã ghi: {out}")

    if args.exp and not args.baseline:
        print("⚠️  Có --exp nhưng thiếu --baseline: kết quả này không gắn được vào chuỗi "
              "thí nghiệm.")
    if args.baseline:
        print(f"Chạy gate:  uv run --project services/chat-service python bench/run_bench.py "
              f"--gate {args.baseline} {out}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
