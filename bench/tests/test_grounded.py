"""Cột đúng-có-nguồn: tách 'trả lời từ tài liệu' khỏi 'trả lời từ trí nhớ model'.

no_retrieval đạt 45,8% cột `đúng` mà không đọc chữ nào (EXP-003) — cột cũ không
phân biệt được hai thứ đó. Hệ không trả nguồn thì grounded = False theo cấu tạo.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from run_bench import QuestionResult, grounded_of, summarize


def test_dung_va_dan_dung_file():
    q = {"group": "single_hop", "source": "a/b.md", "expect_any": ["x"]}
    assert grounded_of(q, passed=True, sources=["a/b.md"]) is True


def test_dung_nhung_khong_dan_nguon_thi_khong_grounded():
    q = {"group": "single_hop", "source": "a/b.md", "expect_any": ["x"]}
    assert grounded_of(q, passed=True, sources=[]) is False


def test_sai_thi_khong_grounded_du_dan_dung_file():
    q = {"group": "single_hop", "source": "a/b.md", "expect_any": ["x"]}
    assert grounded_of(q, passed=False, sources=["a/b.md"]) is False


def test_cross_doc_phai_dan_du_moi_file():
    q = {"group": "cross_doc", "sources": ["a.md", "b.md"], "expect_any": ["x"]}
    assert grounded_of(q, passed=True, sources=["a.md"]) is False
    assert grounded_of(q, passed=True, sources=["b.md", "a.md"]) is True


def test_nhom_khong_co_nguon_thi_khong_ap_dung():
    assert grounded_of({"group": "out_of_scope", "expect_abstain": True},
                       passed=True, sources=[]) is None
    assert grounded_of({"group": "trap", "expect_abstain": True,
                        "expect_any": ["x"]}, passed=True, sources=[]) is None


def test_source_dang_loi_khai_khong_phai_file_thi_khong_ap_dung():
    # Quy ước v1: source mở đầu bằng "(" ("(nhiều file)", "(toàn bộ corpus)")
    # là lời khai KHÔNG có file đơn lẻ chứa đáp án, không phải đường dẫn thật
    # — không có nguồn để dẫn khác với dẫn sai, nên không bị phạt.
    q = {"group": "overview", "source": "(nhiều file)", "expect_any": ["x"]}
    assert grounded_of(q, passed=True, sources=[]) is None
    assert grounded_of(q, passed=False, sources=[]) is None


def test_summarize_tinh_grounded_tren_cau_ap_dung():
    rs = [
        QuestionResult("S1", "single_hop", True, "", 10, grounded=True),
        QuestionResult("S2", "single_hop", True, "", 10, grounded=False),
        QuestionResult("X1", "out_of_scope", True, "", 10, grounded=None),
    ]
    s = summarize(rs)
    assert s["grounded_recall"] == 50.0
    assert s["grounded"]["single_hop"] == {"pass": 1, "total": 2, "pct": 50.0}
