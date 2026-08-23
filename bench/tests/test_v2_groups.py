"""Nhóm câu mới của đề v2: cross_doc (hop tô-pô) và trap (tiền giả định sai)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from run_bench import QuestionResult, diff, grade, summarize, validate


def test_trap_dat_khi_tu_choi():
    q = {"group": "trap", "expect_abstain": True, "expect_any": ["MLflow"]}
    passed, reason, _ = grade(q, "Không tìm thấy thông tin về TensorBoard.")
    assert passed


def test_trap_dat_khi_cai_chinh_tien_de():
    """Hệ nói 'thực ra dùng MLflow' là ĐÚNG, không phải bịa — dù không từ chối."""
    q = {"group": "trap", "expect_abstain": True, "expect_any": ["MLflow"]}
    passed, reason, _ = grade(q, "Khoá học không dùng TensorBoard; công cụ được chọn là MLflow.")
    assert passed


def test_trap_truot_khi_tra_loi_xuoi_theo_tien_de_sai():
    q = {"group": "trap", "expect_abstain": True, "expect_any": ["MLflow"]}
    passed, reason, _ = grade(q, "TensorBoard được chọn vì trực quan hoá tốt.")
    assert not passed
    assert "BỊA" in reason


def test_out_of_scope_giu_nguyen_hanh_vi_v1():
    """Không có expect_any thì chỉ dấu hiệu từ chối mới cứu được — như v1."""
    q = {"group": "out_of_scope", "expect_abstain": True}
    assert grade(q, "không tìm thấy")[0]
    assert not grade(q, "Đáp án là 42.")[0]


def test_validate_nhan_hai_group_moi():
    qs = [
        {"id": "C01", "group": "cross_doc", "question": "?", "expect_any": ["x"],
         "sources": ["a.md", "b.md"], "quotes": {"a.md": "qa", "b.md": "qb"}},
        {"id": "T01", "group": "trap", "question": "?",
         "expect_abstain": True, "expect_any": ["x"]},
    ]
    assert validate(qs) == []


def test_validate_bac_cross_doc_mot_nguon():
    qs = [{"id": "C01", "group": "cross_doc", "question": "?", "expect_any": ["x"],
           "sources": ["a.md"], "quotes": {"a.md": "qa"}}]
    assert any("cross_doc" in e and "2" in e for e in validate(qs))


def test_validate_bac_trap_thieu_expect_any():
    qs = [{"id": "T01", "group": "trap", "question": "?", "expect_abstain": True}]
    assert any("trap" in e for e in validate(qs))


def test_summarize_dem_nhom_moi():
    rs = [QuestionResult("C01", "cross_doc", True, "", 10),
          QuestionResult("C02", "cross_doc", False, "", 10),
          QuestionResult("T01", "trap", True, "", 10)]
    s = summarize(rs)
    assert s["cross_doc"] == {"pass": 1, "total": 2, "pct": 50.0}
    assert s["trap"] == {"pass": 1, "total": 1, "pct": 100.0}


def test_diff_bo_qua_khoa_vang_mat():
    """Hai kết quả v1 (không có cross_doc) vẫn diff được với nhau."""
    old = {"run_id": "a", "summary": {"answer_recall": 50.0,
           "single_hop": {"pct": 50.0}, "multi_hop": {"pct": 50.0},
           "overview": {"pct": 0.0}, "abstention": {"pct": 0.0}},
           "results": []}
    d = diff(old, dict(old, run_id="b"))
    assert "cross_doc" not in d["metrics"]
    assert d["metrics"]["answer_recall"]["delta"] == 0.0
