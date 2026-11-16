"""Đơn vị chấm: mở câu hỏi thành danh sách phẳng. Dữ liệu dựng tay, không đọc đề thật."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from run_bench import QuestionResult
from units import HEADLINE_GROUPS, la_tieu_de, mo_don_vi


def test_cau_thuong_thanh_mot_don_vi_cham_chuoi():
    us = mo_don_vi([{"id": "S01", "group": "single_hop", "question": "q?",
                     "expect_any": ["x"], "source": "f.md"}])
    assert len(us) == 1
    u = us[0]
    assert (u["id"], u["chain"], u["turn"], u["variant_of"], u["variant"], u["cham"]) == \
        ("S01", "", 0, "", "", "chuoi")
    assert u["question"] == "q?" and u["source"] == "f.md"


def test_chuoi_nhieu_luot_mo_thanh_tung_luot():
    us = mo_don_vi([{"id": "H01", "group": "multi_turn", "turns": [
        {"question": "a?", "expect_any": ["x"], "source": "f.md", "quote": "x"},
        {"question": "b?", "expect_any": ["y"], "source": "g.md", "quote": "y"}]}])
    assert [(u["id"], u["chain"], u["turn"]) for u in us] == [("H01.1", "H01", 1), ("H01.2", "H01", 2)]
    assert us[1]["question"] == "b?" and us[1]["source"] == "g.md"
    assert us[0]["expect_any"] == ["x"] and "turns" not in us[0]
    assert all(u["group"] == "multi_turn" for u in us)


def test_bien_the_thua_huong_dap_an_cau_goc():
    goc = {"id": "S01", "group": "single_hop", "question": "Cổng nào?",
           "expect_any": ["8080"], "expect_all": ["cổng"], "source": "f.md",
           "sources": ["f.md"], "source_any": ["g.md"]}
    bt = {"id": "R-S01-kd", "group": "robustness", "question": "Cong nao?",
          "variant_of": "S01", "variant": "khong_dau"}
    u = mo_don_vi([goc, bt])[1]
    assert u["id"] == "R-S01-kd" and u["group"] == "robustness"
    assert u["question"] == "Cong nao?"
    assert u["expect_any"] == ["8080"] and u["expect_all"] == ["cổng"]
    assert u["source"] == "f.md" and u["sources"] == ["f.md"] and u["source_any"] == ["g.md"]
    assert (u["variant_of"], u["variant"], u["chain"], u["turn"]) == ("S01", "khong_dau", "", 0)
    # không làm bẩn câu gốc
    assert mo_don_vi([goc, bt])[0]["question"] == "Cổng nào?"


def test_cau_co_claims_la_giam_khao_va_khong_vao_tieu_de():
    u = mo_don_vi([{"id": "E01", "group": "explain", "question": "vì sao?",
                    "claims": ["a", "b"], "source": "f.md"}])[0]
    assert u["cham"] == "giam_khao" and la_tieu_de(u) is False
    # nhóm tiêu đề nhưng có claims cũng là giám khảo
    r = mo_don_vi([{"id": "Q01", "group": "real", "claims": ["a"], "source": "f.md"}])[0]
    assert r["cham"] == "giam_khao" and la_tieu_de(r) is False


def test_la_tieu_de_loai_robustness_out_of_scope_ambiguous():
    for g in ("robustness", "out_of_scope", "ambiguous", "trap", "explain"):
        assert la_tieu_de({"group": g, "cham": "chuoi"}) is False
    for g in HEADLINE_GROUPS:
        assert la_tieu_de({"group": g, "cham": "chuoi"}) is True
    assert la_tieu_de(QuestionResult("S01", "single_hop", True, "", 0)) is True
    assert la_tieu_de(QuestionResult("E01", "explain", True, "", 0)) is False
    assert la_tieu_de(QuestionResult("Q01", "real", True, "", 0, cham="giam_khao")) is False


def test_source_any_cua_luot_chi_vao_don_vi_cua_luot_do():
    """`source_any` khai ở cấp lượt vào đúng đơn vị lượt đó, không lan sang lượt khác."""
    us = mo_don_vi([{"id": "H01", "group": "multi_turn", "turns": [
        {"question": "a?", "expect_any": ["x"], "source": "f.md", "quote": "x"},
        {"question": "b?", "expect_any": ["y"], "source": "g.md", "quote": "y",
         "source_any": ["h.md"], "quote_any": {"h.md": "y"}},
        {"question": "c?", "expect_any": ["z"], "source": "g.md", "quote": "z"}]}])
    assert us[1]["source_any"] == ["h.md"]
    assert "source_any" not in us[0] and "source_any" not in us[2]
    from run_bench import dan_dung
    assert dan_dung(us[1], ["h.md"]) is True
    assert dan_dung(us[2], ["h.md"]) is False
