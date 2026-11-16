"""Các adapter hệ thống cần đo.

Bộ đề (`questions.yaml`) và cách chấm (`run_bench.py`) **không biết gì** về hệ thống nào
đang trả lời. Mỗi hệ thống chỉ cần cài một hàm:

    async def ask(client, qid, question) -> Answer

Nhờ vậy khi có hệ retrieval mới — vector thuần, hybrid, rerank, agentic — chỉ thêm một
adapter là so ngang được với chatbot (chat-service, gọi qua HTTP/SSE như hộp đen) trên
**cùng bộ đề, cùng cách chấm**. Không có bước này thì mỗi hệ đo bằng thước riêng và mọi
so sánh đều vô nghĩa. Adapter có `stateful = True` (chatbot) còn nhận thêm `thread` để
nhiều lượt hỏi dùng chung một cuộc trò chuyện. Adapter có `duoc_toi_uu = True` là hệ được
tối ưu: kết quả `holdout` của nó bị giấu id (mặc định False).

Adapter `no_retrieval` là quan trọng nhất và hay bị bỏ qua nhất: nó hỏi thẳng LLM, không
đưa tài liệu nào. Nếu chatbot chỉ hơn nó vài điểm thì công sức dựng graph gần như không
đóng góp gì — đó là phép **ablation** cơ bản mà thiếu nó ta không biết mình đang đo cái
gì.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Protocol

import httpx

TIMEOUT = 120.0


def che_bi_mat(s: str) -> str:
    """Che khoá API trong chuỗi lỗi trước khi lưu vào file kết quả (được commit) hay in.

    SDK có thể chèn URL kèm `?key=…` vào thông báo lỗi; khoá Google có dạng `AIza…`.
    """
    s = re.sub(r"(?i)(\b[\w-]*key=)[^&\s'\"]+", r"\1***", s)
    return re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "AIza***", s)


@dataclass
class Answer:
    """Kết quả một lượt hỏi, đã tách khỏi mọi chi tiết vận chuyển."""
    text: str
    latency_ms: int
    debug: dict[str, Any] = field(default_factory=dict)
    # File nguồn hệ đã dùng, đường dẫn tương đối gốc corpus, đúng định dạng
    # trường `source` của questions.yaml. Hệ không có nguồn để dẫn thì để [] —
    # cột grounded của nó bằng 0 theo cấu tạo, và với no_retrieval thì 0 là
    # đúng nghĩa đen. chatbot đọc nguồn từ trường `sources` của sự kiện `citation`
    # (đã chuẩn hoá bằng `chuan_hoa_nguon`); chat-service chưa phát trường này thì [].
    sources: list[str] = field(default_factory=list)


class Adapter(Protocol):
    """Hợp đồng mà mọi hệ thống cần đo phải thoả."""

    name: str
    stateful: bool

    async def ask(self, client: httpx.AsyncClient, qid: str, question: str) -> Answer: ...


# ─────────────────────────────────────────────────────────────────────────────
# 1. Chatbot — chat-service hiện tại, gọi qua HTTP/SSE như hộp đen
# ─────────────────────────────────────────────────────────────────────────────

CORPUS_MOUNT = "/app/corpus/"  # điểm mount corpus trong container (docker-compose.yml)


def chuan_hoa_nguon(raw: Any) -> list[str]:
    """Đưa danh sách nguồn chat-service trả về về dạng trường `source` của questions.yaml.

    Không phải list → []; chỉ giữ phần tử `str` khác rỗng; bỏ tiền tố `./` và
    `/app/corpus/`; khử trùng lặp, giữ thứ tự.
    """
    if not isinstance(raw, list):
        return []
    ra: list[str] = []
    for x in raw:
        if not isinstance(x, str) or not x:
            continue
        if x.startswith("./"):
            x = x[2:]
        if x.startswith(CORPUS_MOUNT):
            x = x[len(CORPUS_MOUNT):]
        if x:
            ra.append(x)
    return list(dict.fromkeys(ra))


def noi_lich_su(history: list[tuple[str, str]], question: str) -> str:
    """Nối các lượt hỏi-đáp trước vào câu hỏi cho hệ không có bộ nhớ hội thoại.

    `history` rỗng thì trả nguyên `question`.
    """
    if not history:
        return question
    dong = ["Các lượt hỏi-đáp trước trong cùng cuộc trò chuyện:"]
    for hoi, dap in history:
        dong += [f"Người dùng: {hoi}", f"Trợ lý: {dap}"]
    dong.append(f"Câu hỏi hiện tại: {question}")
    return "\n".join(dong)


class ChatServiceAdapter:
    """Gọi `chat-service` qua SSE và gom token thành câu trả lời."""

    name = "chatbot"
    stateful = True
    # Hệ được tối ưu: runner giấu id từng câu `holdout` của nó, chỉ đo nó trên đề đã đóng
    # băng, và không đưa bài làm của nó vào hiệu chuẩn giám khảo. Adapter mới của chính
    # sản phẩm (tên khác) phải khai thuộc tính này — đừng dựa vào tên "chatbot".
    duoc_toi_uu = True

    def __init__(self, url: str | None = None) -> None:
        # Cổng lấy từ CÙNG biến môi trường mà compose dùng
        # (`${CHAT_SERVICE_PORT:-8002}`), không hardcode. Hardcode ở đây đã sai thật:
        # adapter ghi 8012 trong khi compose xuất bản 8002, nên cả lượt bench không
        # kết nối được câu nào và chấm ra 0,0% — xem `assert_reachable`.
        port = os.environ.get("CHAT_SERVICE_PORT", "8002")
        self.url = url or f"http://localhost:{port}/api/kg/chat"

    async def ask(self, client: httpx.AsyncClient, qid: str, question: str,
                  thread: str | None = None) -> Answer:
        """Hỏi một câu; mặc định mỗi câu một `thread_id` riêng.

        Dùng chung thread thì `condense_question` viết lại câu hỏi theo lịch sử câu
        trước, và điểm số phụ thuộc thứ tự câu trong bộ đề — nên chỉ các lượt của cùng
        một chuỗi hội thoại mới chung `thread`. `run_bench.chay_de` truyền thread cho mọi
        câu: `bench-<id chuỗi hoặc id câu>-<giây thực lúc bắt đầu lượt đo>`.
        """
        t0 = time.perf_counter()
        parts: list[str] = []
        cypher = ""
        sources: list[str] = []
        loi: str | None = None
        try:
            # time.time() chứ không phải perf_counter (tính từ lúc boot): chat-service nhớ
            # thread bằng MongoDB bền qua các lượt, trùng thread thì condense_question viết
            # lại câu hỏi theo lịch sử của lượt trước.
            payload = {"thread_id": thread or f"bench-{qid}-{int(time.time())}",
                       "question": question}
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
                        sources = chuan_hoa_nguon(ev.get("sources"))
                    elif kind == "error":
                        # Lỗi giữa dòng: câu trả lời là LỖI, không phải "token dở + lỗi"
                        # — nối vào sau token thì chuỗi không bắt đầu bằng __ERROR__,
                        # lọt qua mọi chỗ nhận diện lỗi và bị chấm như bài làm.
                        loi = f"__ERROR__ {che_bi_mat(str(ev.get('message', '')))}"
                        break
                    elif kind == "done":
                        break
            text = loi if loi is not None else "".join(parts)
        except Exception as e:  # noqa: BLE001 — một câu hỏng không được làm hỏng cả lượt
            text = f"__ERROR__ {type(e).__name__}: {che_bi_mat(str(e))}"
        debug: dict[str, Any] = {"cypher": cypher}
        if text.startswith("__ERROR__") and parts:
            debug["partial"] = "".join(parts)
        return Answer(text, int((time.perf_counter() - t0) * 1000), debug, sources)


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
    stateful = False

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
            # Như các adapter khác: có trần thời gian (client google có thể chờ vô hạn) và
            # thử lại khi 429; content_text bóc chữ khỏi list block thay vì repr của list.
            r = await ainvoke_retry(self._llm, prompt)
            text = content_text(r.content)
        except Exception as e:  # noqa: BLE001
            text = f"__ERROR__ {type(e).__name__}: {che_bi_mat(str(e))}"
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


async def ainvoke_retry(llm: Any, prompt: str, lan_toi_da: int = 4, cho_giay: float = 20.0,
                        timeout_giay: float = 120.0) -> Any:
    """Gọi LLM có trần thời gian; gặp 429 thì chờ rồi thử lại — lỗi khác ném ngay.

    Mỗi lượt long_context nặng ~100k token nên trần token-mỗi-phút của gemini dính
    thường xuyên khi hỏi 72 câu liên tiếp; 429 ở đây là "chờ một chút", không phải
    "câu này hỏng". Chờ tăng dần: cho_giay × (1, 2, 3, ...).

    `timeout_giay` là bắt buộc phải có: client google có thể chờ vô hạn — một lượt
    EXP-006 đã treo 6h38m với 1,2s CPU vì đúng một request không bao giờ trả lời.
    Quá hạn ném TimeoutError (không retry — treo không phải 429).
    """
    import asyncio
    for lan in range(lan_toi_da):
        try:
            return await asyncio.wait_for(llm.ainvoke(prompt), timeout=timeout_giay)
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
    stateful = False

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
            text = f"__ERROR__ {type(e).__name__}: {che_bi_mat(str(e))}"
        return Answer(text, int((time.perf_counter() - t0) * 1000))


# ─────────────────────────────────────────────────────────────────────────────
# 4. Vector RAG — top-k mẩu theo độ giống, tự chứa trong bench. MỐC ĐỐI CHỨNG.
# ─────────────────────────────────────────────────────────────────────────────

def chunk_corpus(root: Path, max_tu: int = 350) -> list[tuple[str, str]]:
    """Cắt corpus thành mẩu ~max_tu từ, không chồng lấp, mỗi mẩu thuộc đúng một file.

    Cắt theo ranh giới đoạn văn (dòng trống) — gom đoạn cho tới khi vượt giới hạn
    thì chốt mẩu. Kích thước theo vai trò "đơn vị tìm kiếm" của spec ingest-02
    (300–400 từ): mẩu dài làm embedding loãng và prompt nhiễu.

    Returns:
        Danh sách (đường dẫn tương đối, văn bản mẩu), thứ tự ổn định theo file.

    Raises:
        SystemExit: Thư mục không có file .md nào — corpus trỏ sai chỗ.
    """
    files = sorted(root.rglob("*.md"))
    if not files:
        raise SystemExit(f"Corpus tại {root} không có file .md nào — kiểm CORPUS_PATH.")
    chunks: list[tuple[str, str]] = []
    for f in files:
        rel = str(f.relative_to(root))
        gom: list[str] = []
        so_tu = 0
        for doan in f.read_text(encoding="utf-8").split("\n\n"):
            if not doan.strip():
                continue
            # Đoạn đơn lẻ quá khổ (code block, bảng dài) tự cắt theo từ — không thì
            # một đoạn 800 từ thành nguyên một mẩu, embedding loãng đúng cái spec
            # ingest-02 cảnh báo.
            tu = doan.split()
            manh = ([doan] if len(tu) <= max_tu else
                    [" ".join(tu[i:i + max_tu]) for i in range(0, len(tu), max_tu)])
            for phan in manh:
                gom.append(phan)
                so_tu += len(phan.split())
                if so_tu >= max_tu:
                    chunks.append((rel, "\n\n".join(gom)))
                    gom, so_tu = [], 0
        if gom:
            chunks.append((rel, "\n\n".join(gom)))
    return chunks


def _retry_429(fn: Callable[[], Any], lan_toi_da: int = 4, cho_giay: float = 20.0) -> Any:
    """Bản sync của `ainvoke_retry`: 429 thì chờ tăng dần rồi thử lại, lỗi khác ném ngay."""
    for lan in range(lan_toi_da):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 — chỉ nuốt 429
            chuoi = str(e)
            if "429" not in chuoi and "RESOURCE_EXHAUSTED" not in chuoi:
                raise
            if lan == lan_toi_da - 1:
                raise
            time.sleep(cho_giay * (lan + 1))
    raise RuntimeError("không tới được đây")


def embed_lo(embedder: Any, texts: list[str], kich_lo: int = 20, cho_giay: float = 20.0) -> list[list[float]]:
    """Embed theo lô nhỏ, chờ-thử-lại khi 429.

    Gửi 145 mẩu dồn một lượt đã dính trần request-mỗi-phút thật (thử khói EXP-006);
    lô nhỏ + retry biến 429 thành "chờ một chút" thay vì hỏng cả chỉ mục.
    """
    vecs: list[list[float]] = []
    for i in range(0, len(texts), kich_lo):
        lo = texts[i:i + kich_lo]
        vecs.extend(_retry_429(lambda lo=lo: embedder.embed_documents(lo), cho_giay=cho_giay))
    return vecs


def top_k(qvec: list[float], vecs: list[list[float]], k: int) -> list[int]:
    """Chỉ số k vector giống qvec nhất, theo cosine giảm dần."""
    import numpy as np
    m = np.asarray(vecs, dtype=float)
    q = np.asarray(qvec, dtype=float)
    sim = (m @ q) / (np.linalg.norm(m, axis=1) * np.linalg.norm(q) + 1e-12)
    return [int(i) for i in np.argsort(-sim)[:k]]


def build_rag_prompt(manh: list[tuple[str, str]], question: str) -> str:
    """Prompt cho vector RAG: các trích đoạn kèm file nguồn + chỉ dẫn từ chối + câu hỏi."""
    khoi = "\n\n".join(f"### FILE: {rel}\n\n{text}" for rel, text in manh)
    return (
        "Dưới đây là các trích đoạn liên quan từ tài liệu khoá học. Chỉ trả lời dựa "
        "trên các trích đoạn này; nếu chúng không chứa thông tin để trả lời, hãy nói "
        "rõ là không tìm thấy thông tin.\n\n"
        f"{khoi}\n\n"
        f"Câu hỏi: {question}"
    )


class VectorRagAdapter:
    """RAG vector thuần: top-k mẩu theo độ giống, không dùng graph.

    Tài liệu Microsoft GraphRAG gọi đây là *basic search* và dùng nó làm mốc đối
    chứng. Bản này TỰ CHỨA trong bench (embed corpus trong bộ nhớ, không cần
    Qdrant) — nó đo KIẾN TRÚC vector-thuần với tới đâu so với trần long-context,
    trước khi bỏ công xây kho vector thật theo spec ingest-02.

    Khác no_retrieval/long_context, adapter này TRẢ NGUỒN: `sources` là các file
    của mẩu được lấy — cột grounded lần đầu đo được trên hệ thật.
    """

    name = "vector"
    stateful = False

    def __init__(self, model: str | None = None, corpus_root: Path | None = None,
                 k: int = 10, embedder: Any | None = None, llm: Any | None = None) -> None:
        # k=10 thay vì 5: EXP-007 mức A đo được top-5 chỉ phủ 90,4% chuỗi đáp án
        # (cross_doc 62,5%), còn top-10 phủ 100% — câu cần sâu nhất ở hạng 9.
        root = corpus_root or (Path(os.environ["CORPUS_PATH"]) if os.environ.get("CORPUS_PATH") else None)
        if root is None:
            raise SystemExit("Adapter vector cần CORPUS_PATH để đọc corpus "
                             "(set -a && source .env && set +a).")
        self._chunks = chunk_corpus(root)
        self._k = k
        if embedder is None:
            from langchain_google_genai import GoogleGenerativeAIEmbeddings  # nhập muộn
            embedder = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")
        self._embedder = embedder
        if llm is None:
            from langchain.chat_models import init_chat_model  # nhập muộn
            llm = init_chat_model(model or "google_genai:gemini-3.5-flash-lite", temperature=0.0)
        self._llm = llm
        self._vecs: list[list[float]] | None = None  # embed lười: lần ask đầu tiên

    async def _bao_dam_chi_muc(self) -> None:
        """Embed toàn bộ mẩu một lần, theo lô — embedding tính vào hạn mức request."""
        if self._vecs is None:
            import asyncio
            # wait_for vì client google có thể chờ vô hạn (bài học lượt treo 6h38m);
            # thread nền không hủy được nhưng lượt đo thoát ra được với lỗi rõ ràng.
            self._vecs = await asyncio.wait_for(
                asyncio.to_thread(embed_lo, self._embedder, [t for _, t in self._chunks]),
                timeout=900.0)

    async def ask(self, client: httpx.AsyncClient, qid: str, question: str) -> Answer:
        import asyncio
        t0 = time.perf_counter()
        try:
            await self._bao_dam_chi_muc()
            qvec = await asyncio.wait_for(
                asyncio.to_thread(_retry_429, lambda: self._embedder.embed_query(question)),
                timeout=180.0)
            chon = [self._chunks[i] for i in top_k(qvec, self._vecs, self._k)]
            r = await ainvoke_retry(self._llm, build_rag_prompt(chon, question))
            text = content_text(r.content)
        except Exception as e:  # noqa: BLE001
            return Answer(f"__ERROR__ {type(e).__name__}: {che_bi_mat(str(e))}",
                          int((time.perf_counter() - t0) * 1000))
        # dict.fromkeys: khử trùng lặp mà giữ thứ tự độ giống
        sources = list(dict.fromkeys(rel for rel, _ in chon))
        return Answer(text, int((time.perf_counter() - t0) * 1000), {}, sources)


REGISTRY: dict[str, Callable[[], Adapter]] = {
    "chatbot": ChatServiceAdapter,
    "graphrag": ChatServiceAdapter,  # bí danh cũ của `chatbot` (mặc định của run_bench.py)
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
