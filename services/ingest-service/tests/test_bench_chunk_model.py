"""Ghim ngữ nghĩa của phép chấm phân giải đầu mút trong `bench_chunk_model`.

Vì sao một script đo lại cần test: cả EXP-002 đặt cược vào chỗ `evaluate_resolution`
phân loại cạnh ĐÚNG NHƯ Neo4j sẽ làm. Nếu nó phân loại sai thì con số vẫn in ra đẹp và
vẫn vào sổ thí nghiệm, mà không có cách nào phát hiện — đúng kiểu hỏng im lặng mà bất
biến I7 của spec ingest-01 sinh ra để chặn. Số đo cũng là code, và code không có test
thì không đáng tin hơn code nào khác.

Cấu hình trong các ca dưới đây lấy thẳng từ ví dụ chủ đạo của spec (`MLflow`/`MLFlow`,
`Model Registry`/`MODEL_REGISTRY`), nên test hỏng nghĩa là đã lệch khỏi spec.
"""
import unicodedata

from bench_chunk_model import cache_defect, canonical_key, evaluate_resolution


def _cache(nodes, edges):
    """Cache tối thiểu đủ cho `evaluate_resolution`, id thô như LLM trả về."""
    return {
        "nodes": [{"id": i, "type": "Tool", "chunk": 0, "source_file": "a.md"} for i in nodes],
        "edges": [
            {"source_id": s, "target_id": t, "type": r, "chunk": 0, "source_file": "a.md"}
            for s, t, r in edges
        ],
    }


def test_canonical_key_gop_bien_the_hinh_thuc():
    assert canonical_key("MLflow") == canonical_key("MLFlow") == canonical_key("ML Flow")
    assert canonical_key("dbt") == canonical_key("DBT")
    assert canonical_key("Scikit-Learn") == canonical_key("scikit learn")


def test_canonical_key_giu_gach_duoi_cho_dinh_danh_ma_nguon():
    """Mục 6.1: quy tắc SINH KHOÁ, nên hai dạng không bao giờ va nhau."""
    assert canonical_key("MODEL_REGISTRY") == "model_registry"
    assert canonical_key("Model Registry") == "modelregistry"
    assert canonical_key("MODEL_REGISTRY") != canonical_key("Model Registry")


def test_canonical_key_chuan_hoa_nfc_truoc():
    """Hai chuỗi hiện giống hệt trên màn hình phải cho cùng một khoá.

    Dạng tổ hợp (`e` + dấu mũ + dấu sắc) và dạng dựng sẵn của `ế` là hai chuỗi khác
    nhau với máy. Thiếu bước NFC thì `MERGE` tạo hai node và mọi phép so khớp thất bại
    trong im lặng.
    """
    dung_san = unicodedata.normalize("NFC", "Kiến Trúc")
    to_hop = unicodedata.normalize("NFD", "Kiến Trúc")
    assert dung_san != to_hop
    assert canonical_key(dung_san) == canonical_key(to_hop)


def test_canh_vao_duoc_db_khi_va_chi_khi_hai_dau_mut_khop_chuoi_tho():
    """Đúng điều kiện của `_EDGE_MERGE`: `MATCH` bằng chuỗi thô, cả hai đầu."""
    rep = evaluate_resolution(_cache(
        nodes=["MLflow", "Databricks"],
        edges=[
            ("Databricks", "MLflow", "USES"),      # cả hai khớp thô -> vào được
            ("Databricks", "MLFlow", "USES"),      # đích chỉ khác hoa/thường -> rơi
        ],
    ))

    assert rep["dropped_edges_exact"] == 1
    assert rep["dropped_edges_exact_pct"] == 50.0


def test_tach_phan_cuu_duoc_khoi_phan_dau_mut_bia():
    """Hai loại rơi khác hẳn nhau về hệ quả, nên không được cộng chung.

    Biến thể hình thức thì chuẩn hoá cứu được. Đầu mút không tồn tại ở đâu cả thì
    không phép chuẩn hoá nào cứu được — `MERGE` nó chỉ sinh ra node không nhãn, nên nó
    là SÀN của tỉ lệ rơi chứ không phải phần việc còn lại.
    """
    rep = evaluate_resolution(_cache(
        nodes=["MLflow", "Databricks"],
        edges=[
            ("Databricks", "ML Flow", "USES"),          # cứu được bằng canonical_key
            ("MLflow", "Kubeflow", "ALTERNATIVE_TO"),   # `Kubeflow` không được khai báo
        ],
    ))

    assert rep["dropped_edges_exact"] == 2
    assert rep["recoverable_by_canonical"] == 1
    assert rep["dropped_edges_canonical"] == 1


def test_moi_canh_dem_dung_mot_lan_du_hong_ca_hai_dau_mut():
    rep = evaluate_resolution(_cache(
        nodes=["MLflow"],
        edges=[("Airflow", "Kubeflow", "INTEGRATES_WITH")],
    ))

    assert rep["edges_extracted"] == 1
    assert rep["dropped_edges_exact"] == 1
    assert rep["dropped_edges_canonical"] == 1


def test_dem_nhom_gop_va_so_node_bot_di():
    """`merged_by_canonical` là số node THÔ biến mất, không phải số nhóm."""
    rep = evaluate_resolution(_cache(
        nodes=["MLflow", "MLFlow", "ML Flow", "NumPy", "Numpy", "Ray"],
        edges=[],
    ))

    assert rep["canonical_groups"] == 2           # {mlflow×3}, {numpy×2}
    assert rep["merged_by_canonical"] == 3        # (3-1) + (2-1)
    assert rep["unique_raw_ids"] == 6
    assert rep["unique_canonical_keys"] == 3


def test_dem_nhom_bi_chan_vi_dinh_danh_ma_nguon():
    """Luật giữ `_` đã tách một nhóm mà quy tắc ngây thơ sẽ gộp — phải đếm được."""
    rep = evaluate_resolution(_cache(
        nodes=["Model Registry", "MODEL_REGISTRY", "MLflow", "MLFlow"],
        edges=[],
    ))

    assert rep["blocked_code_identifier"] == 1
    assert rep["canonical_groups"] == 1           # chỉ còn nhóm MLflow


def test_ung_vien_so_nhieu_chi_de_nguoi_duyet_khong_tu_dong_gop():
    """Mục 6.2: 10% cặp là gộp sai, nên chỉ liệt kê chứ không gộp."""
    rep = evaluate_resolution(_cache(
        nodes=["Model", "Models", "Ray"],
        edges=[],
    ))

    assert rep["plural_candidates"] == 1
    assert rep["canonical_groups"] == 0           # KHÔNG được gộp vào nhau
    assert rep["unique_canonical_keys"] == 3


def test_dem_quan_he_ngoai_tu_vung_dong():
    rep = evaluate_resolution(_cache(
        nodes=["A", "B"],
        edges=[("A", "B", "USES"), ("A", "B", "CONTAINS")],
    ))

    assert rep["relation_types"] == 2
    assert rep["off_vocab_relations"] == 1


def test_khong_co_canh_nao_thi_khong_chia_cho_khong():
    rep = evaluate_resolution(_cache(nodes=["A"], edges=[]))

    assert rep["edges_extracted"] == 0
    assert rep["dropped_edges_exact_pct"] == 0.0


def test_cache_lanh_thi_khong_co_khiem_khuyet():
    c = _cache(nodes=["A"], edges=[])
    c.update({"chunks": 3, "failed_chunks": 0})

    assert cache_defect(c) == ""


def test_cache_thung_bi_tu_choi():
    """Chunk hỏng làm phép đo sai theo đúng hướng mình đang muốn tin — nguy nhất.

    Ca thật: `gemini-3.6-flash` hết hạn mức free tier (20 lượt/ngày) giữa lượt trích,
    39/115 chunk hỏng. Node khai báo trong 39 chunk đó biến mất khỏi tập đối chiếu, nên
    cạnh lành trỏ tới chúng bị đếm thành cạnh rơi — tức cache thủng SẼ "xác nhận" giả
    thuyết cạnh-rơi mà thí nghiệm này đang kiểm.
    """
    c = _cache(nodes=["A"], edges=[])
    c.update({"chunks": 115, "failed_chunks": 39})

    loi = cache_defect(c)
    assert "39/115" in loi
    assert "không chấm" in loi


def test_chunk_hong_bien_canh_lanh_thanh_canh_roi():
    """Chứng minh bằng số vì sao chốt trên là bắt buộc, không phải cẩn thận thừa."""
    day_du = evaluate_resolution(_cache(
        nodes=["Ray", "Kubernetes"],
        edges=[("Ray", "Kubernetes", "RUNS_ON")],
    ))
    thung = evaluate_resolution(_cache(   # chunk khai báo `Kubernetes` đã hỏng
        nodes=["Ray"],
        edges=[("Ray", "Kubernetes", "RUNS_ON")],
    ))

    assert day_du["dropped_edges_exact"] == 0
    assert thung["dropped_edges_exact"] == 1     # cạnh y hệt, kết luận ngược hẳn
