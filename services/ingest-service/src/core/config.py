"""Cấu hình ứng dụng — đọc từ .env qua pydantic-settings."""
import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Tất cả biến môi trường được validate tự động khi khởi động.
    """
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USERNAME: str = "neo4j"
    NEO4J_PASSWORD: str = "password123"
    MONGODB_URI: str = "mongodb://localhost:27017"

    # Provider: Gemini
    GOOGLE_API_KEY: str = ""
    LLM_MODEL: str = "google_genai:gemini-3.5-flash-lite"

    LOG_LEVEL: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = AppSettings()

# `init_chat_model` / `ChatGoogleGenerativeAI` đọc API key trực tiếp từ
# `os.environ["GOOGLE_API_KEY"]` (không nhận qua pydantic-settings). Khi chạy trong
# Docker, biến này đã có sẵn trong environment thật của container (docker-compose
# truyền vào) — trường hợp đó KHÔNG được ghi đè bằng giá trị rỗng từ settings. Khi
# chạy local (uvicorn trực tiếp), biến chỉ tồn tại trong `.env` nên cần đẩy nó vào
# `os.environ` một lần ở đây, trước khi bất kỳ chat model nào được khởi tạo.
if settings.GOOGLE_API_KEY and not os.environ.get("GOOGLE_API_KEY"):
    os.environ["GOOGLE_API_KEY"] = settings.GOOGLE_API_KEY
