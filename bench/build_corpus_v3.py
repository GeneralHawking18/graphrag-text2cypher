"""Lắp ráp corpus v3 và đóng băng bằng manifest SHA-256.

Corpus v3 = lõi chứa đáp án (23 file khoá học MLOps, GIỮ NGUYÊN đường dẫn tương
đối để trường `source` của đề v2 không phải sửa) + nhiễu cùng miền copy vào
`nhieu/<slug>/`. Nguồn là các thư mục học liệu SỐNG — người dùng còn sửa hằng
ngày — nên đóng băng bằng manifest: chạy lại script mà nguồn đã đổi so với
manifest là LỖI, chỉ `--update` khi chấp nhận đây là một corpus MỚI (mọi kết quả
đo trên corpus cũ hết so được, phải chạy lại mốc).

Nội dung `bench/corpus_v3/` không commit (2MB học liệu cá nhân); manifest commit.
Trường `src` trong manifest ghi tương đối với `~/workspaces/study` (chỉ để tra nguồn;
việc đối chiếu corpus chỉ dùng `dst` và `sha256`).
Kết quả và bối cảnh: docs/experiments/EXP-008-moc-de-v3.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
DICH = BENCH_DIR / "corpus_v3"
MANIFEST = BENCH_DIR / "corpus_v3.manifest.json"

_STUDY = Path.home() / "workspaces" / "study"
NGUON: list[tuple[str, Path]] = [
    ("", _STUDY / "mlops" / "docs" / "course"),
    ("nhieu/ai_reliability", _STUDY / "ai_realiability_engineering"),
    ("nhieu/llm", _STUDY / "llm"),
    ("nhieu/rag", _STUDY / "rag"),
    ("nhieu/k8s", _STUDY / "distributed-system"),
]

# Thư mục môi trường/cache — trạng thái máy, không phải học liệu: license tiếng Anh
# trong .venv vừa không "cùng miền, cùng tiếng Việt" vừa làm manifest trôi theo pip.
BO_QUA = frozenset({".venv", "venv", ".git", ".pytest_cache", "__pycache__", "node_modules"})


def quet(nguon: list[tuple[str, Path]]) -> list[dict]:
    """Liệt kê mọi file .md của các nguồn, kèm hash — thứ tự ổn định theo đường dẫn.

    Raises:
        SystemExit: nguồn không tồn tại hoặc không có file .md nào — trỏ sai chỗ
            thì corpus lắp ra vô nghĩa, chết ngay tại đây.
    """
    entries: list[dict] = []
    for prefix, root in nguon:
        files = sorted(root.rglob("*.md")) if root.is_dir() else []
        filtered_files = []
        for f in files:
            if any(p in BO_QUA for p in f.relative_to(root).parts):
                continue
            filtered_files.append(f)
        if not filtered_files:
            raise SystemExit(f"Nguồn {root} không tồn tại hoặc không có file .md nào.")
        for f in filtered_files:
            dst = str(Path(prefix) / f.relative_to(root)) if prefix else str(f.relative_to(root))
            entries.append({"src": str(f), "dst": dst,
                            "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                            "bytes": f.stat().st_size})
    return entries


def src_manifest(entries: list[dict]) -> list[dict]:
    """Bản ghi cho manifest: `src` tương đối với `_STUDY`, không lộ đường dẫn tuyệt đối của máy."""
    out = []
    for e in entries:
        src = Path(e["src"])
        try:
            src_rel = str(src.relative_to(_STUDY))
        except ValueError:
            src_rel = src.name
        out.append({**e, "src": src_rel})
    return out


def lech_manifest(entries: list[dict], manifest_path: Path) -> str | None:
    """Nguồn hiện tại có lệch với manifest đã đóng băng không. None = chưa có/khớp."""
    if not manifest_path.exists():
        return None
    cu = {e["dst"]: e["sha256"] for e in json.loads(manifest_path.read_text())["files"]}
    moi = {e["dst"]: e["sha256"] for e in entries}
    if cu == moi:
        return None
    them = sorted(set(moi) - set(cu))
    mat = sorted(set(cu) - set(moi))
    doi = sorted(d for d in cu.keys() & moi.keys() if cu[d] != moi[d])
    vi_du = (them + mat + doi)[:3]
    return f"thêm {len(them)}, mất {len(mat)}, đổi {len(doi)} file (vd: {vi_du})"


def build(entries: list[dict], dich: Path) -> None:
    """Copy toàn bộ entries vào thư mục đích — xoá sạch đích trước cho tái lập."""
    if dich.exists():
        shutil.rmtree(dich)
    for e in entries:
        out = dich / e["dst"]
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(e["src"], out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--update", action="store_true",
                    help="chấp nhận nguồn đã đổi: ghi đè manifest — đây là corpus MỚI")
    args = ap.parse_args()
    entries = quet(NGUON)
    lech = lech_manifest(entries, MANIFEST)
    if lech and not args.update:
        raise SystemExit(f"NGUỒN ĐÃ ĐỔI so với manifest: {lech}\n"
                         "Corpus v3 đã đóng băng. Chỉ chạy lại với --update khi chấp "
                         "nhận đây là corpus MỚI (kết quả đo cũ hết so được).")
    build(entries, DICH)
    MANIFEST.write_text(json.dumps({
        "version": 3, "built_at": time.strftime("%Y-%m-%d"),
        "tong_file": len(entries), "tong_bytes": sum(e["bytes"] for e in entries),
        "files": src_manifest(entries),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Corpus v3: {len(entries)} file, {sum(e['bytes'] for e in entries):,} bytes "
          f"→ {DICH}\nManifest: {MANIFEST}" + ("  (đã --update: corpus MỚI)" if lech else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
