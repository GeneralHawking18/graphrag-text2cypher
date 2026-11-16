"""Lỗi vận chuyển (`__ERROR__`) và câu trả lời rỗng không được chấm theo nội dung (C1).

Chúng là "không có số đo", không phải bài làm: không đậu oan, không bị gán nhãn Bịa /
đoán bừa / hỏng-truy-xuất, không vào phép thử dấu.
"""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

import adapters
import run_bench
from confirm import xac_nhan
from run_bench import QuestionResult, cham_don_vi, print_table, summarize
from units import LOI_VAN_CHUYEN, la_loi_van_chuyen, mo_don_vi

LOI_500 = ("__ERROR__ HTTPStatusError: Server error '500 Internal Server Error' for url "
           "'http://localhost:8002/api/kg/chat'\nFor more information check: "
           "https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/500")


def chay(coro):
    return asyncio.run(coro)


def don_vi(q):
    return mo_don_vi([q])[0]


S11 = {"id": "S11", "group": "single_hop", "question": "?", "source": "a.md",
       "expect_any": ["developer", "nhà phát triển"]}


def test_predicate():
    assert la_loi_van_chuyen("__ERROR__ x") and la_loi_van_chuyen("") and la_loi_van_chuyen("  \n")
    assert not la_loi_van_chuyen("MLflow")


def test_loi_http_500_khong_dau_oan_du_chua_chuoi_dap_an():
    c = chay(cham_don_vi(don_vi(S11), LOI_500, []))
    assert c["passed"] is False and c["reason"] == LOI_VAN_CHUYEN
    assert c["missing"] == [] and c["source_hit"] is None
    assert c["outcome"] == "" and c["judge"] is None
    # vẫn là một đơn vị trượt trong mẫu số "Đúng có nguồn"
    assert c["grounded"] is False


@pytest.mark.parametrize("tra_loi", ["", "   ", "__ERROR__ timeout"])
def test_cau_mo_ho_loi_khong_la_doan_bua(tra_loi):
    u = don_vi({"id": "U01", "group": "ambiguous", "question": "Nó?", "expect_clarify": True})
    c = chay(cham_don_vi(u, tra_loi, []))
    assert c["outcome"] == "" and c["reason"] == LOI_VAN_CHUYEN and c["passed"] is False


def test_cau_ngoai_pham_vi_loi_khong_bi_ghi_la_bia():
    u = don_vi({"id": "X01", "group": "out_of_scope", "question": "?", "expect_abstain": True})
    c = chay(cham_don_vi(u, "", []))
    assert c["reason"] == LOI_VAN_CHUYEN and "BỊA" not in c["reason"]


def test_don_vi_giam_khao_loi_khong_goi_giam_khao():
    class GK:
        goi = 0

        async def cham(self, unit, answer, **kw):
            GK.goi += 1
            return {"passed": True, "claims": [True], "contradiction": False}

    u = don_vi({"id": "E01", "group": "explain", "question": "?", "claims": ["a"]})
    c = chay(cham_don_vi(u, "  ", [], GK()))
    assert GK.goi == 0 and c["reason"] == LOI_VAN_CHUYEN and c["judge"] is None


def R(id, group, passed=False, reason="", **kw):
    return QuestionResult(id=id, group=group, passed=passed, reason=reason, latency_ms=1, **kw)


def test_summarize_bia_khong_dem_loi_van_chuyen_va_co_khoa_dem_loi():
    rs = [R("X01", "out_of_scope", reason=LOI_VAN_CHUYEN),
          R("X02", "out_of_scope", reason="BỊA — trả lời như thể có đáp án"),
          R("X03", "out_of_scope", True),
          R("X04", "out_of_scope", True),
          R("S01", "single_hop", reason=LOI_VAN_CHUYEN)]
    s = summarize(rs)
    assert s["hallucination_rate"] == 25.0      # chỉ X02 là bịa
    assert s["abstention"]["pass"] == 2         # lỗi vẫn là trượt
    assert s["loi_van_chuyen"] == 2


def test_bang_tong_in_so_loi_van_chuyen(capsys):
    print_table(summarize([R("S01", "single_hop", reason=LOI_VAN_CHUYEN)]))
    assert "Lỗi vận chuyển: 1" in capsys.readouterr().out


class HeLoi:
    name = "vector"
    stateful = False

    def __init__(self, tra):
        self.tra = tra

    async def ask(self, client, qid, question):
        return adapters.Answer(text=self.tra(qid), latency_ms=1)


def test_luot_chuoi_gay_mang_ly_do_loi_van_chuyen():
    chuoi = {"id": "H01", "group": "multi_turn", "turns": [
        {"question": "Một?", "expect_any": ["MLflow"], "source": "a.md"},
        {"question": "Hai?", "expect_any": ["chuỗi"], "source": "a.md"}]}
    rs = chay(run_bench.chay_de(HeLoi(lambda q: "__ERROR__ x"), [chuoi], None,
                                {"H01": "dev"}, "dev"))
    assert [r.reason for r in rs] == [LOI_VAN_CHUYEN, LOI_VAN_CHUYEN]
    assert rs[1].missing == []


def test_tra_loi_rong_lam_gay_chuoi():
    chuoi = {"id": "H01", "group": "multi_turn", "turns": [
        {"question": "Một?", "expect_any": ["x"], "source": "a.md"},
        {"question": "Hai?", "expect_any": ["x"], "source": "a.md"}]}
    he = HeLoi(lambda q: "")
    rs = chay(run_bench.chay_de(he, [chuoi], None, {"H01": "dev"}, "dev"))
    assert rs[1].answer.startswith("__ERROR__ chuỗi gãy")


# --- adapter chatbot ----------------------------------------------------------------

def _ask_voi(handler):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await adapters.ChatServiceAdapter("http://x/api/kg/chat").ask(c, "S01", "Q?")
    return asyncio.run(run())


def test_adapter_su_kien_error_giua_dong_tra_han_loi():
    evs = [{"type": "token", "content": "Một nửa câu "},
           {"type": "error", "message": "quota exceeded"},
           {"type": "token", "content": "không được tới đây"}]
    body = "".join(f"data: {json.dumps(e)}\n\n" for e in evs)
    a = _ask_voi(lambda req: httpx.Response(200, text=body))
    assert a.text == "__ERROR__ quota exceeded"
    assert a.debug["partial"] == "Một nửa câu "


def test_adapter_http_500_la_loi_van_chuyen():
    a = _ask_voi(lambda req: httpx.Response(500, text="boom"))
    assert a.text.startswith("__ERROR__ HTTPStatusError")
    c = chay(cham_don_vi(don_vi(S11), a.text, a.sources))
    assert c["passed"] is False and c["reason"] == LOI_VAN_CHUYEN


# --- phép thử dấu -------------------------------------------------------------------

def _r(i, passed, answer="ok", **kw):
    return {"id": f"T{i}", "group": "single_hop", "passed": passed, "cham": "chuoi",
            "answer": answer, "reason": "", **kw}


def test_xac_nhan_loai_cap_co_mot_phia_loi_van_chuyen():
    truoc = {"results": [_r(0, False, "__ERROR__ 429"), _r(1, False, ""),
                         _r(2, False), _r(3, True), _r(4, False, reason=LOI_VAN_CHUYEN)]}
    sau = {"results": [_r(0, True), _r(1, True), _r(2, True), _r(3, False, "__ERROR__ x"),
                       _r(4, True)]}
    kq = xac_nhan(truoc, sau)
    assert kq["loai"] == 4 and kq["n"] == 1
    assert (kq["b"], kq["c"]) == (1, 0)


def test_cli_confirm_in_so_cap_bi_loai(tmp_path, monkeypatch, capsys):
    from conftest import make_run
    docs = []
    for rs in ([_r(0, False, "__ERROR__ x")] + [_r(i, False) for i in range(1, 6)],
               [_r(0, True)] + [_r(i, True) for i in range(1, 6)]):
        d = make_run(questions_version=4)
        d.update(results=[{**r, "split": "holdout", "latency_ms": 1} for r in rs],
                 split="holdout", corpus_manifest_sha="s")
        p = tmp_path / f"{len(docs)}.json"
        p.write_text(json.dumps(d), encoding="utf-8")
        docs.append(str(p))
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--confirm", *docs])
    assert asyncio.run(run_bench.main()) == 0
    out = capsys.readouterr().out
    assert "bị loại vì lỗi vận chuyển: 1" in out and "b (trượt→đậu): 5" in out


def test_main_khong_dem_loi_van_chuyen_vao_don_vi_giam_khao_chua_cham(tmp_path, monkeypatch, capsys):
    import yaml

    cau = [{"id": f"S0{i}", "group": "single_hop", "question": "?", "expect_any": ["ok"],
            "source": "a.md"} for i in range(1, 10)]
    cau.append({"id": "E01", "group": "explain", "question": "?", "claims": ["a", "b"],
                "reference": "r", "source": "a.md"})
    qf = tmp_path / "q.yaml"
    qf.write_text(yaml.safe_dump({"meta": {"version": 3, "frozen_at": "2026-11-15"},
                                  "questions": cau}, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(run_bench, "QUESTIONS", qf)
    monkeypatch.setattr(run_bench, "RESULTS_DIR", tmp_path / "res")
    monkeypatch.setattr(run_bench, "nap_split", lambda: {})
    monkeypatch.setattr(run_bench.adapters, "build",
                        lambda name: HeLoi(lambda q: "__ERROR__ x" if q == "E01" else "ok"))
    monkeypatch.setattr(run_bench.sys, "argv", ["run_bench.py", "--system", "long_context", "--no-judge"])
    assert asyncio.run(run_bench.main()) == 0
    out = capsys.readouterr().out
    assert "chưa chấm được" not in out and "1/10 câu lỗi tầng vận chuyển" in out
