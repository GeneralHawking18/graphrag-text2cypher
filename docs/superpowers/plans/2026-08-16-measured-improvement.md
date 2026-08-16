# Kế hoạch triển khai — skill `measured-improvement`

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dựng thủ tục bắt buộc cho mọi cải tiến — đặt tên, đo trước, sửa, đo sau, gate, ghi sổ — gồm skill, cửa chặn bằng máy trong runner, và khung sổ thí nghiệm.

**Architecture:** Ba thành phần tách theo vòng đời. Cửa chặn nằm trong `bench/run_bench.py` dưới dạng chế độ `--gate`, dựng trên một hàm `diff()` thuần được tách ra từ `compare()` hiện có (hàm này đang in thẳng ra màn hình, không trả về gì). Sổ là markdown trong `docs/experiments/`. Thủ tục là `.claude/skills/measured-improvement/SKILL.md`.

**Tech Stack:** Python 3.13, pytest 9.1.1 (qua môi trường `services/chat-service`), stdlib `json`/`argparse`/`pathlib`. Không thêm phụ thuộc mới.

**Spec:** `docs/superpowers/specs/2026-08-16-measured-improvement-design.md`

## Global Constraints

- Mọi nội dung tài liệu, docstring, thông điệp in ra màn hình và commit message viết **tiếng Việt** có dấu đầy đủ. Tên hàm, biến, file, ID giữ tiếng Anh.
- Biên nhiễu đọc từ `bench/noise.json` — **ngoài** `bench/results/`, vì runner đang `RESULTS_DIR.glob("*.json")` (dòng 314) để tìm lần chạy trước.
- Không có `bench/noise.json` → ngưỡng tạm `DEFAULT_BAND = 5.0` cho mọi chỉ số, **và in cảnh báo ở mỗi lần chạy gate**.
- Năm khoá chỉ số, đúng thứ tự này ở mọi nơi: `answer_recall`, `single_hop`, `multi_hop`, `overview`, `abstention`.
- Phán quyết ba trạng thái với exit code: `PASS` → 0, `NEUTRAL` → 1, `FAIL` → 2.
- ID thí nghiệm dạng `EXP-<3 chữ số>-<slug>`, ví dụ `EXP-004-chunk-window`.
- Không sửa `questions.yaml` — bộ đề đã đóng băng (spec benchmark §3 N4).
- Không đụng vào `services/ingest-service/sweep_tmp.py` (bản nháp của người dùng, vẫn untracked).
- `bench/results/*.json` **được theo dõi bởi git**, có chủ đích: mốc phải sống lâu hơn phiên làm việc, và spec benchmark §7.2 gắn mỗi kết quả với một commit. Mỗi file ~40–60 KB (40 câu, mỗi câu giữ 400 ký tự đầu của câu trả lời). Thư mục này mọc thêm một file mỗi lần chạy — khi nào nặng thì lọc bớt các lần chạy trung gian, đừng thêm `.gitignore` vì mất mốc là mất khả năng so.
- `run_id` giữ đúng dạng `<thời gian>-<hệ>-<sha>`. ID thí nghiệm chỉ vào tên file và trường `exp`, không vào `run_id` — nếu không, phần tử cuối khi tách bằng dấu gạch không còn là SHA.
- Lệnh chạy test, từ thư mục gốc kho:
  `uv run --project services/chat-service pytest bench/tests -q`

---

## Cấu trúc file

| File | Trách nhiệm |
|---|---|
| `bench/run_bench.py` (sửa) | thêm `diff`/`print_diff`/`load_noise`/`noise_band`/`classify`/`verdict`/`build_result_doc` và ba cờ CLI mới |
| `bench/tests/conftest.py` (mới) | đưa `bench/` vào `sys.path`; helper dựng dữ liệu kết quả giả |
| `bench/tests/test_gate.py` (mới) | test cho toàn bộ hàm thuần nói trên |
| `bench/noise.json` (sinh lúc chạy) | biên nhiễu đo được |
| `docs/experiments/README.md` (mới) | bảng tổng, một dòng mỗi thí nghiệm |
| `docs/experiments/EXP-001-chunk-window.md` (mới) | biên bản thí nghiệm đang dở, ghi ngược |
| `docs/knowledge/README.md` (mới) | mục lục bài học |
| `.claude/skills/measured-improvement/SKILL.md` (mới) | thủ tục bảy bước |

Mọi hàm mới đều **thuần** (nhận dict, trả dict/str) và tách khỏi phần in ấn — đó là lý do test được mà không cần Docker, Neo4j hay lượt gọi LLM nào.

---

### Task 1: Tách logic so sánh khỏi phần in

**Files:**
- Create: `bench/tests/conftest.py`
- Create: `bench/tests/test_gate.py`
- Modify: `bench/run_bench.py:168-193` (hàm `compare`)

**Interfaces:**
- Consumes: định dạng JSON kết quả do `summarize()` sinh (`run_bench.py:116-139`)
- Produces:
  - `GROUPS: list[tuple[str, str]]` — 4 cặp (khoá, nhãn tiếng Việt)
  - `METRIC_KEYS: list[str]` — 5 khoá chỉ số
  - `metric_pct(run: dict, key: str) -> float`
  - `diff(a: dict, b: dict) -> dict`
  - `print_diff(d: dict) -> None`

- [ ] **Step 1: Viết conftest dựng dữ liệu giả**

Tạo `bench/tests/conftest.py`:

```python
"""Đưa `bench/` vào sys.path và dựng dữ liệu kết quả giả cho test.

Test ở đây chỉ chạm các hàm THUẦN của runner — không gọi API, không cần Docker.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))


def make_run(
    run_id: str = "20260816-100000-graphrag-aaaaaaa",
    single: float = 60.0,
    multi: float = 40.0,
    overview: float = 50.0,
    abstention: float = 80.0,
    recall: float = 50.0,
    passed: dict[str, bool] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Dựng một tài liệu kết quả tối thiểu, đúng hình dạng `summarize()` sinh ra."""
    def grp(pct: float) -> dict[str, Any]:
        return {"pass": 0, "total": 10, "pct": pct}

    passed = passed if passed is not None else {"S01": True, "S02": False}
    doc: dict[str, Any] = {
        "run_id": run_id,
        "system": "graphrag",
        "questions_version": 1,
        "git": run_id.split("-")[-1],
        "summary": {
            "answer_recall": recall,
            "single_hop": grp(single),
            "multi_hop": grp(multi),
            "overview": grp(overview),
            "abstention": grp(abstention),
            "hallucination_rate": 0.0,
            "latency_ms": {"p50": 1000, "p95": 2000, "max": 3000},
        },
        "results": [
            {"id": qid, "group": "single_hop", "passed": ok, "reason": "", "latency_ms": 1000}
            for qid, ok in passed.items()
        ],
    }
    doc.update(extra)
    return doc
```

- [ ] **Step 2: Viết test thất bại cho `diff`**

Tạo `bench/tests/test_gate.py`:

```python
"""Test cho cửa chặn: so sánh, biên nhiễu, phán quyết."""
from __future__ import annotations

from conftest import make_run

import run_bench


def test_diff_tinh_chenh_lech_tung_nhom():
    a = make_run(single=66.7, multi=41.7, recall=54.2)
    b = make_run(run_id="20260816-110000-graphrag-bbbbbbb", single=58.3, multi=47.9, recall=53.1)

    d = run_bench.diff(a, b)

    assert d["metrics"]["single_hop"]["delta"] == -8.4
    assert d["metrics"]["multi_hop"]["delta"] == 6.2
    assert d["metrics"]["answer_recall"]["before"] == 54.2
    assert d["metrics"]["answer_recall"]["after"] == 53.1
    assert d["before_run"] == "20260816-100000-graphrag-aaaaaaa"
    assert d["after_run"] == "20260816-110000-graphrag-bbbbbbb"


def test_diff_liet_ke_cau_doi_trang_thai():
    a = make_run(passed={"S01": True, "S02": False, "S03": True})
    b = make_run(passed={"S01": False, "S02": True, "S03": True})

    d = run_bench.diff(a, b)

    assert d["fixed"] == ["S02"]
    assert d["broke"] == ["S01"]
```

- [ ] **Step 3: Chạy test, xác nhận nó trượt**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: FAIL — `AttributeError: module 'run_bench' has no attribute 'diff'`

- [ ] **Step 4: Thêm hằng số và hàm `diff`**

Trong `bench/run_bench.py`, ngay dưới `ABSTAIN_MARKERS` (sau dòng 52), thêm:

```python
# Bốn nhóm in theo thứ tự này ở mọi bảng. Nhãn tách khỏi khoá để đổi cách hiển thị
# không phải đụng vào logic tính toán.
GROUPS = [
    ("single_hop", "Một bước"),
    ("multi_hop", "Nhiều bước ★"),
    ("overview", "Tổng quan"),
    ("abstention", "Ngoài phạm vi"),
]

# Năm chỉ số mà gate xét. `answer_recall` là số tổng, nằm ở tầng khác trong JSON nên
# `metric_pct` phải phân biệt — xem hàm đó.
METRIC_KEYS = ["answer_recall"] + [k for k, _ in GROUPS]
```

Rồi thay toàn bộ hàm `compare` (dòng 168–193) bằng ba hàm sau:

```python
def metric_pct(run: dict[str, Any], key: str) -> float:
    """Lấy giá trị phần trăm của một chỉ số, bất kể nó nằm ở tầng nào trong JSON."""
    s = run["summary"]
    return float(s[key] if key == "answer_recall" else s[key]["pct"])


def diff(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Chênh lệch giữa hai lần chạy. Thuần: nhận dict, trả dict, không in gì.

    Tách khỏi phần in để `--compare` và `--gate` dùng chung một phép tính — hai chỗ
    tính riêng thì sớm muộn cũng lệch nhau.
    """
    metrics = {
        key: {
            "before": metric_pct(a, key),
            "after": metric_pct(b, key),
            "delta": round(metric_pct(b, key) - metric_pct(a, key), 1),
        }
        for key in METRIC_KEYS
    }

    pa = {r["id"]: r["passed"] for r in a["results"]}
    pb = {r["id"]: r["passed"] for r in b["results"]}
    return {
        "before_run": a["run_id"],
        "after_run": b["run_id"],
        "metrics": metrics,
        "fixed": sorted(i for i in pb if pb[i] and not pa.get(i, False)),
        "broke": sorted(i for i in pb if not pb[i] and pa.get(i, False)),
    }


def print_diff(d: dict[str, Any]) -> None:
    """In bảng chênh lệch giữa hai lần chạy."""
    print(f"\n{d['before_run']}  →  {d['after_run']}\n")
    print(f"{'chỉ số':<24}{'trước':>9}{'sau':>9}{'chênh':>9}")
    print("─" * 51)
    for key, label in GROUPS:
        m = d["metrics"][key]
        print(f"{label:<24}{m['before']:>8.1f}%{m['after']:>8.1f}%{m['delta']:>+8.1f}")
    print("─" * 51)
    m = d["metrics"]["answer_recall"]
    print(f"{'ANSWER RECALL':<24}{m['before']:>8.1f}%{m['after']:>8.1f}%{m['delta']:>+8.1f}")

    # Câu nào đổi trạng thái — quan trọng hơn con số tổng, vì nó chỉ ra CHỖ nào đổi
    if d["fixed"]:
        print(f"\n✅ mới đạt ({len(d['fixed'])}): {', '.join(d['fixed'])}")
    if d["broke"]:
        print(f"❌ mới trượt ({len(d['broke'])}): {', '.join(d['broke'])}")
    if not d["fixed"] and not d["broke"]:
        print("\nKhông câu nào đổi trạng thái.")
```

- [ ] **Step 5: Nối `--compare` vào hàm mới**

Trong `main()`, thay khối:

```python
    if args.compare:
        compare(Path(args.compare[0]), Path(args.compare[1]))
        return 0
```

bằng:

```python
    if args.compare:
        a = json.loads(Path(args.compare[0]).read_text(encoding="utf-8"))
        b = json.loads(Path(args.compare[1]).read_text(encoding="utf-8"))
        print_diff(diff(a, b))
        return 0
```

- [ ] **Step 6: Chạy test, xác nhận đạt**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: PASS, 2 passed

- [ ] **Step 7: Kiểm bộ đề vẫn chạy được (không hồi quy phần cũ)**

Run: `uv run --project services/chat-service python bench/run_bench.py --dry-run`
Expected: in `Bộ đề v1 đóng băng 2026-08-12: 40 câu — ...` rồi `Bộ đề hợp lệ.`

- [ ] **Step 8: Commit**

```bash
git add bench/run_bench.py bench/tests/conftest.py bench/tests/test_gate.py
git commit -m "refactor(bench): tách phép tính chênh lệch khỏi phần in

compare() in thẳng ra màn hình nên gate không dùng lại được. Tách thành
diff() thuần và print_diff(), --compare giữ nguyên hành vi.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: Biên nhiễu

**Files:**
- Modify: `bench/run_bench.py` (thêm hằng số và hai hàm sau `diff`)
- Modify: `bench/tests/test_gate.py` (thêm test)

**Interfaces:**
- Consumes: `METRIC_KEYS`, `metric_pct` (Task 1)
- Produces:
  - `NOISE_FILE: Path` — `bench/noise.json`
  - `DEFAULT_BAND: float` — `5.0`
  - `load_noise(path: Path | None = None) -> tuple[dict[str, float], bool]` trả `(biên, dùng_ngưỡng_tạm)`
  - `noise_band(runs: list[dict]) -> dict[str, float]`

- [ ] **Step 1: Viết test thất bại**

Thêm vào cuối `bench/tests/test_gate.py`:

```python
def test_noise_band_lay_bien_do_max_tru_min():
    runs = [
        make_run(single=45.1, recall=45.1),
        make_run(single=47.2, recall=47.2),
        make_run(single=46.0, recall=46.0),
    ]

    band = run_bench.noise_band(runs)

    assert band["single_hop"] == 2.1
    assert band["answer_recall"] == 2.1


def test_load_noise_khong_co_file_thi_dung_nguong_tam(tmp_path):
    band, tam = run_bench.load_noise(tmp_path / "khong-ton-tai.json")

    assert tam is True
    assert set(band) == set(run_bench.METRIC_KEYS)
    assert all(v == run_bench.DEFAULT_BAND for v in band.values())


def test_load_noise_doc_duoc_file_da_do(tmp_path):
    import json

    p = tmp_path / "noise.json"
    p.write_text(json.dumps({
        "measured_at": "2026-08-16", "git": "aaaaaaa", "runs": 3,
        "band": {"answer_recall": 2.1, "single_hop": 4.2},
    }), encoding="utf-8")

    band, tam = run_bench.load_noise(p)

    assert tam is False
    assert band["single_hop"] == 4.2
    # khoá thiếu trong file rơi về ngưỡng tạm, không nổ
    assert band["multi_hop"] == run_bench.DEFAULT_BAND
```

- [ ] **Step 2: Chạy test, xác nhận trượt**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: FAIL — `AttributeError: module 'run_bench' has no attribute 'noise_band'`

- [ ] **Step 3: Cài đặt**

Thêm vào `bench/run_bench.py`, ngay sau `RESULTS_DIR = BENCH_DIR / "results"` (dòng 44):

```python
# Ngoài RESULTS_DIR có chủ đích: runner glob("*.json") trên thư mục đó để tìm lần chạy
# trước, để noise.json vào trong sẽ bị nhặt nhầm thành một kết quả chạy.
NOISE_FILE = BENCH_DIR / "noise.json"

# Ngưỡng dùng khi chưa đo nhiễu. Là số phỏng đoán — mọi lần dùng đều in cảnh báo.
DEFAULT_BAND = 5.0
```

Và thêm hai hàm, đặt sau `print_diff`:

```python
def noise_band(runs: list[dict[str, Any]]) -> dict[str, float]:
    """Biên dao động của hệ khi KHÔNG sửa gì: max − min qua các lần chạy.

    Con số này quyết định mọi kết luận về sau — cải tiến nhỏ hơn biên là nhiễu, không
    phải cải tiến (spec benchmark §5.6).
    """
    return {
        key: round(max(metric_pct(r, key) for r in runs)
                   - min(metric_pct(r, key) for r in runs), 1)
        for key in METRIC_KEYS
    }


def load_noise(path: Path | None = None) -> tuple[dict[str, float], bool]:
    """Đọc biên nhiễu đã đo.

    Returns:
        (biên theo từng chỉ số, có đang dùng ngưỡng tạm không)
    """
    path = path or NOISE_FILE
    if not path.exists():
        return {k: DEFAULT_BAND for k in METRIC_KEYS}, True
    doc = json.loads(path.read_text(encoding="utf-8"))
    band = doc.get("band", {})
    return {k: float(band.get(k, DEFAULT_BAND)) for k in METRIC_KEYS}, False
```

- [ ] **Step 4: Chạy test, xác nhận đạt**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: PASS, 5 passed

- [ ] **Step 5: Thêm cờ `--noise-band`**

Trong `main()`, thêm vào phần khai báo tham số, sau dòng `--compare-systems`:

```python
    ap.add_argument("--noise-band", nargs="+", metavar="FILE",
                    help="đo biên nhiễu từ ≥3 lần chạy CÙNG cấu hình, ghi bench/noise.json")
```

Và thêm nhánh xử lý, ngay sau nhánh `--compare-systems`:

```python
    if args.noise_band:
        if len(args.noise_band) < 3:
            print("Cần ít nhất 3 lần chạy để đo biên nhiễu.")
            return 1
        runs = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.noise_band]
        band = noise_band(runs)
        NOISE_FILE.write_text(json.dumps({
            "measured_at": time.strftime("%Y-%m-%d"),
            "git": git_rev(),
            "runs": len(runs),
            "band": band,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nBiên nhiễu qua {len(runs)} lần chạy:")
        for key, label in [("answer_recall", "ANSWER RECALL"), *GROUPS]:
            print(f"  {label:<24}±{band[key]:>5.1f}")
        print(f"\nĐã ghi: {NOISE_FILE}")
        return 0
```

- [ ] **Step 6: Kiểm bằng tay với ba file dựng sẵn**

```bash
mkdir -p /tmp/nb && uv run --project services/chat-service python - <<'PY'
import json, sys
sys.path.insert(0, "bench/tests")
from conftest import make_run
for i, v in enumerate([45.1, 47.2, 46.0], 1):
    p = f"/tmp/nb/r{i}.json"
    open(p, "w").write(json.dumps(make_run(single=v, recall=v), ensure_ascii=False))
PY
uv run --project services/chat-service python bench/run_bench.py --noise-band /tmp/nb/r1.json /tmp/nb/r2.json /tmp/nb/r3.json
```

Expected: in `ANSWER RECALL ±  2.1`, `Một bước ±  2.1`, và ghi `bench/noise.json`

- [ ] **Step 7: Xoá file nhiễu vừa sinh (nó là số giả)**

```bash
rm bench/noise.json /tmp/nb/r1.json /tmp/nb/r2.json /tmp/nb/r3.json && rmdir /tmp/nb
```

- [ ] **Step 8: Commit**

```bash
git add bench/run_bench.py bench/tests/test_gate.py
git commit -m "feat(bench): đo và đọc biên dao động của hệ

--noise-band tính max−min qua ≥3 lần chạy cùng cấu hình, ghi bench/noise.json.
Chưa đo thì rơi về ngưỡng tạm 5,0.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: Phán quyết ba trạng thái

**Files:**
- Modify: `bench/run_bench.py` (thêm hai hàm và một hằng sau `load_noise`)
- Modify: `bench/tests/test_gate.py`

**Interfaces:**
- Consumes: `METRIC_KEYS`, `diff` (Task 1), `load_noise` (Task 2)
- Produces:
  - `classify(delta: float, band: float) -> str` — trả `"up"` | `"noise"` | `"down"`
  - `verdict(d: dict, band: dict[str, float]) -> str` — trả `"PASS"` | `"NEUTRAL"` | `"FAIL"`
  - `EXIT_CODE: dict[str, int]`

- [ ] **Step 1: Viết test thất bại**

Thêm vào cuối `bench/tests/test_gate.py`:

```python
def test_classify_ba_nhan():
    assert run_bench.classify(6.2, 2.1) == "up"
    assert run_bench.classify(1.4, 3.5) == "noise"
    assert run_bench.classify(-8.4, 4.2) == "down"
    # đúng bằng biên vẫn là nhiễu — biên là ngưỡng phải VƯỢT
    assert run_bench.classify(2.1, 2.1) == "noise"
    assert run_bench.classify(-2.1, 2.1) == "noise"


def _band(v: float = 2.0) -> dict[str, float]:
    return {k: v for k in run_bench.METRIC_KEYS}


def test_verdict_fail_khi_co_hoi_quy():
    a = make_run(single=66.7, multi=41.7, recall=54.2)
    b = make_run(single=58.3, multi=47.9, recall=53.1)

    assert run_bench.verdict(run_bench.diff(a, b), _band()) == "FAIL"


def test_verdict_pass_khi_co_tang_that_va_khong_hoi_quy():
    a = make_run(single=66.7, multi=41.7, recall=54.2)
    b = make_run(single=66.7, multi=47.9, recall=58.0)

    assert run_bench.verdict(run_bench.diff(a, b), _band()) == "PASS"


def test_verdict_neutral_khi_moi_thay_doi_deu_trong_nhieu():
    a = make_run(single=66.7, multi=41.7, recall=54.2)
    b = make_run(single=67.5, multi=42.9, recall=55.1)

    assert run_bench.verdict(run_bench.diff(a, b), _band()) == "NEUTRAL"


def test_exit_code_khop_voi_phan_quyet():
    assert run_bench.EXIT_CODE["PASS"] == 0
    assert run_bench.EXIT_CODE["NEUTRAL"] == 1
    assert run_bench.EXIT_CODE["FAIL"] == 2
```

- [ ] **Step 2: Chạy test, xác nhận trượt**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: FAIL — `AttributeError: module 'run_bench' has no attribute 'classify'`

- [ ] **Step 3: Cài đặt**

Thêm vào `bench/run_bench.py` sau `load_noise`:

```python
# Ba trạng thái chứ không phải đạt/trượt: "không hỏng gì" khác hẳn "tốt lên", gộp lại
# thì mọi thay đổi vô thưởng vô phạt đều được ghi công.
EXIT_CODE = {"PASS": 0, "NEUTRAL": 1, "FAIL": 2}


def classify(delta: float, band: float) -> str:
    """Xếp một chênh lệch vào ba nhãn, lấy biên nhiễu làm mốc."""
    if delta > band:
        return "up"
    if delta < -band:
        return "down"
    return "noise"


def verdict(d: dict[str, Any], band: dict[str, float]) -> str:
    """Phán quyết cho một lần so sánh.

    FAIL nếu bất kỳ chỉ số nào hồi quy — kể cả khi chỉ số khác tăng mạnh. Đây chính là
    ràng buộc "không câu nào ở single_hop mới trượt" của spec benchmark §8.4.
    """
    labels = [classify(d["metrics"][k]["delta"], band[k]) for k in METRIC_KEYS]
    if "down" in labels:
        return "FAIL"
    if "up" in labels:
        return "PASS"
    return "NEUTRAL"
```

- [ ] **Step 4: Chạy test, xác nhận đạt**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: PASS, 10 passed

- [ ] **Step 5: Commit**

```bash
git add bench/run_bench.py bench/tests/test_gate.py
git commit -m "feat(bench): phán quyết ba trạng thái theo biên nhiễu

PASS/NEUTRAL/FAIL thay cho đạt-trượt: không hồi quy mà cũng không tăng thật
thì chưa chứng minh được gì.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: Chế độ `--gate`

**Files:**
- Modify: `bench/run_bench.py` (thêm `print_gate`, cờ CLI, nhánh xử lý)
- Modify: `bench/tests/test_gate.py`

**Interfaces:**
- Consumes: `diff`, `load_noise`, `classify`, `verdict`, `EXIT_CODE`
- Produces: `print_gate(d: dict, band: dict[str, float], dung_nguong_tam: bool) -> str` — in bảng và trả phán quyết

- [ ] **Step 1: Viết test thất bại**

Thêm vào cuối `bench/tests/test_gate.py`:

```python
def test_print_gate_in_nhan_va_tra_phan_quyet(capsys):
    a = make_run(single=66.7, multi=41.7, recall=54.2)
    b = make_run(single=58.3, multi=47.9, recall=53.1)

    kq = run_bench.print_gate(run_bench.diff(a, b), _band(2.0), False)
    out = capsys.readouterr().out

    assert kq == "FAIL"
    assert "❌" in out
    assert "FAIL" in out
    assert "ngưỡng tạm" not in out


def test_print_gate_canh_bao_khi_chua_do_nhieu(capsys):
    a = make_run()
    b = make_run()

    run_bench.print_gate(run_bench.diff(a, b), _band(5.0), True)

    assert "ngưỡng tạm" in capsys.readouterr().out
```

- [ ] **Step 2: Chạy test, xác nhận trượt**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: FAIL — `AttributeError: module 'run_bench' has no attribute 'print_gate'`

- [ ] **Step 3: Cài đặt `print_gate`**

Thêm vào `bench/run_bench.py` sau `verdict`:

```python
MARK = {"up": "✅", "noise": "⚠️ ", "down": "❌"}


def print_gate(d: dict[str, Any], band: dict[str, float], dung_nguong_tam: bool) -> str:
    """In bảng gate kèm nhãn từng chỉ số, trả về phán quyết."""
    print(f"\n{d['before_run']}  →  {d['after_run']}\n")
    print(f"{'chỉ số':<22}{'trước':>9}{'sau':>9}{'chênh':>9}{'biên':>8}  đọc")
    print("─" * 66)
    for key, label in [*GROUPS, ("answer_recall", "ANSWER RECALL")]:
        m = d["metrics"][key]
        nhan = classify(m["delta"], band[key])
        print(f"{label:<22}{m['before']:>8.1f}%{m['after']:>8.1f}%"
              f"{m['delta']:>+9.1f}{band[key]:>8.1f}  {MARK[nhan]}")

    if d["broke"]:
        print(f"\n❌ mới trượt ({len(d['broke'])}): {', '.join(d['broke'])}")
    if d["fixed"]:
        print(f"✅ mới đạt ({len(d['fixed'])}): {', '.join(d['fixed'])}")

    kq = verdict(d, band)
    print(f"\n{kq}", end="")
    print({
        "PASS": " — có chỉ số tăng vượt nhiễu, không chỉ số nào hồi quy.",
        "NEUTRAL": " — không hồi quy, nhưng cũng chưa chứng minh được cải thiện.",
        "FAIL": " — có hồi quy. KHÔNG được ghi \"cải thiện\" vào sổ.",
    }[kq])

    if dung_nguong_tam:
        print(f"\n⚠️  Đang dùng ngưỡng tạm {DEFAULT_BAND} cho mọi chỉ số — chưa đo biên "
              f"nhiễu.\n   Đo bằng: run_bench.py --noise-band <3 lần chạy cùng cấu hình>")
    return kq
```

- [ ] **Step 4: Chạy test, xác nhận đạt**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: PASS, 12 passed

- [ ] **Step 5: Thêm cờ CLI và nhánh xử lý**

Trong `main()`, thêm sau `--noise-band`:

```python
    ap.add_argument("--gate", nargs=2, metavar=("TRƯỚC", "SAU"),
                    help="so hai lần chạy và phán quyết PASS/NEUTRAL/FAIL")
```

Và thêm nhánh, ngay sau nhánh `--noise-band`:

```python
    if args.gate:
        a = json.loads(Path(args.gate[0]).read_text(encoding="utf-8"))
        b = json.loads(Path(args.gate[1]).read_text(encoding="utf-8"))
        band, tam = load_noise()
        return EXIT_CODE[print_gate(diff(a, b), band, tam)]
```

- [ ] **Step 6: Kiểm bằng tay, xác nhận exit code**

```bash
mkdir -p /tmp/gt && uv run --project services/chat-service python - <<'PY'
import json, sys
sys.path.insert(0, "bench/tests")
from conftest import make_run
open("/tmp/gt/a.json","w").write(json.dumps(make_run(single=66.7, multi=41.7, recall=54.2), ensure_ascii=False))
open("/tmp/gt/b.json","w").write(json.dumps(make_run(run_id="20260816-110000-graphrag-bbbbbbb", single=58.3, multi=47.9, recall=53.1), ensure_ascii=False))
PY
uv run --project services/chat-service python bench/run_bench.py --gate /tmp/gt/a.json /tmp/gt/b.json
echo "exit=$?"
```

Expected: bảng có `❌` ở dòng `Một bước`, dòng `FAIL — có hồi quy...`, cảnh báo ngưỡng tạm, và `exit=2`

- [ ] **Step 7: Dọn file tạm**

```bash
rm -rf /tmp/gt
```

- [ ] **Step 8: Commit**

```bash
git add bench/run_bench.py bench/tests/test_gate.py
git commit -m "feat(bench): chế độ --gate với exit code theo phán quyết

Không qua cửa thì không được ghi cải thiện vào sổ. Exit code 0/1/2 để
thủ tục kiểm được bằng máy chứ không bằng lời hứa.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: Gắn ID thí nghiệm vào kết quả

**Files:**
- Modify: `bench/run_bench.py:298-317` (phần ghi file trong `main`)
- Modify: `bench/tests/test_gate.py`

**Interfaces:**
- Consumes: định dạng kết quả hiện có
- Produces: `build_result_doc(run_id: str, system: str, questions_version: int, git: str, summary: dict, results: list[dict], exp: str | None = None, baseline: str | None = None) -> dict`

- [ ] **Step 1: Viết test thất bại**

Thêm vào cuối `bench/tests/test_gate.py`:

```python
def _doc(**kw):
    return run_bench.build_result_doc(
        run_id="20260816-100000-graphrag-aaaaaaa", system="graphrag",
        questions_version=1, git="aaaaaaa", summary={}, results=[], **kw)


def test_build_result_doc_khong_co_exp_thi_khong_them_khoa():
    d = _doc()

    assert "exp" not in d
    assert "baseline" not in d
    assert d["run_id"] == "20260816-100000-graphrag-aaaaaaa"


def test_build_result_doc_ghi_exp_va_baseline():
    d = _doc(exp="EXP-004-chunk-window", baseline="20260815-143022-graphrag-f808ce9.json")

    assert d["exp"] == "EXP-004-chunk-window"
    assert d["baseline"] == "20260815-143022-graphrag-f808ce9.json"
```

- [ ] **Step 2: Chạy test, xác nhận trượt**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: FAIL — `AttributeError: module 'run_bench' has no attribute 'build_result_doc'`

- [ ] **Step 3: Cài đặt**

Thêm vào `bench/run_bench.py` sau `print_gate`:

```python
def build_result_doc(
    run_id: str,
    system: str,
    questions_version: int,
    git: str,
    summary: dict[str, Any],
    results: list[dict[str, Any]],
    exp: str | None = None,
    baseline: str | None = None,
) -> dict[str, Any]:
    """Dựng tài liệu kết quả.

    `baseline` trỏ tới file được dùng làm mốc. Không có nó thì chuỗi thí nghiệm chỉ tồn
    tại trong bảng markdown — mà SHA trong `git` không cho biết thay đổi ấy còn nằm
    trong HEAD hay đã bị hoàn nguyên.
    """
    doc: dict[str, Any] = {
        "run_id": run_id,
        "system": system,
        "questions_version": questions_version,
        "git": git,
        "summary": summary,
        "results": results,
    }
    if exp:
        doc["exp"] = exp
    if baseline:
        doc["baseline"] = baseline
    return doc
```

- [ ] **Step 4: Chạy test, xác nhận đạt**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: PASS, 14 passed

- [ ] **Step 5: Nối vào `main()`**

Thêm hai cờ, sau `--gate`:

```python
    ap.add_argument("--exp", metavar="ID",
                    help="ID thí nghiệm, dạng EXP-004-chunk-window; chèn vào tên file kết quả")
    ap.add_argument("--baseline", metavar="FILE",
                    help="file kết quả dùng làm mốc — chọn theo docs/experiments/README.md")
```

Thay khối ghi file (dòng 301–312) bằng:

```python
    RESULTS_DIR.mkdir(exist_ok=True)
    # ID thí nghiệm vào TÊN FILE nhưng không vào `run_id`: `ls bench/results/` tự nói
    # được nó chứa gì, mà `run_id` vẫn giữ dạng <thời gian>-<hệ>-<sha> tách được bằng
    # dấu gạch. Nhét ID vào run_id thì phần tử cuối thành mảnh slug, không còn là SHA.
    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{system.name}-{git_rev()}"
    out = RESULTS_DIR / (f"{run_id}-{args.exp}.json" if args.exp else f"{run_id}.json")
    out.write_text(json.dumps(build_result_doc(
        run_id=run_id,
        system=system.name,
        questions_version=doc["meta"]["version"],
        git=git_rev(),
        summary=summary,
        results=[asdict(r) for r in results],
        exp=args.exp,
        baseline=Path(args.baseline).name if args.baseline else None,
    ), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nĐã ghi: {out}")

    if args.exp and not args.baseline:
        print("⚠️  Có --exp nhưng thiếu --baseline: kết quả này không gắn được vào chuỗi "
              "thí nghiệm.")
    if args.baseline:
        print(f"Chạy gate:  uv run python bench/run_bench.py --gate {args.baseline} {out}")
```

Xoá hai dòng gợi ý `--compare` cũ (dòng 314–316), vì `--gate` đã thay chỗ nó.

- [ ] **Step 6: Kiểm bộ đề vẫn chạy**

Run: `uv run --project services/chat-service python bench/run_bench.py --dry-run`
Expected: `Bộ đề hợp lệ. (--dry-run: không gọi API)`

- [ ] **Step 7: Commit**

```bash
git add bench/run_bench.py bench/tests/test_gate.py
git commit -m "feat(bench): gắn ID thí nghiệm và mốc vào kết quả

--exp chèn ID vào tên file, --baseline ghi file mốc vào JSON. Không có
trường baseline thì chuỗi thí nghiệm chỉ sống trong bảng markdown.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 6: Khung sổ thí nghiệm

**Files:**
- Create: `docs/experiments/README.md`
- Create: `docs/experiments/EXP-001-chunk-window.md`
- Create: `docs/knowledge/README.md`

**Interfaces:**
- Consumes: định dạng ở spec §8.2, §8.3, §8.4
- Produces: bảng sổ mà bước 6.2 của skill đọc để chọn mốc

- [ ] **Step 1: Tạo bảng tổng**

Tạo `docs/experiments/README.md`:

```markdown
# Sổ thí nghiệm

Mỗi lần cải tiến hệ thống là một thí nghiệm có tên, có số trước–sau, có kết luận.
Thủ tục: [`.claude/skills/measured-improvement/SKILL.md`](../../.claude/skills/measured-improvement/SKILL.md) ·
Đặc tả: [thiết kế](../superpowers/specs/2026-08-16-measured-improvement-design.md)

**Cột `Commit` trống nghĩa là không giữ.** Chọn mốc cho thí nghiệm mới thì lấy file kết
quả "sau" của thí nghiệm gần nhất **có** commit — không lấy file mới nhất theo thời gian,
vì file mới nhất có thể thuộc một thí nghiệm vừa bị bỏ.

| ID | Tên | Giả thuyết | Mức | Kết luận | Commit |
|---|---|---|---|---|---|
| [EXP-001](EXP-001-chunk-window.md) | chunk-window | cửa sổ lớn hơn giảm quan hệ mất ở biên | A | ⏳ đang dở, chưa có số ghi lại | — |

**Mức A** — bằng chứng cục bộ, đo một tầng của pipeline.
**Mức B** — bằng chứng hệ thống, chạy `bench/` đầy đủ. Đổi mặc định trong code chính thì
bắt buộc mức B.
```

- [ ] **Step 2: Ghi ngược thí nghiệm đang dở**

Tạo `docs/experiments/EXP-001-chunk-window.md`:

```markdown
# EXP-001 — chunk-window

**Ngày:** 2026-08-16 (ghi ngược) · **Mức:** A · **Nhánh:** `fix/cypher-generation-quality`

**Giả thuyết:** cửa sổ chunk hiện tại cắt mất quan hệ ở chỗ nối giữa hai chunk; cửa sổ
lớn hơn sẽ giảm phần mất đó.

**Cách đo:** `services/ingest-service/bench_chunk_model.py` — trích trên một file, so
với mốc "một cửa sổ chứa cả tài liệu" (theo định nghĩa thì mốc này không thể mất quan hệ
vì biên). Ba chỉ số khách quan không cần mốc: tỉ lệ cạnh mồ côi, tỉ lệ quan hệ ngoài từ
vựng đóng, số id gần trùng.

**Trạng thái:** chưa có số nào được ghi lại. Thí nghiệm chạy trước khi có thủ tục này;
kết quả in ra terminal rồi mất — đây chính là vấn đề mà
[thiết kế](../superpowers/specs/2026-08-16-measured-improvement-design.md) §1 mô tả.

**Việc tiếp theo:** chạy lại `bench_chunk_model.py`, điền bảng trước–sau vào đây. Nếu
kết quả dẫn tới đổi `chunk_size` trong code chính thì phải xác nhận bằng mức B trước khi
commit.

**Ghi chú:** `sweep_tmp.py` cùng thư mục là bản nháp rút gọn của cùng thí nghiệm này,
vẫn để untracked.
```

- [ ] **Step 3: Tạo mục lục bài học**

Tạo `docs/knowledge/README.md`:

```markdown
# Bài học

Kiến thức rút ra từ các thí nghiệm, tách riêng vì vòng đời khác: một thí nghiệm thất bại
vẫn để lại bài học đúng, và một bài học thường được nhiều thí nghiệm sau tham chiếu tới.

Mỗi bài học một file, viết văn xuôi ngắn có lý do — người đọc chính là người dùng sau vài
tháng, ngang với Claude. Kết bằng dòng **Áp dụng:** nói rõ lần sau làm gì khác đi, và
dòng **Từ:** trỏ về thí nghiệm sinh ra nó.

_Chưa có bài học nào._
```

- [ ] **Step 4: Xác nhận đường dẫn tương đối không gãy**

Run:
```bash
uv run --project services/chat-service python - <<'PY'
from pathlib import Path
base = Path("docs/experiments")
for rel in ["../../.claude/skills/measured-improvement/SKILL.md",
            "../superpowers/specs/2026-08-16-measured-improvement-design.md",
            "EXP-001-chunk-window.md"]:
    p = (base / rel).resolve()
    print(("OK " if p.exists() else "THIẾU ") + str(p))
PY
```

Expected: hai dòng `OK` cho spec và EXP-001; `THIẾU` cho `SKILL.md` là đúng ở bước này — Task 7 tạo nó.

- [ ] **Step 5: Commit**

```bash
git add docs/experiments docs/knowledge
git commit -m "docs(experiments): khung sổ thí nghiệm và bài học

Ghi ngược EXP-001 cho thí nghiệm cỡ cửa sổ chunk đang dở: giả thuyết và
cách đo còn giữ được, số liệu thì đã mất cùng phiên làm việc.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 7: Skill

**Files:**
- Create: `.claude/skills/measured-improvement/SKILL.md`

**Interfaces:**
- Consumes: `--exp`, `--baseline`, `--gate`, `--noise-band` (Task 2–5); bảng sổ (Task 6)
- Produces: thủ tục mà Claude đọc mỗi khi được nhờ cải tiến

- [ ] **Step 1: Viết SKILL.md**

Tạo `.claude/skills/measured-improvement/SKILL.md`:

````markdown
---
name: measured-improvement
description: >
  Dùng khi được yêu cầu cải tiến, cải thiện, tối ưu, thử nghiệm, tinh chỉnh, hay
  thay đổi chất lượng của ingest / trích xuất / graph / retrieval / prompt / chunk /
  model / Cypher. Cũng dùng khi cần biết một thay đổi trước đây có hiệu quả không,
  hoặc khi muốn so hai cấu hình. improve, optimize, tune, experiment, benchmark, sweep.
---

# Cải tiến có đo

Không có cặp số trước–sau thì không được gọi là cải tiến. Thủ tục này bắt buộc cho mọi
thay đổi nhằm làm hệ tốt lên.

Đặc tả đầy đủ: `docs/superpowers/specs/2026-08-16-measured-improvement-design.md`

## Bảy bước

Tạo một todo cho mỗi bước và làm theo thứ tự.

### 1. Đặt tên và chốt giả thuyết

Đọc `docs/experiments/README.md`, lấy số kế tiếp. ID dạng `EXP-<3 chữ số>-<slug>`.

Phát biểu giả thuyết **một câu, có thể sai được** — nêu rõ chỉ số nào đổi theo hướng nào.
"Cải thiện chất lượng graph" không phải giả thuyết. "Cửa sổ 4000 làm đứt quan hệ ở biên,
tăng lên 8000 sẽ giảm tỉ lệ cạnh mồ côi" thì có.

Xác nhận tên + giả thuyết với người dùng trước khi đi tiếp.

### 2. Kiểm mốc

Đọc `docs/experiments/README.md`, tìm thí nghiệm gần nhất có **cột Commit không trống**;
mốc là file kết quả "sau" của nó trong `bench/results/`.

Chưa có thí nghiệm nào được giữ → mốc là lần chạy gốc. Không có lần chạy gốc nào
(`bench/results/` rỗng) → **DỪNG**, không sửa code, báo người dùng:

```bash
# cần Docker bật
uv run --project services/chat-service python bench/run_bench.py --system no_retrieval
uv run --project services/chat-service python bench/run_bench.py --system graphrag
```

**Không lấy file mới nhất theo thời gian** — nó có thể thuộc một thí nghiệm vừa bị bỏ.

### 3. Chọn mức bằng chứng

| | Mức A — cục bộ | Mức B — hệ thống |
|---|---|---|
| Đo gì | một tầng của pipeline | 40 câu qua toàn hệ |
| Công cụ | script riêng kiểu `bench_chunk_model.py` | `bench/run_bench.py` |
| Cần | không cần Docker | Docker + Neo4j + chat-service |
| Chi phí | vài phút | ~15 phút, vài chục lượt LLM |

Thăm dò dùng mức A. **Đổi giá trị mặc định trong code chính thì bắt buộc mức B**, bất kể
mức A đẹp đến đâu — đo cục bộ mù với chuyện thay đổi làm hỏng tầng khác.

Mức A vẫn phải commit script đo, vì không có script thì con số không tái lập được.

### 4. Sửa code

Nhánh riêng đặt tên theo ID: `exp/004-chunk-window`.

### 5. Đo lại

Cùng cách đo, cùng tham số như bước 2. Mức B:

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --system graphrag --exp EXP-004-chunk-window --baseline bench/results/<mốc>.json
```

### 6. Chạy gate

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --gate bench/results/<trước>.json bench/results/<sau>.json
```

| Kết quả | Exit | Nghĩa |
|---|---|---|
| `PASS` | 0 | có chỉ số tăng vượt nhiễu, không chỉ số nào hồi quy → giữ |
| `NEUTRAL` | 1 | không hồi quy, cũng không chứng minh được gì → không đủ cớ để giữ |
| `FAIL` | 2 | có hồi quy → hoàn nguyên hoặc sửa tiếp |

**KHÔNG được viết kết luận vào sổ trước khi lệnh này chạy xong.** Gate in `FAIL` thì
không được dùng chữ "cải thiện" ở bất kỳ đâu, kể cả khi có chỉ số khác tăng mạnh.

Mức A không có gate bằng máy; ràng buộc duy nhất là ghi đủ số trước–sau vào sổ.

### 7. Ghi sổ

Ba việc, cả ba bắt buộc **kể cả khi thí nghiệm thất bại** — biết một hướng đã thử và
hỏng thì lần sau khỏi thử lại:

**1. Tạo `docs/experiments/EXP-NNN-<slug>.md`:**

```markdown
# EXP-004 — chunk-window

**Ngày:** 2026-08-16 · **Mức:** A → B · **Nhánh:** `exp/004-chunk-window`

**Giả thuyết:** cửa sổ 4000 làm đứt quan hệ ở biên; 8000 sẽ giảm tỉ lệ cạnh mồ côi.

**Thay đổi:** `document_loader.py` — `chunk_size` 4000 → 8000.

**Mức A** — `bench_chunk_model.py`, một file, model `gemma-4-31b-it`:

| Chỉ số | Trước | Sau | Δ | Đọc |
|---|---|---|---|---|
| quan hệ tìm được | 47 | 51 | +4 | ✅ |
| cạnh mồ côi | 12% | 9% | −3 | ✅ |

**Mức B** — `--gate <trước>.json <sau>.json`:

| Chỉ số | Trước | Sau | Δ | Biên | Đọc |
|---|---|---|---|---|---|
| một bước | 66,7% | 58,3% | −8,4 | 4,2 | ❌ hồi quy |

**Phán quyết:** FAIL — bỏ, giữ 4000.

**Học được:** → [[chunk-lon-hai-tang-tra-loi]]
```

Ghi xong thì file đóng băng. Muốn thử lại hướng đó thì mở thí nghiệm mới, trỏ ngược về.

**2. Thêm một dòng vào bảng `docs/experiments/README.md`** — cột Commit để trống nếu
không giữ. Cột đó là thứ bước 2 đọc để chọn mốc, nên bỏ trống sai chỗ sẽ làm hỏng mốc
của mọi thí nghiệm sau.

**3. Có bài học tổng quát hơn thí nghiệm → thêm file vào `docs/knowledge/`**, kết bằng
dòng **Áp dụng:** (lần sau làm gì khác đi) và **Từ:** (trỏ về thí nghiệm).

## Biên nhiễu

Gate so chênh lệch với biên dao động của chính hệ. Chưa đo thì nó dùng ngưỡng tạm 5,0 và
in cảnh báo mỗi lần. Đo bằng cách chạy **cùng một cấu hình** ba lần rồi:

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --noise-band bench/results/r1.json bench/results/r2.json bench/results/r3.json
```

## Chi phí

| | Tốn gì |
|---|---|
| Một lần duy nhất, lúc đầu | mốc + ba lần đo nhiễu ≈ 1 giờ |
| Mỗi cải tiến sau đó | một lần đo ≈ 15 phút |

Vì "sau" của lần này là "trước" của lần sau.
````

- [ ] **Step 2: Kiểm frontmatter đọc được**

Run:
```bash
uv run --project services/chat-service python - <<'PY'
import yaml
from pathlib import Path
raw = Path(".claude/skills/measured-improvement/SKILL.md").read_text(encoding="utf-8")
assert raw.startswith("---\n"), "thiếu frontmatter"
fm = yaml.safe_load(raw.split("---", 2)[1])
print("name:", fm["name"])
print("description dài", len(fm["description"]), "ký tự")
assert fm["name"] == "measured-improvement"
for tu in ["cải tiến", "tối ưu", "improve", "benchmark"]:
    assert tu in fm["description"], f"description thiếu từ khoá {tu!r}"
print("OK")
PY
```

Expected: in `name: measured-improvement`, độ dài description, và `OK`

- [ ] **Step 3: Kiểm mọi đường dẫn nêu trong skill đều có thật**

Run:
```bash
uv run --project services/chat-service python - <<'PY'
from pathlib import Path
for p in ["docs/experiments/README.md",
          "docs/knowledge/README.md",
          "docs/superpowers/specs/2026-08-16-measured-improvement-design.md",
          "bench/run_bench.py",
          "services/ingest-service/bench_chunk_model.py"]:
    print(("OK " if Path(p).exists() else "THIẾU ") + p)
PY
```

Expected: tất cả `OK`

- [ ] **Step 4: Kiểm ba cờ mới đều tồn tại trong runner**

Run: `uv run --project services/chat-service python bench/run_bench.py --help`
Expected: trong danh sách có `--gate`, `--noise-band`, `--exp`, `--baseline`

- [ ] **Step 5: Commit**

```bash
git add .claude/skills/measured-improvement/SKILL.md
git commit -m "feat(skills): thủ tục cải tiến có đo

Bảy bước từ đặt tên tới ghi sổ, với cửa chặn gọi run_bench.py --gate.
description phủ cả từ khoá tiếng Việt lẫn tiếng Anh để skill kích hoạt
đúng lúc.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 8: Chạy mốc thật

**Files:**
- Create: `bench/results/*.json` (do runner sinh)
- Create: `bench/noise.json` (do runner sinh)
- Modify: `docs/experiments/README.md` (ghi lần chạy mốc)

**Interfaces:**
- Consumes: toàn bộ Task 1–7
- Produces: mốc B1 và biên nhiễu thật — điều kiện để bước 2 của skill không dừng

**Cần người dùng bật Docker.** Không tự chạy được; nếu Docker chưa bật thì dừng ở đây và
báo, phần còn lại của kế hoạch đã hoàn tất và dùng được ngay khi có mốc.

- [ ] **Step 1: Xác nhận hạ tầng đã lên**

Run: `docker compose ps`
Expected: các dịch vụ ở trạng thái `running`. Chưa lên thì `docker compose up -d` rồi chờ.

- [ ] **Step 2: Chạy mốc sàn**

Run: `uv run --project services/chat-service python bench/run_bench.py --system no_retrieval`
Expected: bảng kết quả và dòng `Đã ghi: bench/results/...-no_retrieval-....json`

- [ ] **Step 3: Chạy mốc thật, ba lần**

```bash
for i in 1 2 3; do
  uv run --project services/chat-service python bench/run_bench.py --system graphrag
done
```

Expected: ba file kết quả `-graphrag-` trong `bench/results/`

- [ ] **Step 4: Đo biên nhiễu**

Run:
```bash
uv run --project services/chat-service python bench/run_bench.py --noise-band \
    $(ls -1 bench/results/*graphrag*.json | tail -3)
```

Expected: bảng biên nhiễu và `Đã ghi: bench/noise.json`

- [ ] **Step 5: Xếp hai hệ cạnh nhau**

Run:
```bash
uv run --project services/chat-service python bench/run_bench.py --compare-systems \
    $(ls -1 bench/results/*no_retrieval*.json | tail -1) \
    $(ls -1 bench/results/*graphrag*.json | tail -1)
```

Expected: bảng hai cột, kèm dòng "Chênh so với 'no_retrieval'" — đây là đóng góp thật của
toàn bộ pipeline ingest + graph, con số quan trọng nhất của lần chạy này.

- [ ] **Step 6: Ghi lần chạy mốc vào sổ**

Thêm vào đầu bảng trong `docs/experiments/README.md`, thay `<...>` bằng số thật:

```markdown
| B1 | mốc gốc | — | B | recall `<số>`%, nhiễu ±`<số>` | `<sha>` |
```

- [ ] **Step 7: Commit**

```bash
git add bench/results bench/noise.json docs/experiments/README.md
git commit -m "bench: mốc gốc và biên nhiễu đo được

Lần chạy đầu tiên của bộ đề. no_retrieval làm mốc sàn để thấy đóng góp
thật của retrieval; ba lần graphrag để chốt biên dao động.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

## Kiểm lại toàn bộ

- [ ] **Bước cuối: chạy lại toàn bộ test và kiểm skill kích hoạt được**

Run: `uv run --project services/chat-service pytest bench/tests -q`
Expected: 14 passed

Run: `uv run --project services/chat-service python bench/run_bench.py --dry-run`
Expected: `Bộ đề hợp lệ.`

Rồi thử bằng câu thật: nói với Claude *"cải thiện phần trích xuất giúp tôi"* trong một
phiên mới, xác nhận skill `measured-improvement` kích hoạt và nó dừng đúng ở bước 2 nếu
chưa có mốc. Không kích hoạt → sửa `description`, đó là chế độ hỏng số một của skill
(đặc tả §11).
