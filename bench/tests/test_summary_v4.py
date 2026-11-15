"""Chỉ số v4: số nhỏ tính tay cho từng khoá của `summarize` và bảng in."""
from __future__ import annotations

import conftest  # noqa: F401  (đưa bench/ vào sys.path)
import run_bench
from run_bench import QuestionResult, metric_pct, print_table, summarize


def R(id, group, passed=True, **kw):
    return QuestionResult(id=id, group=group, passed=passed, reason="", latency_ms=10, **kw)


def test_overall_recall_chi_tinh_don_vi_tieu_de():
    rs = [R("S01", "single_hop"), R("S02", "single_hop", False), R("K01", "structured"),
          R("R-S01-kd", "robustness"), R("O01", "out_of_scope")]
    assert summarize(rs)["overall_recall"] == 66.7


def test_overall_recall_bo_don_vi_giam_khao():
    rs = [R("K01", "structured"), R("K02", "structured", False, cham="giam_khao")]
    assert summarize(rs)["overall_recall"] == 100.0


def test_grounded_recall_bo_robustness_va_cau_khong_nguon():
    rs = [R("S01", "single_hop", grounded=True), R("S02", "single_hop", grounded=False),
          R("S03", "single_hop", grounded=None), R("R-S01-kd", "robustness", grounded=True)]
    s = summarize(rs)
    assert s["grounded_recall"] == 50.0
    assert s["grounded"]["single_hop"]["total"] == 2  # cách tính cũ của khoá con giữ nguyên


def test_multi_turn_theo_luot_theo_chuoi_va_luot_dau_truot():
    rs = [R("H01.1", "multi_turn", chain="H01", turn=1), R("H01.2", "multi_turn", chain="H01", turn=2),
          R("H02.1", "multi_turn", chain="H02", turn=1),
          R("H02.2", "multi_turn", False, chain="H02", turn=2),
          R("H02.3", "multi_turn", chain="H02", turn=3)]
    s = summarize(rs)
    assert s["multi_turn"] == {"pass": 4, "total": 5, "pct": 80.0}
    assert s["multi_turn_chain"] == {"pass": 1, "total": 2, "pct": 50.0}
    assert s["multi_turn_first_fail"] == {"2": 1}


def test_structured_va_real():
    s = summarize([R("K01", "structured"), R("K02", "structured", False), R("Q01", "real")])
    assert s["structured"]["pct"] == 50.0 and s["real"] == {"pass": 1, "total": 1, "pct": 100.0}


def test_ambiguous_dem_ba_ket_cuc():
    rs = [R("U01", "ambiguous", outcome="hoi_lai"), R("U02", "ambiguous", outcome="hoi_lai"),
          R("U03", "ambiguous", outcome="tu_choi"), R("U04", "ambiguous", outcome="doan_bua")]
    assert summarize(rs)["ambiguous"] == {"pass": 2, "total": 4, "pct": 50.0,
                                          "tu_choi": 1, "doan_bua": 1, "guess_pct": 25.0}


def test_robustness_delta_so_voi_cau_goc():
    rs = [R("S01", "single_hop"), R("S02", "single_hop"), R("S03", "single_hop", False),
          R("R-S01-kd", "robustness", variant_of="S01", variant="khong_dau"),
          R("R-S01-sc", "robustness", False, variant_of="S01", variant="sai_chinh_ta"),
          R("R-S02-kd", "robustness", variant_of="S02", variant="khong_dau"),
          R("R-S02-sc", "robustness", False, variant_of="S02", variant="sai_chinh_ta")]
    r = summarize(rs)["robustness"]
    assert (r["pct"], r["base_pct"], r["delta"]) == (50.0, 100.0, -50.0)
    assert r["khong_dau"]["pct"] == 100.0 and r["sai_chinh_ta"]["pct"] == 0.0


def test_robustness_khong_co_bien_the():
    r = summarize([R("S01", "single_hop")])["robustness"]
    assert (r["total"], r["pct"], r["base_pct"], r["delta"]) == (0, 0.0, 0.0, 0.0)


def test_quadrant_va_so_file_dan_trung_binh():
    rs = [R("S01", "single_hop", source_hit=True, sources=["a", "b"]),
          R("S02", "single_hop", source_hit=False, sources=["a"]),
          R("S03", "single_hop", False, source_hit=True, sources=["a", "b", "c"]),
          R("S04", "single_hop", False, source_hit=False, sources=[]),
          R("S05", "single_hop", source_hit=None, sources=["x"] * 9),
          R("R-S01-kd", "robustness", source_hit=True, sources=["x"] * 9)]
    s = summarize(rs)
    assert s["quadrant"] == {"dung_dan": 1, "dung_khong_dan": 1, "sai_dan": 1, "sai_khong_dan": 1}
    assert s["sources_mean"] == 1.5


def test_explain_chi_tinh_don_vi_da_cham_va_mang_co_hieu_chuan():
    rs = [R("E01", "explain", judge={"x": 1}), R("E02", "explain", False, judge={"x": 0}),
          R("E03", "explain", False, judge=None)]
    e = summarize(rs)["explain"]
    assert (e["pass"], e["total"], e["pct"], e["calibrated"]) == (1, 2, 50.0, False)
    assert summarize(rs, judge_calibrated=True)["explain"]["calibrated"] is True


def test_khoa_cu_khong_doi():
    rs = [R("S01", "single_hop"), R("M01", "multi_hop", False), R("X01", "cross_doc"),
          R("O01", "out_of_scope", False)]
    s = summarize(rs)
    assert s["answer_recall"] == 50.0 and s["hallucination_rate"] == 100.0
    assert s["cross_doc"]["pct"] == 100.0


def test_khoa_moi_luon_co_mat_va_metric_pct_khong_loi():
    s = summarize([R("S01", "single_hop")])
    run = {"summary": s}
    for k in run_bench.METRIC_KEYS:
        assert isinstance(metric_pct(run, k), float)
    assert s["ambiguous"]["total"] == 0 and s["multi_turn_first_fail"] == {}


def _day_du():
    return [R("S01", "single_hop", source_hit=True, grounded=True, sources=["a"]),
            R("S02", "single_hop", False, source_hit=False, grounded=False),
            R("O01", "out_of_scope", False),
            R("K01", "structured"), R("Q01", "real"),
            R("H01.1", "multi_turn", chain="H01", turn=1),
            R("H01.2", "multi_turn", False, chain="H01", turn=2),
            R("U01", "ambiguous", outcome="hoi_lai"), R("U02", "ambiguous", outcome="doan_bua"),
            R("R-S01-kd", "robustness", variant_of="S01", variant="khong_dau"),
            R("E01", "explain", judge={"x": 1})]


def test_bang_in_co_ba_dong_tieu_de_va_nhan_tham_khao(capsys):
    print_table(summarize(_day_du()))
    out = capsys.readouterr().out
    dong = [d for d in out.splitlines() if d.strip()]
    assert dong[0].startswith("TRẢ LỜI ĐÚNG")
    assert dong[1].startswith("BỊA")
    assert dong[2].startswith("ĐÚNG CÓ NGUỒN")
    assert "Giải thích (tham khảo)" in out
    for nhan in ("Gõ lỗi", "Mơ hồ (hỏi lại)", "Chuỗi nhiều lượt", "Số file dẫn trung bình"):
        assert nhan in out
    print_table(summarize(_day_du(), judge_calibrated=True))
    assert "(tham khảo)" not in capsys.readouterr().out
