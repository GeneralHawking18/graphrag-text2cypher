"""Adapter chatbot: đọc nguồn từ sự kiện citation, chung thread cho hội thoại.

SSE giả dựng bằng httpx.MockTransport — không gọi mạng, không gọi API.
"""
import asyncio
import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent.parent))
from adapters import REGISTRY, ChatServiceAdapter, chuan_hoa_nguon, noi_lich_su


def _sse(citation: dict) -> str:
    evs = [{"type": "token", "content": "Xin "}, {"type": "token", "content": "chào"},
           {"type": "citation", "cypher_query": "MATCH (n) RETURN n", **citation},
           {"type": "done"}]
    return "".join(f"data: {json.dumps(e)}\n\n" for e in evs)


def _ask(citation: dict, qid="H01", **kw):
    guii: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        guii.append(json.loads(req.content))
        return httpx.Response(200, text=_sse(citation),
                              headers={"content-type": "text/event-stream"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await ChatServiceAdapter("http://x/api/kg/chat").ask(c, qid, "Q?", **kw)

    return asyncio.run(run()), guii


def test_doc_sources_tu_su_kien_citation():
    a, _ = _ask({"sources": ["a/b.md"]})
    assert a.sources == ["a/b.md"] and a.text == "Xin chào"


def test_khong_co_truong_sources_thi_rong():
    a, _ = _ask({})
    assert a.sources == [] and a.debug["cypher"] == "MATCH (n) RETURN n"


def test_chuan_hoa_nguon():
    assert chuan_hoa_nguon(["./a.md", "/app/corpus/b/c.md", "a.md", "", 3]) == ["a.md", "b/c.md"]
    assert chuan_hoa_nguon("a.md") == [] and chuan_hoa_nguon(None) == []


def test_thread_duoc_dung_lam_thread_id():
    _, guii = _ask({}, thread="bench-H01")
    assert guii[0]["thread_id"] == "bench-H01"


def test_khong_truyen_thread_thi_moi_cau_mot_thread():
    _, guii = _ask({}, qid="S07")
    assert guii[0]["thread_id"].startswith("bench-S07-")


def test_graphrag_la_bi_danh_cua_chatbot():
    assert REGISTRY["graphrag"] is REGISTRY["chatbot"] and ChatServiceAdapter.name == "chatbot"
    assert ChatServiceAdapter.stateful is True


def test_noi_lich_su():
    assert noi_lich_su([], "Q") == "Q"
    s = noi_lich_su([("A?", "B.")], "C?")
    assert "Người dùng: A?" in s and "Trợ lý: B." in s and s.endswith("Câu hỏi hiện tại: C?")
    assert s.startswith("Các lượt hỏi-đáp trước trong cùng cuộc trò chuyện:\n")


# --- M7: no_retrieval dùng ainvoke_retry (trần thời gian + thử lại 429) và content_text

def test_no_retrieval_dung_ainvoke_retry_va_content_text(monkeypatch):
    import adapters

    class Msg:
        content = [{"type": "text", "text": "MLflow"}, {"type": "thinking", "signature": "x"}]

    goi = []

    async def gia_retry(llm, prompt, **kw):
        goi.append(prompt)
        return Msg()

    monkeypatch.setattr(adapters, "ainvoke_retry", gia_retry)
    he = object.__new__(adapters.NoRetrievalAdapter)
    he._llm = object()
    a = asyncio.run(he.ask(None, "S01", "Công cụ nào?"))
    assert a.text == "MLflow" and len(goi) == 1 and "Công cụ nào?" in goi[0]


def test_thread_mac_dinh_dung_thoi_gian_thuc_khong_phai_uptime():
    import time
    truoc = int(time.time())
    _, guii = _ask({}, qid="S07")
    hau_to = int(guii[0]["thread_id"].rsplit("-", 1)[1])
    assert truoc <= hau_to <= int(time.time())
