"""Tiêu đề Bịa của gate v4 theo đúng định nghĩa spec §7 (R18): `khong_bia` = 100 − tỉ lệ
bịa, không tính lỗi vận chuyển; `abstention` chỉ còn là chỉ số nhóm."""
from __future__ import annotations

from conftest import make_run

import run_bench
from run_bench import QuestionResult, diff, khoa_phan_quyet, print_gate, summarize, verdict
from units import LOI_VAN_CHUYEN


def R(id, passed, reason=""):
    return QuestionResult(id=id, group="out_of_scope", passed=passed, reason=reason,
                          latency_ms=1)


def test_loi_van_chuyen_khong_lam_giam_khong_bia_nhung_lam_giam_abstention():
    sach = summarize([R("X01", True), R("X02", True), R("X03", False, "BỊA"), R("X04", True)])
    loi = summarize([R("X01", True), R("X02", False, LOI_VAN_CHUYEN), R("X03", False, "BỊA"),
                     R("X04", True)])
    assert sach["khong_bia"] == loi["khong_bia"] == 75.0
    assert loi["abstention"]["pct"] < sach["abstention"]["pct"]


def test_khong_co_cau_ngoai_pham_vi_theo_le_khoa_tang_tren():
    assert summarize([])["khong_bia"] == 0.0
    assert summarize([QuestionResult("S01", "single_hop", True, "", 1)])["khong_bia"] == 0.0


def _v4(hall, abst, **kw):
    d = make_run(questions_version=4, abstention=abst, **kw)
    d["summary"].update(overall_recall=50.0, grounded_recall=40.0, hallucination_rate=hall,
                        khong_bia=round(100 - hall, 1))
    d.update(split="dev", corpus_manifest_sha="s")
    return d


def _band(v=2.0):
    return {k: v for k in run_bench.METRIC_KEYS}


def test_gate_v4_abstention_tut_vi_loi_van_chuyen_khong_fail(capsys):
    d = diff(_v4(12.5, 87.5), _v4(12.5, 62.5))
    assert verdict(d, _band(), khoa_phan_quyet(4)) == "NEUTRAL"
    print_gate(d, _band(), False, khoa_phan_quyet(4))
    out = capsys.readouterr().out
    assert [x for x in out.splitlines() if x.startswith("KHÔNG BỊA")]
    assert "cảnh báo ❌" in [x for x in out.splitlines() if x.startswith("Ngoài phạm vi")][0]


def test_gate_v4_bia_that_tang_thi_fail():
    d = diff(_v4(12.5, 87.5), _v4(25.0, 75.0))
    assert verdict(d, _band(), khoa_phan_quyet(4)) == "FAIL"


def test_gate_v4_mot_phia_thieu_khoa_thi_tinh_tu_hallucination_rate():
    a = _v4(12.5, 87.5)
    del a["summary"]["khong_bia"]
    d = diff(a, _v4(25.0, 75.0))
    assert d["metrics"]["khong_bia"]["before"] == 87.5
    assert verdict(d, _band(), khoa_phan_quyet(4)) == "FAIL"


def test_de_cu_verdict_khong_doi():
    a = make_run(questions_version=3, abstention=80.0)
    b = make_run(questions_version=3, abstention=60.0)
    b["summary"]["hallucination_rate"] = 40.0
    d = diff(a, b)
    assert "khong_bia" not in d["metrics"]
    assert verdict(d, _band(), khoa_phan_quyet(3)) == "FAIL"   # vì abstention, như cũ
    assert khoa_phan_quyet(3) is None
    assert khoa_phan_quyet(4) == ["overall_recall", "khong_bia", "grounded_recall"]


def test_noise_band_co_bien_khong_bia():
    runs = [_v4(h, 80.0) for h in (10.0, 12.5, 20.0)]
    assert run_bench.noise_band(runs)["khong_bia"] == 10.0


def test_cau_hoi_da_doi_khong_tinh_la_bia():
    from run_bench import CAU_HOI_DOI
    s = summarize([R("X01", False, CAU_HOI_DOI), R("X02", False, CAU_HOI_DOI + " (lượt 1…)"),
                   R("X03", True), R("X04", False, "BỊA")])
    assert s["hallucination_rate"] == 25.0 and s["khong_bia"] == 75.0
