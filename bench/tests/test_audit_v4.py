"""Rà nguồn thay thế: file khác chứa trọn đáp án mới là ứng viên."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from audit_v4 import nguon_thay_the


def _corpus(tmp_path, files):
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")


def test_tim_file_khac_chua_tron_dap_an(tmp_path):
    _corpus(tmp_path, {"a.md": "Dùng MLflow trên S3.", "b.md": "Cũng  dùng\nmlflow trên s3.",
                       "c.md": "Chuyện khác."})
    qs = [{"id": "S1", "group": "single_hop", "source": "a.md",
           "expect_all": ["MLflow"], "expect_any": ["S3"]}]
    assert nguon_thay_the(qs, tmp_path) == [{"id": "S1", "source": "a.md", "ung_vien": ["b.md"]}]


def test_file_chi_chua_mot_phan_expect_all_khong_la_ung_vien(tmp_path):
    _corpus(tmp_path, {"a.md": "MLflow và S3.", "b.md": "Chỉ MLflow."})
    qs = [{"id": "S1", "group": "single_hop", "source": "a.md", "expect_all": ["MLflow", "S3"]}]
    assert nguon_thay_the(qs, tmp_path) == []


def test_chi_expect_any_can_mot_chuoi_va_bo_qua_cau_khong_hop_le(tmp_path):
    _corpus(tmp_path, {"a.md": "MLflow.", "b.md": "S3.", "c.md": "MLflow."})
    qs = [
        {"id": "S1", "source": "a.md", "expect_any": ["MLflow", "S3"], "source_any": ["c.md"]},
        {"id": "S2", "source": "(toàn bộ corpus)", "expect_any": ["MLflow"]},
        {"id": "S3", "source": "a.md", "expect_any": ["MLflow"], "variant_of": "S1"},
        {"id": "S4", "source": "a.md", "expect_any": ["MLflow"], "expect_abstain": True},
        {"id": "S5", "sources": ["a.md", "b.md"], "expect_any": ["MLflow"]},
    ]
    assert nguon_thay_the(qs, tmp_path) == [{"id": "S1", "source": "a.md", "ung_vien": ["b.md"]}]


def test_xet_tung_luot_cua_chuoi_nhieu_luot(tmp_path):
    """Mỗi lượt của chuỗi multi_turn xét như một câu một-nguồn, id dạng `H01.2`."""
    _corpus(tmp_path, {"a.md": "Dùng MLflow.", "b.md": "Dùng MLflow và Typer.",
                       "c.md": "Typer.", "d.md": "MLflow."})
    qs = [{"id": "H01", "group": "multi_turn", "turns": [
        {"question": "x", "expect_any": ["MLflow"], "source": "a.md", "source_any": ["d.md"]},
        {"question": "y", "expect_all": ["Typer"], "source": "c.md"},
        {"question": "z", "expect_clarify": True, "source": "(nhiều file)"},
    ]}]
    assert nguon_thay_the(qs, tmp_path) == [
        {"id": "H01.1", "source": "a.md", "ung_vien": ["b.md"]},
        {"id": "H01.2", "source": "c.md", "ung_vien": ["b.md"]},
    ]
