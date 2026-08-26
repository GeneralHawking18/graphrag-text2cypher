"""Audit rò: chuỗi đáp án xuất hiện trong kho nhiễu thì grounded khó đọc — phải biết trước."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from audit_v3 import ro_dap_an


def test_bat_duoc_chuoi_ro_trong_nhieu(tmp_path):
    nhieu = tmp_path / "nhieu" / "rag"
    nhieu.mkdir(parents=True)
    (nhieu / "x.md").write_text("Chúng tôi cũng dùng MLflow để theo dõi.", encoding="utf-8")
    qs = [{"id": "S03", "expect_any": ["MLflow"]},
          {"id": "S99", "expect_all": ["KhôngCóTrongNhiễu"]},
          {"id": "X01", "expect_abstain": True, "expect_any": ["MLflow"]}]
    rows = ro_dap_an(qs, tmp_path / "nhieu")
    assert rows == [{"id": "S03", "chuoi": "MLflow", "files": ["nhieu/rag/x.md"]}]
    # X01 là expect_abstain — không có "đáp án" để rò, không được báo


def test_khop_khong_phan_biet_hoa_thuong(tmp_path):
    nhieu = tmp_path / "nhieu"
    nhieu.mkdir()
    (nhieu / "y.md").write_text("dòng lệnh: mlflow ui", encoding="utf-8")
    rows = ro_dap_an([{"id": "S03", "expect_any": ["MLflow"]}], nhieu)
    assert rows and rows[0]["files"] == ["nhieu/y.md"]
