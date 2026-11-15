"""Chia dev/holdout: tất định, phân tầng, bền qua phiên bản đề. Dữ liệu dựng tay."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import splits
from robustness import BASE_IDS
from splits import gan_split, nap_split, split_cua


def _de():
    qs = [{"id": i, "group": "single_hop", "question": "q"} for i in BASE_IDS]
    qs += [{"id": f"M{i:02d}", "group": "multi_hop", "question": "q"} for i in range(1, 8)]
    qs += [{"id": f"R-{i}-kd", "group": "robustness", "question": "q", "variant_of": i}
           for i in BASE_IDS]
    qs.append({"id": "H01", "group": "multi_turn",
               "turns": [{"question": "a"}, {"question": "b"}]})
    return qs


def test_tat_dinh():
    assert gan_split(_de()) == gan_split(list(reversed(_de())))


def test_can_bang_trong_tung_tang():
    qs = _de()
    s = gan_split(qs)
    tang: dict = {}
    for q in qs:
        if q.get("variant_of"):
            continue
        tang.setdefault((q["group"], q["id"] in BASE_IDS), []).append(s[q["id"]])
    for v in tang.values():
        assert abs(v.count("dev") - v.count("holdout")) <= 1


def test_muoi_hai_cau_goc_chia_sau_sau():
    s = gan_split(_de())
    vals = [s[i] for i in BASE_IDS]
    assert vals.count("dev") == 6 and vals.count("holdout") == 6


def test_bien_the_theo_cau_goc():
    s = gan_split(_de())
    for i in BASE_IDS:
        assert s[f"R-{i}-kd"] == s[i]


def test_chuoi_nhieu_luot_la_mot_don_vi():
    qs = _de()
    s = gan_split(qs)
    assert "H01" in s and not any(k.startswith("H01.") for k in s)
    assert split_cua({"id": "H01.2", "chain": "H01"}, s) == s["H01"]
    assert split_cua({"id": "S01", "chain": ""}, s) == s["S01"]


def test_giu_nguyen_phep_gan_da_co():
    qs = _de()
    assert gan_split(qs, {"S01": "holdout"})["S01"] == "holdout"
    s = gan_split(qs, {"S01": "holdout"})
    assert s["R-S01-kd"] == "holdout"


def test_nap_split_vang_file(tmp_path):
    assert nap_split(tmp_path / "khong_co.json") == {}


def _chay(tmp_path, da_co):
    import yaml
    (tmp_path / "q.yaml").write_text(
        yaml.safe_dump({"meta": {"version": 4}, "questions": _de()}), encoding="utf-8")
    out = tmp_path / "splits.json"
    if da_co is not None:
        out.write_text(json.dumps({"version": 4, "splits": da_co}), encoding="utf-8")
    return splits.main(["--write"], questions_path=tmp_path / "q.yaml", out_path=out), out


def test_write_ghi_file(tmp_path):
    ma, out = _chay(tmp_path, None)
    assert ma == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["version"] == 4 and doc["splits"] == gan_split(_de())


def test_write_tu_choi_doi_phep_gan_cu(tmp_path, capsys):
    # biến thể đang ở tập khác câu gốc: quy tắc không giữ được
    da_co = {"S01": "dev", "R-S01-kd": "holdout"}
    ma, out = _chay(tmp_path, da_co)
    assert ma != 0
    assert "R-S01-kd" in capsys.readouterr().err
    assert json.loads(out.read_text(encoding="utf-8"))["splits"] == da_co
