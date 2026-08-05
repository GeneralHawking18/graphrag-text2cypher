"""Tải và băm tài liệu Markdown bằng LangChain splitters."""
import os
from typing import List, Optional
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from src.features.knowledge_graph.domain.entities.graph_entity import DocumentChunk
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.core.config import settings
from src.core.logging import logger

class LocalMarkdownLoader(IDocumentLoader):
    """Implementation của IDocumentLoader sử dụng LangChain 1.x splitters chuyên dụng cho Markdown."""

    def __init__(
        self,
        chunk_size: int = settings.CHUNK_SIZE,
        chunk_overlap: int = settings.CHUNK_OVERLAP,
        chunk_min_size: int = settings.CHUNK_MIN_SIZE,
    ) -> None:
        """Khởi tạo hai tầng splitter.

        Args:
            chunk_size (int): Số ký tự tối đa mỗi chunk sau khi sub-split. Mỗi chunk là
                MỘT lượt gọi LLM, nên tham số này quyết định cả thời gian nạp lẫn chất
                lượng: chunk nhỏ thì quan hệ vắt qua hai đoạn bị mất vì LLM không thấy
                hai đầu cùng lúc (đã đo: `TensorFlow Serving USED_FOR Model Serving` bị
                mất đúng vì lý do này). Mặc định lấy từ `settings`.
            chunk_overlap (int): Số ký tự chồng lấp giữa hai chunk liền kề, giúp câu
                bị cắt ngang vẫn còn ngữ cảnh ở chunk sau.
            chunk_min_size (int): SÀN kích thước. Các đoạn liền kề nhỏ hơn ngưỡng này
                được gộp lại. Xem `_merge_small` để biết vì sao đây là cách tổng quát
                thay cho việc bỏ bớt cấp header.
        """
        self.chunk_size = chunk_size
        self.chunk_min_size = chunk_min_size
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

                # Bước 3: Gộp các đoạn quá nhỏ. Gộp TRONG TỪNG FILE, không bao giờ
                # vắt qua hai file — hai file khác nhau là hai ngữ cảnh khác nhau, và
                # `source_file` phải giữ đúng một giá trị cho mỗi chunk.
                for doc in self._merge_small(final_splits):
                    metadata = doc.metadata.copy()
                    metadata["source_file"] = file_path
                    chunks.append(DocumentChunk(content=doc.page_content, metadata=metadata))

            except Exception as e:
                logger.error(f"[DocumentLoader] Lỗi khi đọc file {file_path}: {e}")

        logger.info(f"[DocumentLoader] Đã tạo tổng cộng {len(chunks)} document chunks.")
        return chunks

    def _merge_small(self, docs: List[Document]) -> List[Document]:
        """Gộp các đoạn liền kề cho tới khi đạt `chunk_min_size`, không vượt `chunk_size`.

        Vì sao cần bước này, và vì sao nó là cách TỔNG QUÁT:

        Cắt theo header cho ra đoạn có kích thước phụ thuộc hoàn toàn vào hình dạng tài
        liệu. Đo thật, không có bước gộp: bộ course cho 9% chunk dưới 300 ký tự, nhỏ
        nhất 35; bộ docs văn xuôi cho 12%, nhỏ nhất 78. Mỗi chunk như vậy tốn trọn một
        lượt gọi LLM mà gần như không có thông tin, và mọi quan hệ nó tham gia đều vô
        hình vì LLM không thấy hai đầu cùng lúc.

        Cách chữa sai là bỏ bớt cấp header — nó tinh chỉnh cho một bộ tài liệu và phá
        cấu trúc của mọi bộ khác. Đo đối chứng trên ba hình dạng tài liệu:

            bộ course:  bỏ `###` -> 137 chunk, nhỏ nhất  52, 3% vụn
                        sàn 1500 -> 115 chunk, nhỏ nhất 607, 0% vụn
            bộ docs:    bỏ `###` -> 130 chunk, nhỏ nhất 118, 4% vụn
                        sàn 1500 -> 115 chunk, nhỏ nhất 296, 1% vụn

        Sàn thắng trên cả hai, và giữ nguyên cấu trúc header. Nó chỉ can thiệp đúng chỗ
        đoạn quá nhỏ, nên tài liệu có mục lớn thì không bị ảnh hưởng gì.

        Metadata lấy từ đoạn ĐẦU của nhóm được gộp. Không mất thông tin tiêu đề, vì
        `strip_headers=False` nên tiêu đề vẫn nằm trong nội dung.

        Args:
            docs (List[Document]): Các đoạn của MỘT file, theo đúng thứ tự trong file.

        Returns:
            List[Document]: Các đoạn sau khi gộp.
        """
        merged: List[Document] = []
        buffer: Optional[Document] = None

        for doc in docs:
            if buffer is None:
                buffer = doc
                continue
            fits = len(buffer.page_content) + len(doc.page_content) + 1 <= self.chunk_size
            if len(buffer.page_content) < self.chunk_min_size and fits:
                buffer = Document(
                    page_content=f"{buffer.page_content}\n{doc.page_content}",
                    metadata=buffer.metadata,
                )
            else:
                merged.append(buffer)
                buffer = doc

        if buffer is not None:
            # Đoạn cuối file còn nhỏ thì nhập vào đoạn trước nếu còn chỗ, để không để
            # lại một chunk vụn ở cuối mỗi file.
            tail_fits = (
                merged
                and len(buffer.page_content) < self.chunk_min_size
                and len(merged[-1].page_content) + len(buffer.page_content) + 1 <= self.chunk_size
            )
            if tail_fits:
                merged[-1] = Document(
                    page_content=f"{merged[-1].page_content}\n{buffer.page_content}",
                    metadata=merged[-1].metadata,
                )
            else:
                merged.append(buffer)

        return merged
