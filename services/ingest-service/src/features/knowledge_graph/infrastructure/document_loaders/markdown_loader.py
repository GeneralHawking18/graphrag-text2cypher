"""Tải và băm tài liệu Markdown bằng LangChain splitters."""
import os
from typing import List
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from src.features.knowledge_graph.domain.entities.graph_entity import DocumentChunk
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.core.logging import logger

class LocalMarkdownLoader(IDocumentLoader):
    """Implementation của IDocumentLoader sử dụng LangChain 1.x splitters chuyên dụng cho Markdown."""

    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 100) -> None:
        """Khởi tạo hai tầng splitter.

        Args:
            chunk_size (int): Số ký tự tối đa mỗi chunk sau khi sub-split.
            chunk_overlap (int): Số ký tự chồng lấp giữa hai chunk liền kề, giúp câu
                bị cắt ngang vẫn còn ngữ cảnh ở chunk sau.
        """
        self.headers_to_split_on = [
            ("#", "Header 1"),
            ("##", "Header 2"),
            ("###", "Header 3"),
        ]
        self.markdown_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=self.headers_to_split_on,
            strip_headers=False
        )
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap
        )

    async def load_and_split(self, source_path: str) -> List[DocumentChunk]:
        """Tải mọi file `.md` từ đường dẫn và băm nhỏ.

        Băm hai tầng: trước theo Markdown header để giữ ngữ cảnh mục, sau đó sub-split
        các đoạn còn quá dài. File đọc lỗi được log và bỏ qua, không làm dừng cả lượt.

        Args:
            source_path (str): Đường dẫn file đơn hoặc thư mục.

        Returns:
            List[DocumentChunk]: Các chunk kèm metadata, có thêm `source_file`. Rỗng
                nếu không tìm thấy file `.md` nào.
        """
        chunks: List[DocumentChunk] = []

        files_to_process = []
        if os.path.isfile(source_path):
            files_to_process.append(source_path)
        elif os.path.isdir(source_path):
            for root, _, files in os.walk(source_path):
                for file in files:
                    if file.endswith(".md"):
                        files_to_process.append(os.path.join(root, file))

        logger.info(f"[DocumentLoader] Tìm thấy {len(files_to_process)} file markdown để xử lý từ: {source_path}")

        for file_path in files_to_process:
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()

                # Bước 1: Split theo Markdown Headers (LangChain 1.x)
                header_splits = self.markdown_splitter.split_text(content)

                # Bước 2: Sub-split các đoạn quá dài bằng RecursiveCharacterTextSplitter
                final_splits = self.text_splitter.split_documents(header_splits)

                for doc in final_splits:
                    metadata = doc.metadata.copy()
                    metadata["source_file"] = file_path
                    chunks.append(DocumentChunk(content=doc.page_content, metadata=metadata))

            except Exception as e:
                logger.error(f"[DocumentLoader] Lỗi khi đọc file {file_path}: {e}")

        logger.info(f"[DocumentLoader] Đã tạo tổng cộng {len(chunks)} document chunks.")
        return chunks
