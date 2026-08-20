"""Fixture dùng chung cho test các node.

Regression: real Gemini responses (`google_genai:gemini-*`) come back with LIST-shaped
`.content` (content blocks, e.g. `[{"type": "text", "text": "...", ...}]`), not a plain
string. Every node must flatten via `.text`, not read `.content` directly, or it silently
produces lists where strings are expected (broken regex matches, broken history text,
list-typed payloads sent to clients). Tests using this fixture pass plain `AIMessage`s
(not chunks) with list content, so they fail loudly if a node regresses to `.content`.
"""
import pytest


@pytest.fixture
def list_shaped():
    """Trả về hàm dựng `.content` dạng list content-block như Gemini thật trả về."""
    def _make(text: str) -> list:
        return [{"type": "text", "text": text, "extras": {}}]

    return _make
