"""Sinh biến thể gõ lỗi cho nhóm `robustness` — tất định, không dùng ngẫu nhiên.

Từ 12 câu gốc S01–S12 sinh 24 biến thể: một bỏ dấu (`-kd`), một sai chính tả (`-sc`).
Biến thể thừa hưởng đáp án của câu gốc nên đề không được tự khai `expect_*`; và
`kiem_bien_the` bắt mọi biến thể đã bị sửa tay so với đầu ra của hàm sinh.

Chạy: `python bench/robustness.py` — in khối YAML 24 mục ra stdout (không ghi file đề).
"""
from __future__ import annotations

import hashlib
import sys
import unicodedata
from pathlib import Path
from typing import Any

import yaml

BASE_IDS = [f"S{i:02d}" for i in range(1, 13)]
_VARIANT_KD, _VARIANT_SC = "khong_dau", "sai_chinh_ta"
_DO_DAI_TU_TOI_THIEU = 4


def bo_dau(s: str) -> str:
    """Bỏ dấu thanh và dấu mũ/móc; `đ`→`d`, `Đ`→`D`."""
    s = s.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", s)
    return "".join(c for c in nfd if not unicodedata.combining(c))


def _cac_vi_tri_hoan_vi(s: str) -> list[int]:
    """Chỉ số i sao cho hoán s[i], s[i+1] là hợp lệ: hai chữ cái khác nhau, cùng một từ
    dài ≥ 4 ký tự chữ cái."""
    vi_tri, i, n = [], 0, len(s)
    while i < n:
        if not s[i].isalpha():
            i += 1
            continue
        j = i
        while j < n and s[j].isalpha():
            j += 1
        if j - i >= _DO_DAI_TU_TOI_THIEU:
            vi_tri += [k for k in range(i, j - 1) if s[k] != s[k + 1]]
        i = j
    return vi_tri


def sai_chinh_ta(s: str, khoa: str) -> str:
    """Hoán đúng một cặp ký tự chữ cái liền kề; vị trí chọn tất định theo `khoa`."""
    vi_tri = _cac_vi_tri_hoan_vi(s)
    if not vi_tri:
        raise ValueError(f"không có từ nào đủ điều kiện để gõ sai: {s!r}")
    h = int.from_bytes(hashlib.sha256(khoa.encode("utf-8")).digest()[:8], "big")
    i = vi_tri[h % len(vi_tri)]
    return s[:i] + s[i + 1] + s[i] + s[i + 2:]


def _sinh_cau(variant: str, base: dict[str, Any]) -> str:
    if variant == _VARIANT_KD:
        return bo_dau(base["question"])
    return sai_chinh_ta(base["question"], base["id"])


def _muc(base: dict[str, Any], hau_to: str, variant: str) -> dict[str, Any]:
    return {"id": f"R-{base['id']}-{hau_to}", "group": "robustness", "since": 4,
            "variant_of": base["id"], "variant": variant,
            "question": _sinh_cau(variant, base)}


def sinh_bien_the(base: dict[str, Any]) -> list[dict[str, Any]]:
    return [_muc(base, "kd", _VARIANT_KD), _muc(base, "sc", _VARIANT_SC)]


def kiem_bien_the(questions: list[dict[str, Any]]) -> list[str]:
    """Lỗi cho mỗi biến thể có `question` khác đầu ra của hàm sinh (đề bị sửa tay).

    Biến thể mất câu gốc hoặc có `variant` lạ do `validate` báo; ở đây bỏ qua.
    """
    goc = {q.get("id"): q for q in questions}
    errs = []
    for q in questions:
        if q.get("group") != "robustness":
            continue
        base = goc.get(q.get("variant_of"))
        if base is None or q.get("variant") not in {_VARIANT_KD, _VARIANT_SC} \
                or "question" not in base:
            continue
        if q.get("question") != _sinh_cau(q["variant"], base):
            errs.append(f"{q.get('id', '?')}: câu hỏi biến thể khác đầu ra của "
                        "robustness.py (đề bị sửa tay) — sinh lại bằng script")
    return errs


def main() -> None:
    from run_bench import QUESTIONS, loc_retired  # nhập muộn: run_bench import module này

    with open(QUESTIONS, encoding="utf-8") as f:
        de = yaml.safe_load(f)
    ds = de["questions"] if isinstance(de, dict) else de
    goc = {q["id"]: q for q in loc_retired(ds, 4)}
    muc = [m for bid in BASE_IDS for m in sinh_bien_the(goc[bid])]
    sys.stdout.write(yaml.safe_dump(muc, allow_unicode=True, sort_keys=False, width=1000))


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    main()
