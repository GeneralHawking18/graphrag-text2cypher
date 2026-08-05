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
        GOOGLE_API_KEY (str): API key Gemini.
        LLM_MODEL (str): Tên model, phải giữ tiền tố `google_genai:`.
        CHUNK_SIZE (int): TRẦN số ký tự mỗi chunk. Mỗi chunk là MỘT lượt gọi LLM.
        CHUNK_MIN_SIZE (int): SÀN số ký tự. Các đoạn liền kề nhỏ hơn ngưỡng này được gộp.
        CHUNK_OVERLAP (int): Số ký tự chồng lấp giữa hai chunk liền kề.
        LOG_LEVEL (str): Mức log (INFO, DEBUG, ...).
    """
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USERNAME: str = "neo4j"
    NEO4J_PASSWORD: str

    # Provider: Gemini
    GOOGLE_API_KEY: str = ""
    # Trích xuất đồ thị cần model mạnh hơn chat. Đo trên tài liệu mẫu với 13 quan hệ
    # tham chiếu: `gemini-3.6-flash` đạt recall cặp 1.00 và 0 cạnh mồ côi, còn
    # `gemini-3.5-flash-lite` chỉ 0,77-0,92. Docker truyền biến `INGEST_LLM_MODEL`;
    # giá trị mặc định này dành cho lúc chạy local bằng `uv run`.
    LLM_MODEL: str = "google_genai:gemini-3.6-flash"

    # Mỗi chunk là một lượt gọi LLM, nên ba con số này quyết định cả thời gian nạp lẫn
    # chất lượng đồ thị:
    #   - chunk NHỎ -> nhiều lượt gọi, và quan hệ vắt qua hai đoạn bị mất vì LLM không
    #     thấy hai đầu cùng lúc
    #   - chunk LỚN -> ít lượt gọi, ngữ cảnh rộng hơn, nhưng LLM dễ bỏ sót chi tiết
    #
    # CHUNK_MIN_SIZE là cái quan trọng nhất và cũng dễ bị bỏ qua nhất. Cắt theo header
    # cho ra đoạn có kích thước phụ thuộc hình dạng tài liệu, nên không có sàn thì bộ
    # nào nhiều tiêu đề nhỏ sẽ sinh ra hàng loạt chunk vài chục ký tự. Đo thật: bộ
    # course 9% chunk dưới 300 ký tự, bộ docs văn xuôi 12%. Có sàn 1500 thì cả hai về
    # 0-1%, và tổng số chunk còn GIẢM (480 -> 115 và 574 -> 115).
    CHUNK_SIZE: int = 6000
    CHUNK_MIN_SIZE: int = 1500
    CHUNK_OVERLAP: int = 200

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
