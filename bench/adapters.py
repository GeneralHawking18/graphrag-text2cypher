"""Các adapter hệ thống cần đo.

Bộ đề (`questions.yaml`) và cách chấm (`run_bench.py`) **không biết gì** về hệ thống nào
đang trả lời. Mỗi hệ thống chỉ cần cài một hàm:

    async def ask(client, qid, question) -> Answer

Nhờ vậy khi có hệ retrieval mới — vector thuần, hybrid, rerank, agentic — chỉ thêm một
adapter là so ngang được với GraphRAG trên **cùng bộ đề, cùng cách chấm**. Không có bước
này thì mỗi hệ đo bằng thước riêng và mọi so sánh đều vô nghĩa.

Adapter `no_retrieval` là quan trọng nhất và hay bị bỏ qua nhất: nó hỏi thẳng LLM, không
đưa tài liệu nào. Nếu GraphRAG chỉ hơn nó vài điểm thì công sức dựng graph gần như không
đóng góp gì — đó là phép **ablation** cơ bản mà thiếu nó ta không biết mình đang đo cái
gì.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Protocol

import httpx

TIMEOUT = 120.0


@dataclass
class Answer:
    """Kết quả một lượt hỏi, đã tách khỏi mọi chi tiết vận chuyển."""
    text: str
    latency_ms: int
    debug: dict[str, Any] = field(default_factory=dict)
    # File nguồn hệ đã dùng, đường dẫn tương đối gốc corpus, đúng định dạng
    # trường `source` của questions.yaml. Hệ không có nguồn để dẫn thì để [] —
    # cột grounded của nó bằng 0 theo cấu tạo, và với no_retrieval thì 0 là
    # đúng nghĩa đen. chat-service hiện chưa trả nguồn nên graphrag cũng [];
    # cột này sinh ra để chấm các hệ SẮP xây.
    sources: list[str] = field(default_factory=list)


class Adapter(Protocol):
    """Hợp đồng mà mọi hệ thống cần đo phải thoả."""

    name: str

    async def ask(self, client: httpx.AsyncClient, qid: str, question: str) -> Answer: ...


# ─────────────────────────────────────────────────────────────────────────────
# 1. GraphRAG — chat-service hiện tại (Text-to-Cypher)
# ─────────────────────────────────────────────────────────────────────────────

class GraphRagAdapter:
    """Gọi `chat-service` qua SSE và gom token thành câu trả lời."""

    name = "graphrag"

    def __init__(self, url: str | None = None) -> None:
        # Cổng lấy từ CÙNG biến môi trường mà compose dùng
        # (`${CHAT_SERVICE_PORT:-8002}`), không hardcode. Hardcode ở đây đã sai thật:
        # adapter ghi 8012 trong khi compose xuất bản 8002, nên cả lượt bench không
        # kết nối được câu nào và chấm ra 0,0% — xem `assert_reachable`.
        port = os.environ.get("CHAT_SERVICE_PORT", "8002")
        self.url = url or f"http://localhost:{port}/api/kg/chat"

    async def ask(self, client: httpx.AsyncClient, qid: str, question: str) -> Answer:
        """Hỏi một câu, mỗi câu một `thread_id` riêng.

        Dùng chung thread thì `condense_question` viết lại câu hỏi theo lịch sử câu
        trước, và điểm số phụ thuộc thứ tự câu trong bộ đề — tức không còn đo được cái
        cần đo.
        """
        t0 = time.perf_counter()
        parts: list[str] = []
        cypher = ""
        try:
            payload = {"thread_id": f"bench-{qid}-{int(t0)}", "question": question}
            async with client.stream("POST", self.url, json=payload, timeout=TIMEOUT) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    ev = json.loads(line[5:].strip())
                    kind = ev.get("type")
                    if kind == "token":
                        parts.append(ev.get("content", ""))
                    elif kind == "citation":
                        cypher = ev.get("cypher_query", "")
                    elif kind == "error":
                        parts.append(f"__ERROR__ {ev.get('message', '')}")
                    elif kind == "done":
                        break
            text = "".join(parts)
        except Exception as e:  # noqa: BLE001 — một câu hỏng không được làm hỏng cả lượt
            text = f"__ERROR__ {type(e).__name__}: {e}"
        return Answer(text, int((time.perf_counter() - t0) * 1000), {"cypher": cypher})


# ─────────────────────────────────────────────────────────────────────────────
# 2. No-retrieval — LLM trần, không tài liệu. PHÉP ABLATION CƠ BẢN.
# ─────────────────────────────────────────────────────────────────────────────

class NoRetrievalAdapter:
    """Hỏi thẳng LLM, không đưa tài liệu nào.

    Đây là **sàn** mà mọi hệ retrieval phải vượt qua. Corpus là tài liệu MLOps phổ biến
    (MLflow, Ray, FastAPI), nên LLM biết sẵn khá nhiều — nếu không đo sàn này thì rất dễ
    tưởng graph đang đóng góp trong khi thật ra model tự trả lời được.

    Ở nhóm `out_of_scope`, adapter này gần như chắc chắn **bịa**, vì không có gì nói cho
    nó biết câu trả lời nằm ngoài kho. Đó chính là điều cần thấy: nó cho biết retrieval
    đóng góp bao nhiêu vào khả năng **từ chối**.
    """

    name = "no_retrieval"

    def __init__(self, model: str | None = None) -> None:
        from langchain.chat_models import init_chat_model  # nhập muộn: chỉ adapter này cần
        self._llm = init_chat_model(model or "google_genai:gemini-3.5-flash-lite", temperature=0.0)

    async def ask(self, client: httpx.AsyncClient, qid: str, question: str) -> Answer:
        t0 = time.perf_counter()
        prompt = (
            "Trả lời câu hỏi sau dựa trên hiểu biết của bạn. Nếu bạn không biết chắc, "
            "hãy nói rõ là không tìm thấy thông tin.\n\n"
            f"Câu hỏi: {question}"
        )
        try:
            r = await self._llm.ainvoke(prompt)
            text = r.content if isinstance(r.content, str) else str(r.content)
        except Exception as e:  # noqa: BLE001
            text = f"__ERROR__ {type(e).__name__}: {e}"
        return Answer(text, int((time.perf_counter() - t0) * 1000))


# ─────────────────────────────────────────────────────────────────────────────
# 3. Long-context — nhét TOÀN BỘ corpus vào prompt. ĐIỂM TRẦN của việc đọc tài liệu.
# ─────────────────────────────────────────────────────────────────────────────

def load_corpus(root: Path) -> str:
    """Gom mọi file .md của corpus thành một khối, mỗi file kèm đường dẫn tương đối.

    Sắp theo đường dẫn để hai lần đọc ra đúng một khối — kết quả đo tái lập được.
    Header đường dẫn cho model biết dữ kiện nằm ở file nào, cùng định dạng trường
    `source` của questions.yaml.

    Raises:
        SystemExit: Thư mục không có file .md nào — corpus trỏ sai chỗ thì mọi
            con số đo sau đó vô nghĩa, phải chết ngay tại đây.
    """
    files = sorted(root.rglob("*.md"))
    if not files:
        raise SystemExit(f"Corpus tại {root} không có file .md nào — kiểm CORPUS_PATH.")
    parts = []
    for f in files:
        rel = f.relative_to(root)
        parts.append(f"### FILE: {rel}\n\n{f.read_text(encoding='utf-8')}")
    return "\n\n".join(parts)


async def ainvoke_retry(llm: Any, prompt: str, lan_toi_da: int = 4, cho_giay: float = 20.0) -> Any:
    """Gọi LLM, gặp 429 thì chờ rồi thử lại — lỗi khác ném ngay.

    Mỗi lượt long_context nặng ~100k token nên trần token-mỗi-phút của gemini dính
    thường xuyên khi hỏi 72 câu liên tiếp; 429 ở đây là "chờ một chút", không phải
    "câu này hỏng". Chờ tăng dần: cho_giay × (1, 2, 3, ...).
    """
    import asyncio
    for lan in range(lan_toi_da):
        try:
            return await llm.ainvoke(prompt)
        except Exception as e:  # noqa: BLE001 — chỉ nuốt 429, xem dưới
            chuoi = str(e)
            if "429" not in chuoi and "RESOURCE_EXHAUSTED" not in chuoi:
                raise
            if lan == lan_toi_da - 1:
                raise
            await asyncio.sleep(cho_giay * (lan + 1))
    raise RuntimeError("không tới được đây")


def content_text(content: Any) -> str:
    """Bóc phần chữ từ `content` của langchain — gemini trả list block khi kèm chữ ký.

    Lưu nguyên repr của list vào kết quả đo là nhét rác `extras`/`signature` vào
    câu trả lời được chấm; chỉ phần `text` của các block text mới là câu trả lời.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content
                       if isinstance(b, dict) and b.get("type") == "text")
    return str(content)


def build_prompt(context: str, question: str) -> str:
    """Prompt cho long_context: tài liệu + chỉ dẫn từ chối + câu hỏi.

    Chỉ dẫn "chỉ trả lời từ tài liệu" là bắt buộc: thiếu nó, model trả lời bằng
    trí nhớ và phép đo trần lẫn với phép đo sàn (no_retrieval).
    """
    return (
        "Dưới đây là toàn bộ tài liệu của khoá học. Chỉ trả lời dựa trên tài liệu "
        "này; nếu tài liệu không chứa thông tin để trả lời, hãy nói rõ là "
        "không tìm thấy thông tin.\n\n"
        f"{context}\n\n"
        f"Câu hỏi: {question}"
    )


class LongContextAdapter:
    """Đưa nguyên văn cả corpus (~100k token) vào context, không truy xuất gì.

    Đây là **trần** mà mọi hệ retrieval bị so vào: hệ truy xuất chỉ đưa model một
    phần tài liệu, nên gần như không thể vượt điểm "được đọc tất cả". Khoảng cách
    trần↔hệ là thiệt hại do khâu truy xuất gây ra. Không phải hướng sản phẩm —
    corpus thật sẽ lớn hơn context — chỉ là thước đo.

    `sources` để [] có chủ đích: không truy xuất thì không có nguồn để dẫn,
    grounded = 0 theo cấu tạo, giống no_retrieval.
    """

    name = "long_context"

    def __init__(self, model: str | None = None, corpus_root: Path | None = None) -> None:
        root = corpus_root or (Path(os.environ["CORPUS_PATH"]) if os.environ.get("CORPUS_PATH") else None)
        if root is None:
            raise SystemExit("Adapter long_context cần CORPUS_PATH để đọc corpus "
                             "(set -a && source .env && set +a).")
        self._context = load_corpus(root)
        from langchain.chat_models import init_chat_model  # nhập muộn: chỉ khi chạy thật
        self._llm = init_chat_model(model or "google_genai:gemini-3.5-flash-lite", temperature=0.0)

    async def ask(self, client: httpx.AsyncClient, qid: str, question: str) -> Answer:
        t0 = time.perf_counter()
        try:
            r = await ainvoke_retry(self._llm, build_prompt(self._context, question))
            text = content_text(r.content)
        except Exception as e:  # noqa: BLE001
            text = f"__ERROR__ {type(e).__name__}: {e}"
        return Answer(text, int((time.perf_counter() - t0) * 1000))


# ─────────────────────────────────────────────────────────────────────────────
# 4. Vector RAG — chỗ dành sẵn, cài được sau khi có spec 02
# ─────────────────────────────────────────────────────────────────────────────

class VectorRagAdapter:
    """RAG vector thuần: top-k chunk theo độ giống, không dùng graph.

    Tài liệu Microsoft GraphRAG gọi đây là *basic search* và dùng nó làm mốc đối chứng.
    Nghiên cứu MSU/Meta đo được nó **thắng** graph ở câu một bước (64,8 vs 63,0) — nên
    thiếu mốc này thì không biết graph đang lãi hay lỗ.

    Chưa cài được: repo chưa có kho vector. Sẽ cài sau khi
    `2026-08-12-ingest-02-hai-kho-design.md` chạy xong, dùng chính collection `chunks`.
    """

    name = "vector"

    async def ask(self, client: httpx.AsyncClient, qid: str, question: str) -> Answer:
        raise NotImplementedError(
            "Adapter `vector` cần kho vector từ spec 02 (bench/README.md). "
            "Chạy `--system graphrag` hoặc `--system no_retrieval` cho tới lúc đó."
        )


REGISTRY: dict[str, Callable[[], Adapter]] = {
    "graphrag": GraphRagAdapter,
    "no_retrieval": NoRetrievalAdapter,
    "long_context": LongContextAdapter,
    "vector": VectorRagAdapter,
}


def build(name: str) -> Adapter:
    """Dựng adapter theo tên.

    Raises:
        SystemExit: Khi tên không có trong registry — fail sớm với danh sách hợp lệ,
            thay vì chạy nửa chừng rồi mới hỏng.
    """
    if name not in REGISTRY:
        raise SystemExit(f"Không có adapter {name!r}. Hợp lệ: {', '.join(REGISTRY)}")
    return REGISTRY[name]()
