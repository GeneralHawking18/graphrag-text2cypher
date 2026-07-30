import asyncio
import sys
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsCommand, IngestDocumentsUseCase
from src.core.logging import logger

async def main():
    course_root = "~/workspaces/study/mlops/docs/course"
    
    logger.info(f"=== BẮT ĐẦU BATCH INGESTION TOÀN BỘ KHÓA HỌC MLOPS (GIAI ĐOẠN 2) ===")
    logger.info(f"Đường dẫn khóa học: {course_root}")

    use_case = IngestDocumentsUseCase()
    result = await use_case.execute(IngestDocumentsCommand(source_path=course_root))

    logger.info(f"=== HOÀN THÀNH BATCH INGESTION TOÀN BỘ KHÓA HỌC ===")
    logger.info(f"Tổng số Nodes trích xuất được: {result['nodes_count']}")
    logger.info(f"Tổng số Edges trích xuất được: {result['edges_count']}")
    logger.info(f"Trạng thái: {result['status']}")

if __name__ == "__main__":
    asyncio.run(main())
