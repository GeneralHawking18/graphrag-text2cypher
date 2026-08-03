"""Điểm khởi động ứng dụng FastAPI cho chat-service."""
from fastapi import FastAPI
from src.features.knowledge_graph.presentation.di_container import KGContainer
from src.features.knowledge_graph.presentation.controllers import http_kg_controller
from src.core.logging import setup_logging

setup_logging()

app = FastAPI(title="Chat Service", version="1.0.0")

container = KGContainer()
container.wire(modules=[http_kg_controller])
app.container = container

app.include_router(http_kg_controller.router)


@app.get("/")
async def root():
    """Health check đơn giản, xác nhận service đang chạy."""
    return {"message": "Chat Service đang chạy!"}
