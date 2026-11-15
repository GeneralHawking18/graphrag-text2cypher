"""Corpus v4: băm manifest không phụ thuộc ngày build, kiểm corpus khớp manifest, lõi khớp v3."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from build_corpus_v4 import corpus_sha, kiem_corpus

BENCH = Path(__file__).parent.parent


def _dung_corpus(tmp_path):
    """Corpus 2 file + manifest khớp."""
    root = tmp_path / "corpus"
    (root / "01").mkdir(parents=True)
    files = []
    for dst, nd in [("01/a.md", "lõi A"), ("b.md", "lõi B")]:
        (root / dst).write_text(nd, encoding="utf-8")
        files.append({"dst": dst, "sha256": hashlib.sha256(nd.encode()).hexdigest()})
    manifest = tmp_path / "m.json"
    manifest.write_text(json.dumps({"built_at": "2026-11-15", "files": files}), encoding="utf-8")
    return root, manifest, files


def _ghi(path, files, built_at):
    path.write_text(json.dumps({"built_at": built_at, "files": files}), encoding="utf-8")


def test_corpus_sha_khong_phu_thuoc_ngay_build(tmp_path):
    _, _, files = _dung_corpus(tmp_path)
    m1, m2, m3 = tmp_path / "1.json", tmp_path / "2.json", tmp_path / "3.json"
    _ghi(m1, files, "2026-11-15")
    _ghi(m2, list(reversed(files)), "2030-01-01")      # khác ngày và khác thứ tự
    assert corpus_sha(m1) == corpus_sha(m2)
    doi = [dict(files[0], sha256="0" * 64), files[1]]
    _ghi(m3, doi, "2026-11-15")
    assert corpus_sha(m3) != corpus_sha(m1)


def test_kiem_corpus_khop_thi_none(tmp_path):
    root, manifest, _ = _dung_corpus(tmp_path)
    assert kiem_corpus(root, manifest) is None


def test_kiem_corpus_bao_khi_file_doi_noi_dung(tmp_path):
    root, manifest, _ = _dung_corpus(tmp_path)
    (root / "b.md").write_text("ĐÃ SỬA", encoding="utf-8")
    assert "đổi" in kiem_corpus(root, manifest)


def test_kiem_corpus_bao_khi_thua_file_md(tmp_path):
    root, manifest, _ = _dung_corpus(tmp_path)
    (root / "c.md").write_text("lạ", encoding="utf-8")
    assert "thừa" in kiem_corpus(root, manifest)


def test_loi_v4_khop_loi_v3():
    v4, v3 = BENCH / "corpus_v4.manifest.json", BENCH / "corpus_v3.manifest.json"
    if not (v4.exists() and v3.exists()):
        pytest.skip("thiếu manifest v3 hoặc v4")
    m4, m3 = json.loads(v4.read_text()), json.loads(v3.read_text())
    cap3 = {(e["dst"], e["sha256"]) for e in m3["files"]}
    assert all((e["dst"], e["sha256"]) in cap3 for e in m4["files"])
    assert m4["tong_file"] == 23
