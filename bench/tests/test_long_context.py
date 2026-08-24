"""Adapter long_context: nhét toàn bộ corpus vào prompt — điểm TRẦN của việc đọc tài liệu.

Vì sao tồn tại: EXP-004 chỉ cho biết graphrag (15,8%) thua no_retrieval (23,7%),
không cho biết lỗi nằm ở tài liệu hay ở khâu truy xuất. Trần đo được thì khoảng
cách trần↔graphrag mới quy được cho khâu truy xuất.

Test không gọi LLM thật: chỉ kiểm phần thuần (đọc corpus, dựng prompt, registry,
fail sớm khi thiếu CORPUS_PATH).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from adapters import REGISTRY, LongContextAdapter, build_prompt, load_corpus


def _corpus(tmp_path: Path) -> Path:
    (tmp_path / "01-design").mkdir()
    (tmp_path / "01-design" / "a.md").write_text("Khoá học dùng MLflow.", encoding="utf-8")
    (tmp_path / "b.md").write_text("Artifact lưu trên S3.", encoding="utf-8")
    return tmp_path


def test_load_corpus_gom_moi_file_md_kem_duong_dan(tmp_path):
    text = load_corpus(_corpus(tmp_path))
    assert "Khoá học dùng MLflow." in text
    assert "Artifact lưu trên S3." in text
    # Header đường dẫn tương đối: model đọc được dữ kiện nằm ở file nào
    assert "01-design/a.md" in text
    assert "b.md" in text


def test_load_corpus_giu_thu_tu_on_dinh(tmp_path):
    """Sắp theo đường dẫn — hai lần đọc ra cùng một khối, kết quả đo tái lập được."""
    text = load_corpus(_corpus(tmp_path))
    assert text.index("01-design/a.md") < text.index("b.md")


def test_load_corpus_thu_muc_khong_co_md_thi_bao_ro(tmp_path):
    with pytest.raises(SystemExit, match="không có file"):
        load_corpus(tmp_path)


def test_build_prompt_chua_tai_lieu_cau_hoi_va_chi_dan_tu_choi():
    p = build_prompt("TÀI LIỆU X", "Câu hỏi Y?")
    assert "TÀI LIỆU X" in p
    assert "Câu hỏi Y?" in p
    assert "không tìm thấy" in p  # chỉ dẫn từ chối — nhóm out_of_scope cần nó


def test_registry_co_long_context():
    assert "long_context" in REGISTRY


def test_thieu_corpus_path_thi_fail_som(monkeypatch):
    monkeypatch.delenv("CORPUS_PATH", raising=False)
    with pytest.raises(SystemExit, match="CORPUS_PATH"):
        LongContextAdapter()


def test_content_text_boc_text_tu_list_block():
    """Gemini trả content dạng list block khi kèm chữ ký — phải bóc đúng phần text,
    không được lưu nguyên repr chứa rác 'extras'/'signature' vào kết quả đo."""
    from adapters import content_text
    blocks = [{"type": "text", "text": "Dùng MLflow."},
              {"type": "other", "x": 1},
              {"type": "text", "text": " Trên S3."}]
    assert content_text(blocks) == "Dùng MLflow. Trên S3."
    assert content_text("chuỗi thường") == "chuỗi thường"


class _LlmGia:
    """LLM giả: hỏng N lần với 429 rồi mới trả lời — mô phỏng trần token-mỗi-phút."""

    def __init__(self, hong_truoc: int):
        self.hong_truoc = hong_truoc
        self.goi = 0

    async def ainvoke(self, prompt):
        self.goi += 1
        if self.goi <= self.hong_truoc:
            raise RuntimeError("429 RESOURCE_EXHAUSTED: You exceeded your current quota")

        class _R:
            content = "đáp án"
        return _R()


def test_ainvoke_retry_thu_lai_khi_429():
    """Mỗi lượt long_context nặng ~100k token nên 429 theo phút là chuyện thường —
    phải chờ rồi thử lại thay vì tính câu đó là hỏng."""
    import asyncio
    from adapters import ainvoke_retry
    llm = _LlmGia(hong_truoc=2)
    r = asyncio.run(ainvoke_retry(llm, "p", cho_giay=0))
    assert r.content == "đáp án"
    assert llm.goi == 3


def test_ainvoke_retry_het_luot_thi_nem_loi():
    import asyncio
    from adapters import ainvoke_retry
    llm = _LlmGia(hong_truoc=99)
    with pytest.raises(RuntimeError, match="429"):
        asyncio.run(ainvoke_retry(llm, "p", cho_giay=0))


def test_ainvoke_retry_loi_khac_429_thi_nem_ngay():
    import asyncio
    from adapters import ainvoke_retry

    class _LlmHongHan:
        goi = 0
        async def ainvoke(self, prompt):
            self.goi += 1
            raise ValueError("hỏng thật")

    llm = _LlmHongHan()
    with pytest.raises(ValueError):
        asyncio.run(ainvoke_retry(llm, "p", cho_giay=0))
    assert llm.goi == 1


def test_ainvoke_retry_cat_request_treo_bang_timeout():
    """Lượt EXP-006 treo 6h38m với 1,2s CPU — request mạng không có trần thời gian.
    ainvoke_retry phải cắt request quá hạn thay vì chờ vô hạn."""
    import asyncio
    from adapters import ainvoke_retry

    class _LlmTreo:
        async def ainvoke(self, prompt):
            await asyncio.sleep(3600)

    with pytest.raises(TimeoutError):
        asyncio.run(ainvoke_retry(_LlmTreo(), "p", cho_giay=0, timeout_giay=0.05))
