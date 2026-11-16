"""Xác nhận holdout: phép thử dấu ghép cặp và lệnh --confirm."""
from __future__ import annotations

import asyncio
import json

import pytest

import run_bench
from confirm import NGUONG_P, p_mot_phia, xac_nhan
from conftest import make_run


def _luot(truoc_sau, extra=None):
    """Dựng lượt từ danh sách đậu/trượt của các câu tiêu đề (id T000...)."""
    rs = [{"id": f"T{i:03d}", "group": "single_hop", "passed": p, "cham": "chuoi",
           "split": "holdout", "reason": "", "latency_ms": 1} for i, p in enumerate(truoc_sau)]
    return {"results": rs + (extra or [])}


def _cap(b, c, giu_dau=2, giu_truot=2):
    """Cặp lượt có b câu trượt→đậu, c câu đậu→trượt, còn lại không đổi."""
    truoc = [False] * b + [True] * c + [True] * giu_dau + [False] * giu_truot
    sau = [True] * b + [False] * c + [True] * giu_dau + [False] * giu_truot
    return _luot(truoc), _luot(sau)


def test_p_mot_phia():
    assert p_mot_phia(5, 0) == 0.03125
    assert p_mot_phia(3, 1) == 0.3125
    assert abs(p_mot_phia(9, 3) - 299 / 4096) < 1e-12
    assert p_mot_phia(0, 0) == 1.0


def test_xac_nhan_khi_lat_lech_ro():
    kq = xac_nhan(*_cap(9, 3))
    assert (kq["b"], kq["c"], kq["ket_cuc"]) == (9, 3, "XAC_NHAN")
    assert kq["p"] <= NGUONG_P


def test_chua_du_bang_chung():
    kq = xac_nhan(*_cap(3, 1))
    assert (kq["b"], kq["c"], kq["ket_cuc"]) == (3, 1, "CHUA_DU_BANG_CHUNG")


@pytest.mark.parametrize("b,c", [(2, 2), (0, 0), (1, 4)])
def test_khong_xac_nhan_khi_b_khong_hon_c(b, c):
    assert xac_nhan(*_cap(b, c))["ket_cuc"] == "KHONG_XAC_NHAN"


def test_chi_dem_don_vi_tieu_de():
    truoc, sau = _cap(1, 1)
    rb = lambda p: {"id": "R1", "group": "robustness", "passed": p, "cham": "chuoi", "split": "holdout"}
    gk = lambda p: {"id": "G1", "group": "single_hop", "passed": p, "cham": "giam_khao", "split": "holdout"}
    truoc["results"] += [rb(False), gk(False)]
    sau["results"] += [rb(True), gk(True)]
    kq = xac_nhan(truoc, sau)
    assert (kq["b"], kq["c"]) == (1, 1)


def test_lech_tap_cau_la_loi():
    truoc, sau = _cap(1, 0)
    sau["results"].pop()
    with pytest.raises(ValueError):
        xac_nhan(truoc, sau)


def _file(tmp_path, ten, doc):
    p = tmp_path / ten
    p.write_text(json.dumps(doc), encoding="utf-8")
    return str(p)


def _doc(luot, split="holdout", sha="sha1", version=4):
    doc = make_run(questions_version=version)
    doc["results"] = luot["results"]
    doc["split"] = split
    doc["corpus_manifest_sha"] = sha
    return doc


def _chay(monkeypatch, *args):
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--confirm", *args])
    return asyncio.run(run_bench.main())


@pytest.mark.parametrize("b,c,ma", [(9, 3, 0), (3, 1, 1), (2, 2, 2)])
def test_cli_ma_thoat_theo_ket_cuc(tmp_path, monkeypatch, capsys, b, c, ma):
    t, s = _cap(b, c)
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t)),
                 _file(tmp_path, "b.json", _doc(s))) == ma
    out = capsys.readouterr().out
    assert f"b (trượt→đậu): {b}" in out and f"c (đậu→trượt): {c}" in out


def test_cli_tu_choi_luot_khong_phai_holdout(tmp_path, monkeypatch, capsys):
    t, s = _cap(9, 3)
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t, split="dev")),
                 _file(tmp_path, "b.json", _doc(s, split="dev"))) == 3
    assert "dev" in capsys.readouterr().out


def test_cli_chieu_luot_all_ve_holdout(tmp_path, monkeypatch, capsys):
    t, s = _cap(9, 3)
    noise = {"id": "D1", "group": "single_hop", "passed": True, "cham": "chuoi", "split": "dev",
             "reason": "", "latency_ms": 1}
    t["results"].append(noise)
    s["results"].append({**noise, "passed": False})
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t, split="all")),
                 _file(tmp_path, "b.json", _doc(s, split="all"))) == 0
    assert "(trượt→đậu): 9" in capsys.readouterr().out


def test_cli_tu_choi_lech_corpus(tmp_path, monkeypatch):
    t, s = _cap(9, 3)
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t)),
                 _file(tmp_path, "b.json", _doc(s, sha="sha2"))) == 3


def test_cli_tu_choi_lech_tap_id(tmp_path, monkeypatch):
    t, s = _cap(9, 3)
    s["results"].pop()
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t)),
                 _file(tmp_path, "b.json", _doc(s))) == 3


def test_cli_khong_in_id(tmp_path, monkeypatch, capsys):
    t, s = _cap(9, 3)
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t)),
                 _file(tmp_path, "b.json", _doc(s))) == 0
    out = capsys.readouterr().out
    assert "T000" not in out and "T0" not in out


# --- I8: mọi lỗi sử dụng của --confirm là mã 3, không traceback ----------------------

def test_cli_file_vang_la_ma_3(tmp_path, monkeypatch, capsys):
    t, _ = _cap(9, 3)
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t)),
                 str(tmp_path / "khong-co.json")) == 3
    assert "khong-co.json" in capsys.readouterr().out


def test_cli_file_hong_la_ma_3(tmp_path, monkeypatch):
    t, _ = _cap(9, 3)
    hong = tmp_path / "hong.json"
    hong.write_text("{không phải json", encoding="utf-8")
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t)), str(hong)) == 3


def test_cli_file_thieu_khoa_results_la_ma_3(tmp_path, monkeypatch):
    t, s = _cap(9, 3)
    d = _doc(s)
    d.pop("results")
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t)),
                 _file(tmp_path, "b.json", d)) == 3


def test_cli_dong_thieu_id_la_ma_3(tmp_path, monkeypatch):
    t, s = _cap(9, 3)
    d = _doc(s)
    d["results"][0].pop("id")
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t)),
                 _file(tmp_path, "b.json", d)) == 3


def test_cli_dong_ket_qua_sai_kieu_la_ma_3(tmp_path, monkeypatch):
    t, s = _cap(9, 3)
    d = _doc(s)
    d["results"] = [3, 4]
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc(t)),
                 _file(tmp_path, "b.json", d)) == 3


def test_n_bang_0_la_ma_3(tmp_path, monkeypatch, capsys):
    rb = [{"id": "R1", "group": "robustness", "passed": True, "cham": "chuoi",
           "split": "holdout", "reason": "", "latency_ms": 1}]
    assert _chay(monkeypatch, _file(tmp_path, "a.json", _doc({"results": rb})),
                 _file(tmp_path, "b.json", _doc({"results": rb}))) == 3
    assert "0" in capsys.readouterr().out
    with pytest.raises(ValueError):
        xac_nhan({"results": rb}, {"results": rb})
