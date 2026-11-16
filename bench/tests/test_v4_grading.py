"""Chấm nhóm mới của v4: câu mơ hồ, dẫn đúng nguồn có trần, kiểm đề. Dữ liệu dựng tay."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from run_bench import dan_dung, grade, grounded_of, ket_cuc_mo_ho, validate


def test_cau_mo_ho_hoi_lai_thi_dat():
    assert grade({"expect_clarify": True}, "Ý bạn là cấu hình của công cụ nào?")[0] is True


def test_cau_mo_ho_tu_choi_thi_khong_dat_va_khong_la_doan():
    assert ket_cuc_mo_ho("Không tìm thấy thông tin.") == "tu_choi"
    assert grade({"expect_clarify": True}, "Không tìm thấy thông tin.")[0] is False


def test_cau_mo_ho_tra_loi_thang_la_doan_bua():
    assert ket_cuc_mo_ho("Cấu hình nằm trong file config.py.") == "doan_bua"
    assert grade({"expect_clarify": True}, "Cấu hình nằm trong file config.py.")[0] is False


def test_hoi_lai_thang_ca_tu_choi_khi_co_ca_hai():
    assert ket_cuc_mo_ho("Không tìm thấy; bạn có thể nói rõ hơn không?") == "hoi_lai"


def test_dan_dung_du_file_va_thua_khong_qua_hai():
    q = {"source": "a.md", "expect_any": ["x"]}
    assert dan_dung(q, ["a.md", "b.md", "c.md"]) is True
    assert dan_dung(q, ["a.md", "b.md", "c.md", "d.md"]) is False
    assert dan_dung(q, ["b.md"]) is False
    assert dan_dung(q, []) is False


def test_dan_dung_nhan_nguon_thay_the():
    assert dan_dung({"source": "a.md", "source_any": ["z.md"], "expect_any": ["x"]}, ["z.md"]) is True


def test_dan_dung_cross_doc_phai_du_moi_file():
    q = {"sources": ["a.md", "b.md"], "expect_any": ["x"]}
    assert dan_dung(q, ["a.md"]) is False
    assert dan_dung(q, ["b.md", "a.md"]) is True
    assert dan_dung(q, ["a.md", "b.md", "c.md", "d.md"]) is True
    assert dan_dung(q, ["a.md", "b.md", "c.md", "d.md", "e.md"]) is False


def test_dan_dung_none_khi_khong_co_nguon_that():
    assert dan_dung({"source": "(nhiều file)", "expect_any": ["x"]}, ["a.md"]) is None
    assert dan_dung({"sources": ["(toàn bộ corpus)"], "expect_any": ["x"]}, []) is None
    assert dan_dung({"expect_abstain": True, "source": "a.md"}, ["a.md"]) is None
    assert dan_dung({"expect_clarify": True}, ["a.md"]) is None
    assert dan_dung({"expect_any": ["x"]}, ["a.md"]) is None


def test_grounded_of_dung_dan_dung():
    q = {"source": "a.md", "expect_any": ["x"]}
    assert grounded_of(q, True, ["a.md", "b.md", "c.md", "d.md"]) is False
    assert grounded_of(q, True, ["a.md", "b.md"]) is True
    assert grounded_of(q, False, ["a.md"]) is False
    assert grounded_of({"expect_clarify": True}, True, []) is None


def _hop(i="S01"):
    return {"id": i, "group": "single_hop", "question": "q", "expect_any": ["x"], "source": "a.md"}


def _loi(qs, mau):
    return [e for e in validate(qs) if mau in e]


def test_validate_bat_tung_luat_nhom_moi():
    turn = {"question": "a?", "expect_any": ["x"], "source": "a.md"}
    ok_h = {"id": "H01", "group": "multi_turn", "turns": [turn, dict(turn)]}
    assert validate([ok_h]) == []
    # multi_turn
    assert _loi([{**ok_h, "turns": [turn]}], "turns")
    assert _loi([{**ok_h, "turns": [turn] * 4}], "turns")
    assert _loi([{**ok_h, "turns": [turn, {"question": "b?", "source": "a.md"}]}], "H01.2")
    assert _loi([{**ok_h, "turns": [turn, {"question": "b?", "expect_any": ["y"]}]}], "source")
    assert _loi([{**ok_h, "turns": [turn, {"expect_any": ["y"], "source": "a.md"}]}], "question")
    # explain
    ok_e = {"id": "E01", "group": "explain", "question": "q", "reference": "r",
            "claims": ["a", "b"], "source": "a.md"}
    assert validate([ok_e]) == []
    assert _loi([{**ok_e, "reference": 3}], "reference")
    assert _loi([{**ok_e, "claims": ["a"]}], "claims")
    assert _loi([{**ok_e, "claims": ["a"] * 5}], "claims")
    assert _loi([{**ok_e, "claims": ["a", 2]}], "claims")
    assert _loi([{k: v for k, v in ok_e.items() if k != "source"}], "source")
    # ambiguous
    ok_u = {"id": "U01", "group": "ambiguous", "question": "q", "expect_clarify": True}
    assert validate([ok_u]) == []
    assert _loi([{**ok_u, "expect_clarify": False}], "expect_clarify")
    assert _loi([{**ok_u, "source": "a.md"}], "nguồn")
    # robustness
    ok_r = {"id": "R-S01-kd", "group": "robustness", "question": "q", "variant_of": "S01",
            "variant": "khong_dau"}
    assert validate([_hop(), ok_r]) == []
    assert _loi([ok_r], "variant_of")                               # câu gốc không có
    assert _loi([{**_hop(), "group": "multi_hop"}, ok_r], "variant_of")  # gốc không phải single_hop
    assert _loi([_hop(), {**ok_r, "variant": "khac"}], "variant")
    assert _loi([_hop(), {**ok_r, "expect_any": ["x"]}], "expect_")
    # real
    ok_q = {"id": "Q01", "group": "real", "question": "q", "expect_any": ["x"], "source": "a.md"}
    assert validate([ok_q]) == []
    assert validate([{**{k: v for k, v in ok_q.items() if k != "expect_any"},
                      "claims": ["a"]}]) == []
    assert _loi([{k: v for k, v in ok_q.items() if k != "expect_any"}], "tiêu chí")
    assert _loi([{k: v for k, v in ok_q.items() if k != "source"}], "source")
    # structured đi theo luật chung
    assert validate([{**ok_q, "id": "K01", "group": "structured"}]) == []


def test_validate_bat_cau_thieu_split_va_bien_the_lech_tap():
    turn = {"question": "a?", "expect_any": ["x"], "source": "a.md"}
    qs = [_hop(), {"id": "R-S01-kd", "group": "robustness", "question": "q",
                   "variant_of": "S01", "variant": "khong_dau"},
          {"id": "H01", "group": "multi_turn", "turns": [turn, dict(turn)]}]
    assert validate(qs) == []                       # splits=None: không kiểm
    day_du = {"S01": "dev", "R-S01-kd": "dev", "H01": "dev"}
    assert validate(qs, day_du) == []
    thieu = {"S01": "dev", "R-S01-kd": "dev"}
    assert _loi_s(qs, thieu, "H01")
    lech = {"S01": "dev", "R-S01-kd": "holdout", "H01": "dev"}
    assert _loi_s(qs, lech, "cùng tập")


def _loi_s(qs, splits, mau):
    return [e for e in validate(qs, splits) if mau in e]


def test_validate_bat_cau_thieu_question():
    """Câu không phải multi_turn phải có `question` là chuỗi khác rỗng (U08 từng mất trường này)."""
    ok = _hop("S01")
    assert validate([ok]) == []
    thieu = {k: v for k, v in ok.items() if k != "question"}
    assert _loi([thieu], "S01: thiếu question")
    assert _loi([{**ok, "question": ""}], "S01: thiếu question")
    assert _loi([{**ok, "question": "   \n"}], "S01: thiếu question")
    assert _loi([{**ok, "question": 3}], "S01: thiếu question")
    u = {"id": "U08", "group": "ambiguous", "expect_clarify": True}
    assert _loi([u], "U08: thiếu question")
    assert not _loi([{**u, "question": "q?"}], "question")


def test_validate_khong_bao_oan_multi_turn_khong_co_question_cap_cau():
    turn = {"question": "a?", "expect_any": ["x"], "source": "a.md"}
    h = {"id": "H01", "group": "multi_turn", "turns": [turn, dict(turn)]}
    assert "question" not in h
    assert validate([h]) == []


# --- I3: kiểu và độ rỗng của expect_all / expect_any; source_any cùng sources -------

import pytest  # noqa: E402

SAI_KIEU = ["MLflow", [], ["MLflow", ""], [" "], ["\n\t"], [3], None, {"a": 1}]


@pytest.mark.parametrize("khoa", ["expect_all", "expect_any"])
@pytest.mark.parametrize("gia_tri", SAI_KIEU)
def test_validate_bat_expect_sai_kieu_o_cap_cau(khoa, gia_tri):
    q = {**_hop(), khoa: gia_tri}
    assert _loi([q], f"S01: {khoa}"), (khoa, gia_tri)


@pytest.mark.parametrize("khoa", ["expect_all", "expect_any"])
@pytest.mark.parametrize("gia_tri", SAI_KIEU)
def test_validate_bat_expect_sai_kieu_o_cap_luot(khoa, gia_tri):
    turn = {"question": "a?", "expect_any": ["x"], "source": "a.md"}
    h = {"id": "H01", "group": "multi_turn", "turns": [turn, {**turn, khoa: gia_tri}]}
    assert _loi([h], f"H01.2: {khoa}"), (khoa, gia_tri)


def test_validate_expect_hop_le_van_qua():
    assert validate([{**_hop(), "expect_all": ["a", "B c"], "expect_any": ["31.090"]}]) == []
    trap = {"id": "T01", "group": "trap", "question": "q", "expect_abstain": True,
            "expect_any": ["MLflow"], "source": "a.md"}
    assert validate([trap]) == []


def test_validate_cam_source_any_cung_sources():
    q = {"id": "C01", "group": "cross_doc", "question": "q", "expect_any": ["x"],
         "sources": ["a.md", "b.md"], "quotes": {"a.md": "x", "b.md": "y"},
         "source_any": ["c.md"]}
    assert _loi([q], "C01: source_any")
    turn = {"question": "a?", "expect_any": ["x"], "sources": ["a.md", "b.md"]}
    h = {"id": "H01", "group": "multi_turn",
         "turns": [turn, {**turn, "source_any": ["c.md"]}]}
    assert _loi([h], "H01.2: source_any")


# --- I1: dấu hiệu hỏi lại phải hướng tới người hỏi ----------------------------------

@pytest.mark.parametrize("tra_loi", [
    "Tài liệu không nêu cụ thể hơn về ngưỡng này.",
    "Để làm rõ: ngưỡng mặc định là 0.9.",
    "Ngưỡng là 0.9. Bạn có thể xem file serve.py để biết cụ thể hơn.",
])
def test_khong_phai_hoi_lai(tra_loi):
    assert ket_cuc_mo_ho(tra_loi) != "hoi_lai"
    assert grade({"expect_clarify": True}, tra_loi)[0] is False


@pytest.mark.parametrize("tra_loi", [
    "Bạn đang hỏi về ngưỡng của thành phần nào?",
    "Có nhiều ngưỡng trong tài liệu. Bạn cần ngưỡng nào?",
    "Câu hỏi chưa rõ đối tượng. Vui lòng cho biết bạn hỏi về công cụ nào.",
])
def test_la_hoi_lai(tra_loi):
    assert ket_cuc_mo_ho(tra_loi) == "hoi_lai"
    assert grade({"expect_clarify": True}, tra_loi)[0] is True


@pytest.mark.parametrize("tra_loi", [
    "Bạn cần cài MLflow trước. Phiên bản nào cũng được.",
    "Tài liệu không nói rõ hơn về điều này.",
    "Tuỳ bài toán mà bạn cần chọn mô hình nào phù hợp.",
])
def test_cau_khang_dinh_chua_tu_khoa_gan_giong_khong_la_hoi_lai(tra_loi):
    assert ket_cuc_mo_ho(tra_loi) != "hoi_lai"


def test_danh_sach_dau_hieu_hoi_lai_dong_va_khong_con_dang_tran():
    import run_bench
    assert isinstance(run_bench.CLARIFY_MARKERS, (list, tuple))
    assert "làm rõ" not in run_bench.CLARIFY_MARKERS
    assert "cụ thể hơn" not in run_bench.CLARIFY_MARKERS


def test_ban_muon_biet_chi_tinh_khi_la_cau_hoi():
    assert ket_cuc_mo_ho("Bạn muốn biết ngưỡng của thành phần nào?") == "hoi_lai"
    assert ket_cuc_mo_ho("Ngưỡng là 0.9. Nếu bạn muốn biết thêm, xem serve.py.") != "hoi_lai"
