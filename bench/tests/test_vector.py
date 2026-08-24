"""Adapter vector: RAG top-k thuần trong bench — mốc đối chứng của chuỗi kiến trúc.

Vì sao tồn tại: EXP-005 chứng minh trần long-context là 100% — chỉ cần model NHÌN
THẤY đoạn văn chứa đáp án. Vector RAG là cách rẻ nhất đưa đúng vài đoạn về; đo nó
TRƯỚC khi xây kho vector thật (spec ingest-02) để biết kiến trúc này với tới đâu.

Test không gọi API: embedder và LLM đều tiêm giả được.
"""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from adapters import VectorRagAdapter, build_rag_prompt, chunk_corpus, top_k


def _corpus(tmp_path: Path) -> Path:
    (tmp_path / "01-meo").mkdir()
    # Hai đoạn ~400 từ để a.md thành HAI mẩu với max_tu mặc định 350 — cần cho
    # test khử-trùng-lặp nguồn (k=2 lấy cả hai mẩu của cùng một file).
    (tmp_path / "01-meo" / "a.md").write_text(
        "Con mèo thích cá. " * 100 + "\n\n" + "Mèo ngủ nhiều. " * 100, encoding="utf-8")
    (tmp_path / "b.md").write_text("Con chó giữ nhà. " * 30, encoding="utf-8")
    return tmp_path


def test_chunk_corpus_cat_theo_file_va_gioi_han_tu(tmp_path):
    chunks = chunk_corpus(_corpus(tmp_path), max_tu=60)
    # Mỗi mẩu thuộc đúng một file, mang đường dẫn tương đối
    assert all(rel in ("01-meo/a.md", "b.md") for rel, _ in chunks)
    # File dài bị cắt thành nhiều mẩu; không mẩu nào phình quá ~2× giới hạn
    assert sum(1 for rel, _ in chunks if rel == "01-meo/a.md") >= 2
    assert all(len(text.split()) <= 120 for _, text in chunks)
    # Không mất chữ: ghép các mẩu của một file lại phải chứa nội dung gốc
    ghep = " ".join(t for rel, t in chunks if rel == "b.md")
    assert "Con chó giữ nhà." in ghep


def test_chunk_corpus_thu_muc_rong_thi_bao_ro(tmp_path):
    with pytest.raises(SystemExit, match="không có file"):
        chunk_corpus(tmp_path)


def test_top_k_xep_theo_cosine_giam_dan():
    vecs = [[1.0, 0.0], [0.0, 1.0], [0.7, 0.7]]
    assert top_k([1.0, 0.0], vecs, k=2) == [0, 2]
    assert top_k([0.0, 2.0], vecs, k=1) == [1]


def test_build_rag_prompt_chua_manh_cau_hoi_va_chi_dan_tu_choi():
    p = build_rag_prompt([("a.md", "MẨU MỘT"), ("b.md", "MẨU HAI")], "Câu hỏi Z?")
    assert "MẨU MỘT" in p and "MẨU HAI" in p
    assert "a.md" in p and "b.md" in p
    assert "Câu hỏi Z?" in p
    assert "không tìm thấy" in p


class _EmbedderGia:
    """Vector 2 chiều theo chủ đề: chứa 'mèo' → trục 0, còn lại → trục 1."""

    def embed_documents(self, texts):
        return [[1.0, 0.0] if "mèo" in t.lower() else [0.0, 1.0] for t in texts]

    def embed_query(self, text):
        return [1.0, 0.0] if "mèo" in text.lower() else [0.0, 1.0]


class _LlmGia:
    async def ainvoke(self, prompt):
        class _R:
            content = "Mèo thích cá."
        return _R()


def test_adapter_tra_loi_kem_dung_file_nguon(tmp_path):
    a = VectorRagAdapter(corpus_root=_corpus(tmp_path), k=2,
                         embedder=_EmbedderGia(), llm=_LlmGia())
    ans = asyncio.run(a.ask(None, "q1", "Mèo ăn gì?"))
    assert ans.text == "Mèo thích cá."
    # Cột grounded sống: sources là file của các mẩu được lấy, không trùng lặp
    assert ans.sources == ["01-meo/a.md"]


def test_adapter_thieu_corpus_path_thi_fail_som(monkeypatch):
    monkeypatch.delenv("CORPUS_PATH", raising=False)
    with pytest.raises(SystemExit, match="CORPUS_PATH"):
        VectorRagAdapter()
