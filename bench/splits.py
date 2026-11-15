"""Chia bộ đề thành `dev` (dùng hằng ngày) và `holdout` (giữ kín để bắt việc khớp đề).

Tất định, phân tầng theo (nhóm, là-câu-gốc-S01..S12), và bền: câu đã có trong
`splits.json` ở tập nào thì ở mãi tập đó qua các phiên bản đề. Biến thể gõ lỗi theo
tập của câu gốc; chuỗi nhiều lượt chỉ có một mục, khoá là id chuỗi.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from robustness import BASE_IDS

BENCH_DIR = Path(__file__).parent
SPLITS_FILE = BENCH_DIR / "splits.json"
QUESTIONS = BENCH_DIR / "questions.yaml"
VERSION = 4
TAP = ("dev", "holdout")


def gan_split(questions: list[dict[str, Any]],
              da_co: dict[str, str] | None = None) -> dict[str, str]:
    """Gán tập cho từng câu; giữ nguyên `da_co`, câu mới chia xen kẽ theo tầng."""
    out = dict(da_co or {})
    goc = [q for q in questions if not q.get("variant_of")]
    tang: dict[tuple[str, bool], list[str]] = {}
    for q in goc:
        if q["id"] not in out:
            tang.setdefault((q.get("group", ""), q["id"] in BASE_IDS), []).append(q["id"])
    for ids in tang.values():
        ids.sort(key=lambda i: hashlib.sha256(i.encode("utf-8")).hexdigest())
        for k, i in enumerate(ids):
            out[i] = TAP[k % 2]
    for q in questions:
        if q.get("variant_of") and q["id"] not in out:
            if q["variant_of"] not in out:
                raise ValueError(f"biến thể {q['id']} trỏ tới câu gốc {q['variant_of']} không có trong đề")
            out[q["id"]] = out[q["variant_of"]]
    return out


def nap_split(path: Path | None = None) -> dict[str, str]:
    """Đọc splits.json; file vắng thì `{}`."""
    p = path or SPLITS_FILE
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))["splits"]


def split_cua(unit: dict[str, Any], splits: dict[str, str]) -> str:
    """Tập của một đơn vị chấm; lượt trong chuỗi tra theo id chuỗi."""
    return splits[unit.get("chain") or unit["id"]]


def _kiem_phep_gan(questions: list[dict[str, Any]], da_co: dict[str, str],
                   moi: dict[str, str]) -> list[str]:
    """Liệt kê phép gán đã có bị đổi, hoặc biến thể lệch tập với câu gốc."""
    loi = [f"{i}: {t} -> {moi.get(i)}" for i, t in da_co.items() if moi.get(i) != t]
    for q in questions:
        g = q.get("variant_of")
        if g and moi.get(q["id"]) != moi.get(g):
            loi.append(f"{q['id']}: {moi.get(q['id'])} khác câu gốc {g} ({moi.get(g)})")
    return loi


def main(argv: list[str] | None = None, questions_path: Path | None = None,
         out_path: Path | None = None) -> int:
    ap = argparse.ArgumentParser(description="Chia dev/holdout")
    ap.add_argument("--write", action="store_true", help="ghi splits.json")
    args = ap.parse_args(argv)
    if not args.write:
        ap.print_help()
        return 0
    import yaml
    from run_bench import loc_retired  # nhập muộn: run_bench sẽ import splits

    doc = yaml.safe_load((questions_path or QUESTIONS).read_text(encoding="utf-8"))
    questions = loc_retired(doc["questions"], doc["meta"]["version"])
    dich = out_path or SPLITS_FILE
    da_co = nap_split(dich)
    moi = gan_split(questions, da_co)
    loi = _kiem_phep_gan(questions, da_co, moi)
    if loi:
        print("Từ chối ghi — sẽ đổi phép gán đã có:\n  " + "\n  ".join(loi), file=sys.stderr)
        return 1
    dich.write_text(json.dumps({"version": VERSION, "splits": dict(sorted(moi.items()))},
                               ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    n = sum(1 for v in moi.values() if v == "dev")
    print(f"Đã ghi {dich}: {n} dev, {len(moi) - n} holdout")
    return 0


if __name__ == "__main__":
    sys.exit(main())
