"""Test bước gộp đoạn nhỏ — phần quyết định số lượt gọi LLM và chất lượng đồ thị."""
import textwrap

import pytest

from src.features.knowledge_graph.infrastructure.document_loaders.markdown_loader import (
    LocalMarkdownLoader,
)


def _loader(**kw) -> LocalMarkdownLoader:
    defaults = {"chunk_size": 100, "chunk_overlap": 0, "chunk_min_size": 40}
    return LocalMarkdownLoader(**{**defaults, **kw})


class FakeDoc:
    """Đủ giống `langchain_core.documents.Document` cho `_merge_small`."""

    def __init__(self, text: str, meta=None):
        self.page_content = text
        self.metadata = meta or {}


def _texts(docs) -> list:
    return [d.page_content for d in docs]


def test_merge_combines_adjacent_chunks_until_the_floor_is_reached():
    """Không có bước này, cắt theo header sinh ra chunk vài chục ký tự.

    Đo thật trên tài liệu thật: bộ course có 9% chunk dưới 300 ký tự (nhỏ nhất 35),
    bộ docs văn xuôi 12% (nhỏ nhất 78). Mỗi chunk đó tốn trọn một lượt gọi LLM mà
    gần như không mang thông tin, và mọi quan hệ nó tham gia đều vô hình vì LLM
    không thấy hai đầu quan hệ cùng lúc.
    """
    docs = [FakeDoc("a" * 10), FakeDoc("b" * 10), FakeDoc("c" * 10), FakeDoc("d" * 10)]

    merged = _loader()._merge_small(docs)

    assert len(merged) == 1
    assert len(merged[0].page_content) >= 40


def test_merge_never_exceeds_the_ceiling():
    """Sàn không được phép đẩy chunk vượt trần — trần là giới hạn ngữ cảnh cho LLM."""
    docs = [FakeDoc("a" * 30), FakeDoc("b" * 30), FakeDoc("c" * 30), FakeDoc("d" * 30)]

    merged = _loader(chunk_size=70, chunk_min_size=60)._merge_small(docs)

    assert all(len(d.page_content) <= 70 for d in merged)


def test_merge_leaves_large_chunks_untouched():
    """Tài liệu có mục lớn thì bước gộp không được can thiệp gì."""
    docs = [FakeDoc("a" * 90), FakeDoc("b" * 95)]

    merged = _loader()._merge_small(docs)

    assert _texts(merged) == ["a" * 90, "b" * 95]


def test_merge_folds_a_small_trailing_chunk_into_the_previous_one():
    """Đoạn cuối file hay bị lẻ ra một mẩu vụn; nó phải được nhập vào đoạn trước."""
    docs = [FakeDoc("a" * 45), FakeDoc("b" * 5)]

    merged = _loader(chunk_size=100, chunk_min_size=40)._merge_small(docs)

    assert len(merged) == 1
    assert merged[0].page_content.endswith("b" * 5)


def test_merge_keeps_metadata_of_the_first_chunk_in_a_group():
    """Metadata lấy từ đoạn đầu nhóm. Không mất tiêu đề vì `strip_headers=False` giữ
    tiêu đề trong nội dung."""
    docs = [FakeDoc("a" * 10, {"Header 1": "Mục A"}), FakeDoc("b" * 10, {"Header 1": "Mục B"})]

    merged = _loader()._merge_small(docs)

    assert merged[0].metadata == {"Header 1": "Mục A"}


def test_merge_handles_empty_input():
    assert _loader()._merge_small([]) == []


@pytest.mark.asyncio
async def test_small_document_is_not_split_at_all(tmp_path):
    """Một tài liệu nhỏ phải ra ĐÚNG một chunk.

    Cấu hình cũ (trần 1000) cắt một file 1KB thành 2 chunk, và đó chính là cơ chế làm
    mất quan hệ `TensorFlow Serving USED_FOR Model Serving`: hai đầu của quan hệ nằm ở
    hai chunk khác nhau nên LLM không bao giờ thấy chúng cùng lúc.
    """
    doc = tmp_path / "small.md"
    doc.write_text(
        textwrap.dedent(
            """\
            # Model Serving

            Model serving là quá trình đưa mô hình đã huấn luyện vào ứng dụng.

            ## TensorFlow Serving

            TensorFlow Serving do Google tạo ra để triển khai mô hình.
            """
        ),
        encoding="utf-8",
    )

    chunks = await LocalMarkdownLoader().load_and_split(str(doc))

    assert len(chunks) == 1
    assert "TensorFlow Serving" in chunks[0].content
    assert "Model serving" in chunks[0].content
    assert chunks[0].metadata["source_file"] == str(doc)


@pytest.mark.asyncio
async def test_merge_never_crosses_file_boundaries(tmp_path):
    """Hai file là hai ngữ cảnh khác nhau, và `source_file` phải giữ đúng một giá trị
    cho mỗi chunk — gộp vắt qua file sẽ gán xuất xứ sai."""
    (tmp_path / "a.md").write_text("# A\n\nngắn.\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# B\n\ncũng ngắn.\n", encoding="utf-8")

    chunks = await LocalMarkdownLoader().load_and_split(str(tmp_path))

    assert len(chunks) == 2
    sources = {c.metadata["source_file"] for c in chunks}
    assert sources == {str(tmp_path / "a.md"), str(tmp_path / "b.md")}
    for c in chunks:
        expected = "A" if c.metadata["source_file"].endswith("a.md") else "B"
        assert expected in c.content
