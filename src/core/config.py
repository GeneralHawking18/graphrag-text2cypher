"""Cấu hình ứng dụng — đọc từ .env qua pydantic-settings."""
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
    LLM_MODEL: str = "gemini-1.5-pro"

    LOG_LEVEL: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = AppSettings()
