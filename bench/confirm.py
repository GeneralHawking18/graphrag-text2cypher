"""Xác nhận trên `holdout`: phép thử dấu ghép cặp (sign test) giữa lượt mốc và lượt mới.

Một thay đổi đã thắng trên `dev` được xác nhận bằng đúng một lượt `holdout`, so từng
đơn vị tiêu đề: đếm đơn vị lật trượt→đậu (b) và đậu→trượt (c). Module này không import
`run_bench` (để `run_bench` import được nó) và không in id đơn vị nào.
"""
from math import comb
from typing import Any

from units import ket_qua_loi_van_chuyen, la_tieu_de

NGUONG_P = 0.10

XAC_NHAN = "XAC_NHAN"
CHUA_DU = "CHUA_DU_BANG_CHUNG"
KHONG_XAC_NHAN = "KHONG_XAC_NHAN"

# Mã thoát của --confirm: 0/1/2 theo kết cục, 3 là lỗi sử dụng.
MA_THOAT = {XAC_NHAN: 0, CHUA_DU: 1, KHONG_XAC_NHAN: 2}
MA_LOI_SU_DUNG = 3

GIAI_THICH = {
    XAC_NHAN: "số câu lật trượt→đậu nhiều hơn rõ rệt số câu lật ngược lại — thay đổi được xác nhận trên holdout.",
    CHUA_DU: "số câu lật trượt→đậu nhiều hơn nhưng chưa vượt ngưỡng ý nghĩa — chưa đủ bằng chứng để xác nhận.",
    KHONG_XAC_NHAN: "số câu lật trượt→đậu không nhiều hơn số câu lật ngược lại — không xác nhận được cải thiện.",
}


def p_mot_phia(b: int, c: int) -> float:
    """P(X ≥ b) với X ~ Binomial(b + c, 0,5); không có câu lật nào thì trả 1,0."""
    n = b + c
    if n == 0:
        return 1.0
    # Cộng số nguyên rồi chia một lần để kết quả chính xác tuyệt đối.
    return sum(comb(n, k) for k in range(b, n + 1)) / 2 ** n


def _tieu_de(run: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in run["results"] if la_tieu_de(r)}


def xac_nhan(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Phép thử dấu trên các đơn vị tiêu đề có ở cả hai lượt.

    Cặp có một phía là lỗi vận chuyển bị loại (đếm vào `loai`): mốc `holdout` được dùng
    lại cho mọi thí nghiệm sau, nên một lỗi trong mốc sẽ là một "trượt→đậu" biếu không
    cho mọi lượt về sau.

    Raises:
        ValueError: hai lượt không có cùng tập id đơn vị tiêu đề, hoặc không còn đơn vị
            tiêu đề nào để so (n = 0) — "không xác nhận" trên mẫu rỗng là vô nghĩa.
    """
    rt, rs = _tieu_de(before), _tieu_de(after)
    if rt.keys() != rs.keys():
        raise ValueError(
            f"hai lượt lệch tập đơn vị tiêu đề ({len(rt)} so với {len(rs)}, "
            f"{len(rt.keys() ^ rs.keys())} đơn vị chỉ có ở một phía) — không so từng câu được.")
    giu = [k for k in rt
           if not ket_qua_loi_van_chuyen(rt[k]) and not ket_qua_loi_van_chuyen(rs[k])]
    truoc = {k: bool(rt[k]["passed"]) for k in giu}
    sau = {k: bool(rs[k]["passed"]) for k in giu}
    if not truoc:
        raise ValueError(f"không còn đơn vị tiêu đề nào để so (n = 0; {len(rt) - len(giu)} cặp "
                         "bị loại vì lỗi vận chuyển) — kiểm lại hai file kết quả.")
    b = sum(1 for k in truoc if not truoc[k] and sau[k])
    c = sum(1 for k in truoc if truoc[k] and not sau[k])
    p = p_mot_phia(b, c)
    if b <= c:
        ket_cuc = KHONG_XAC_NHAN
    elif p <= NGUONG_P:
        ket_cuc = XAC_NHAN
    else:
        ket_cuc = CHUA_DU
    return {"b": b, "c": c, "p": p, "ket_cuc": ket_cuc, "n": len(truoc),
            "loai": len(rt) - len(giu)}


def in_xac_nhan(ten_truoc: str, ten_sau: str, kq: dict[str, Any]) -> None:
    """In kết quả xác nhận — chỉ số đếm, tuyệt đối không có id câu."""
    print(f"Xác nhận holdout: {ten_truoc} (trước) → {ten_sau} (sau)")
    print(f"  Số đơn vị tiêu đề được xét: {kq['n']}")
    print(f"  Cặp bị loại vì lỗi vận chuyển: {kq.get('loai', 0)}")
    print(f"  b (trượt→đậu): {kq['b']}")
    print(f"  c (đậu→trượt): {kq['c']}")
    print(f"  p một phía: {kq['p']:.4f} (ngưỡng {NGUONG_P:.2f})")
    print(f"  Kết cục: {kq['ket_cuc']} — {GIAI_THICH[kq['ket_cuc']]}")
