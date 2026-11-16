"""Khoá so sánh phủ nội dung đề và hằng số chấm (I7b): hai lượt chấm bằng hai thước khác
nhau thì không so được, cho tới khi --regrade đóng dấu thước hiện hành."""
from __future__ import annotations

import asyncio
import json

import run_bench
from conftest import make_run
from run_bench import bam_cham, bam_de, check_same_version, cham_lai


def cau(**kw):
    return {"id": "S01", "group": "single_hop", "question": "Hỏi?", "expect_any": ["MLflow"],
            "source": "a.md", "quote": "MLflow là…", **kw}


def test_bam_de_doi_theo_cau_hoi_va_truong_cham_khong_theo_chu_thich():
    goc = bam_de([cau()])
    assert goc == bam_de([cau()])
    assert bam_de([cau(quote="khác")]) == goc
    assert bam_de([cau(note="ghi chú")]) == goc
    assert bam_de([cau(question="Hỏi khác?")]) != goc
    assert bam_de([cau(expect_any=["MLflow", "ml-flow"])]) != goc
    assert bam_de([cau(source_any=["b.md"])]) != goc
    chuoi = {"id": "H01", "group": "multi_turn", "turns": [
        {"question": "a?", "expect_any": ["x"], "source": "a.md"},
        {"question": "b?", "expect_any": ["x"], "source": "a.md"}]}
    doi = json.loads(json.dumps(chuoi))
    doi["turns"][1]["expect_any"] = ["y"]
    assert bam_de([chuoi]) != bam_de([doi])


def test_bam_cham_doi_khi_hang_so_cham_doi(monkeypatch):
    goc = bam_cham()
    assert goc == bam_cham()
    for ten, gia_tri in (("ABSTAIN_MARKERS", run_bench.ABSTAIN_MARKERS + ["không rõ"]),
                         ("CLARIFY_MARKERS", run_bench.CLARIFY_MARKERS[:-1]),
                         ("MAX_NGUON_THUA", 3)):
        with monkeypatch.context() as m:
            m.setattr(run_bench, ten, gia_tri)
            assert bam_cham() != goc, ten


def _run(**kw):
    d = make_run(questions_version=4)
    d.update(split="dev", corpus_manifest_sha="s", **kw)
    return d


def test_check_same_version_tu_choi_khi_ca_hai_co_bam_ma_lech():
    msg = check_same_version([_run(de_sha="a", cham_sha="x"), _run(de_sha="b", cham_sha="x")])
    assert msg and "--regrade" in msg
    msg = check_same_version([_run(de_sha="a", cham_sha="x"), _run(de_sha="a", cham_sha="y")])
    assert msg and "--regrade" in msg
    assert check_same_version([_run(de_sha="a", cham_sha="x")] * 2) is None
    # nhiều lượt: chỉ cần hai lượt có băm mà lệch
    assert check_same_version([_run(de_sha="a"), _run(), _run(de_sha="b")])


def test_luot_cu_khong_co_bam_so_nhu_truoc():
    assert check_same_version([_run(), _run(de_sha="a", cham_sha="x")]) is None
    assert check_same_version([_run(), _run()]) is None


def test_gate_tu_choi_hai_luot_khac_thuoc(tmp_path, monkeypatch, capsys):
    ps = []
    for i, sha in enumerate(("a", "b")):
        p = tmp_path / f"{i}.json"
        p.write_text(json.dumps(_run(de_sha=sha, cham_sha="x")), encoding="utf-8")
        ps.append(str(p))
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--gate", *ps])
    assert asyncio.run(run_bench.main()) == 1
    assert "--regrade" in capsys.readouterr().out


def test_regrade_dong_dau_bam_hien_hanh():
    run = {"run_id": "r", "system": "vector", "questions_version": 4, "git": "g",
           "split": "dev", "corpus_manifest_sha": "s", "de_sha": "cu", "cham_sha": "cu",
           "results": [{"id": "S01", "group": "single_hop", "passed": False, "reason": "",
                        "latency_ms": 1, "answer": "MLflow", "split": "dev"}]}
    doc = asyncio.run(cham_lai(run, [cau()], {"S01": "dev"}))
    assert doc["de_sha"] == bam_de([cau()]) and doc["cham_sha"] == bam_cham()


def test_regrade_con_cau_hoi_da_doi_khong_mang_bam_de_hien_hanh():
    """Câu đã đổi lời bị tính là trượt — file đó không được so như lượt chấm trên đề hiện
    hành (ví dụ: lượt trần soát đề dùng lại làm trần của mốc)."""
    run = {"run_id": "r", "system": "long_context", "questions_version": 4, "git": "g",
           "split": "all", "corpus_manifest_sha": "s",
           "results": [{"id": "S01", "group": "single_hop", "passed": True, "reason": "",
                        "latency_ms": 1, "answer": "MLflow", "split": "dev",
                        "question": "Hỏi cũ?"}]}
    doc = asyncio.run(cham_lai(run, [cau()], {"S01": "dev"}))
    assert doc["de_sha"] != bam_de([cau()])
    moi = {**doc, "de_sha": bam_de([cau()]), "run_id": "moi"}
    assert check_same_version([doc, moi])
