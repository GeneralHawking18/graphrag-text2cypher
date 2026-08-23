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
