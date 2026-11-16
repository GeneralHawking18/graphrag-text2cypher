"""So sánh, gate và biên nhiễu cho đề v4: khoá theo tập + corpus, chiếu tập, trung bình
nhiều lượt, gate chỉ phán theo ba con số tiêu đề, giấu id holdout của chatbot."""
from __future__ import annotations

import asyncio
import json

import pytest

import run_bench
from conftest import make_run
from run_bench import (HEADLINE_KEYS, check_same_version, chieu_split, diff,
                       khoa_phan_quyet, print_diff, print_gate, trung_binh, verdict)


def _kq(qid, group, passed, split, **kw):
    return {"id": qid, "group": group, "passed": passed, "reason": "", "latency_ms": 10,
            "split": split, **kw}


def run(split="dev", sha="sha1", version=4, judge=None, overall=50.0, abstention=80.0,
        grounded=40.0, passed=None, **extra):
    doc = make_run(questions_version=version, abstention=abstention,
                   passed=passed, **extra)
    doc["summary"]["overall_recall"] = overall
    doc["summary"]["grounded_recall"] = grounded
    if version >= 4:
        doc["split"] = split
        doc["corpus_manifest_sha"] = sha
    if judge is not None:
        doc["judge"] = judge
    return doc


def _band(v=2.0):
    return {k: v for k in run_bench.METRIC_KEYS}


# --- khoá so sánh -------------------------------------------------------------------

def test_khac_split_bi_tu_choi_va_chi_cach_sua():
    assert "--split" in check_same_version([run(split="dev"), run(split="all")])


def test_khac_sha_corpus_bi_tu_choi():
    msg = check_same_version([run(sha="aaa"), run(sha="bbb")])
    assert msg is not None and "corpus" in msg


def test_cung_split_cung_sha_cho_qua():
    assert check_same_version([run(), run()]) is None


def test_luot_cu_khong_co_split_van_so_duoc_voi_nhau():
    assert check_same_version([run(version=3), run(version=3)]) is None


# --- chiếu tập ----------------------------------------------------------------------

def _run_all():
    doc = run(split="all")
    doc["results"] = [
        _kq("S01", "single_hop", True, "dev"),
        _kq("S02", "single_hop", False, "dev"),
        _kq("X01", "out_of_scope", True, "holdout"),
        _kq("S03", "single_hop", True, "holdout"),
    ]
    return doc


def test_chieu_all_ve_dev_tinh_lai_tom_tat():
    r = chieu_split(_run_all(), "dev")
    assert r["split"] == "dev"
    assert [x["id"] for x in r["results"]] == ["S01", "S02"]
    assert r["summary"]["single_hop"]["total"] == 2
    assert r["summary"]["single_hop"]["pct"] == 50.0


def test_chieu_cung_tap_tra_nguyen():
    r = run(split="dev")
    assert chieu_split(r, "dev") is r


def test_chieu_dev_ve_holdout_la_loi():
    with pytest.raises(ValueError):
        chieu_split(run(split="dev"), "holdout")


def test_chieu_giu_co_giam_khao_hieu_chuan():
    r = _run_all()
    r["judge"] = {"model": "m", "version": "1", "calibrated": True}
    assert chieu_split(r, "dev")["summary"]["explain"]["calibrated"] is True


# --- trung bình ---------------------------------------------------------------------

def test_trung_binh_hai_luot():
    a = run(overall=50.0, passed={"S01": True, "S02": True, "S03": False},
            run_id="20260816-100000-graphrag-aaaaaaa")
    b = run(overall=60.0, passed={"S01": True, "S02": False, "S03": False},
            run_id="20260816-110000-graphrag-bbbbbbb")
    m = trung_binh([a, b])
    assert m["summary"]["overall_recall"] == 55.0
    assert m["summary"]["single_hop"]["pct"] == 60.0
    p = {r["id"]: r["passed"] for r in m["results"]}
    assert p == {"S01": True, "S02": False, "S03": False}  # đạt 1/2 → không quá nửa
    assert m["run_id"] == "20260816-100000-graphrag-aaaaaaa+20260816-110000-graphrag-bbbbbbb"


# --- gate ---------------------------------------------------------------------------

def test_khoa_phan_quyet():
    assert khoa_phan_quyet(4) == HEADLINE_KEYS
    assert khoa_phan_quyet(3) is None


def test_gate_v4_chi_phan_theo_ba_tieu_de(capsys):
    a, b = run(single=60.0), run(single=40.0)
    d = diff(a, b)
    keys = khoa_phan_quyet(4)
    assert verdict(d, _band(), keys) == "NEUTRAL"
    assert verdict(d, _band()) == "FAIL"
    print_gate(d, _band(), False, keys)
    assert "cảnh báo" in capsys.readouterr().out


def test_gate_v4_fail_khi_tieu_de_tut():
    d = diff(run(overall=60.0), run(overall=50.0))
    assert verdict(d, _band(), khoa_phan_quyet(4)) == "FAIL"


def test_gate_v4_pass_khi_tieu_de_tang():
    # R18: tiêu đề Bịa là `khong_bia` (= 100 − hallucination_rate), không phải `abstention`.
    a, b = run(abstention=60.0), run(abstention=80.0)
    a["summary"]["hallucination_rate"], b["summary"]["hallucination_rate"] = 40.0, 20.0
    assert verdict(diff(a, b), _band(), khoa_phan_quyet(4)) == "PASS"


def test_gate_de_cu_van_xet_moi_chi_so(capsys):
    a, b = make_run(single=60.0, questions_version=3), make_run(single=40.0, questions_version=3)
    d = diff(a, b)
    assert verdict(d, _band(), khoa_phan_quyet(3)) == "FAIL"
    print_gate(d, _band(), False, khoa_phan_quyet(3))
    assert "cảnh báo" not in capsys.readouterr().out


def _ghi(tmp_path, name, doc):
    p = tmp_path / name
    p.write_text(json.dumps(doc), encoding="utf-8")
    return str(p)


def _chay_gate(monkeypatch, *args):
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", *args])
    return asyncio.run(run_bench.main())


def test_gate_nhan_nhieu_file_moi_phia(tmp_path, monkeypatch, capsys):
    a1 = _ghi(tmp_path, "a1.json", run(overall=50.0, run_id="20260816-100000-g-aaaaaaa"))
    a2 = _ghi(tmp_path, "a2.json", run(overall=50.0, run_id="20260816-100100-g-aaaaaaa"))
    b1 = _ghi(tmp_path, "b1.json", run(overall=80.0, run_id="20260816-110000-g-bbbbbbb"))
    b2 = _ghi(tmp_path, "b2.json", run(overall=70.0, run_id="20260816-110100-g-bbbbbbb"))
    noise = tmp_path / "noise.json"
    noise.write_text(json.dumps({"questions_version": 4, "split": "dev",
                                 "band": _band()}), encoding="utf-8")
    monkeypatch.setattr(run_bench, "NOISE_FILE", noise)

    code = _chay_gate(monkeypatch, "--gate", f"{a1}, {a2}", f"{b1},{b2}")
    out = capsys.readouterr().out

    assert code == run_bench.EXIT_CODE["PASS"]
    assert "+20260816-100100-g-aaaaaaa" in out  # run_id nối bằng +
    assert "+20260816-110100-g-bbbbbbb" in out
    assert "75.0%" in out  # trung bình của 70 và 80


def test_gate_nhieu_file_lech_tap_bi_tu_choi(tmp_path, monkeypatch, capsys):
    a = _ghi(tmp_path, "a.json", run(split="dev"))
    b = _ghi(tmp_path, "b.json", run(split="all"))
    assert _chay_gate(monkeypatch, "--gate", a, b) == 1
    assert "--split" in capsys.readouterr().out


def _all_dev_doi():
    """Lượt `all`: dev S01 đậu, S02 đậu (mới); holdout S03 trượt, X01 đậu."""
    doc = _run_all()
    doc["results"][1]["passed"] = True
    doc["results"][3]["passed"] = False
    return doc


def _dev_goc():
    doc = run(split="dev", passed={})
    doc["results"] = [_kq("S01", "single_hop", True, "dev"),
                      _kq("S02", "single_hop", False, "dev")]
    return doc


def test_split_chieu_luot_toan_de_truoc_khi_gate(tmp_path, monkeypatch, capsys):
    a = _ghi(tmp_path, "a.json", _dev_goc())
    b = _ghi(tmp_path, "b.json", _all_dev_doi())
    noise = tmp_path / "noise.json"
    noise.write_text(json.dumps({"questions_version": 4, "split": "dev",
                                 "band": _band()}), encoding="utf-8")
    monkeypatch.setattr(run_bench, "NOISE_FILE", noise)
    # Không --split: lệch tập bị từ chối.
    assert _chay_gate(monkeypatch, "--gate", a, b) == 1
    assert "--split" in capsys.readouterr().out
    code = _chay_gate(monkeypatch, "--gate", a, b, "--split", "dev")
    out = capsys.readouterr().out
    assert code in run_bench.EXIT_CODE.values()
    assert "--split" not in out  # không bị từ chối vì lệch tập
    # Phía sau đã được chiếu về dev và tính lại: Một bước 60% → 100% (S01, S02 đậu).
    dong = [d for d in out.splitlines() if d.startswith("Một bước")][0]
    assert "60.0%" in dong and "100.0%" in dong
    # Chỉ đơn vị dev được so: S02 mới đạt; S03/X01 (holdout) đã bị chiếu bỏ.
    assert "✅ mới đạt (1): S02" in out and "S03" not in out and "X01" not in out


def test_noise_khac_split_thi_dung_nguong_tam(tmp_path, monkeypatch, capsys):
    a = _ghi(tmp_path, "a.json", run(split="dev"))
    b = _ghi(tmp_path, "b.json", run(split="dev"))
    noise = tmp_path / "noise.json"
    noise.write_text(json.dumps({"questions_version": 4, "split": "all",
                                 "band": _band(0.1)}), encoding="utf-8")
    monkeypatch.setattr(run_bench, "NOISE_FILE", noise)
    _chay_gate(monkeypatch, "--gate", a, b)
    out = capsys.readouterr().out
    assert "tập all" in out and "tập dev" in out
    assert "ngưỡng tạm" in out


def test_load_noise_tra_split(tmp_path):
    p = tmp_path / "noise.json"
    p.write_text(json.dumps({"questions_version": 4, "split": "dev", "band": {}}),
                 encoding="utf-8")
    assert run_bench.load_noise(p)[3] == "dev"
    p.write_text(json.dumps({"questions_version": 3, "band": {}}), encoding="utf-8")
    assert run_bench.load_noise(p)[3] is None


def test_noise_cu_khong_split_tren_de_cu_khong_canh_bao_them(tmp_path, monkeypatch, capsys):
    a = _ghi(tmp_path, "a.json", run(version=3))
    b = _ghi(tmp_path, "b.json", run(version=3))
    noise = tmp_path / "noise.json"
    noise.write_text(json.dumps({"questions_version": 3, "band": _band()}), encoding="utf-8")
    monkeypatch.setattr(run_bench, "NOISE_FILE", noise)
    _chay_gate(monkeypatch, "--gate", a, b)
    out = capsys.readouterr().out
    assert "tập" not in out and "ngưỡng tạm" not in out


def test_noise_band_ghi_khoa_split(tmp_path, monkeypatch):
    paths = []
    for i in range(3):
        d = _run_all()
        d["run_id"] = f"r{i}"
        paths.append(_ghi(tmp_path, f"r{i}.json", d))
    noise = tmp_path / "noise.json"
    monkeypatch.setattr(run_bench, "NOISE_FILE", noise)
    assert _chay_gate(monkeypatch, "--noise-band", *paths, "--split", "dev") == 0
    assert json.loads(noise.read_text(encoding="utf-8"))["split"] == "dev"


# --- giấu id holdout ----------------------------------------------------------------

def _cap_chatbot(system="chatbot"):
    a = run(passed={}, system=system)
    b = run(passed={}, system=system)
    a["results"] = [_kq("S01", "single_hop", False, "dev"),
                    _kq("S02", "single_hop", False, "holdout"),
                    _kq("S03", "single_hop", True, "holdout")]
    b["results"] = [_kq("S01", "single_hop", True, "dev"),
                    _kq("S02", "single_hop", True, "holdout"),
                    _kq("S03", "single_hop", False, "holdout")]
    return a, b


def test_gate_chatbot_khong_in_id_holdout(capsys):
    a, b = _cap_chatbot()
    d = diff(a, b)
    print_gate(d, _band(), False, khoa_phan_quyet(4))
    print_diff(d)
    out = capsys.readouterr().out
    assert "S01" in out
    assert "S02" not in out and "S03" not in out
    assert "holdout" in out


def test_he_khac_chatbot_van_in_id_holdout(capsys):
    a, b = _cap_chatbot(system="vector")
    a["system"] = b["system"] = "vector"
    print_diff(diff(a, b))
    out = capsys.readouterr().out
    assert "S02" in out and "S03" in out


# --- giám khảo khác phiên bản -------------------------------------------------------

def test_judge_khac_phien_ban_bo_explain_va_noi_ly_do(capsys):
    a = run(judge={"version": "1"})
    b = run(judge={"version": "2"})
    for r in (a, b):
        r["summary"]["explain"] = {"pass": 1, "total": 2, "pct": 50.0, "calibrated": True}
    d = diff(a, b)
    assert "explain" not in d["metrics"]
    assert "overall_recall" in d["metrics"]
    print_diff(d)
    assert "giám khảo" in capsys.readouterr().out
    print_gate(d, _band(), False, khoa_phan_quyet(4))
    assert "giám khảo" in capsys.readouterr().out


def test_judge_cung_phien_ban_giu_explain(capsys):
    a = run(judge={"version": "1"})
    b = run(judge={"version": "1"})
    for r in (a, b):
        r["summary"]["explain"] = {"pass": 1, "total": 2, "pct": 50.0, "calibrated": True}
    d = diff(a, b)
    assert "explain" in d["metrics"]
    print_diff(d)
    assert "giám khảo" not in capsys.readouterr().out


def test_mot_ben_vang_judge_cung_la_khac():
    a = run()
    b = run(judge={"version": "1"})
    for r in (a, b):
        r["summary"]["explain"] = {"pass": 1, "total": 2, "pct": 50.0}
    assert "explain" not in diff(a, b)["metrics"]


def test_ca_hai_vang_judge_khong_bo_explain():
    a, b = run(), run()
    for r in (a, b):
        r["summary"]["explain"] = {"pass": 1, "total": 2, "pct": 50.0}
    assert "explain" in diff(a, b)["metrics"]


def test_compare_systems_v4_in_ba_dong_tieu_de(tmp_path, capsys):
    p1 = tmp_path / "a.json"
    p2 = tmp_path / "b.json"
    for p, ov in ((p1, 50.0), (p2, 60.0)):
        d = run(overall=ov)
        d["summary"]["hallucination_rate"] = 25.0
        p.write_text(json.dumps(d), encoding="utf-8")
    run_bench.compare_systems([p1, p2])
    out = capsys.readouterr().out
    head, _, _ = out.partition("Một bước")
    assert "60.0%" in head and "40.0%" in head and "75.0%" in head   # KHÔNG BỊA = 100 − 25


# --- I9(ii)(iii): Giải thích chưa hiệu chuẩn là "tham khảo"; --compare v4 in ba tiêu đề

def _co_explain(r, calibrated, pct):
    r["summary"]["explain"] = {"pass": 1, "total": 2, "pct": pct, "calibrated": calibrated}
    r["judge"] = {"version": "2"}
    return r


def _dong(out, nhan):
    return [d for d in out.splitlines() if d.startswith(nhan)]


def test_gate_explain_chua_hieu_chuan_la_tham_khao_khong_nhan_dau(capsys):
    d = diff(_co_explain(run(), False, 0.0), _co_explain(run(), False, 100.0))
    print_gate(d, _band(), False, khoa_phan_quyet(4))
    dong = _dong(capsys.readouterr().out, "Giải thích")
    assert len(dong) == 1 and "(tham khảo)" in dong[0]
    assert not any(m in dong[0] for m in ("✅", "❌", "⚠️"))


def test_gate_explain_da_hieu_chuan_la_canh_bao(capsys):
    d = diff(_co_explain(run(), True, 0.0), _co_explain(run(), True, 100.0))
    print_gate(d, _band(), False, khoa_phan_quyet(4))
    dong = _dong(capsys.readouterr().out, "Giải thích")
    assert len(dong) == 1 and "(tham khảo)" not in dong[0] and "cảnh báo ✅" in dong[0]


def test_gate_explain_mot_ben_chua_hieu_chuan_van_la_tham_khao(capsys):
    d = diff(_co_explain(run(), True, 0.0), _co_explain(run(), False, 100.0))
    print_gate(d, _band(), False, khoa_phan_quyet(4))
    assert "(tham khảo)" in _dong(capsys.readouterr().out, "Giải thích")[0]


def test_compare_v4_in_ba_tieu_de_khong_chot_answer_recall(capsys):
    a = run(overall=50.0, abstention=80.0, grounded=40.0)
    b = run(overall=46.0, abstention=90.0, grounded=41.0)
    a["summary"]["hallucination_rate"], b["summary"]["hallucination_rate"] = 20.0, 10.0
    print_diff(diff(a, b))
    out = capsys.readouterr().out
    assert "ANSWER RECALL" not in out
    dong = [d for d in out.splitlines() if d.strip()]
    i = next(k for k, d in enumerate(dong) if d.startswith("TRẢ LỜI ĐÚNG"))
    assert "-4.0" in dong[i]
    assert dong[i + 1].startswith("KHÔNG BỊA") and "+10.0" in dong[i + 1]
    assert dong[i + 2].startswith("ĐÚNG CÓ NGUỒN") and "+1.0" in dong[i + 2]


def test_compare_de_cu_van_chot_answer_recall(capsys):
    print_diff(diff(make_run(questions_version=3), make_run(questions_version=3, recall=60.0)))
    out = capsys.readouterr().out
    assert "ANSWER RECALL" in out and "TRẢ LỜI ĐÚNG" not in out


# --- M3 / T8: explain không trộn qua các phiên bản giám khảo; trung_binh không giữ
#     giá trị của runs[0] cho chỉ số vắng ở lượt khác

def _ex(r, version, pct, prompt_sha=None):
    r["summary"]["explain"] = {"pass": 1, "total": 2, "pct": pct, "calibrated": True}
    r["judge"] = {"version": version, **({"prompt_sha": prompt_sha} if prompt_sha else {})}
    return r


def test_noise_band_bo_explain_khi_khac_giam_khao():
    runs = [_ex(run(), "1", 0.0), _ex(run(), "2", 100.0), _ex(run(), "2", 50.0)]
    assert "explain" not in run_bench.noise_band(runs)
    runs = [_ex(run(), "2", 0.0), _ex(run(), "2", 100.0), _ex(run(), "2", 50.0)]
    assert run_bench.noise_band(runs)["explain"] == 100.0


def test_khac_bam_prompt_cung_la_khac_giam_khao():
    assert "explain" not in diff(_ex(run(), "2", 0.0, "a"), _ex(run(), "2", 0.0, "b"))["metrics"]


def test_trung_binh_bo_explain_khi_khac_giam_khao():
    m = trung_binh([_ex(run(), "1", 0.0), _ex(run(), "2", 100.0)])
    assert "explain" not in m["summary"]
    m = trung_binh([_ex(run(), "2", 0.0), _ex(run(), "2", 100.0)])
    assert m["summary"]["explain"]["pct"] == 50.0


def test_trung_binh_khong_giu_chi_so_vang_o_luot_khac():
    a, b = run(), run()
    a["summary"]["structured"] = {"pass": 1, "total": 1, "pct": 100.0}
    m = trung_binh([a, b])
    assert "structured" not in m["summary"]


def test_compare_systems_bo_dong_explain_khi_khac_giam_khao(tmp_path, capsys):
    runs = [_ex(run(), "1", 0.0), _ex(run(), "2", 100.0)]
    for r in runs:
        r["summary"]["hallucination_rate"] = 0.0
    run_bench.compare_systems([], runs)
    out = capsys.readouterr().out
    assert "Giải thích" not in out.split("ANSWER RECALL")[0] and "giám khảo" in out


# --- M1: bảng in của --noise-band có biên của hai tiêu đề tầng trên -----------------

def test_noise_band_in_bien_tra_loi_dung_va_co_nguon(tmp_path, monkeypatch, capsys):
    paths = []
    for i, (ov, gr) in enumerate(((50.0, 40.0), (56.0, 43.0), (52.0, 41.0))):
        paths.append(_ghi(tmp_path, f"r{i}.json", run(overall=ov, grounded=gr, run_id=f"r{i}")))
    monkeypatch.setattr(run_bench, "NOISE_FILE", tmp_path / "noise.json")
    assert _chay_gate(monkeypatch, "--noise-band", *paths) == 0
    out = capsys.readouterr().out
    assert [d for d in out.splitlines() if "TRẢ LỜI ĐÚNG" in d][0].endswith("±  6.0")
    assert [d for d in out.splitlines() if "ĐÚNG CÓ NGUỒN" in d][0].endswith("±  3.0")


# --- M2: nhóm không có đơn vị nào (total == 0 ở mọi phía) không in thành 0.0% ---------

def _co_nhom_rong(r, real_total=0):
    r["summary"]["real"] = {"pass": 0, "total": real_total, "pct": 0.0}
    r["summary"]["explain"] = {"pass": 0, "total": 0, "pct": 0.0, "calibrated": False}
    return r


def test_diff_va_gate_khong_in_nhom_rong(capsys):
    d = diff(_co_nhom_rong(run()), _co_nhom_rong(run()))
    kq = print_gate(d, _band(), False, khoa_phan_quyet(4))
    print_diff(d)
    out = capsys.readouterr().out
    assert "Câu hỏi thật" not in out and "Giải thích" not in out
    # chỉ là chuyện in: phán quyết giữ nguyên
    assert kq == verdict(d, _band(), khoa_phan_quyet(4))


def test_nhom_co_don_vi_o_mot_phia_van_in(capsys):
    print_diff(diff(_co_nhom_rong(run()), _co_nhom_rong(run(), real_total=2)))
    assert "Câu hỏi thật" in capsys.readouterr().out


def test_compare_systems_khong_in_nhom_rong(capsys):
    runs = [_co_nhom_rong(run()), _co_nhom_rong(run())]
    for r in runs:
        r["summary"]["hallucination_rate"] = 0.0
    run_bench.compare_systems([], runs)
    out = capsys.readouterr().out
    assert "Câu hỏi thật" not in out and "Giải thích" not in out and "Một bước" in out


# --- M4: biên nhiễu thuộc về hệ ở phía "trước" -------------------------------------

def _gate_voi_noise(tmp_path, monkeypatch, noise_extra, system="chatbot"):
    a = _ghi(tmp_path, "a.json", run(system=system))
    b = _ghi(tmp_path, "b.json", run(system=system))
    noise = tmp_path / "noise.json"
    noise.write_text(json.dumps({"questions_version": 4, "split": "dev", "band": _band(),
                                 **noise_extra}), encoding="utf-8")
    monkeypatch.setattr(run_bench, "NOISE_FILE", noise)
    return _chay_gate(monkeypatch, "--gate", a, b)


def test_gate_canh_bao_khi_bien_do_tren_he_khac(tmp_path, monkeypatch, capsys):
    _gate_voi_noise(tmp_path, monkeypatch, {"system": "vector"})
    out = capsys.readouterr().out
    assert "hệ vector" in out and "chatbot" in out


@pytest.mark.parametrize("extra", [{}, {"system": "chatbot"}])
def test_gate_khong_canh_bao_he_khi_cung_he_hoac_noise_cu(tmp_path, monkeypatch, capsys, extra):
    _gate_voi_noise(tmp_path, monkeypatch, extra)
    assert "đo trên hệ" not in capsys.readouterr().out


def test_noise_band_ghi_he(tmp_path, monkeypatch):
    paths = [_ghi(tmp_path, f"r{i}.json", run(system="chatbot", run_id=f"r{i}")) for i in range(3)]
    noise = tmp_path / "noise.json"
    monkeypatch.setattr(run_bench, "NOISE_FILE", noise)
    assert _chay_gate(monkeypatch, "--noise-band", *paths) == 0
    assert json.loads(noise.read_text(encoding="utf-8"))["system"] == "chatbot"


# --- T8: --compare và --compare-systems với --split ---------------------------------

def test_compare_split_chieu_luot_all(tmp_path, monkeypatch, capsys):
    a = _ghi(tmp_path, "a.json", _dev_goc())
    b = _ghi(tmp_path, "b.json", _all_dev_doi())
    assert _chay_gate(monkeypatch, "--compare", a, b) == 1
    assert "--split" in capsys.readouterr().out
    assert _chay_gate(monkeypatch, "--compare", a, b, "--split", "dev") == 0
    out = capsys.readouterr().out
    assert "✅ mới đạt (1): S02" in out and "S03" not in out and "X01" not in out


def test_compare_systems_split_chieu_luot_all(tmp_path, monkeypatch, capsys):
    a = _dev_goc()
    a["system"] = "chatbot"
    b = _all_dev_doi()
    b["system"] = "vector"
    for r in (a, b):
        r["summary"]["hallucination_rate"] = 0.0
    pa, pb = _ghi(tmp_path, "a.json", a), _ghi(tmp_path, "b.json", b)
    assert _chay_gate(monkeypatch, "--compare-systems", pa, pb) == 1
    assert "--split" in capsys.readouterr().out
    assert _chay_gate(monkeypatch, "--compare-systems", pa, pb, "--split", "dev") == 0
    out = capsys.readouterr().out
    dong = [d for d in out.splitlines() if d.startswith("Một bước")][0]
    assert "chatbot" in out and "vector" in out
    assert dong.split()[-1] == "100.0%"   # cột vector đã chiếu về dev
