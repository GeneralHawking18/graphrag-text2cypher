"""Giấu holdout theo thuộc tính `duoc_toi_uu` của adapter, ghi vào file kết quả (M5).

File cũ không có trường này thì rơi về so `system == "chatbot"`.
"""
from __future__ import annotations

import asyncio
import json

import yaml

import adapters
import judge
import run_bench
from conftest import make_run
from units import la_he_duoc_toi_uu


def chay(coro):
    return asyncio.run(coro)


class SanPhamMoi:
    """Adapter mới của chính sản phẩm, tên khác `chatbot`."""
    name = "chatbot_v2"
    stateful = False
    duoc_toi_uu = True

    async def ask(self, client, qid, question):
        return adapters.Answer(text="MLflow", latency_ms=1)


def don(qid):
    return {"id": qid, "group": "single_hop", "question": "?", "expect_any": ["MLflow"],
            "source": "a.md"}


def test_adapter_khai_duoc_toi_uu():
    assert adapters.ChatServiceAdapter.duoc_toi_uu is True
    for ten in ("no_retrieval", "long_context", "vector"):
        assert getattr(adapters.REGISTRY[ten], "duoc_toi_uu", False) is False


def test_la_he_duoc_toi_uu_doc_truong_roi_moi_roi_ve_ten():
    assert la_he_duoc_toi_uu({"system": "x", "duoc_toi_uu": True})
    assert not la_he_duoc_toi_uu({"system": "chatbot", "duoc_toi_uu": False})
    assert la_he_duoc_toi_uu({"system": "chatbot"})          # file cũ
    assert not la_he_duoc_toi_uu({"system": "vector"})


def test_chay_de_giau_holdout_theo_thuoc_tinh(capsys):
    chay(run_bench.chay_de(SanPhamMoi(), [don("S02")], None, {"S02": "holdout"}, "holdout"))
    assert "S02" not in capsys.readouterr().out


def _cap(**extra):
    a, b = make_run(questions_version=4, **extra), make_run(questions_version=4, **extra)
    a["results"] = [{"id": "S02", "group": "single_hop", "passed": False, "split": "holdout"}]
    b["results"] = [{"id": "S02", "group": "single_hop", "passed": True, "split": "holdout"}]
    return a, b


def test_diff_giau_theo_truong_trong_file(capsys):
    run_bench.print_diff(run_bench.diff(*_cap(system="chatbot_v2", duoc_toi_uu=True)))
    assert "S02" not in capsys.readouterr().out
    run_bench.print_diff(run_bench.diff(*_cap(system="chatbot")))       # file cũ
    assert "S02" not in capsys.readouterr().out
    run_bench.print_diff(run_bench.diff(*_cap(system="vector", duoc_toi_uu=False)))
    assert "S02" in capsys.readouterr().out


def test_main_ghi_duoc_toi_uu_vao_file(tmp_path, monkeypatch):
    qf = tmp_path / "q.yaml"
    qf.write_text(yaml.safe_dump({"meta": {"version": 3, "frozen_at": "2026-11-15"},
                                  "questions": [don("S01")]}, allow_unicode=True),
                  encoding="utf-8")
    monkeypatch.setattr(run_bench, "QUESTIONS", qf)
    monkeypatch.setattr(run_bench, "RESULTS_DIR", tmp_path / "res")
    monkeypatch.setattr(run_bench, "nap_split", lambda: {})
    monkeypatch.setattr(run_bench.adapters, "build", lambda name: SanPhamMoi())
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--system", "long_context"])
    assert chay(run_bench.main()) == 0
    d = json.loads(next((tmp_path / "res").glob("*.json")).read_text(encoding="utf-8"))
    assert d["duoc_toi_uu"] is True and d["system"] == "chatbot_v2"


def test_chua_dong_bang_tu_choi_moi_adapter_duoc_toi_uu(tmp_path, monkeypatch, capsys):
    qf = tmp_path / "q.yaml"
    qf.write_text(yaml.safe_dump({"meta": {"version": 4, "frozen_at": "CHƯA ĐÓNG BĂNG"},
                                  "questions": [don("S01")]}, allow_unicode=True),
                  encoding="utf-8")
    monkeypatch.setattr(run_bench, "QUESTIONS", qf)
    monkeypatch.setattr(run_bench, "RESULTS_DIR", tmp_path / "res")
    monkeypatch.setattr(run_bench, "nap_split", lambda: {"S01": "dev"})
    monkeypatch.setitem(run_bench.adapters.REGISTRY, "chatbot_v2", SanPhamMoi)
    monkeypatch.setattr(run_bench.adapters, "build", lambda name: SanPhamMoi())
    monkeypatch.setenv("CORPUS_PATH", str(tmp_path))
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: None)
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--system", "chatbot_v2"])
    assert chay(run_bench.main()) == 1
    assert "đóng băng" in capsys.readouterr().out


def test_regrade_giau_va_giu_truong(tmp_path, monkeypatch, capsys):
    run = {"run_id": "r", "system": "chatbot_v2", "duoc_toi_uu": True, "questions_version": 4,
           "git": "g", "split": "holdout", "results": [
               {"id": "S01", "group": "single_hop", "passed": False, "reason": "x",
                "latency_ms": 1, "answer": "MLflow", "split": "holdout"}]}
    doc = chay(run_bench.cham_lai(run, [don("S01")], {"S01": "holdout"}))
    assert doc["duoc_toi_uu"] is True
    qf = tmp_path / "q.yaml"
    qf.write_text(yaml.safe_dump({"meta": {"version": 4, "frozen_at": "x"},
                                  "questions": [don("S01")]}, allow_unicode=True),
                  encoding="utf-8")
    monkeypatch.setattr(run_bench, "QUESTIONS", qf)
    monkeypatch.setattr(run_bench, "nap_split", lambda: {"S01": "holdout"})
    f = tmp_path / "r.json"
    f.write_text(json.dumps(run), encoding="utf-8")
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--regrade", str(f)])
    assert chay(run_bench.main()) == 0
    assert "S01" not in capsys.readouterr().out


def test_judge_draft_tu_choi_file_duoc_toi_uu_ten_khac(tmp_path, monkeypatch):
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"system": "chatbot_v2", "duoc_toi_uu": True, "results": []}),
                 encoding="utf-8")
    monkeypatch.setattr(judge, "CALIB_PATH", tmp_path / "cal.yaml")
    assert judge.main(["--draft", str(f)]) != 0
    assert not (tmp_path / "cal.yaml").exists()
