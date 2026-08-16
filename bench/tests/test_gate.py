"""Test cho cửa chặn: so sánh, biên nhiễu, phán quyết."""
from __future__ import annotations

from conftest import make_run

import run_bench


def test_diff_tinh_chenh_lech_tung_nhom():
    a = make_run(single=66.7, multi=41.7, recall=54.2)
    b = make_run(run_id="20260816-110000-graphrag-bbbbbbb", single=58.3, multi=47.9, recall=53.1)

    d = run_bench.diff(a, b)

    assert d["metrics"]["single_hop"]["delta"] == -8.4
    assert d["metrics"]["multi_hop"]["delta"] == 6.2
    assert d["metrics"]["answer_recall"]["before"] == 54.2
    assert d["metrics"]["answer_recall"]["after"] == 53.1
    assert d["before_run"] == "20260816-100000-graphrag-aaaaaaa"
    assert d["after_run"] == "20260816-110000-graphrag-bbbbbbb"


def test_diff_liet_ke_cau_doi_trang_thai():
    a = make_run(passed={"S01": True, "S02": False, "S03": True})
    b = make_run(passed={"S01": False, "S02": True, "S03": True})

    d = run_bench.diff(a, b)

    assert d["fixed"] == ["S02"]
    assert d["broke"] == ["S01"]


def test_noise_band_lay_bien_do_max_tru_min():
    runs = [
        make_run(single=45.1, recall=45.1),
        make_run(single=47.2, recall=47.2),
        make_run(single=46.0, recall=46.0),
    ]

    band = run_bench.noise_band(runs)

    assert band["single_hop"] == 2.1
    assert band["answer_recall"] == 2.1


def test_load_noise_khong_co_file_thi_dung_nguong_tam(tmp_path):
    band, tam = run_bench.load_noise(tmp_path / "khong-ton-tai.json")

    assert tam is True
    assert set(band) == set(run_bench.METRIC_KEYS)
    assert all(v == run_bench.DEFAULT_BAND for v in band.values())


def test_load_noise_doc_duoc_file_da_do(tmp_path):
    import json

    p = tmp_path / "noise.json"
    p.write_text(json.dumps({
        "measured_at": "2026-08-16", "git": "aaaaaaa", "runs": 3,
        "band": {"answer_recall": 2.1, "single_hop": 4.2},
    }), encoding="utf-8")

    band, tam = run_bench.load_noise(p)

    assert tam is False
    assert band["single_hop"] == 4.2
    # khoá thiếu trong file rơi về ngưỡng tạm, không nổ
    assert band["multi_hop"] == run_bench.DEFAULT_BAND
