"""Chấm lại từ file kết quả: đổi cách chấm, giữ nguyên câu trả lời đã lưu."""
from __future__ import annotations

import asyncio
import json

import pytest
import yaml

import run_bench
from run_bench import cham_lai


def chay(coro):
    return asyncio.run(coro)


def kq(qid, answer, passed=False, **extra):
    return {"id": qid, "group": "single_hop", "passed": passed, "reason": "x",
            "latency_ms": 7, "answer": answer, "missing": [], "cypher": "MATCH", "sources": ["a.md"],
            "grounded": None, "split": "dev", "chain": "", "turn": 0, "variant_of": "",
            "variant": "", "cham": "chuoi", "source_hit": None, "outcome": "", "judge": None,
            **extra}


def run_goc(results, **extra):
    return {"run_id": "20261115-000000-vector-abc1234", "system": "vector",
            "questions_version": 4, "git": "old", "split": "dev",
            "corpus_manifest_sha": "SHA", "exp": "EXP-1", "baseline": "b.json",
            "results": results, **extra}


def cau(qid="S01", **extra):
    return {"id": qid, "group": "single_hop", "question": "?", "expect_any": ["MLflow"],
            "source": "a.md", **extra}


EXPLAIN = {"id": "E01", "group": "explain", "question": "Vì sao?", "reference": "R",
           "claims": ["a", "b"]}


class GKGia:
    def __init__(self, pq):
        self.pq, self.goi = pq, []

    async def cham(self, unit, answer, giau=False):
        self.goi.append((unit["id"], answer))
        return self.pq


def test_them_bien_the_cham_thi_cau_doi_tu_truot_sang_dat():
    run = run_goc([kq("S01", "Dùng ml-flow để theo dõi")])
    doc = chay(cham_lai(run, [cau(expect_any=["MLflow", "ml-flow"])], {"S01": "dev"}))
    r = doc["results"][0]
    assert r["passed"] is True and r["answer"] == "Dùng ml-flow để theo dõi"
    assert r["latency_ms"] == 7 and r["cypher"] == "MATCH" and r["sources"] == ["a.md"]
    assert doc["regraded_from"] == run["run_id"]
    assert doc["run_id"] == run["run_id"] + "-regrade"
    assert doc["summary"]["single_hop"]["pass"] == 1
    for k in ("system", "questions_version", "split", "corpus_manifest_sha", "exp", "baseline"):
        assert doc[k] == run[k]
    assert doc["git"] != "old" and "judge" not in doc


def test_giu_split_da_gan_luc_do():
    run = run_goc([kq("S01", "MLflow", split="holdout")])
    doc = chay(cham_lai(run, [cau()], {"S01": "dev"}))
    assert doc["results"][0]["split"] == "holdout"


def test_don_vi_bi_bo_khoi_de_thi_roi_khoi_ket_qua():
    run = run_goc([kq("S01", "MLflow"), kq("S99", "MLflow")])
    doc = chay(cham_lai(run, [cau()], {"S01": "dev"}))
    assert [r["id"] for r in doc["results"]] == ["S01"]
    assert doc["summary"]["single_hop"]["total"] == 1


def test_giam_khao_duoc_goi_cho_don_vi_explain_chua_cham():
    run = run_goc([kq("E01", "trả lời dài", group="explain", cham="giam_khao",
                      reason="chưa chấm")])
    gk = GKGia({"passed": True, "claims": [True, True], "contradiction": False})
    doc = chay(cham_lai(run, [EXPLAIN], {"E01": "dev"}, judge=gk))
    r = doc["results"][0]
    assert gk.goi == [("E01", "trả lời dài")]
    assert r["passed"] is True and r["judge"]["claims"] == [True, True] and r["cham"] == "giam_khao"
    assert doc["judge"]["model"] == run_bench.JUDGE_MODEL


def test_loi_van_chuyen_khong_goi_giam_khao():
    run = run_goc([kq("E01", "__ERROR__ timeout", group="explain", cham="giam_khao")])
    gk = GKGia({"passed": True, "claims": [True, True], "contradiction": False})
    doc = chay(cham_lai(run, [EXPLAIN], {"E01": "dev"}, judge=gk))
    assert gk.goi == [] and doc["results"][0]["passed"] is False


def test_tu_choi_file_truoc_v4():
    with pytest.raises(ValueError, match="cắt"):
        chay(cham_lai(run_goc([], questions_version=3), [cau()], {}))


def _chuan_bi(tmp_path, monkeypatch, run, cau_hoi, splits=None):
    qf = tmp_path / "q.yaml"
    qf.write_text(yaml.safe_dump({"meta": {"version": 4, "frozen_at": "x"},
                                  "questions": cau_hoi}, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(run_bench, "QUESTIONS", qf)
    # Đề v4 thiếu splits thì --regrade dừng (I4): mặc định gán mọi câu vào dev.
    splits = splits or {q["id"]: "dev" for q in cau_hoi}
    monkeypatch.setattr(run_bench, "nap_split", lambda: splits)
    monkeypatch.setattr(run_bench, "validate", lambda qs, sp=None: [])
    monkeypatch.setattr(run_bench, "git_rev", lambda: "newsha")
    f = tmp_path / "goc.json"
    f.write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")
    return f


def test_ghi_file_moi_khong_de_len_file_goc(tmp_path, monkeypatch, capsys):
    run = run_goc([kq("S01", "ml-flow")])
    f = _chuan_bi(tmp_path, monkeypatch, run, [cau(expect_any=["ml-flow"])])
    goc = f.read_text(encoding="utf-8")
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--regrade", str(f)])
    assert chay(run_bench.main()) == 0
    assert f.read_text(encoding="utf-8") == goc
    moi = tmp_path / "goc-regrade.json"
    assert json.loads(moi.read_text(encoding="utf-8"))["regraded_from"] == run["run_id"]
    out = capsys.readouterr().out
    assert "đổi trạng thái: 1" in out and "S01" in out and "Ghi đè" not in out
    assert chay(run_bench.main()) == 0
    assert "Ghi đè" in capsys.readouterr().out


def test_chatbot_holdout_chi_in_so_dem(tmp_path, monkeypatch, capsys):
    run = run_goc([kq("S01", "ml-flow", split="holdout"), kq("S02", "ml-flow", split="dev")],
                  system="chatbot")
    f = _chuan_bi(tmp_path, monkeypatch, run,
                  [cau(expect_any=["ml-flow"]), cau("S02", expect_any=["ml-flow"])])
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--regrade", str(f)])
    assert chay(run_bench.main()) == 0
    out = capsys.readouterr().out
    assert "đổi trạng thái: 2" in out and "S02" in out and "S01" not in out


def test_de_loi_thi_dung_ma_1(tmp_path, monkeypatch, capsys):
    f = _chuan_bi(tmp_path, monkeypatch, run_goc([kq("S01", "x")]), [cau()])
    monkeypatch.setattr(run_bench, "validate", lambda qs, sp=None: ["lỗi giả"])
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--regrade", str(f)])
    assert chay(run_bench.main()) == 1
    assert not (tmp_path / "goc-regrade.json").exists()


def test_khong_dung_giam_khao_khi_no_judge(tmp_path, monkeypatch):
    run = run_goc([kq("E01", "x", group="explain", cham="giam_khao")])
    f = _chuan_bi(tmp_path, monkeypatch, run, [EXPLAIN])
    monkeypatch.setattr(run_bench, "dung_giam_khao",
                        lambda: (_ for _ in ()).throw(AssertionError("không dựng")))
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--regrade", str(f), "--no-judge"])
    assert chay(run_bench.main()) == 0
    d = json.loads((tmp_path / "goc-regrade.json").read_text(encoding="utf-8"))
    assert d["results"][0]["reason"] == "chưa chấm" and "judge" not in d


# --- I2: câu hỏi đã đổi lời thì không chấm lại câu trả lời cũ -----------------------

def test_chay_de_luu_nguyen_van_loi_hoi_cua_don_vi():
    import adapters

    class He:
        name, stateful = "vector", False

        async def ask(self, client, qid, question):
            return adapters.Answer(text="MLflow", latency_ms=1)

    chuoi = {"id": "H01", "group": "multi_turn", "turns": [
        {"question": "Câu một?", "expect_any": ["MLflow"], "source": "a.md"},
        {"question": "Câu hai?", "expect_any": ["MLflow"], "source": "a.md"}]}
    rs = chay(run_bench.chay_de(He(), [chuoi, cau("S01", question="Hỏi gì?")], None,
                                {"H01": "dev", "S01": "dev"}, "dev"))
    # Lưu lời hỏi của đơn vị, không phải prompt đã nối lịch sử gửi cho hệ không trạng thái.
    assert [r.question for r in rs] == ["Câu một?", "Câu hai?", "Hỏi gì?"]


def test_cau_hoi_doi_loi_thi_truot_va_giu_loi_hoi_cu():
    run = run_goc([kq("S01", "MLflow", passed=True, question="Hỏi cũ?"),
                   kq("S02", "MLflow", question="?")])
    doc = chay(cham_lai(run, [cau("S01", question="Hỏi mới?"), cau("S02")],
                        {"S01": "dev", "S02": "dev"}))
    r1, r2 = doc["results"]
    assert r1["passed"] is False and r1["reason"] == run_bench.CAU_HOI_DOI
    assert r1["question"] == "Hỏi cũ?"     # chấm lại lần nữa vẫn còn dấu "đã đổi"
    assert r1["source_hit"] is None and r1["missing"] == []
    assert r2["passed"] is True
    doc2 = chay(cham_lai(doc, [cau("S01", question="Hỏi mới?"), cau("S02")], {}))
    assert doc2["results"][0]["reason"] == run_bench.CAU_HOI_DOI


def test_file_cu_khong_co_truong_question_thi_khong_coi_la_doi():
    run = run_goc([kq("S01", "MLflow")])
    assert "question" not in run["results"][0]
    doc = chay(cham_lai(run, [cau("S01", question="Hỏi mới?")], {"S01": "dev"}))
    assert doc["results"][0]["passed"] is True


def test_doi_loi_mot_luot_lam_hong_cac_luot_sau_cua_chuoi():
    chuoi = {"id": "H01", "group": "multi_turn", "turns": [
        {"question": "Một?", "expect_any": ["MLflow"], "source": "a.md"},
        {"question": "Hai mới?", "expect_any": ["MLflow"], "source": "a.md"},
        {"question": "Ba?", "expect_any": ["MLflow"], "source": "a.md"}]}
    run = run_goc([kq(f"H01.{i}", "MLflow", group="multi_turn", chain="H01", turn=i,
                      question=q) for i, q in ((1, "Một?"), (2, "Hai?"), (3, "Ba?"))])
    doc = chay(cham_lai(run, [chuoi], {"H01": "dev"}))
    assert [r["passed"] for r in doc["results"]] == [True, False, False]
    assert all(r["reason"].startswith(run_bench.CAU_HOI_DOI) for r in doc["results"][1:])


def test_cli_in_rieng_so_cau_hoi_da_doi(tmp_path, monkeypatch, capsys):
    run = run_goc([kq("S01", "MLflow", question="cũ?"), kq("S02", "MLflow", question="?")])
    f = _chuan_bi(tmp_path, monkeypatch, run, [cau("S01", question="mới?"), cau("S02")],
                  {"S01": "dev", "S02": "dev"})
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--regrade", str(f)])
    assert chay(run_bench.main()) == 0
    out = capsys.readouterr().out
    assert "câu hỏi đã đổi: 1" in out and "S01" in out


def test_cli_chatbot_holdout_cau_hoi_doi_chi_in_so_dem(tmp_path, monkeypatch, capsys):
    run = run_goc([kq("S01", "MLflow", question="cũ?", split="holdout")], system="chatbot")
    f = _chuan_bi(tmp_path, monkeypatch, run, [cau("S01", question="mới?")], {"S01": "holdout"})
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--regrade", str(f)])
    assert chay(run_bench.main()) == 0
    out = capsys.readouterr().out
    assert "câu hỏi đã đổi: 1" in out and "S01" not in out
