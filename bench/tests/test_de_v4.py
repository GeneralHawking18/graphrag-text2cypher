"""Đề v4 thật (`bench/questions.yaml`): số câu và độ phủ kiểu của các nhóm mới.

Đọc file đề thật, không dựng đề giả — test này canh chính bộ đề đóng băng.
"""
from collections import Counter
from pathlib import Path

import yaml

DE = Path(__file__).resolve().parent.parent / "questions.yaml"
KIEU_CO_CAU_TRUC = {"dem", "loc", "so_sanh", "phu_dinh"}


def _cau(group: str) -> list[dict]:
    """Các câu thuộc một nhóm trong đề thật."""
    return [q for q in yaml.safe_load(DE.read_text(encoding="utf-8"))["questions"]
            if q.get("group") == group]


def _dem(group: str) -> int:
    return len(_cau(group))


def test_structured_muoi_cau():
    assert _dem("structured") == 10


def test_ambiguous_tam_cau():
    assert _dem("ambiguous") == 8


def test_structured_phu_du_bon_kieu():
    """Mỗi câu K khai `kind` hợp lệ; mỗi kiểu có ít nhất 2 câu."""
    cau = _cau("structured")
    assert all(q.get("kind") in KIEU_CO_CAU_TRUC for q in cau)
    dem = Counter(q["kind"] for q in cau)
    assert all(dem[k] >= 2 for k in KIEU_CO_CAU_TRUC), dem


def test_multi_turn_tam_chuoi_hai_muoi_luot():
    """H01–H08, `since: 4`; 4 chuỗi 3 lượt + 4 chuỗi 2 lượt = 20 lượt."""
    chuoi = _cau("multi_turn")
    assert [q["id"] for q in chuoi] == [f"H{i:02d}" for i in range(1, 9)]
    assert all(q.get("since") == 4 for q in chuoi)
    so_luot = [len(q.get("turns") or []) for q in chuoi]
    assert Counter(so_luot) == Counter({3: 4, 2: 4}), so_luot
    assert sum(so_luot) == 20


def test_explain_muoi_cau_moi_cau_hai_den_bon_y():
    """E01–E10, `since: 4`; mỗi câu có reference là chuỗi và 2–4 ý (claims) là chuỗi."""
    cau = _cau("explain")
    assert [q["id"] for q in cau] == [f"E{i:02d}" for i in range(1, 11)]
    assert all(q.get("since") == 4 for q in cau)
    for q in cau:
        assert isinstance(q.get("reference"), str) and q["reference"].strip(), q["id"]
        claims = q.get("claims")
        assert isinstance(claims, list) and 2 <= len(claims) <= 4, q["id"]
        assert all(isinstance(c, str) and c.strip() for c in claims), q["id"]
        assert len(set(claims)) == len(claims), q["id"]


def test_id_va_since_cua_nhom_moi():
    """K01–K10 và U01–U08, đều `since: 4`."""
    assert [q["id"] for q in _cau("structured")] == [f"K{i:02d}" for i in range(1, 11)]
    assert [q["id"] for q in _cau("ambiguous")] == [f"U{i:02d}" for i in range(1, 9)]
    assert all(q.get("since") == 4 for q in _cau("structured") + _cau("ambiguous"))
