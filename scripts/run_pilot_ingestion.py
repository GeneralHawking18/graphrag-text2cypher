import asyncio
import os
import sys
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsCommand, IngestDocumentsUseCase
from src.core.logging import logger

async def main():
    # Thư mục Pilot Run mặc định: Chapter 07 (Reproducibility) hoặc Chapter 03 (Model)
    default_path = "~/workspaces/study/mlops/docs/course/07-reproducibility"
    
    target_path = sys.argv[1] if len(sys.argv) > 1 else default_path
    
    logger.info(f"=== BẮT ĐẦU CHẠY PILOT INGESTION (GIAI ĐOẠN 1) ===")
    logger.info(f"Mục tiêu: {target_path}")

    if not os.path.exists(target_path):
        logger.error(f"Thư mục không tồn tại: {target_path}")
        return

    use_case = IngestDocumentsUseCase()
    result = await use_case.execute(IngestDocumentsCommand(source_path=target_path))

    logger.info(f"=== KẾT QUẢ TRIỂN KHAI PILOT RUN ===")
    logger.info(f"Source: {result['source_path']}")
    logger.info(f"Tổng số Nodes trích xuất được: {result['nodes_count']}")
    logger.info(f"Tổng số Edges trích xuất được: {result['edges_count']}")
    logger.info(f"Trạng thái: {result['status']}")

if __name__ == "__main__":
    asyncio.run(main())
