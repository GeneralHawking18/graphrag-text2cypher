"""Lắp ráp corpus v3: đúng layout, manifest đúng hash, và báo lỗi khi nguồn trôi."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from build_corpus_v3 import build, lech_manifest, quet


def _nguon(tmp_path):
    loi = tmp_path / "loi"
    (loi / "01-design").mkdir(parents=True)
    (loi / "01-design" / "a.md").write_text("lõi A", encoding="utf-8")
    nhieu = tmp_path / "rag"
    nhieu.mkdir()
    (nhieu / "b.md").write_text("nhiễu B", encoding="utf-8")
    return [("", loi), ("nhieu/rag", nhieu)]


def test_quet_giu_duong_dan_loi_va_prefix_nhieu(tmp_path):
    entries = quet(_nguon(tmp_path))
    assert [e["dst"] for e in entries] == ["01-design/a.md", "nhieu/rag/b.md"]
    assert all(len(e["sha256"]) == 64 and e["bytes"] > 0 for e in entries)


def test_quet_bao_loi_khi_nguon_rong(tmp_path):
    rong = tmp_path / "rong"
    rong.mkdir()
    import pytest
    with pytest.raises(SystemExit):
        quet([("", rong)])


def test_build_copy_dung_noi_dung(tmp_path):
    entries = quet(_nguon(tmp_path))
    dich = tmp_path / "corpus_v3"
    build(entries, dich)
    assert (dich / "01-design" / "a.md").read_text(encoding="utf-8") == "lõi A"
    assert (dich / "nhieu" / "rag" / "b.md").read_text(encoding="utf-8") == "nhiễu B"


def test_lech_manifest_none_khi_chua_co_va_khi_khop(tmp_path):
    entries = quet(_nguon(tmp_path))
    mf = tmp_path / "m.json"
    assert lech_manifest(entries, mf) is None          # chưa có manifest
    mf.write_text(json.dumps({"files": entries}), encoding="utf-8")
    assert lech_manifest(entries, mf) is None          # khớp


def test_lech_manifest_bao_khi_nguon_doi(tmp_path):
    nguon = _nguon(tmp_path)
    entries = quet(nguon)
    mf = tmp_path / "m.json"
    mf.write_text(json.dumps({"files": entries}), encoding="utf-8")
    (nguon[0][1] / "01-design" / "a.md").write_text("ĐÃ SỬA", encoding="utf-8")
    lech = lech_manifest(quet(nguon), mf)
    assert lech is not None and "đổi 1" in lech


def test_quet_bo_qua_thu_muc_moi_truong(tmp_path):
    loi = tmp_path / "loi"
    (loi / ".venv" / "lib").mkdir(parents=True)
    (loi / ".venv" / "lib" / "LICENSE.md").write_text("MIT", encoding="utf-8")
    (loi / "notes").mkdir()
    (loi / "notes" / "a.md").write_text("học liệu", encoding="utf-8")
    entries = quet([("", loi)])
    assert [e["dst"] for e in entries] == ["notes/a.md"]
