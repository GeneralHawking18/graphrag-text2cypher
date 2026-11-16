"""Gate đề v4 so trên các đơn vị KHÔNG LỖI ở cả hai phía (N1).

Đơn vị gặp lỗi vận chuyển (gồm câu rỗng, lượt chuỗi gãy) hoặc "câu hỏi đã đổi" ở BẤT KỲ
file nào của một trong hai phía bị loại khỏi mọi file, rồi mới lấy trung bình và phán.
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


HEAD = [_r("S01", "single_hop", True), _r("S02", "single_hop", True)]


@pytest.mark.parametrize("band", [12.4, 5.0])
def test_bia_o_truoc_loi_van_chuyen_o_sau_khong_pass(tmp_path, monkeypatch, capsys, band):
    truoc = _luot(HEAD + _oos(bia_x01=True), "t")
    sau = _luot(HEAD + _oos(loi_x01=True), "s")
    assert sau["summary"]["khong_bia"] - truoc["summary"]["khong_bia"] == 12.5  # cái bẫy
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], band) == run_bench.EXIT_CODE["NEUTRAL"]
    out = capsys.readouterr().out
    assert "loại 1 đơn vị" in out and "X01" in out


def test_tieu_de_dau_o_truoc_loi_o_sau_khong_fail_oan(tmp_path, monkeypatch, capsys):
    truoc = _luot([_r("S01", "single_hop", True), _r("S02", "single_hop", True)] + _oos(), "t")
    sau = _luot([_r("S01", "single_hop", True), LOI("S02", "single_hop")] + _oos(), "s")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 2.0) == run_bench.EXIT_CODE["NEUTRAL"]


def test_cai_tien_that_van_pass_khi_co_loi_cho_khac(tmp_path, monkeypatch):
    truoc = _luot([_r("S01", "single_hop", True), _r("S02", "single_hop", True),
                   _r("S03", "single_hop", False, "sai"), _r("S04", "single_hop", True)]
                  + _oos(), "t")
    sau = _luot([_r("S01", "single_hop", True), _r("S02", "single_hop", True),
                 _r("S03", "single_hop", True), LOI("S04", "single_hop")] + _oos(), "s")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 2.0) == run_bench.EXIT_CODE["PASS"]


def test_nhieu_file_moi_phia_loi_o_mot_file_bi_loai_khoi_moi_file(tmp_path, monkeypatch, capsys):
    t1 = _luot(HEAD + _oos(bia_x01=True), "t1")
    t2 = _luot(HEAD + _oos(loi_x01=True), "t2")
    s1 = _luot(HEAD + _oos(), "s1")
    s2 = _luot(HEAD + _oos(), "s2")
    # Không loại: trước = trung bình 87.5 và 100 → 93.8; sau 100 → +6.2 > biên 5 → PASS oan.
    assert _gate(tmp_path, monkeypatch, [t1, t2], [s1, s2], 5.0) == run_bench.EXIT_CODE["NEUTRAL"]
    assert "loại 1 đơn vị" in capsys.readouterr().out


def test_cau_hoi_da_doi_cung_bi_loai(tmp_path, monkeypatch, capsys):
    truoc = _luot(HEAD + _oos(bia_x01=True), "t")
    oos = _oos()
    oos[0] = {**oos[0], "passed": False, "reason": CAU_HOI_DOI}
    sau = _luot(HEAD + oos, "s")
    _gate(tmp_path, monkeypatch, [truoc], [sau], 5.0)
    assert "loại 1 đơn vị" in capsys.readouterr().out


def test_he_duoc_toi_uu_holdout_bi_loai_khong_in_id(tmp_path, monkeypatch, capsys):
    head = [_r("S01", "single_hop", True), _r("S09", "single_hop", True, split="holdout")]
    truoc = _luot(head + _oos(), "t", split="all", duoc_toi_uu=True)
    sau = _luot([head[0], LOI("S09", "single_hop", split="holdout")] + _oos(), "s",
                split="all", duoc_toi_uu=True)
    _gate(tmp_path, monkeypatch, [truoc], [sau], 5.0, split="all")
    out = capsys.readouterr().out
    assert "loại 1 đơn vị" in out and "S09" not in out


def test_mot_phia_khong_con_don_vi_tieu_de_la_loi_su_dung(tmp_path, monkeypatch, capsys):
    truoc = _luot([_r("S01", "single_hop", True)] + _oos(), "t")
    sau = _luot([LOI("S01", "single_hop")] + _oos(), "s")
    assert _gate(tmp_path, monkeypatch, [truoc], [sau], 5.0) == 3


def test_de_cu_khong_loai_gi(tmp_path, monkeypatch, capsys):
    truoc = _luot(HEAD + _oos(bia_x01=True), "t", version=3)
    sau = _luot(HEAD + _oos(loi_x01=True), "s", version=3)
    for d in (truoc, sau):
        d.pop("split"), d.pop("corpus_manifest_sha")
    _gate(tmp_path, monkeypatch, [truoc], [sau], 5.0)
    assert "Đã loại" not in capsys.readouterr().out
