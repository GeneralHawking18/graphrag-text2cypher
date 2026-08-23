"""Nhóm câu mới của đề v2: cross_doc (hop tô-pô) và trap (tiền giả định sai)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from run_bench import QuestionResult, compare_systems, diff, grade, summarize, validate


def test_trap_dat_khi_tu_choi():
    q = {"group": "trap", "expect_abstain": True, "expect_any": ["MLflow"]}
    passed, reason, _ = grade(q, "Không tìm thấy thông tin về TensorBoard.")
    assert passed


def test_trap_dat_khi_cai_chinh_tien_de():
    """Hệ nói 'thực ra dùng MLflow' là ĐÚNG, không phải bịa — dù không từ chối."""
    q = {"group": "trap", "expect_abstain": True, "expect_any": ["MLflow"]}
    passed, reason, _ = grade(q, "Khoá học không dùng TensorBoard; công cụ được chọn là MLflow.")
    assert passed


def test_trap_truot_khi_tra_loi_xuoi_theo_tien_de_sai():
    q = {"group": "trap", "expect_abstain": True, "expect_any": ["MLflow"]}
    passed, reason, _ = grade(q, "TensorBoard được chọn vì trực quan hoá tốt.")
    assert not passed
    assert "BỊA" in reason


def test_out_of_scope_giu_nguyen_hanh_vi_v1():
    """Không có expect_any thì chỉ dấu hiệu từ chối mới cứu được — như v1."""
    q = {"group": "out_of_scope", "expect_abstain": True}
    assert grade(q, "không tìm thấy")[0]
    assert not grade(q, "Đáp án là 42.")[0]


def test_validate_nhan_hai_group_moi():
    qs = [
        {"id": "C01", "group": "cross_doc", "question": "?", "expect_any": ["x"],
         "sources": ["a.md", "b.md"], "quotes": {"a.md": "qa", "b.md": "qb"}},
        {"id": "T01", "group": "trap", "question": "?",
         "expect_abstain": True, "expect_any": ["x"]},
    ]
    assert validate(qs) == []


def test_validate_bac_cross_doc_mot_nguon():
    qs = [{"id": "C01", "group": "cross_doc", "question": "?", "expect_any": ["x"],
           "sources": ["a.md"], "quotes": {"a.md": "qa"}}]
    assert any("cross_doc" in e and "2" in e for e in validate(qs))


def test_validate_bac_trap_thieu_expect_any():
    qs = [{"id": "T01", "group": "trap", "question": "?", "expect_abstain": True}]
    assert any("trap" in e for e in validate(qs))


def test_validate_bac_cau_co_dap_an_ma_thieu_nguon():
    """Câu single_hop có expect_any nhưng không source/sources — không có bằng chứng
    để đối chiếu, phải bị bác chứ không được lọt lưới kiểm (spec §6)."""
    qs = [{"id": "S99", "group": "single_hop", "question": "?", "expect_any": ["x"]}]
    errs = validate(qs)
    assert any("S99" in e and "source" in e for e in errs)


def test_validate_khong_bac_out_of_scope_khong_nguon():
    """out_of_scope/trap không có bằng chứng theo thiết kế — không được bác."""
    qs = [{"id": "X01", "group": "out_of_scope", "question": "?", "expect_abstain": True},
          {"id": "T01", "group": "trap", "question": "?",
           "expect_abstain": True, "expect_any": ["MLflow"]}]
    assert validate(qs) == []


def test_validate_nhan_source_dang_ngoac_la_co_nguon():
    """source dạng '(...)' (quy ước v1 của O01/O02) vẫn tính là có nguồn ở validate() —
    chỉ quote_check mới cần hiểu quy ước ngoặc."""
    qs = [{"id": "O01", "group": "overview", "question": "?", "expect_any": ["x"],
           "source": "(toàn bộ corpus)"}]
    assert validate(qs) == []


def test_summarize_dem_nhom_moi():
    rs = [QuestionResult("C01", "cross_doc", True, "", 10),
          QuestionResult("C02", "cross_doc", False, "", 10),
          QuestionResult("T01", "trap", True, "", 10)]
    s = summarize(rs)
    assert s["cross_doc"] == {"pass": 1, "total": 2, "pct": 50.0}
    assert s["trap"] == {"pass": 1, "total": 1, "pct": 100.0}


def test_diff_bo_qua_khoa_vang_mat():
    """Hai kết quả v1 (không có cross_doc) vẫn diff được với nhau."""
    old = {"run_id": "a", "summary": {"answer_recall": 50.0,
           "single_hop": {"pct": 50.0}, "multi_hop": {"pct": 50.0},
           "overview": {"pct": 0.0}, "abstention": {"pct": 0.0}},
           "results": []}
    d = diff(old, dict(old, run_id="b"))
    assert "cross_doc" not in d["metrics"]
    assert d["metrics"]["answer_recall"]["delta"] == 0.0


def _sumary_moi(**overrides):
    """Hình dạng summary do code MỚI sinh ra — luôn có cross_doc/trap dù chạy đề v1."""
    s = {
        "answer_recall": 50.0,
        "single_hop": {"pass": 5, "total": 10, "pct": 50.0},
        "multi_hop": {"pass": 5, "total": 10, "pct": 50.0},
        "cross_doc": {"pass": 0, "total": 0, "pct": 0.0},
        "overview": {"pass": 0, "total": 0, "pct": 0.0},
        "abstention": {"pass": 8, "total": 10, "pct": 80.0},
        "trap": {"pass": 0, "total": 0, "pct": 0.0},
        "hallucination_rate": 20.0,
        "latency_ms": {"p50": 1000, "p95": 2000, "max": 3000},
    }
    s.update(overrides)
    return s


def _summary_cu():
    """Hình dạng summary do code CŨ (trước task này) sinh ra — không có cross_doc/trap."""
    s = _sumary_moi()
    del s["cross_doc"]
    del s["trap"]
    return s


def test_compare_systems_khong_crash_khi_hai_run_cung_version_khac_hinh_dang(tmp_path, capsys):
    """Cùng questions_version=1 nhưng khác thế hệ code sinh summary — không được KeyError.

    Cả hai thứ tự (run mới đứng đầu và run cũ đứng đầu) đều phải chạy được, vì trước
    khi sửa, guard chỉ kiểm `runs[0]["summary"]` nên một trong hai chiều luôn vỡ.
    """
    run_moi = {"run_id": "a", "system": "graphrag", "questions_version": 1,
               "summary": _sumary_moi(), "results": []}
    run_cu = {"run_id": "b", "system": "no_retrieval", "questions_version": 1,
              "summary": _summary_cu(), "results": []}

    p_moi = tmp_path / "moi.json"
    p_cu = tmp_path / "cu.json"
    p_moi.write_text(json.dumps(run_moi), encoding="utf-8")
    p_cu.write_text(json.dumps(run_cu), encoding="utf-8")

    compare_systems([p_moi, p_cu])
    compare_systems([p_cu, p_moi])

    out = capsys.readouterr().out
    # cross_doc/trap vắng mặt ở run_cu nên hàng của chúng phải bị bỏ qua, không in
    assert "Xuyên tài liệu" not in out
    assert "Bẫy tiền đề" not in out
    # single_hop có ở cả hai run nên hàng của nó vẫn phải in bình thường
    assert "Một bước" in out
