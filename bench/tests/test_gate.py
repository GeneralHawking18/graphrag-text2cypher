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


def test_classify_ba_nhan():
    assert run_bench.classify(6.2, 2.1) == "up"
    assert run_bench.classify(1.4, 3.5) == "noise"
    assert run_bench.classify(-8.4, 4.2) == "down"
    # đúng bằng biên vẫn là nhiễu — biên là ngưỡng phải VƯỢT
    assert run_bench.classify(2.1, 2.1) == "noise"
    assert run_bench.classify(-2.1, 2.1) == "noise"


def _band(v: float = 2.0) -> dict[str, float]:
    return {k: v for k in run_bench.METRIC_KEYS}


def test_verdict_fail_khi_co_hoi_quy():
    a = make_run(single=66.7, multi=41.7, recall=54.2)
    b = make_run(single=58.3, multi=47.9, recall=53.1)

    assert run_bench.verdict(run_bench.diff(a, b), _band()) == "FAIL"


def test_verdict_pass_khi_co_tang_that_va_khong_hoi_quy():
    a = make_run(single=66.7, multi=41.7, recall=54.2)
    b = make_run(single=66.7, multi=47.9, recall=58.0)

    assert run_bench.verdict(run_bench.diff(a, b), _band()) == "PASS"


def test_verdict_neutral_khi_moi_thay_doi_deu_trong_nhieu():
    a = make_run(single=66.7, multi=41.7, recall=54.2)
    b = make_run(single=67.5, multi=42.9, recall=55.1)

    assert run_bench.verdict(run_bench.diff(a, b), _band()) == "NEUTRAL"


def test_exit_code_khop_voi_phan_quyet():
    assert run_bench.EXIT_CODE["PASS"] == 0
    assert run_bench.EXIT_CODE["NEUTRAL"] == 1
    assert run_bench.EXIT_CODE["FAIL"] == 2


def test_print_gate_in_nhan_va_tra_phan_quyet(capsys):
    a = make_run(single=66.7, multi=41.7, recall=54.2)
    b = make_run(single=58.3, multi=47.9, recall=53.1)

    kq = run_bench.print_gate(run_bench.diff(a, b), _band(2.0), False)
    out = capsys.readouterr().out

    assert kq == "FAIL"
    assert "❌" in out
    assert "FAIL" in out
    assert "ngưỡng tạm" not in out


def test_print_gate_canh_bao_khi_chua_do_nhieu(capsys):
    a = make_run()
    b = make_run()

    run_bench.print_gate(run_bench.diff(a, b), _band(5.0), True)

    assert "ngưỡng tạm" in capsys.readouterr().out


def test_print_gate_in_dong_co_nguon_khi_khoa_co_mat(capsys):
    """`grounded_recall` nằm trong METRIC_KEYS nên lọt vào verdict — bảng phải có
    hàng riêng giải thích, không được FAIL/PASS câm."""
    a = make_run(run_id="20260816-100000-graphrag-aaaaaaa")
    b = make_run(run_id="20260816-110000-graphrag-bbbbbbb")
    a["summary"]["grounded_recall"] = 60.0
    b["summary"]["grounded_recall"] = 40.0

    run_bench.print_gate(run_bench.diff(a, b), _band(2.0), False)
    out = capsys.readouterr().out

    assert "CÓ NGUỒN" in out


def test_print_gate_khong_in_dong_co_nguon_khi_thieu_khoa(capsys):
    """File kết quả cũ (v1/v2 trước Task 3) không có `grounded_recall` — bảng
    không được bịa ra một hàng cho khoá không tồn tại."""
    a = make_run(run_id="20260816-100000-graphrag-aaaaaaa")
    b = make_run(run_id="20260816-110000-graphrag-bbbbbbb")

    run_bench.print_gate(run_bench.diff(a, b), _band(2.0), False)
    out = capsys.readouterr().out

    assert "CÓ NGUỒN" not in out


def _doc(**kw):
    return run_bench.build_result_doc(
        run_id="20260816-100000-graphrag-aaaaaaa", system="graphrag",
        questions_version=1, git="aaaaaaa", summary={}, results=[], **kw)


def test_build_result_doc_khong_co_exp_thi_khong_them_khoa():
    d = _doc()

    assert "exp" not in d
    assert "baseline" not in d
    assert d["run_id"] == "20260816-100000-graphrag-aaaaaaa"


def test_build_result_doc_ghi_exp_va_baseline():
    d = _doc(exp="EXP-004-chunk-window", baseline="20260815-143022-graphrag-f808ce9.json")

    assert d["exp"] == "EXP-004-chunk-window"
    assert d["baseline"] == "20260815-143022-graphrag-f808ce9.json"


def test_main_ghi_file_gan_id_thi_nghiem(tmp_path, monkeypatch):
    """Chạy trọn main() với adapter giả — phủ ĐƯỜNG GHI FILE, thứ mà --dry-run bỏ qua.

    Test đơn vị cho build_result_doc() không chạm tới chỗ gọi nó, mà chỗ gọi mới là
    nơi dễ gõ nhầm tên thuộc tính argparse.

    Gọi asyncio.run() thẳng thay vì để pytest-asyncio lo: `asyncio_mode = "auto"` nằm
    trong pyproject của chat-service, mà rootdir khi chạy bộ test này là gốc kho.
    """
    import asyncio
    import json

    import adapters

    class GiaAdapter:
        name = "graphrag"

        async def ask(self, client, qid, question):
            return adapters.Answer(text="MLflow", latency_ms=1, debug={"cypher": "MATCH (n) RETURN n"})

    monkeypatch.setattr(run_bench, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(run_bench.adapters, "build", lambda name: GiaAdapter())
    monkeypatch.setattr(run_bench.sys, "argv", [
        "run_bench.py", "--system", "graphrag",
        "--exp", "EXP-004-chunk-window", "--baseline", "bench/results/moc.json",
    ])

    assert asyncio.run(run_bench.main()) == 0

    files = list(tmp_path.glob("*.json"))
    assert len(files) == 1
    assert files[0].name.endswith("-EXP-004-chunk-window.json")

    doc = json.loads(files[0].read_text(encoding="utf-8"))
    assert doc["exp"] == "EXP-004-chunk-window"
    assert doc["baseline"] == "moc.json"
    # run_id giữ dạng <thời gian>-<hệ>-<sha>: ID thí nghiệm chỉ ở tên file
    assert doc["run_id"].count("-") == 3
    assert not doc["run_id"].endswith("chunk-window")
