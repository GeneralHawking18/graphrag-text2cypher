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
