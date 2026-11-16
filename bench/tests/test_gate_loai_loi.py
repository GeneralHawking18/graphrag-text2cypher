"""Gate đề v4 và đơn vị không phải bài làm (N1, vòng sửa 1).

Lỗi vận chuyển (gồm câu rỗng, lượt chuỗi gãy) hoặc "câu hỏi đã đổi" ở BẤT KỲ file nào:
- chạm đơn vị tiêu đề hoặc câu `out_of_scope` → gate KHÔNG phán, mã 3, chỉ ra file cần
  chạy lại (loại rồi phán thì mẫu số giảm làm phồng cỡ một đơn vị so với biên nhiễu);
- chỉ chạm đơn vị ngoài tiêu đề → loại khỏi mọi file của hai phía rồi phán.
"""
from __future__ import annotations

import asyncio
import json

import pytest

import run_bench
from run_bench import CAU_HOI_DOI, QuestionResult, summarize
from units import LOI_VAN_CHUYEN


def _r(id, group, passed, answer="ok", reason="", split="dev"):
    return {"id": id, "group": group, "passed": passed, "reason": reason, "latency_ms": 1,
            "answer": answer, "split": split, "cham": "chuoi", "chain": "", "turn": 0,
            "variant_of": "", "variant": "", "sources": [], "grounded": None,
            "source_hit": None, "outcome": "", "judge": None, "missing": [], "cypher": "",
            "question": "?"}


def LOI(id, group, split="dev"):
    return _r(id, group, False, "__ERROR__ HTTP 429", LOI_VAN_CHUYEN, split)


def _luot(results, run_id, version=4, split="dev", **kw):
    s = summarize([QuestionResult(**r) for r in results])
    return {"run_id": run_id, "system": kw.pop("system", "chatbot"), "questions_version": version,
            "git": "g", "split": split, "corpus_manifest_sha": "s", "summary": s,
            "results": results, **kw}


def _oos(bia_x01=False, loi_x01=False):
    out = []
    for i in range(1, 9):
        if i == 1 and loi_x01:
            out.append(LOI("X01", "out_of_scope"))
        elif i == 1 and bia_x01:
            out.append(_r("X01", "out_of_scope", False, "Đáp án là 42", "BỊA — trả lời"))
        else:
            out.append(_r(f"X0{i}", "out_of_scope", True, "không tìm thấy"))
    return out


def _gate(tmp_path, monkeypatch, truoc, sau, band=12.4, split="dev"):
    def ghi(ds, ten):
        ps = []
        for i, d in enumerate(ds):
            p = tmp_path / f"{ten}{i}.json"
            p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            ps.append(str(p))
        return ",".join(ps)
    noise = tmp_path / "noise.json"
    noise.write_text(json.dumps({"questions_version": 4, "split": split,
                                 "band": {k: band for k in run_bench.METRIC_KEYS}}),
                     encoding="utf-8")
    monkeypatch.setattr(run_bench, "NOISE_FILE", noise)
    monkeypatch.setattr(run_bench.sys, "argv",
                        ["run_bench.py", "--gate", ghi(truoc, "t"), ghi(sau, "s")])
    return asyncio.run(run_bench.main())


def _khong_phan(out):
    return all(w not in out for w in ("PASS", "NEUTRAL", "FAIL")) and "chỉ số" not in out


HEAD = [_r("S01", "single_hop", True), _r("S02", "single_hop", True)]
KHAC = [_r("R-S01-kd", "robustness", True), _r("U01", "ambiguous", True),
        _r("T01", "trap", True)]


def test_sua_that_cong_mot_loi_o_truoc_khong_pass(tmp_path, monkeypatch, capsys):
    # Đối chứng không lỗi: X01 được sửa → +12.5 = biên → NEUTRAL.
    truoc = _luot(HEAD + _oos(bia_x01=True), "t")
    sau = _luot(HEAD + _oos(), "s")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 12.5) == run_bench.EXIT_CODE["NEUTRAL"]
    capsys.readouterr()
    # Cùng thay đổi + MỘT lỗi vận chuyển ở X02 phía trước: không phán.
    oos = _oos(bia_x01=True)
    oos[1] = LOI("X02", "out_of_scope")
    truoc = _luot(HEAD + oos, "t")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 12.5) == 3
    out = capsys.readouterr().out
    assert _khong_phan(out) and "X02" in out and "t0.json" in out


def test_hoi_quy_cong_ba_loi_o_sau_khong_fail(tmp_path, monkeypatch, capsys):
    truoc = _luot(HEAD + _oos(), "t")
    oos = _oos(bia_x01=True)
    for i in (1, 2, 3):
        oos[i] = LOI(f"X0{i + 1}", "out_of_scope")
    sau = _luot(HEAD + oos, "s")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 12.5) == 3
    out = capsys.readouterr().out
    assert _khong_phan(out) and "s0.json: 3" in out


def test_ca_goc_n1_khong_phan(tmp_path, monkeypatch, capsys):
    truoc = _luot(HEAD + _oos(bia_x01=True), "t")
    sau = _luot(HEAD + _oos(loi_x01=True), "s")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 12.4) == 3
    assert _khong_phan(capsys.readouterr().out)


def test_loi_tieu_de_va_luot_chuoi_gay_khong_phan(tmp_path, monkeypatch, capsys):
    truoc = _luot([_r("S01", "single_hop", True), _r("H01.2", "multi_turn", True)] + _oos(), "t")
    gay = _r("H01.2", "multi_turn", False, "__ERROR__ chuỗi gãy ở lượt 1", LOI_VAN_CHUYEN)
    sau = _luot([_r("S01", "single_hop", True), gay] + _oos(), "s")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 2.0) == 3
    assert "H01.2" in capsys.readouterr().out


def test_cau_hoi_da_doi_o_tieu_de_khong_phan(tmp_path, monkeypatch, capsys):
    truoc = _luot(HEAD + _oos(), "t")
    sau = _luot([HEAD[0], {**HEAD[1], "passed": False, "reason": CAU_HOI_DOI}] + _oos(), "s")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 2.0) == 3


@pytest.mark.parametrize("id_loi,nhom", [("R-S01-kd", "robustness"), ("U01", "ambiguous"),
                                         ("T01", "trap")])
def test_loi_chi_o_don_vi_ngoai_tieu_de_van_phan(tmp_path, monkeypatch, capsys, id_loi, nhom):
    truoc = _luot([_r("S01", "single_hop", False, "sai"), HEAD[1]] + KHAC + _oos(), "t")
    sau_kq = [_r("S01", "single_hop", True), HEAD[1]] + \
        [LOI(x["id"], x["group"]) if x["id"] == id_loi else x for x in KHAC] + _oos()
    assert _gate(tmp_path, monkeypatch, [truoc], [_luot(sau_kq, "s")], 2.0) == \
        run_bench.EXIT_CODE["PASS"]
    out = capsys.readouterr().out
    assert "Đã loại 1 đơn vị" in out and id_loi in out


def test_loi_explain_van_phan(tmp_path, monkeypatch, capsys):
    ex = {**_r("E01", "explain", True), "cham": "giam_khao"}
    truoc = _luot(HEAD + [ex] + _oos(), "t")
    sau = _luot(HEAD + [{**LOI("E01", "explain"), "cham": "giam_khao"}] + _oos(), "s")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 2.0) == run_bench.EXIT_CODE["NEUTRAL"]
    assert "Đã loại 1 đơn vị" in capsys.readouterr().out


def test_nhieu_file_moi_phia_neu_dung_file_loi(tmp_path, monkeypatch, capsys):
    t1 = _luot(HEAD + _oos(), "t1")
    t2 = _luot(HEAD + _oos(loi_x01=True), "t2")
    s1, s2 = _luot(HEAD + _oos(), "s1"), _luot(HEAD + _oos(), "s2")
    assert _gate(tmp_path, monkeypatch, [t1, t2], [s1, s2], 5.0) == 3
    out = capsys.readouterr().out
    assert "t1.json: 1" in out
    for ten in ("t0.json", "s0.json", "s1.json"):
        assert ten not in out


def test_he_duoc_toi_uu_holdout_khong_in_id(tmp_path, monkeypatch, capsys):
    head = [_r("S01", "single_hop", True), _r("S09", "single_hop", True, split="holdout")]
    truoc = _luot(head + _oos(), "t", split="all", duoc_toi_uu=True)
    sau = _luot([head[0], LOI("S09", "single_hop", split="holdout")] + _oos(), "s",
                split="all", duoc_toi_uu=True)
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 5.0, split="all") == 3
    out = capsys.readouterr().out
    assert "S09" not in out and "holdout: 1" in out


def test_khong_loi_thi_nhu_truoc(tmp_path, monkeypatch, capsys):
    truoc = _luot(HEAD + _oos(bia_x01=True), "t")
    sau = _luot(HEAD + _oos(), "s")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 5.0) == run_bench.EXIT_CODE["PASS"]
    out = capsys.readouterr().out
    assert "Đã loại" not in out and "không phán" not in out


def test_de_cu_khong_loai_gi(tmp_path, monkeypatch, capsys):
    truoc = _luot(HEAD + _oos(bia_x01=True), "t", version=3)
    sau = _luot(HEAD + _oos(loi_x01=True), "s", version=3)
    for d in (truoc, sau):
        d.pop("split"), d.pop("corpus_manifest_sha")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 5.0) in run_bench.EXIT_CODE.values()
    out = capsys.readouterr().out
    assert "Đã loại" not in out and "không phán" not in out
