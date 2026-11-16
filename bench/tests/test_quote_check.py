"""Chốt chặn thay người duyệt: quote phải là trích dẫn nguyên văn của đúng file.

Đề v2 do máy soạn và tự chốt (quyết định 2026-08-19) — validator này là thứ duy
nhất đứng giữa một quote bịa và một bộ đề đóng băng sai.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from quote_check import quote_ok, validate_quotes


def test_quote_nguyen_van_thi_dau():
    assert quote_ok("dùng MLflow", "Chúng ta sẽ  dùng\nMLflow cho việc này.")


def test_quote_bia_thi_truot():
    assert not quote_ok("dùng TensorBoard", "Chúng ta sẽ dùng MLflow.")


def test_ba_cham_tach_manh_va_giu_thu_tu():
    text = "Đầu tiên dùng MLflow. Sau đó lưu lên S3."
    assert quote_ok("dùng MLflow ... lưu lên S3", text)
    assert not quote_ok("lưu lên S3 ... dùng MLflow", text)  # sai thứ tự


def test_khop_sau_chuan_hoa_nfc_va_khoang_trang():
    import unicodedata
    to_hop = unicodedata.normalize("NFD", "Kiến trúc")
    assert quote_ok("kiến trúc", f"bàn về {to_hop}   hai kho")


def test_validate_quotes_tren_corpus_gia(tmp_path):
    (tmp_path / "a.md").write_text("Khoá học dùng MLflow.", encoding="utf-8")
    (tmp_path / "b.md").write_text("Artifact lưu trên S3.", encoding="utf-8")
    qs = [
        {"id": "S1", "group": "single_hop", "expect_any": ["MLflow"],
         "source": "a.md", "quote": "dùng MLflow"},
        {"id": "C1", "group": "cross_doc", "expect_all": ["MLflow", "S3"],
         "sources": ["a.md", "b.md"],
         "quotes": {"a.md": "dùng MLflow", "b.md": "lưu trên S3"}},
        {"id": "X1", "group": "out_of_scope", "expect_abstain": True},  # bỏ qua
    ]
    assert validate_quotes(qs, tmp_path) == []


def test_validate_quotes_bo_qua_source_dang_loi_khai(tmp_path):
    # Quy ước v1: source mở đầu bằng "(" là lời khai "không có file đơn lẻ
    # chứa đáp án" (ví dụ "(toàn bộ corpus)"), không phải đường dẫn — dù quote
    # đi kèm chỉ là mô tả (không nguyên văn của file nào), câu này vẫn phải
    # được BỎ QUA, không báo lỗi, vì không có bằng chứng file để kiểm.
    qs = [{"id": "O1", "group": "overview", "expect_any": ["x"],
           "source": "(toàn bộ corpus)", "quote": "mô tả không nguyên văn"}]
    assert validate_quotes(qs, tmp_path) == []


def test_validate_quotes_bao_dung_cau_hong(tmp_path):
    (tmp_path / "a.md").write_text("Khoá học dùng MLflow.", encoding="utf-8")
    qs = [{"id": "S1", "group": "single_hop", "expect_any": ["x"],
           "source": "a.md", "quote": "dùng TensorBoard"},
          {"id": "S2", "group": "single_hop", "expect_any": ["x"],
           "source": "khong-ton-tai.md", "quote": "gì đó"}]
    errs = validate_quotes(qs, tmp_path)
    assert len(errs) == 2
    assert any("S1" in e for e in errs)
    assert any("S2" in e and "không" in e.lower() for e in errs)


def test_quote_cua_tung_luot_duoc_kiem(tmp_path):
    (tmp_path / "a.md").write_text("Khoá học dùng MLflow.", encoding="utf-8")
    (tmp_path / "b.md").write_text("Artifact lưu trên S3.", encoding="utf-8")
    q = {"id": "H01", "group": "multi_turn", "turns": [
        {"question": "x", "expect_any": ["MLflow"], "source": "a.md", "quote": "dùng MLflow"},
        {"question": "y", "expect_any": ["S3"], "source": "b.md", "quote": "lưu trên GCS"},
        {"question": "z", "expect_all": ["a"], "sources": ["a.md", "b.md"],
         "quotes": {"a.md": "dùng MLflow"}},
    ]}
    errs = validate_quotes([q], tmp_path)
    assert len(errs) == 2
    assert errs[0].startswith("H01.3: thiếu quote cho b.md")
    assert errs[1].startswith("H01.2: quote không phải")


def test_source_any_thieu_quote_la_loi(tmp_path):
    (tmp_path / "a.md").write_text("Dùng MLflow.", encoding="utf-8")
    (tmp_path / "b.md").write_text("Cũng dùng MLflow.", encoding="utf-8")
    base = {"id": "S1", "group": "single_hop", "source": "a.md", "quote": "Dùng MLflow",
            "source_any": ["b.md"]}
    errs = validate_quotes([base], tmp_path)
    assert errs == ["S1: thiếu quote_any cho b.md"]
    ok = {**base, "quote_any": {"b.md": "dùng MLflow"}}
    assert validate_quotes([ok], tmp_path) == []
    sai = {**base, "quote_any": {"b.md": "dùng GCS"}}
    assert "quote không phải" in validate_quotes([sai], tmp_path)[0]
    thua = {**ok, "quote_any": {"b.md": "dùng MLflow", "c.md": "x"}}
    assert validate_quotes([thua], tmp_path) == ["S1: quote_any có c.md nhưng source_any không khai"]


def test_bien_the_duoc_bo_qua(tmp_path):
    (tmp_path / "a.md").write_text("Dùng MLflow.", encoding="utf-8")
    q = {"id": "R-S1-kd", "group": "typo", "variant_of": "S1",
         "source": "khong_co.md", "quote": "bịa"}
    assert validate_quotes([q], tmp_path) == []


def test_source_any_cua_tung_luot_duoc_kiem(tmp_path):
    """Nguồn thay thế khai ở cấp LƯỢT theo cùng luật cấp câu; id lỗi dạng `H01.2`."""
    (tmp_path / "a.md").write_text("Dùng MLflow.", encoding="utf-8")
    (tmp_path / "b.md").write_text("Cũng dùng MLflow.", encoding="utf-8")
    luot1 = {"question": "x", "expect_any": ["MLflow"], "source": "a.md", "quote": "Dùng MLflow"}
    luot2 = {**luot1, "source_any": ["b.md"], "quote_any": {"b.md": "dùng MLflow"}}

    def chuoi(*turns):
        return [{"id": "H01", "group": "multi_turn", "turns": list(turns)}]

    assert validate_quotes(chuoi(luot1, luot2), tmp_path) == []
    thieu = {**luot1, "source_any": ["b.md"]}
    assert validate_quotes(chuoi(luot1, thieu), tmp_path) == ["H01.2: thiếu quote_any cho b.md"]
    sai = {**luot2, "quote_any": {"b.md": "dùng GCS"}}
    assert validate_quotes(chuoi(luot1, sai), tmp_path) == \
        ["H01.2: quote không phải trích dẫn nguyên văn của b.md"]
    thua = {**luot2, "quote_any": {"b.md": "dùng MLflow", "c.md": "x"}}
    assert validate_quotes(chuoi(luot1, thua), tmp_path) == \
        ["H01.2: quote_any có c.md nhưng source_any không khai"]
    mo_coi = {**luot1, "quote_any": {"b.md": "dùng MLflow"}}
    assert validate_quotes(chuoi(mo_coi), tmp_path) == \
        ["H01.1: quote_any có b.md nhưng source_any không khai"]
