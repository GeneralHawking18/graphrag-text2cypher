"""Đề v4 thật (`bench/questions.yaml`): số câu và độ phủ kiểu của các nhóm mới.

Đọc file đề thật, không dựng đề giả — test này canh chính bộ đề đóng băng.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import yaml

BENCH = Path(__file__).resolve().parent.parent
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

from robustness import BASE_IDS  # noqa: E402
from run_bench import da_dong_bang, loc_retired  # noqa: E402
from splits import nap_split, split_cua  # noqa: E402
from units import mo_don_vi  # noqa: E402

DE = BENCH / "questions.yaml"
SPLITS = BENCH / "splits.json"
MANIFEST = BENCH / "corpus_v4.manifest.json"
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


def _doc() -> dict:
    return yaml.safe_load(DE.read_text(encoding="utf-8"))


def _active() -> list[dict]:
    """Các câu còn hiệu lực ở phiên bản đề hiện tại."""
    doc = _doc()
    return loc_retired(doc["questions"], doc["meta"]["version"])


def test_robustness_hai_muoi_bon_bien_the_cua_s01_s12():
    """Mỗi câu S01–S12 có đúng hai biến thể `-kd` (khong_dau) và `-sc` (sai_chinh_ta)."""
    cau = _cau("robustness")
    mong = [(f"R-{b}-{h}", b, v) for b in BASE_IDS
            for h, v in (("kd", "khong_dau"), ("sc", "sai_chinh_ta"))]
    assert [(q["id"], q["variant_of"], q["variant"]) for q in cau] == mong
    assert all(q.get("since") == 4 for q in cau)
    # Biến thể thừa hưởng đáp án — không tự khai.
    assert not any(k.startswith("expect_") or k.startswith("source") or k.startswith("quote")
                   for q in cau for k in q)


def test_tong_don_vi_cham():
    """162 đơn vị chấm ở v4, cộng số câu `real` (trống ở v4)."""
    cau = _active()
    so_real = sum(1 for q in cau if q.get("group") == "real")
    assert len(mo_don_vi(cau)) == 162 + so_real


def test_moi_cau_active_co_tap_va_bien_the_theo_cau_goc():
    splits = nap_split(SPLITS)
    cau = _active()
    assert set(splits) == {q["id"] for q in cau}
    assert set(splits.values()) <= {"dev", "holdout"}
    for q in cau:
        if q.get("variant_of"):
            assert splits[q["id"]] == splits[q["variant_of"]], q["id"]


def test_tap_can_bang():
    """Mỗi tập 81 ± 3 đơn vị chấm (không kể `real`); biến thể chia đều 12/12."""
    splits = nap_split(SPLITS)
    us = [u for u in mo_don_vi(_active()) if u.get("group") != "real"]
    dem = Counter(split_cua(u, splits) for u in us)
    assert abs(dem["dev"] - 81) <= 3 and abs(dem["holdout"] - 81) <= 3, dem
    bt = Counter(split_cua(u, splits) for u in us if u.get("group") == "robustness")
    assert bt == Counter({"dev": 12, "holdout": 12}), bt


def test_meta_tro_corpus_v4():
    meta = _doc()["meta"]
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert meta["version"] == 4
    assert meta["corpus"] == ("bench/corpus_v4 (lắp bằng build_corpus_v4.py, "
                              "hash trong corpus_v4.manifest.json)")
    assert meta["corpus_files"] == 23 == manifest["tong_file"]
    assert meta["corpus_bytes"] == manifest["tong_bytes"]
    # Trước đóng băng: đúng chuỗi đánh dấu; sau đóng băng: một ngày thật (test không
    # được đỏ đúng lúc đóng băng — M12).
    assert meta["frozen_at"] == "CHƯA ĐÓNG BĂNG" or da_dong_bang(meta["frozen_at"]), \
        meta["frozen_at"]


def test_dau_dong_bang_hop_le():
    import datetime
    assert da_dong_bang("2026-11-20") and da_dong_bang(datetime.date(2026, 11, 20))
    for sai in ("CHƯA ĐÓNG BĂNG", "", None, "2026-11-31", "20/11/2026", "2026-11-20x"):
        assert not da_dong_bang(sai), sai
