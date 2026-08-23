"""Khoá phiên bản đề: điểm trên hai đề khác nhau không cùng thang.

So chúng với nhau chỉ sinh kết luận rác — v2 thêm nhóm câu mới nên mọi tỉ lệ
đều đổi mẫu số. Phép so nào cũng phải từ chối chạy khi hai file kết quả thuộc
hai phiên bản đề.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from run_bench import check_same_version


def _run(version=None):
    doc = {"run_id": "r", "system": "s", "summary": {}, "results": []}
    if version is not None:
        doc["questions_version"] = version
    return doc


def test_cung_phien_ban_thi_cho_qua():
    assert check_same_version([_run(2), _run(2), _run(2)]) is None


def test_khac_phien_ban_thi_tu_choi():
    msg = check_same_version([_run(1), _run(2)])
    assert msg is not None
    assert "v1" in msg and "v2" in msg


def test_thieu_truong_phien_ban_doc_la_v1():
    """Hai file mốc 2026-08-18 không có trường này — chúng là v1."""
    assert check_same_version([_run(None), _run(1)]) is None
    assert check_same_version([_run(None), _run(2)]) is not None
