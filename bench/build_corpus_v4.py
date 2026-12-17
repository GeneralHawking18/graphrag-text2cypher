"""Lắp ráp corpus v4 — đúng 23 file lõi (không nhiễu), đóng băng bằng manifest SHA-256.

Lõi v4 = lõi v3 (cùng đường dẫn, cùng hash), bỏ phần nhiễu `nhieu/`. Tái dùng
`quet`/`lech_manifest`/`build` của v3. `corpus_sha` là dấu vân tay của corpus
(không phụ thuộc ngày build), `kiem_corpus` xác minh thư mục corpus còn đúng manifest.

Nội dung `bench/corpus_v4/` không commit (học liệu cá nhân); manifest commit.
Spec: docs/design/2026-11-14-benchmark-v4-chatbot-design.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from build_corpus_v3 import build, lech_manifest, quet, src_manifest

BENCH_DIR = Path(__file__).resolve().parent
NGUON: list[tuple[str, Path]] = [
    ("", Path.home() / "workspaces" / "study" / "mlops" / "docs" / "course"),
]
DICH = BENCH_DIR / "corpus_v4"
MANIFEST = BENCH_DIR / "corpus_v4.manifest.json"


def corpus_sha(manifest_path: Path) -> str:
    """sha256 của các dòng `dst:sha256` sắp theo dst — không phụ thuộc `built_at`."""
    files = json.loads(manifest_path.read_text(encoding="utf-8"))["files"]
    dong = "".join(f"{e['dst']}:{e['sha256']}\n" for e in sorted(files, key=lambda e: e["dst"]))
    return hashlib.sha256(dong.encode("utf-8")).hexdigest()


def kiem_corpus(corpus_root: Path, manifest_path: Path) -> str | None:
    """None khi corpus khớp manifest (đủ file, đúng hash, không thừa .md); ngược lại là thông báo."""
    files = json.loads(manifest_path.read_text(encoding="utf-8"))["files"]
    cho_truoc = {e["dst"]: e["sha256"] for e in files}
    mat, doi = [], []
    for dst, sha in cho_truoc.items():
        f = corpus_root / dst
        if not f.is_file():
            mat.append(dst)
        elif hashlib.sha256(f.read_bytes()).hexdigest() != sha:
            doi.append(dst)
    co_mat = {str(f.relative_to(corpus_root)) for f in corpus_root.rglob("*.md")}
    thua = sorted(co_mat - set(cho_truoc))
    if not (mat or doi or thua):
        return None
    vi_du = (sorted(mat) + sorted(doi) + thua)[:3]
    return f"mất {len(mat)}, đổi {len(doi)}, thừa {len(thua)} file (vd: {vi_du})"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--update", action="store_true",
                    help="chấp nhận nguồn đã đổi: ghi đè manifest — đây là corpus MỚI")
    args = ap.parse_args()
    entries = quet(NGUON)
    lech = lech_manifest(entries, MANIFEST)
    if lech and not args.update:
        raise SystemExit(f"NGUỒN ĐÃ ĐỔI so với manifest: {lech}\n"
                         "Corpus v4 đã đóng băng. Chỉ chạy lại với --update khi chấp "
                         "nhận đây là corpus MỚI (kết quả đo cũ hết so được).")
    build(entries, DICH)
    MANIFEST.write_text(json.dumps({
        "version": 4, "built_at": time.strftime("%Y-%m-%d"),
        "tong_file": len(entries), "tong_bytes": sum(e["bytes"] for e in entries),
        "files": src_manifest(entries),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Corpus v4: {len(entries)} file, {sum(e['bytes'] for e in entries):,} bytes "
          f"→ {DICH}\nManifest: {MANIFEST}" + ("  (đã --update: corpus MỚI)" if lech else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
