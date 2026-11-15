"""Biến thể gõ lỗi: sinh tất định, và đề không được sửa tay."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from robustness import BASE_IDS, bo_dau, kiem_bien_the, sai_chinh_ta, sinh_bien_the
from run_bench import validate


def test_bo_dau():
    assert bo_dau("Ràng buộc độ trễ là bao nhiêu?") == "Rang buoc do tre la bao nhieu?"
    assert bo_dau("Đường dẫn") == "Duong dan"


def test_sai_chinh_ta_tat_dinh_va_dung_mot_hoan_vi():
    s = "Framework nào được dùng để phục vụ mô hình?"
    t = sai_chinh_ta(s, "S04")
    assert t == sai_chinh_ta(s, "S04") and t != s and len(t) == len(s)
    khac = [i for i in range(len(s)) if s[i] != t[i]]
    assert len(khac) == 2 and khac[1] == khac[0] + 1 and s[khac[0]] == t[khac[1]]


def test_sai_chinh_ta_chi_dong_vao_tu_dai_tu_4_ky_tu():
    s = "Ai là tác giả của bộ khung này?"
    t = sai_chinh_ta(s, "S01")
    i = next(i for i in range(len(s)) if s[i] != t[i])
    dau = len(s[:i].split(" ")[-1]) if s[i - 1] != " " else 0
    tu = s[i - dau:].split(" ")[0].strip("?")
    assert len(tu) >= 4


def test_sinh_bien_the_hai_muc_dung_id():
    base = {"id": "S03", "group": "single_hop", "question": "Đường dẫn nào chứa cấu hình?"}
    kd, sc = sinh_bien_the(base)
    assert kd == {"id": "R-S03-kd", "group": "robustness", "since": 4, "variant_of": "S03",
                  "variant": "khong_dau", "question": "Duong dan nao chua cau hinh?"}
    assert sc["id"] == "R-S03-sc" and sc["variant"] == "sai_chinh_ta"
    assert sc["question"] == sai_chinh_ta(base["question"], "S03")
    assert BASE_IDS[0] == "S01" and BASE_IDS[-1] == "S12" and len(BASE_IDS) == 12


def _de():
    base = {"id": "S01", "group": "single_hop", "question": "Độ trễ là bao nhiêu mili giây?",
            "expect_any": ["100ms"], "source": "a.md", "quote": "x"}
    return [base, *sinh_bien_the(base)]


def test_de_sinh_ra_hop_le_va_khong_bi_bat():
    de = _de()
    assert kiem_bien_the(de) == []
    assert validate(de) == []


def test_kiem_bien_the_bat_cau_bi_sua_tay():
    de = _de()
    de[1]["question"] = de[1]["question"] + " nhanh"
    errs = kiem_bien_the(de)
    assert len(errs) == 1 and "R-S01-kd" in errs[0]
    assert any("R-S01-kd" in e for e in validate(de))
