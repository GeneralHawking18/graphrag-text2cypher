"""Chạy thử nạp tài liệu cho một thư mục (pilot run).

Cách dùng:
    uv run python -m scripts.run_pilot_ingestion <đường_dẫn>
"""
import asyncio
import os
import sys

from src.core.logging import logger
from src.features.knowledge_graph.application.use_cases.ingest_documents import (
    IngestDocumentsCommand,
)
from src.features.knowledge_graph.presentation.di_container import KGContainer


async def main(target_path: str) -> int:
    """Nạp tài liệu từ `target_path` và in kết quả.

    Args:
        target_path (str): Đường dẫn file hoặc thư mục cần nạp.

    Returns:
        int: Exit code — 0 nếu thành công, 1 nếu đường dẫn không tồn tại.
    """
    if not os.path.exists(target_path):
        logger.error(f"Đường dẫn không tồn tại: {target_path}")
        return 1

    logger.info(f"=== BẮT ĐẦU PILOT INGESTION: {target_path} ===")

    container = KGContainer()
    use_case = container.ingest_use_case()
    result = await use_case.execute(IngestDocumentsCommand(source_path=target_path))

    logger.info(f"Source: {result.source_path}")
    logger.info(f"Nodes: {result.nodes_count}")
    logger.info(f"Edges: {result.edges_count}")
    logger.info(f"Chunk lỗi: {result.failed_chunks}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Sử dụng: uv run python -m scripts.run_pilot_ingestion <đường_dẫn>")
        sys.exit(1)
    sys.exit(asyncio.run(main(sys.argv[1])))
