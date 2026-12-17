"""So ba cách cho LLM biết về các thực thể đã có trong đồ thị.

Câu hỏi cần trả lời bằng số: bơm danh sách thực thể vào prompt trích xuất thì giúp
(bớt phân mảnh danh tính) hay hại (LLM bịa thực thể không có trong đoạn văn)?

Ba nhánh:
  A  không có sổ tay          — hành vi HEAD hiện tại
  B  sổ tay lọc theo chunk    — chỉ tên xuất hiện dưới dạng chuỗi con trong chunk
  C  sổ tay đầy đủ            — toàn bộ tên trong graph

Chỉ số phân biệt được ba nhánh:
  - `ngoai_van_ban`: số thực thể LLM trả về mà tên KHÔNG xuất hiện trong chunk. Ở nhánh
    B con số này gần 0 theo cấu tạo; ở nhánh C đây chính là chế độ hỏng cần bắt — model
    nhìn thấy `Kubeflow` trong danh sách rồi khẳng định một quan hệ mà đoạn văn không
    hề nói.
  - `khop_so_tay`: số thực thể trùng ĐÚNG tên với sổ tay. Cao là tốt — nghĩa là bớt sinh
    ra biến thể mới của tên đã có.
  - `bien_the_moi`: thực thể có cùng canonical_key với một tên trong sổ tay nhưng viết
    khác. Đây là phân mảnh danh tính, thấp là tốt.
  - `mo_coi`, `ngoai_tu_vung`: hai chỉ số khách quan sẵn có, để nhánh mới không âm thầm
    làm hỏng chất lượng trích xuất.

Chạy:
    GOOGLE_API_KEY=... uv run python bench_gazetteer.py
"""
import asyncio
import os
import re
import sys
import time
from typing import Dict, List, Set

from langchain.chat_models import init_chat_model
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from pydantic import BaseModel, Field

# Import để `src.core.config` đẩy GOOGLE_API_KEY từ `.env` vào `os.environ` — cùng cơ
# chế mà service dùng khi chạy local.
from src.core.config import settings  # noqa: F401

# Mặc định lấy một file của corpus (`CORPUS_PATH`, bỏ trống thì `bench/corpus_v4/`).
_CORPUS = os.environ.get("CORPUS_PATH") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "bench", "corpus_v4"
)
DOC = os.environ.get("BENCH_DOC") or os.path.join(_CORPUS, "03-model", "08-experiment-tracking.md")
MODEL = os.environ.get("BENCH_MODEL", "google_genai:gemini-3.6-flash")
IDS_FILE = os.environ.get("BENCH_IDS", "/tmp/ids.txt")
MAX_CHUNKS = int(os.environ.get("BENCH_MAX_CHUNKS", "4"))

CEILING, FLOOR, OVERLAP = 6000, 1500, 200

VOCAB = {
    "USES", "PART_OF", "BUILT_ON", "PROVIDES", "CREATED_BY", "USED_FOR", "SUPPORTS",
    "REQUIRES", "INTEGRATES_WITH", "ALTERNATIVE_TO", "IS_A", "MEASURES", "PRODUCES",
    "RUNS_ON", "STORES",
}

BASE_PROMPT = """
Bạn là chuyên gia Knowledge Graph. Đọc đoạn văn bản và trích xuất thực thể (nodes) và
quan hệ giữa chúng (edges).

Nguyên tắc:
1. Node id phải chuẩn hoá: Title Case, ưu tiên dạng viết tắt, giữ nguyên cách viết hoa
   riêng của tên sản phẩm (PyTorch, KServe).
2. Node type chọn từ: Technology, Framework, Library, Platform, Tool, Concept, Process,
   Organization, Person, Dataset, Model, Metric, Ecosystem.
3. Edge relation PHẢI chọn từ danh sách đóng: USES, PART_OF, BUILT_ON, PROVIDES,
   CREATED_BY, USED_FOR, SUPPORTS, REQUIRES, INTEGRATES_WITH, ALTERNATIVE_TO, IS_A,
   MEASURES, PRODUCES, RUNS_ON, STORES.
4. Mọi source_id và target_id PHẢI có mặt trong danh sách nodes.
5. CHỈ trích xuất những gì đoạn văn bản thực sự nói. Không suy diễn, không thêm thực thể
   mà đoạn văn không nhắc tới.
""".strip()

GAZETTEER_BLOCK = """

Các thực thể ĐÃ CÓ trong đồ thị. Nếu đoạn văn nói về cùng một thứ, hãy dùng ĐÚNG tên
dưới đây thay vì đặt tên mới. Đây chỉ là danh sách tham chiếu tên gọi — KHÔNG được trích
xuất một thực thể chỉ vì nó có trong danh sách này:
{names}
"""


class PNode(BaseModel):
    id: str = Field(description="Tên thực thể")
    type: str = Field(description="Loại thực thể")
    description: str = Field(default="")


class PEdge(BaseModel):
    source_id: str
    target_id: str
    relation: str
    description: str = Field(default="")


class PGraph(BaseModel):
    nodes: List[PNode] = Field(default_factory=list)
    edges: List[PEdge] = Field(default_factory=list)


def canonical_key(s: str) -> str:
    """Khoá danh tính: hạ chữ thường, bỏ khoảng trắng và dấu nối.

    Giữ `_` khi chuỗi toàn hoa (định danh mã nguồn như MODEL_REGISTRY), theo đúng
    mục 6.1 của spec.
    """
    if "_" in s and s.upper() == s:
        return re.sub(r"[\s\-.]+", "", s).lower()
    return re.sub(r"[\s\-_.]+", "", s).lower()


def make_chunks(text: str) -> List[str]:
    """Băm đúng chiến lược của loader: header -> trần -> gộp tới sàn."""
    md = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("#", "H1"), ("##", "H2"), ("###", "H3")], strip_headers=False
    )
    ts = RecursiveCharacterTextSplitter(chunk_size=CEILING, chunk_overlap=OVERLAP)
    docs = ts.split_documents(md.split_text(text))

    out: List[Document] = []
    buf = None
    for d in docs:
        if buf is None:
            buf = d
            continue
        fits = len(buf.page_content) + len(d.page_content) + 1 <= CEILING
        if len(buf.page_content) < FLOOR and fits:
            buf = Document(page_content=f"{buf.page_content}\n{d.page_content}", metadata=buf.metadata)
        else:
            out.append(buf)
            buf = d
    if buf is not None:
        out.append(buf)
    return [d.page_content for d in out]


def build_chain(names: str):
    """Dựng chain với khối sổ tay đã điền sẵn (chuỗi rỗng = không có sổ tay)."""
    system = BASE_PROMPT + (GAZETTEER_BLOCK.format(names=names) if names else "")
    llm = init_chat_model(MODEL, temperature=0.0)
    prompt = ChatPromptTemplate.from_messages([
        ("system", system),
        ("human", "Hãy trích xuất Knowledge Graph từ đoạn văn bản sau:\n\n{text}"),
    ])
    return prompt | llm.with_structured_output(PGraph)


async def run_arm(label: str, chunks: List[str], gaz: List[str], mode: str) -> Dict[str, float]:
    """Chạy một nhánh trên toàn bộ chunk và trả về các chỉ số.

    Args:
        label: Tên nhánh để in.
        chunks: Các đoạn văn bản.
        gaz: Danh sách tên thực thể đã có trong graph.
        mode: "none" | "filtered" | "full".
    """
    gaz_keys = {canonical_key(g): g for g in gaz}
    t0 = time.perf_counter()
    stats = {
        "nodes": 0, "edges": 0, "ngoai_van_ban": 0, "khop_so_tay": 0,
        "bien_the_moi": 0, "mo_coi": 0, "ngoai_tu_vung": 0, "so_ten_bom": 0,
    }

    for i, chunk in enumerate(chunks):
        low = chunk.lower()
        if mode == "none":
            names = []
        elif mode == "filtered":
            names = [g for g in gaz if g.lower() in low]
        else:
            names = gaz
        stats["so_ten_bom"] += len(names)

        chain = build_chain(", ".join(names))
        try:
            g = await chain.ainvoke({"text": chunk})
        except Exception as e:
            print(f"  [{label}] chunk {i + 1} LỖI: {str(e)[:90]}")
            continue
        if g is None:
            print(f"  [{label}] chunk {i + 1} trả None")
            continue

        declared: Set[str] = set()
        for n in g.nodes:
            stats["nodes"] += 1
            declared.add(n.id)
            if n.id.lower() not in low:
                stats["ngoai_van_ban"] += 1
                # In ra để phán được: tên không khớp chuỗi có thể là LLM BỊA (thấy tên
                # trong sổ tay rồi khẳng định bừa), mà cũng có thể chỉ là chuẩn hoá cách
                # viết. Con số một mình không phân biệt được hai thứ.
                print(f"    [{label}] ngoài văn bản: {n.id!r} ({n.type})"
                      f" — trong sổ tay: {canonical_key(n.id) in gaz_keys}")
            k = canonical_key(n.id)
            if k in gaz_keys:
                if n.id == gaz_keys[k]:
                    stats["khop_so_tay"] += 1
                else:
                    stats["bien_the_moi"] += 1

        for e in g.edges:
            stats["edges"] += 1
            if e.relation not in VOCAB:
                stats["ngoai_tu_vung"] += 1
            if e.source_id not in declared or e.target_id not in declared:
                stats["mo_coi"] += 1

    stats["giay"] = round(time.perf_counter() - t0, 1)
    return stats


async def main() -> None:
    if not os.path.exists(IDS_FILE):
        sys.exit(f"Không thấy file id: {IDS_FILE}")
    gaz = [l.strip() for l in open(IDS_FILE, encoding="utf-8") if l.strip()]
    text = open(DOC, encoding="utf-8").read()
    chunks = make_chunks(text)[:MAX_CHUNKS]

    print(f"Tài liệu : {DOC}")
    print(f"Model    : {MODEL}")
    print(f"Chunk    : {len(chunks)} (mỗi chunk {[len(c) for c in chunks]} ký tự)")
    print(f"Sổ tay   : {len(gaz)} tên\n")

    arms = [("A không sổ tay", "none"), ("B lọc theo chunk", "filtered"), ("C toàn bộ", "full")]
    results = {}
    for label, mode in arms:
        print(f"Đang chạy {label}...")
        results[label] = await run_arm(label, chunks, gaz, mode)

    cols = ["nodes", "edges", "ngoai_van_ban", "khop_so_tay", "bien_the_moi",
            "mo_coi", "ngoai_tu_vung", "so_ten_bom", "giay"]
    print(f"\n{'nhánh':<20}" + "".join(f"{c:>16}" for c in cols))
    for label, _ in arms:
        r = results[label]
        print(f"{label:<20}" + "".join(f"{r[c]:>16}" for c in cols))


if __name__ == "__main__":
    asyncio.run(main())
