"""Nạp toàn bộ tài liệu trong một thư mục gốc (batch run).

Cách dùng:
    uv run python -m scripts.run_batch_ingestion <đường_dẫn_gốc>
"""
import asyncio
import os
import sys

from src.core.logging import logger
from src.features.knowledge_graph.application.use_cases.ingest_documents import (
    IngestDocumentsCommand,
)
from src.features.knowledge_graph.presentation.di_container import KGContainer


async def main(course_root: str) -> int:
    """Nạp toàn bộ tài liệu dưới `course_root`.

    Args:
        course_root (str): Thư mục gốc chứa tài liệu.

    Returns:
        int: Exit code — 0 nếu thành công, 1 nếu thư mục không tồn tại.
    """
    if not os.path.isdir(course_root):
        logger.error(f"Thư mục không tồn tại: {course_root}")
        return 1

    logger.info(f"=== BẮT ĐẦU BATCH INGESTION: {course_root} ===")

    container = KGContainer()
    use_case = container.ingest_use_case()
    result = await use_case.execute(IngestDocumentsCommand(source_path=course_root))

    logger.info(f"=== HOÀN THÀNH BATCH INGESTION ===")
    logger.info(f"Nodes: {result.nodes_count}")
    logger.info(f"Edges: {result.edges_count}")
    logger.info(f"Chunk lỗi: {result.failed_chunks}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Sử dụng: uv run python -m scripts.run_batch_ingestion <đường_dẫn_gốc>")
        sys.exit(1)
    sys.exit(asyncio.run(main(sys.argv[1])))
