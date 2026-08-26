"""Câu `retired: N` nghỉ hưu từ đề vN: kho nhiễu v3 có thể chứa đáp án của câu
out_of_scope cũ — giữ nguyên trong file để đọc lịch sử, nhưng không chấm nữa."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from run_bench import loc_retired


def test_retired_bang_version_hien_hanh_bi_loc():
    qs = [{"id": "X01", "retired": 3}, {"id": "X02"}]
    assert [q["id"] for q in loc_retired(qs, 3)] == ["X02"]


def test_retired_nho_hon_version_cung_bi_loc():
    assert loc_retired([{"id": "X01", "retired": 2}], 3) == []


def test_retired_tuong_lai_van_chay():
    qs = [{"id": "X01", "retired": 4}]
    assert loc_retired(qs, 3) == qs
