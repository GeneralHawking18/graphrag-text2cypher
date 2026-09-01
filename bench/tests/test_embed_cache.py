"""Cache embedding tầng runner — không gọi API, embedder giả đếm lượt gọi.

Hạn mức embedding free-tier là 1.000 mẩu/ngày còn một lượt `vector` tốn 740, nên
cache là điều kiện để đo được biên nhiễu (3 lượt) trong một ngày. Test ở đây khoá ba
tính chất mà con số đó dựa vào: lượt sau không trả tiền lại, ghi đĩa ngay từng lô, và
khoá "doc"/"query" không đụng nhau.
"""
from __future__ import annotations

import json

import pytest

from run_bench import CacheEmbedder, _embed_key


class FakeEmbedder:
    """Embedder giả: vector suy ra từ độ dài chuỗi, và ĐẾM số lượt gọi thật."""

    def __init__(self) -> None:
        self.so_lan_documents = 0
        self.so_lan_query = 0
        self.mau_da_gui: list[str] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.so_lan_documents += 1
        self.mau_da_gui.extend(texts)
        return [[float(len(t)), 1.0] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        self.so_lan_query += 1
        return [float(len(text)), 2.0]


@pytest.fixture
def cache_path(tmp_path):
    return tmp_path / ".embed_cache.json"


def test_lan_hai_khong_goi_api(cache_path):
    """Embed lại đúng bộ mẩu cũ: 0 lượt gọi thật, vector y nguyên."""
    fake = FakeEmbedder()
    texts = ["mẩu một", "mẩu hai", "mẩu ba"]

    e1 = CacheEmbedder(fake, cache_path=cache_path)
    v1 = e1.embed_documents(texts)
    assert fake.so_lan_documents == 1

    # cùng một instance
    v2 = e1.embed_documents(texts)
    assert fake.so_lan_documents == 1, "lần hai vẫn gọi API — cache không ăn"
    assert v2 == v1

    # instance MỚI đọc lại từ đĩa — đây mới là cái quota thật dựa vào
    e2 = CacheEmbedder(fake, cache_path=cache_path)
    v3 = e2.embed_documents(texts)
    assert fake.so_lan_documents == 1, "instance mới gọi lại API — không đọc được cache đĩa"
    assert v3 == v1


def test_chi_embed_phan_thieu(cache_path):
    """Lô sau trùng một phần: chỉ mẩu mới được gửi đi."""
    fake = FakeEmbedder()
    e = CacheEmbedder(fake, cache_path=cache_path)
    e.embed_documents(["a", "b"])
    fake.mau_da_gui.clear()

    ket_qua = e.embed_documents(["b", "c", "d"])

    assert fake.mau_da_gui == ["c", "d"], "gửi lại cả mẩu đã có trong cache"
    assert fake.so_lan_documents == 2
    # thứ tự trả về phải theo `texts`, không theo thứ tự gửi đi
    assert ket_qua == [[1.0, 1.0], [1.0, 1.0], [1.0, 1.0]]


def test_ghi_dia_sau_tung_lo(cache_path):
    """Ghi đĩa NGAY mỗi lô — hỏng giữa đường chỉ mất một lô, không mất cả chỉ mục."""
    fake = FakeEmbedder()
    e = CacheEmbedder(fake, cache_path=cache_path)

    e.embed_documents(["lô1-a", "lô1-b"])
    assert cache_path.exists(), "chưa ghi đĩa sau lô đầu"
    tren_dia = json.loads(cache_path.read_text())
    assert _embed_key("doc", "lô1-a") in tren_dia
    assert _embed_key("doc", "lô1-b") in tren_dia
    assert len(tren_dia) == 2

    e.embed_documents(["lô2-a"])
    tren_dia = json.loads(cache_path.read_text())
    assert _embed_key("doc", "lô2-a") in tren_dia, "lô thứ hai chưa xuống đĩa"
    assert len(tren_dia) == 3, "lô sau ghi đè mất lô trước"


def test_doc_va_query_khong_dung_khoa(cache_path):
    """Cùng một chuỗi, hai task type — phải là hai vector khác nhau.

    gemini dùng task type khác cho mẩu tài liệu và câu hỏi; trộn khoá sẽ làm hạng
    cosine lệch mà không báo lỗi gì.
    """
    text = "cùng một chuỗi"
    assert _embed_key("doc", text) != _embed_key("query", text)

    fake = FakeEmbedder()
    e = CacheEmbedder(fake, cache_path=cache_path)
    v_doc = e.embed_documents([text])[0]
    v_query = e.embed_query(text)

    assert fake.so_lan_documents == 1
    assert fake.so_lan_query == 1, "embed_query ăn cache của embed_documents"
    assert v_doc != v_query
    assert v_doc[1] == 1.0 and v_query[1] == 2.0

    tren_dia = json.loads(cache_path.read_text())
    assert len(tren_dia) == 2


def test_query_cache_qua_instance(cache_path):
    """Câu hỏi cũng được nhớ — 90 câu/lượt, ba lượt thì tiết kiệm 180 mẩu."""
    fake = FakeEmbedder()
    e1 = CacheEmbedder(fake, cache_path=cache_path)
    v1 = e1.embed_query("câu hỏi")
    assert fake.so_lan_query == 1

    e2 = CacheEmbedder(fake, cache_path=cache_path)
    assert e2.embed_query("câu hỏi") == v1
    assert fake.so_lan_query == 1, "instance mới gọi lại embed_query"


def test_khoa_khop_bench_k_sweep():
    """Dạng khoá phải trùng `bench_k_sweep._key` — hai công cụ dùng chung một kho."""
    import bench_k_sweep

    for loai in ("doc", "query"):
        assert _embed_key(loai, "x") == bench_k_sweep._key(loai, "x")
    assert bench_k_sweep.CACHE_PATH.name == ".embed_cache.json"


def test_trung_lap_trong_cung_lo_chi_tra_tien_mot_lan(cache_path):
    """Hai mẩu giống nhau trong một lô: gửi đi một lần, trả về đủ hai chỗ."""
    fake = FakeEmbedder()
    e = CacheEmbedder(fake, cache_path=cache_path)

    ket_qua = e.embed_documents(["trùng", "khác", "trùng"])

    assert fake.mau_da_gui == ["trùng", "khác"]
    assert len(ket_qua) == 3
    assert ket_qua[0] == ket_qua[2]
