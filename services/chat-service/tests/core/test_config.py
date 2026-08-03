import pytest
from pydantic import ValidationError

from src.core.config import AppSettings, settings


def test_neo4j_password_has_no_default_so_missing_env_fails_at_boot(monkeypatch):
    """Default `"password123"` là credential nằm trong source, và nó còn làm mất
    validation lúc khởi động: app boot "thành công" với mật khẩu sai rồi chỉ lỗi ở
    query đầu tiên, ở một chỗ hoàn toàn không liên quan."""
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)

    with pytest.raises(ValidationError):
        AppSettings(_env_file=None)


def test_settings_singleton_loads_password_from_environment():
    assert settings.NEO4J_PASSWORD


def test_llm_model_keeps_google_genai_prefix():
    """Thiếu tiền tố `google_genai:`, `init_chat_model` suy luận sang Vertex AI thay vì
    Gemini API và service lỗi lúc khởi động."""
    assert settings.LLM_MODEL.startswith("google_genai:")
