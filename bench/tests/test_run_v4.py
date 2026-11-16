"""Vòng chạy v4: hội thoại nhiều lượt, lọc tập, giấu holdout, nguyên văn câu trả lời."""
from __future__ import annotations

import asyncio
import json

import adapters
import run_bench


def chay(coro):
    return asyncio.run(coro)


class GiaCoTrangThai:
    name = "chatbot"
    stateful = True
    duoc_toi_uu = True

    def __init__(self, tra=None):
        self.goi = []
        self.tra = tra or (lambda qid, q: "MLflow")

    async def ask(self, client, qid, question, thread=None):
        self.goi.append((qid, question, thread))
        return adapters.Answer(text=self.tra(qid, question), latency_ms=1)


class GiaKhongTrangThai:
    name = "vector"
    stateful = False

    def __init__(self, tra=None):
        self.goi = []
        self.tra = tra or (lambda qid, q: "MLflow")

    async def ask(self, client, qid, question):
        self.goi.append((qid, question))
        return adapters.Answer(text=self.tra(qid, question), latency_ms=1)


def chuoi():
    return {"id": "H01", "group": "multi_turn", "turns": [
        {"question": "Câu một?", "expect_any": ["MLflow"]},
        {"question": "Câu hai?", "expect_any": ["MLflow"]},
    ]}


def don(qid, text="Câu?"):
    return {"id": qid, "group": "single_hop", "question": text, "expect_any": ["MLflow"],
            "source": "a.md"}


def test_he_co_trang_thai_dung_chung_thread_cho_ca_chuoi():
    he = GiaCoTrangThai()
    rs = chay(run_bench.chay_de(he, [chuoi()], None, {"H01": "dev"}, "dev"))
    assert [r.id for r in rs] == ["H01.1", "H01.2"]
    threads = {t for _, _, t in he.goi}
    assert len(threads) == 1 and next(iter(threads)).startswith("bench-H01-")
    assert [(r.chain, r.turn) for r in rs] == [("H01", 1), ("H01", 2)]


def test_he_khong_trang_thai_nhan_lich_su_trong_cau_hoi():
    he = GiaKhongTrangThai(tra=lambda qid, q: "Trả lời một MLflow")
    chay(run_bench.chay_de(he, [chuoi()], None, {"H01": "dev"}, "dev"))
    assert he.goi[0][1] == "Câu một?"
    assert "Người dùng: Câu một?" in he.goi[1][1]
    assert "Trợ lý: Trả lời một MLflow" in he.goi[1][1]
    assert he.goi[1][1].endswith("Câu hai?")


def test_chuoi_gay_thi_khong_goi_luot_sau():
    he = GiaKhongTrangThai(tra=lambda qid, q: "__ERROR__ x")
    rs = chay(run_bench.chay_de(he, [chuoi()], None, {"H01": "dev"}, "dev"))
    assert len(he.goi) == 1
    assert rs[1].answer.startswith("__ERROR__ chuỗi gãy")
    assert "1" in rs[1].answer
    assert rs[1].passed is False


def test_loc_theo_split():
    qs = [don("S01"), don("S02")]
    sp = {"S01": "dev", "S02": "holdout"}
    he = GiaKhongTrangThai()
    rs = chay(run_bench.chay_de(he, qs, None, sp, "dev"))
    assert [r.id for r in rs] == ["S01"] and rs[0].split == "dev"
    rs = chay(run_bench.chay_de(GiaKhongTrangThai(), qs, None, sp, "holdout"))
    assert [r.id for r in rs] == ["S02"]
    rs = chay(run_bench.chay_de(GiaKhongTrangThai(), qs, None, sp, "all"))
    assert [r.id for r in rs] == ["S01", "S02"]


def test_holdout_cua_chatbot_khong_in_id_cau(capsys):
    he = GiaCoTrangThai()
    chay(run_bench.chay_de(he, [don("S02")], None, {"S02": "holdout"}, "holdout"))
    out = capsys.readouterr().out
    assert "S02" not in out
    assert "[1/1]" in out


def test_holdout_cua_he_doi_chung_van_in_tung_cau(capsys):
    he = GiaKhongTrangThai()
    chay(run_bench.chay_de(he, [don("S02")], None, {"S02": "holdout"}, "holdout"))
    assert "S02" in capsys.readouterr().out


def test_cau_tra_loi_khong_bi_cat():
    he = GiaKhongTrangThai(tra=lambda qid, q: "MLflow" + "x" * 994)
    rs = chay(run_bench.chay_de(he, [don("S01")], None, {"S01": "dev"}, "dev"))
    assert len(rs[0].answer) == 1000


def test_cau_mo_ho_co_outcome_va_giam_khao_chua_cham():
    mo_ho = {"id": "U01", "group": "ambiguous", "question": "Nó là gì?", "expect_clarify": True}
    gk = {"id": "E01", "group": "explain", "question": "Giải thích?", "claims": ["a"]}
    he = GiaKhongTrangThai(tra=lambda qid, q: "Bạn muốn hỏi cụ thể hơn?")
    rs = chay(run_bench.chay_de(he, [mo_ho, gk], None, {"U01": "dev", "E01": "dev"}, "dev"))
    assert rs[0].outcome == "hoi_lai" and rs[0].passed
    assert rs[1].cham == "giam_khao" and rs[1].passed is False
    assert rs[1].reason == "chưa chấm"


def _chuan_bi_main(tmp_path, monkeypatch, version, splits, he, corpus=None,
                   frozen_at="2026-11-15"):
    doc = {"meta": {"version": version, "frozen_at": frozen_at},
           "questions": [don("S01")]}
    qf = tmp_path / "questions.yaml"
    import yaml
    qf.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(run_bench, "QUESTIONS", qf)
    monkeypatch.setattr(run_bench, "RESULTS_DIR", tmp_path / "res")
    monkeypatch.setattr(run_bench, "nap_split", lambda: splits)
    monkeypatch.setattr(run_bench.adapters, "build", lambda name: he)
    if corpus is None:
        monkeypatch.delenv("CORPUS_PATH", raising=False)
    else:
        monkeypatch.setenv("CORPUS_PATH", str(corpus))
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--system", "chatbot"])


def test_file_ket_qua_co_split_va_sha_corpus(tmp_path, monkeypatch):
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: None)
    monkeypatch.setattr(run_bench, "corpus_sha", lambda manifest: "abc123")
    monkeypatch.setattr(run_bench, "validate", lambda qs, splits=None: [])
    _chuan_bi_main(tmp_path, monkeypatch, 4, {"S01": "dev"}, GiaCoTrangThai(), corpus=tmp_path)
    assert chay(run_bench.main()) == 0
    f = next((tmp_path / "res").glob("*.json"))
    d = json.loads(f.read_text(encoding="utf-8"))
    assert d["split"] == "dev"
    assert d["corpus_manifest_sha"] == "abc123"


def test_corpus_lech_manifest_thi_dung(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: "lệch hash")
    monkeypatch.setattr(run_bench, "validate", lambda qs, splits=None: [])
    _chuan_bi_main(tmp_path, monkeypatch, 4, {"S01": "dev"}, GiaCoTrangThai(), corpus=tmp_path)
    assert chay(run_bench.main()) == 1
    assert "lệch hash" in capsys.readouterr().out
    assert not (tmp_path / "res").exists()


def test_de_v4_thieu_corpus_path_thi_dung(tmp_path, monkeypatch):
    monkeypatch.setattr(run_bench, "validate", lambda qs, splits=None: [])
    _chuan_bi_main(tmp_path, monkeypatch, 4, {"S01": "dev"}, GiaCoTrangThai())
    assert chay(run_bench.main()) == 1


def test_de_cu_chay_nhu_all_va_ghi_split_all(tmp_path, monkeypatch):
    _chuan_bi_main(tmp_path, monkeypatch, 3, {}, GiaKhongTrangThai())
    assert chay(run_bench.main()) == 0
    d = json.loads(next((tmp_path / "res").glob("*.json")).read_text(encoding="utf-8"))
    assert d["split"] == "all"
    assert "corpus_manifest_sha" not in d


# --- I4: đề v4 thiếu splits.json thì dừng, không chạy như `all` ---------------------

def test_de_v4_thieu_splits_thi_dung_ma_1(tmp_path, monkeypatch, capsys):
    he = GiaCoTrangThai()
    _chuan_bi_main(tmp_path, monkeypatch, 4, {}, he, corpus=tmp_path)
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: None)
    assert chay(run_bench.main()) == 1
    assert "splits.json" in capsys.readouterr().out
    assert he.goi == [] and not (tmp_path / "res").exists()


def test_de_v4_thieu_splits_dry_run_cung_dung(tmp_path, monkeypatch, capsys):
    _chuan_bi_main(tmp_path, monkeypatch, 4, {}, GiaCoTrangThai(), corpus=tmp_path)
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--dry-run"])
    assert chay(run_bench.main()) == 1
    assert "splits.json" in capsys.readouterr().out


def test_regrade_de_v4_thieu_splits_thi_dung(tmp_path, monkeypatch, capsys):
    import yaml
    qf = tmp_path / "q.yaml"
    qf.write_text(yaml.safe_dump({"meta": {"version": 4, "frozen_at": "x"},
                                  "questions": [don("S01")]}, allow_unicode=True),
                  encoding="utf-8")
    monkeypatch.setattr(run_bench, "QUESTIONS", qf)
    monkeypatch.setattr(run_bench, "nap_split", lambda: {})
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"run_id": "r", "system": "vector", "questions_version": 4,
                             "split": "dev", "results": []}), encoding="utf-8")
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--regrade", str(f)])
    assert chay(run_bench.main()) == 1
    assert "splits.json" in capsys.readouterr().out
    assert not (tmp_path / "r-regrade.json").exists()


# --- I7(a): chatbot chỉ được đo trên đề đã đóng băng --------------------------------

import datetime  # noqa: E402

import pytest  # noqa: E402


@pytest.mark.parametrize("ten", ["chatbot", "graphrag"])
@pytest.mark.parametrize("frozen", ["CHƯA ĐÓNG BĂNG", "", None, "2026-13-40", "15/11/2026"])
def test_chatbot_tren_de_v4_chua_dong_bang_thi_dung(tmp_path, monkeypatch, capsys, ten, frozen):
    he = GiaCoTrangThai()
    _chuan_bi_main(tmp_path, monkeypatch, 4, {"S01": "dev"}, he, corpus=tmp_path,
                   frozen_at=frozen)
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: None)
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--system", ten])
    assert chay(run_bench.main()) == 1
    assert "đóng băng" in capsys.readouterr().out
    assert he.goi == [] and not (tmp_path / "res").exists()


@pytest.mark.parametrize("frozen", ["2026-11-20", datetime.date(2026, 11, 20)])
def test_chatbot_tren_de_da_dong_bang_thi_chay(tmp_path, monkeypatch, frozen):
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: None)
    monkeypatch.setattr(run_bench, "corpus_sha", lambda manifest: "abc")
    _chuan_bi_main(tmp_path, monkeypatch, 4, {"S01": "dev"}, GiaCoTrangThai(), corpus=tmp_path,
                   frozen_at=frozen)
    assert chay(run_bench.main()) == 0


def test_he_doi_chung_van_chay_tren_de_chua_dong_bang(tmp_path, monkeypatch):
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: None)
    monkeypatch.setattr(run_bench, "corpus_sha", lambda manifest: "abc")
    _chuan_bi_main(tmp_path, monkeypatch, 4, {"S01": "dev"}, GiaKhongTrangThai(),
                   corpus=tmp_path, frozen_at="CHƯA ĐÓNG BĂNG")
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--system", "long_context"])
    assert chay(run_bench.main()) == 0


def test_dry_run_mac_dinh_chatbot_van_chay_tren_de_chua_dong_bang(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: None)
    monkeypatch.setattr(run_bench, "validate_quotes", lambda qs, root: [])
    _chuan_bi_main(tmp_path, monkeypatch, 4, {"S01": "dev"}, GiaCoTrangThai(), corpus=tmp_path,
                   frozen_at="CHƯA ĐÓNG BĂNG")
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--dry-run"])
    assert chay(run_bench.main()) == 0


def test_file_ket_qua_co_bam_de_va_bam_cham(tmp_path, monkeypatch):
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: None)
    monkeypatch.setattr(run_bench, "corpus_sha", lambda manifest: "abc")
    _chuan_bi_main(tmp_path, monkeypatch, 4, {"S01": "dev"}, GiaCoTrangThai(), corpus=tmp_path)
    assert chay(run_bench.main()) == 0
    d = json.loads(next((tmp_path / "res").glob("*.json")).read_text(encoding="utf-8"))
    assert d["de_sha"] == run_bench.bam_de([don("S01")])
    assert d["cham_sha"] == run_bench.bam_cham()


# --- M6: thread của câu đơn dùng thời gian thực, chung t0 với chuỗi ------------------

def test_cau_don_cua_he_co_trang_thai_co_thread_rieng_theo_t0(monkeypatch):
    monkeypatch.setattr(run_bench.time, "time", lambda: 1_790_000_000.7)
    he = GiaCoTrangThai()
    chay(run_bench.chay_de(he, [don("S01"), chuoi()], None, {"S01": "dev", "H01": "dev"}, "dev"))
    threads = [t for _, _, t in he.goi]
    assert threads == ["bench-S01-1790000000", "bench-H01-1790000000", "bench-H01-1790000000"]


def test_goi_y_lenh_gate_co_project(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: None)
    monkeypatch.setattr(run_bench, "corpus_sha", lambda manifest: "abc")
    _chuan_bi_main(tmp_path, monkeypatch, 4, {"S01": "dev"}, GiaCoTrangThai(), corpus=tmp_path)
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--system", "chatbot",
                                                "--baseline", "bench/results/moc.json"])
    assert chay(run_bench.main()) == 0
    dong = [d for d in capsys.readouterr().out.splitlines() if "--gate" in d][0]
    assert "uv run --project services/chat-service python bench/run_bench.py --gate" in dong


# --- M10: --dry-run của đề v4 đối chiếu corpus với manifest ---------------------------

def test_dry_run_de_v4_corpus_lech_manifest_thi_dung(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_bench, "kiem_corpus", lambda root, manifest: "mất 1 file")
    monkeypatch.setattr(run_bench, "validate_quotes", lambda qs, root: [])
    _chuan_bi_main(tmp_path, monkeypatch, 4, {"S01": "dev"}, GiaCoTrangThai(), corpus=tmp_path)
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--dry-run"])
    assert chay(run_bench.main()) == 1
    assert "mất 1 file" in capsys.readouterr().out


def test_dry_run_de_cu_khong_doi_chieu_manifest_v4(tmp_path, monkeypatch):
    monkeypatch.setattr(run_bench, "kiem_corpus",
                        lambda root, manifest: (_ for _ in ()).throw(AssertionError("không gọi")))
    monkeypatch.setattr(run_bench, "validate_quotes", lambda qs, root: [])
    _chuan_bi_main(tmp_path, monkeypatch, 3, {}, GiaKhongTrangThai(), corpus=tmp_path)
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--dry-run"])
    assert chay(run_bench.main()) == 0
