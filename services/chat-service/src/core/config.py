"""Cấu hình ứng dụng — đọc từ .env qua pydantic-settings."""
import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Biến môi trường được validate tự động khi khởi động.

    Attributes:
        NEO4J_URI (str): Connection string Neo4j (bolt).
        NEO4J_USERNAME (str): Tên đăng nhập Neo4j.
        NEO4J_PASSWORD (str): Mật khẩu Neo4j. KHÔNG có giá trị mặc định — thiếu biến
            này thì app fail ngay lúc boot thay vì lỗi mờ ở query đầu tiên, và không
            có credential nào nằm trong source.
        MONGODB_URI (str): Connection string MongoDB cho checkpoint hội thoại.
        GOOGLE_API_KEY (str): API key Gemini.
        LLM_MODEL (str): Tên model, phải giữ tiền tố `google_genai:`.
        LOG_LEVEL (str): Mức log (INFO, DEBUG, ...).
    """
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USERNAME: str = "neo4j"
    NEO4J_PASSWORD: str
    MONGODB_URI: str = "mongodb://localhost:27017"

    # Provider: Gemini
    GOOGLE_API_KEY: str = ""
    LLM_MODEL: str = "google_genai:gemini-3.5-flash-lite"

    LOG_LEVEL: str = "INFO"

    # `env_file` phân giải theo CWD, và mỗi service được chạy từ thư mục riêng của nó
    # (`cd services/<tên> && uv run ...`). Chỉ khai `.env` thì service nào không có
    # `.env` cục bộ sẽ không đọc được gì — đúng cách mà ingest-service từng fail lúc
    # boot trong khi chat-service chạy được, chỉ vì tình cờ có một `.env` riêng.
    #
    # `.env` ở gốc repo là nguồn chuẩn (xem `.env.example`); `.env` cục bộ đứng sau nên
    # ghi đè được khi cần. Trong Docker thì không file nào tồn tại và biến đến từ
    # `environment:` của compose — đó là hành vi mong muốn.
    model_config = SettingsConfigDict(
        env_file=("../../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = AppSettings()

# `init_chat_model` / `ChatGoogleGenerativeAI` đọc API key trực tiếp từ
# `os.environ["GOOGLE_API_KEY"]` (không nhận qua pydantic-settings). Khi chạy trong
# Docker, biến này đã có sẵn trong environment thật của container (docker-compose
# truyền vào) — trường hợp đó KHÔNG được ghi đè bằng giá trị rỗng từ settings. Khi
# chạy local (uvicorn trực tiếp), biến chỉ tồn tại trong `.env` nên cần đẩy nó vào
# `os.environ` một lần ở đây, trước khi bất kỳ chat model nào được khởi tạo.
if settings.GOOGLE_API_KEY and not os.environ.get("GOOGLE_API_KEY"):
    os.environ["GOOGLE_API_KEY"] = settings.GOOGLE_API_KEY
