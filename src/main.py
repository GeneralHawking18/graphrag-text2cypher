from fastapi import FastAPI
from src.features.knowledge_graph.presentation.di_container import KGContainer
from src.features.knowledge_graph.presentation.controllers import http_kg_controller
from src.core.logging import setup_logging, logger

setup_logging()

app = FastAPI(
    title="MLOps Knowledge Graph Builder API",
    description="Hệ thống trích xuất và hỏi đáp Knowledge Graph cho khóa học MLOps sử dụng LangChain 1.x, LangGraph và Neo4j.",
    version="1.0.0"
)

container = KGContainer()
container.wire(modules=[http_kg_controller])
app.container = container

app.include_router(http_kg_controller.router)

@app.get("/")
async def root():
    return {"message": "Knowledge Graph Builder API đang chạy thành công!"}
