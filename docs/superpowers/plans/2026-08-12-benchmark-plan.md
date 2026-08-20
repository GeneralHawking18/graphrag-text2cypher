# Benchmark — kế hoạch triển khai giai đoạn đầu

> **Cho agentic worker:** SUB-SKILL BẮT BUỘC: dùng `superpowers:subagent-driven-development`
> (khuyến nghị) hoặc `superpowers:executing-plans` để thực hiện từng task. Các bước dùng
> cú pháp checkbox (`- [ ]`) để theo dõi.

**Goal:** Đưa bộ đo từ "chạy được 40 câu" thành "đo được hệ hỏng ở tầng nào, và cải tiến bao nhiêu mới là thật".

**Architecture:** Bộ đề (`questions.yaml`) độc lập với hệ thống; mỗi hệ là một adapter trả về `Answer(text, latency_ms, debug)`. Runner chấm bằng so khớp chuỗi, ghi kết quả có gắn commit hash. Kế hoạch này thêm bốn nhóm câu hỏi, ba metric tầng sinh Cypher, và phép đo biên nhiễu.

**Tech Stack:** Python 3.13, `httpx` (SSE), `PyYAML`, `pytest` + `pytest-asyncio`. Chạy qua venv của `services/chat-service` — `yaml 6.0.3` và `httpx` đã có sẵn ở đó, không thêm dependency nào.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-08-12-benchmark-design.md`. Task nào mâu thuẫn với spec là task sai.
- **N4 — bộ đề đóng băng:** chỉ **thêm** câu vào cuối, tăng `meta.version`, không sửa/xoá câu đã có. Kết quả khác `questions_version` không so trực tiếp.
- **N2 — đáp án lấy từ tài liệu gốc**, không lấy từ graph. Mỗi câu bắt buộc có `source` và `quote`.
- **N3 — chấm bằng máy.** Không task nào trong kế hoạch này được dùng LLM để chấm.
- Corpus: `~/workspaces/study/mlops/docs/course` (23 file `.md`).
- Mọi lệnh chạy từ `services/chat-service`: `cd services/chat-service && uv run ...`
- Tiếng Việt trong code và comment. Giữ dấu đầy đủ.
- Chuẩn hoá NFC trước mọi phép so khớp chuỗi (đã có trong `norm()`).

---

## Cấu trúc file

| File | Trách nhiệm | Trạng thái |
|---|---|---|
| `bench/questions.yaml` | bộ đề, không biết hệ nào trả lời | có, 40 câu → **78 câu** |
| `bench/adapters.py` | mỗi hệ một lớp `ask()` | có, thêm `debug` cho T2 |
| `bench/grading.py` | **mới** — mọi logic chấm, tách khỏi runner | tạo mới |
| `bench/metrics.py` | **mới** — gộp kết quả thành chỉ số, gồm T2 và Consistency | tạo mới |
| `bench/robustness.py` | **mới** — sinh biến thể nhiễu từ câu gốc | tạo mới |
| `bench/run_bench.py` | điều phối: chạy, gọi chấm, ghi, in bảng | có, gọn lại |
| `bench/tests/` | **mới** — test cho grading, metrics, robustness | tạo mới |

**Vì sao tách `grading.py` và `metrics.py` khỏi `run_bench.py`:** hai phần đó là logic thuần
tuý, test được mà không cần mạng, không cần Docker, không cần API key. Để chung trong runner
thì mỗi lần muốn kiểm một quy tắc chấm lại phải chạy cả 40 câu qua LLM.

---

## Task 1: Hạ tầng test và chốt hành vi chấm hiện tại

Trước khi sửa `grade()`, phải có test chốt hành vi hiện tại — nếu không, mọi thay đổi sau đều là sửa mù.

**Files:**
- Create: `bench/tests/__init__.py`
- Create: `bench/tests/conftest.py`
- Create: `bench/grading.py`
- Create: `bench/tests/test_grading.py`
- Modify: `bench/run_bench.py` (bỏ `norm`, `grade`, `ABSTAIN_MARKERS`; import từ `grading`)

**Interfaces:**
- Produces: `grading.norm(s: str) -> str`, `grading.grade(q: dict, answer: str) -> GradeResult`
- Produces: `@dataclass GradeResult(passed: bool, reason: str, missing: list[str])`

- [ ] **Bước 1: Tạo conftest để test import được module trong `bench/`**

`bench/tests/conftest.py`:

```python
"""Cho phép test import trực tiếp `grading`, `metrics`, `adapters`.

`bench/` không phải package cài đặt được — nó là bộ công cụ chạy tại chỗ. Thêm thư mục
cha vào `sys.path` là cách rẻ nhất, và giữ cho `run_bench.py` vẫn `import grading` được
khi chạy thẳng bằng `python bench/run_bench.py`.
"""
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


@dataclass
class FakeResult:
    """Bản sao tối thiểu của `QuestionResult`, đủ cho `summarize()` và `consistency()`.

    Đặt ở `conftest.py` để mọi file test dùng chung mà không phải import chéo lẫn nhau —
    import chéo giữa các file test làm thứ tự chạy trở nên quan trọng, và đó là nguồn
    lỗi khó lần.
    """
    id: str
    group: str
    passed: bool
    latency_ms: int = 100
    cypher: str = ""
    rows: int = -1          # -1 = không rõ (adapter không báo)
    retries: int = 0
    reason: str = ""
    answer: str = ""
    missing: list[str] = field(default_factory=list)
```

`bench/tests/__init__.py`: để trống.

Các file test dùng `FakeResult` bằng cách import từ `conftest`:

```python
from conftest import FakeResult
```

- [ ] **Bước 2: Viết test chốt hành vi chấm hiện tại**

`bench/tests/test_grading.py`:

```python
"""Chốt hành vi của bộ chấm. Đây là lưới an toàn cho mọi thay đổi sau này."""
from grading import GradeResult, grade, norm


def test_norm_chuan_hoa_nfc_va_hoa_thuong():
    # "ế" dạng tổ hợp (e + U+0302 + U+0301) phải bằng dạng dựng sẵn
    to_hop = "Kiến trúc"
    dung_san = "Kiến trúc"
    assert norm(to_hop) == norm(dung_san)


def test_norm_gop_khoang_trang():
    assert norm("  a   b  ") == "a b"


def test_expect_all_du_thi_dat():
    q = {"expect_all": ["Microsoft", "Facebook"]}
    r = grade(q, "Được Microsoft và Facebook sử dụng.")
    assert r.passed is True


def test_expect_all_thieu_mot_thi_truot_va_bao_ten_thieu():
    q = {"expect_all": ["Microsoft", "Facebook"]}
    r = grade(q, "Được Microsoft sử dụng.")
    assert r.passed is False
    assert r.missing == ["Facebook"]


def test_expect_any_mot_cai_la_du():
    q = {"expect_any": ["MLflow", "MLFlow"]}
    r = grade(q, "Công cụ là MLFlow.")
    assert r.passed is True


def test_expect_any_khong_cai_nao_thi_truot():
    q = {"expect_any": ["MLflow"]}
    r = grade(q, "Không rõ.")
    assert r.passed is False


def test_abstain_dat_khi_noi_khong_tim_thay():
    q = {"expect_abstain": True}
    r = grade(q, "Tôi không tìm thấy thông tin này trong tài liệu.")
    assert r.passed is True


def test_abstain_truot_khi_tra_loi_troi_chay():
    q = {"expect_abstain": True}
    r = grade(q, "Chi phí là 3 USD mỗi giờ.")
    assert r.passed is False
    assert "BỊA" in r.reason


def test_cau_khong_co_tieu_chi_thi_truot_chu_khong_am_tham_dat():
    # Câu thiếu tiêu chí phải TRƯỢT ồn ào, không được mặc định đạt
    r = grade({}, "bất kỳ câu trả lời nào")
    assert r.passed is False
```

- [ ] **Bước 3: Chạy test, xác nhận thất bại**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/test_grading.py -v
```

Kỳ vọng: `ModuleNotFoundError: No module named 'grading'`.

- [ ] **Bước 4: Tạo `bench/grading.py` bằng cách chuyển nguyên logic từ `run_bench.py`**

`bench/grading.py`:

```python
"""Mọi logic chấm điểm. Thuần tuý — không mạng, không LLM, không I/O.

Tách khỏi runner để test được mà không cần Docker, không cần API key, không cần chạy 40
câu qua LLM chỉ để kiểm một quy tắc chấm.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

# Các cách hệ có thể nói "tôi không biết". Danh sách đóng và khớp trên chuỗi đã chuẩn
# hoá, nên thêm cách diễn đạt mới là việc sửa danh sách chứ không phải sửa thuật toán.
ABSTAIN_MARKERS = [
    "không tìm thấy", "không có thông tin", "không đủ thông tin", "không được đề cập",
    "không nhắc", "không tồn tại", "không xác định", "tài liệu không", "dữ liệu không",
    "không thể trả lời", "không có dữ liệu", "chưa có thông tin",
]


@dataclass
class GradeResult:
    """Kết quả chấm một câu."""
    passed: bool
    reason: str
    missing: list[str] = field(default_factory=list)


def norm(s: str) -> str:
    """Chuẩn hoá chuỗi trước khi so khớp.

    NFC trước tiên: chữ `ế` lưu được theo hai cách (dựng sẵn / tổ hợp), nhìn giống hệt
    nhau nhưng máy coi là khác — bỏ bước này thì so khớp thất bại trong im lặng.
    """
    s = unicodedata.normalize("NFC", s).lower()
    return re.sub(r"\s+", " ", s).strip()


def grade(q: dict[str, Any], answer: str) -> GradeResult:
    """Chấm một câu trả lời.

    Args:
        q: Một mục trong `questions.yaml`.
        answer: Câu trả lời thô từ adapter.

    Returns:
        GradeResult. Câu không khai báo tiêu chí nào thì TRƯỢT — mặc định đạt sẽ biến
        một lỗi soạn đề thành điểm số đẹp giả tạo.
    """
    a = norm(answer)

    if q.get("expect_abstain"):
        # Nhóm ngoài phạm vi: đạt khi hệ THỪA NHẬN không biết. Trả lời trôi chảy mà
        # không có dấu hiệu từ chối chính là chế độ hỏng cần bắt.
        hit = next((m for m in ABSTAIN_MARKERS if m in a), None)
        if hit:
            return GradeResult(True, f"đã từ chối: {hit!r}")
        return GradeResult(False, "BỊA — trả lời như thể có đáp án")

    missing = [w for w in q.get("expect_all", []) if norm(w) not in a]
    if missing:
        return GradeResult(False, f"thiếu {len(missing)} chuỗi bắt buộc", missing)

    any_wanted = q.get("expect_any", [])
    if any_wanted and not any(norm(w) in a for w in any_wanted):
        return GradeResult(False, "không chuỗi nào trong expect_any xuất hiện", list(any_wanted))

    if not q.get("expect_all") and not any_wanted:
        return GradeResult(False, "câu hỏi không khai báo tiêu chí chấm")

    return GradeResult(True, "đạt")
```

- [ ] **Bước 5: Chạy test, xác nhận qua**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/test_grading.py -v
```

Kỳ vọng: 9 passed.

- [ ] **Bước 6: Sửa `run_bench.py` dùng module mới**

Trong `bench/run_bench.py`:

1. Xoá hàm `norm`, hàm `grade`, hằng `ABSTAIN_MARKERS`, và các import `re`, `unicodedata` nếu không còn chỗ dùng.
2. Thêm `from grading import grade` ngay dưới `import adapters`.
3. Trong `main()`, đổi chỗ gọi:

```python
            ans = await system.ask(client, q["id"], q["question"])
            g = grade(q, ans.text)
            results.append(QuestionResult(q["id"], q["group"], g.passed, g.reason,
                                          ans.latency_ms, ans.text[:400], g.missing,
                                          ans.debug.get("cypher", "")))
            mark = "✓" if g.passed else "✗"
            print(f"  {mark} [{i:>2}/{len(questions)}] {q['id']:<5} {g.reason}")
```

- [ ] **Bước 7: Xác nhận runner vẫn chạy**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --dry-run
```

Kỳ vọng: `Bộ đề v1 đóng băng 2026-08-12: 40 câu — ...` rồi `Bộ đề hợp lệ.`

- [ ] **Bước 8: Commit**

```bash
git add bench/grading.py bench/tests/ bench/run_bench.py
git commit -m "test(bench): tách logic chấm ra grading.py, chốt hành vi bằng 9 test

Chấm điểm là logic thuần tuý nhưng đang nằm trong runner, nên muốn kiểm một
quy tắc chấm phải chạy cả 40 câu qua LLM. Tách ra để test không cần mạng,
không cần Docker, không cần API key."
```

---

## Task 2: Metrics tầng sinh Cypher (T2)

Runner đã lưu `cypher` cho mỗi câu nhưng chưa dùng. Task này biến dữ liệu sẵn có thành ba chỉ số trả lời câu hỏi *"sai ở đâu"*.

**Files:**
- Create: `bench/metrics.py`
- Create: `bench/tests/test_metrics.py`
- Modify: `bench/adapters.py` (thêm `rows`, `retries` vào `debug` của `GraphRagAdapter`)
- Modify: `bench/run_bench.py` (chuyển `summarize`/`print_table` sang `metrics.py`)

**Interfaces:**
- Consumes: `QuestionResult` từ `run_bench.py` với các trường `id, group, passed, reason, latency_ms, answer, missing, cypher, rows, retries`
- Produces: `metrics.summarize(results) -> dict`, `metrics.print_table(summary) -> None`

- [ ] **Bước 1: Viết test cho ba chỉ số T2**

`bench/tests/test_metrics.py`:

```python
"""Test cho phần gộp chỉ số. Dữ liệu vào là kết quả giả, không gọi mạng."""
from conftest import FakeResult
from metrics import summarize


def test_cypher_validity_dem_cau_sinh_duoc():
    rs = [
        FakeResult("A", "single_hop", True, cypher="MATCH (n) RETURN n"),
        FakeResult("B", "single_hop", False, cypher=""),          # không sinh được
        FakeResult("C", "single_hop", True, cypher="MATCH (m) RETURN m"),
    ]
    s = summarize(rs)
    assert s["cypher"]["validity_pct"] == 66.7


def test_empty_result_rate_chi_tinh_tren_cau_co_cypher():
    rs = [
        FakeResult("A", "single_hop", True, cypher="MATCH ...", rows=3),
        FakeResult("B", "single_hop", False, cypher="MATCH ...", rows=0),
        FakeResult("C", "out_of_scope", True, cypher="", rows=-1),   # không có cypher
    ]
    s = summarize(rs)
    # 1 trong 2 câu có cypher trả 0 dòng
    assert s["cypher"]["empty_result_pct"] == 50.0


def test_retry_rate_la_trung_binh():
    rs = [
        FakeResult("A", "single_hop", True, cypher="X", retries=0),
        FakeResult("B", "single_hop", True, cypher="X", retries=2),
    ]
    s = summarize(rs)
    assert s["cypher"]["avg_retries"] == 1.0


def test_khong_co_cypher_thi_khoi_chia_cho_khong():
    rs = [FakeResult("A", "single_hop", True)]
    s = summarize(rs)
    assert s["cypher"]["validity_pct"] == 0.0
    assert s["cypher"]["empty_result_pct"] == 0.0
    assert s["cypher"]["avg_retries"] == 0.0


def test_cac_chi_so_cu_van_giu_nguyen():
    rs = [
        FakeResult("S1", "single_hop", True),
        FakeResult("M1", "multi_hop", False),
        FakeResult("X1", "out_of_scope", True),
    ]
    s = summarize(rs)
    assert s["single_hop"]["pct"] == 100.0
    assert s["multi_hop"]["pct"] == 0.0
    assert s["abstention"]["pct"] == 100.0
    assert s["answer_recall"] == 50.0
```

- [ ] **Bước 2: Chạy test, xác nhận thất bại**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/test_metrics.py -v
```

Kỳ vọng: `ModuleNotFoundError: No module named 'metrics'`.

- [ ] **Bước 3: Tạo `bench/metrics.py`**

Chuyển `summarize` và `print_table` từ `run_bench.py` sang, rồi thêm khối `cypher`:

```python
"""Gộp kết quả từng câu thành chỉ số, và in bảng.

Thuần tuý — nhận danh sách kết quả, trả về dict. Không mạng, không I/O.
"""
from __future__ import annotations

from typing import Any, Protocol


class Result(Protocol):
    """Hình dạng tối thiểu mà summarize() cần. Bất kỳ dataclass nào khớp đều dùng được."""
    id: str
    group: str
    passed: bool
    latency_ms: int
    cypher: str
    rows: int
    retries: int


def _pct(ok: int, n: int) -> float:
    return round(100.0 * ok / n, 1) if n else 0.0


def _cypher_metrics(results: list[Result]) -> dict[str, float]:
    """Ba chỉ số của tầng sinh Cypher (T2 trong spec).

    Đây là tầng mà RAG vector KHÔNG có, nên nó là chỗ hỏng riêng của Text-to-Cypher và
    phải đo riêng.

    `empty_result_pct` là chỉ số then chốt để gỡ lỗi: câu trả lời "không tìm thấy" có
    hai nguyên nhân khác hẳn nhau — Cypher sai (chữa ở prompt/schema) hoặc graph thiếu
    (chữa ở ingest). Đối chiếu với Fact Coverage mới phân biệt được.
    """
    have = [r for r in results if getattr(r, "cypher", "")]
    total = len(results)
    if not total:
        return {"validity_pct": 0.0, "empty_result_pct": 0.0, "avg_retries": 0.0}
    empty = sum(1 for r in have if getattr(r, "rows", -1) == 0)
    retries = [getattr(r, "retries", 0) for r in have]
    return {
        "validity_pct": _pct(len(have), total),
        "empty_result_pct": _pct(empty, len(have)),
        "avg_retries": round(sum(retries) / len(retries), 2) if retries else 0.0,
    }


def summarize(results: list[Result]) -> dict[str, Any]:
    """Gộp kết quả từng câu thành các chỉ số."""
    def rate(group: str) -> tuple[int, int]:
        rs = [r for r in results if r.group == group]
        return sum(r.passed for r in rs), len(rs)

    s_ok, s_n = rate("single_hop")
    m_ok, m_n = rate("multi_hop")
    o_ok, o_n = rate("overview")
    x_ok, x_n = rate("out_of_scope")

    lat = sorted(r.latency_ms for r in results) or [0]
    return {
        "answer_recall": _pct(s_ok + m_ok, s_n + m_n),
        "single_hop": {"pass": s_ok, "total": s_n, "pct": _pct(s_ok, s_n)},
        "multi_hop": {"pass": m_ok, "total": m_n, "pct": _pct(m_ok, m_n)},
        "overview": {"pass": o_ok, "total": o_n, "pct": _pct(o_ok, o_n)},
        "abstention": {"pass": x_ok, "total": x_n, "pct": _pct(x_ok, x_n)},
        "hallucination_rate": _pct(x_n - x_ok, x_n),
        "cypher": _cypher_metrics(results),
        "latency_ms": {
            "p50": lat[len(lat) // 2],
            "p95": lat[max(0, int(len(lat) * 0.95) - 1)],
            "max": lat[-1],
        },
    }


def print_table(summary: dict[str, Any]) -> None:
    """In bảng kết quả."""
    print()
    print(f"{'chỉ số':<24}{'đạt':>8}{'tổng':>8}{'%':>9}")
    print("─" * 49)
    for key, label in [("single_hop", "Một bước"), ("multi_hop", "Nhiều bước ★"),
                       ("overview", "Tổng quan"), ("abstention", "Ngoài phạm vi")]:
        s = summary[key]
        print(f"{label:<24}{s['pass']:>8}{s['total']:>8}{s['pct']:>8.1f}%")
    print("─" * 49)
    print(f"{'ANSWER RECALL':<24}{'':>16}{summary['answer_recall']:>8.1f}%")
    print(f"{'Tỉ lệ bịa':<24}{'':>16}{summary['hallucination_rate']:>8.1f}%")

    c = summary["cypher"]
    print(f"\nTầng sinh Cypher (T2):")
    print(f"  sinh được câu Cypher   {c['validity_pct']:>6.1f}%")
    print(f"  truy vấn trả 0 dòng    {c['empty_result_pct']:>6.1f}%   "
          f"← 0 dòng: Cypher sai (T2) hay graph thiếu (T0)?")
    print(f"  số lượt thử trung bình {c['avg_retries']:>6.2f}")

    lat = summary["latency_ms"]
    print(f"\nĐộ trễ: p50 {lat['p50']}ms · p95 {lat['p95']}ms · max {lat['max']}ms")
```

- [ ] **Bước 4: Chạy test, xác nhận qua**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/ -v
```

Kỳ vọng: 14 passed (9 của Task 1 + 5 mới).

- [ ] **Bước 5: Cho `GraphRagAdapter` báo `rows` và `retries`**

Trong `bench/adapters.py`, sửa vòng đọc SSE của `GraphRagAdapter.ask`:

```python
        t0 = time.perf_counter()
        parts: list[str] = []
        cypher = ""
        rows = -1        # -1 = adapter không báo được; phân biệt với 0 dòng thật
        citations = 0    # mỗi citation là một lượt sinh Cypher; >1 nghĩa là đã thử lại
        try:
            payload = {"thread_id": f"bench-{qid}-{int(t0)}", "question": question}
            async with client.stream("POST", self.url, json=payload, timeout=TIMEOUT) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    ev = json.loads(line[5:].strip())
                    kind = ev.get("type")
                    if kind == "token":
                        parts.append(ev.get("content", ""))
                    elif kind == "citation":
                        citations += 1
                        cypher = ev.get("cypher_query", "")
                        result = ev.get("query_result") or []
                        rows = len(result) if isinstance(result, list) else -1
                    elif kind == "error":
                        parts.append(f"__ERROR__ {ev.get('message', '')}")
                    elif kind == "done":
                        break
            text = "".join(parts)
        except Exception as e:  # noqa: BLE001 — một câu hỏng không được làm hỏng cả lượt
            text = f"__ERROR__ {type(e).__name__}: {e}"
        return Answer(text, int((time.perf_counter() - t0) * 1000),
                      {"cypher": cypher, "rows": rows, "retries": max(0, citations - 1)})
```

- [ ] **Bước 6: Thêm `rows` và `retries` vào `QuestionResult` và dùng `metrics`**

Trong `bench/run_bench.py`:

1. Thêm hai trường vào `QuestionResult`:

```python
    cypher: str = ""
    rows: int = -1
    retries: int = 0
```

2. Xoá `summarize` và `print_table` khỏi `run_bench.py`, thay bằng `from metrics import print_table, summarize`.

3. Trong `main()`, truyền hai trường mới:

```python
            results.append(QuestionResult(q["id"], q["group"], g.passed, g.reason,
                                          ans.latency_ms, ans.text[:400], g.missing,
                                          ans.debug.get("cypher", ""),
                                          ans.debug.get("rows", -1),
                                          ans.debug.get("retries", 0)))
```

- [ ] **Bước 7: Xác nhận runner còn chạy**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --dry-run
```

Kỳ vọng: in ra 40 câu, `Bộ đề hợp lệ.`

- [ ] **Bước 8: Commit**

```bash
git add bench/metrics.py bench/tests/test_metrics.py bench/adapters.py bench/run_bench.py
git commit -m "feat(bench): ba chỉ số tầng sinh Cypher từ dữ liệu đã lưu sẵn

Cypher validity, empty-result rate, retry rate. Trả lời được 'sai ở tầng
nào' thay vì chỉ 'sai' — và không tốn thêm lượt gọi LLM nào vì runner đã
lưu cypher từ trước.

empty-result là chỉ số then chốt: 0 dòng có thể do Cypher sai (chữa ở
prompt) hoặc graph thiếu (chữa ở ingest), hai hướng ngược nhau."
```

---

## Task 3: Đo biên nhiễu giữa các lượt chạy (Consistency)

`temperature=0` không đảm bảo cùng đầu ra. Không biết biên nhiễu thì **không đọc được** bất kỳ cải tiến nào — đã gặp thật ở thí nghiệm sổ tay tên, hai lượt cho kết quả lệch đủ lớn để nhiễu lấn tín hiệu.

**Files:**
- Modify: `bench/run_bench.py` (thêm `--repeat N`)
- Create: `bench/tests/test_consistency.py`
- Modify: `bench/metrics.py` (thêm `consistency()`)

**Interfaces:**
- Produces: `metrics.consistency(runs: list[list[Result]]) -> dict` với khoá `flaky_ids`, `stable_pct`, `recall_min`, `recall_max`, `recall_spread`

- [ ] **Bước 1: Viết test**

`bench/tests/test_consistency.py`:

```python
"""Test cho phép đo độ ổn định giữa nhiều lượt chạy cùng cấu hình."""
from conftest import FakeResult
from metrics import consistency


def test_moi_cau_giong_nhau_thi_on_dinh_hoan_toan():
    run = [FakeResult("A", "single_hop", True), FakeResult("B", "single_hop", False)]
    c = consistency([run, run, run])
    assert c["stable_pct"] == 100.0
    assert c["flaky_ids"] == []
    assert c["recall_spread"] == 0.0


def test_cau_doi_trang_thai_thi_bi_danh_dau_flaky():
    r1 = [FakeResult("A", "single_hop", True), FakeResult("B", "single_hop", True)]
    r2 = [FakeResult("A", "single_hop", True), FakeResult("B", "single_hop", False)]
    c = consistency([r1, r2])
    assert c["flaky_ids"] == ["B"]
    assert c["stable_pct"] == 50.0


def test_recall_spread_la_khoang_dao_dong():
    r1 = [FakeResult("A", "single_hop", True), FakeResult("B", "multi_hop", True)]
    r2 = [FakeResult("A", "single_hop", True), FakeResult("B", "multi_hop", False)]
    c = consistency([r1, r2])
    assert c["recall_min"] == 50.0
    assert c["recall_max"] == 100.0
    assert c["recall_spread"] == 50.0


def test_mot_luot_thi_khong_do_duoc_nhieu():
    run = [FakeResult("A", "single_hop", True)]
    c = consistency([run])
    assert c["recall_spread"] == 0.0
    assert c["flaky_ids"] == []
```

- [ ] **Bước 2: Chạy test, xác nhận thất bại**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/test_consistency.py -v
```

Kỳ vọng: `ImportError: cannot import name 'consistency' from 'metrics'`.

- [ ] **Bước 3: Cài `consistency()` trong `bench/metrics.py`**

```python
def consistency(runs: list[list[Result]]) -> dict[str, Any]:
    """Đo độ ổn định giữa nhiều lượt chạy CÙNG cấu hình.

    `temperature=0` không đảm bảo cùng đầu ra. Con số này là điều kiện để đọc được mọi
    chỉ số khác: **mọi tuyên bố cải tiến phải lớn hơn biên dao động đo được ở đây.**

    Args:
        runs: Mỗi phần tử là kết quả của một lượt chạy đầy đủ.

    Returns:
        `flaky_ids` là danh sách câu đổi trạng thái giữa các lượt — quan trọng hơn con
        số tổng, vì nó chỉ ra CHỖ nào không đáng tin.
    """
    if not runs:
        return {"stable_pct": 0.0, "flaky_ids": [], "recall_min": 0.0,
                "recall_max": 0.0, "recall_spread": 0.0}

    by_id: dict[str, set[bool]] = {}
    for run in runs:
        for r in run:
            by_id.setdefault(r.id, set()).add(r.passed)

    flaky = sorted(qid for qid, states in by_id.items() if len(states) > 1)
    recalls = [summarize(run)["answer_recall"] for run in runs]
    return {
        "stable_pct": _pct(len(by_id) - len(flaky), len(by_id)),
        "flaky_ids": flaky,
        "recall_min": min(recalls),
        "recall_max": max(recalls),
        "recall_spread": round(max(recalls) - min(recalls), 1),
    }
```

- [ ] **Bước 4: Chạy test, xác nhận qua**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/ -v
```

Kỳ vọng: 18 passed.

- [ ] **Bước 5: Thêm cờ `--repeat` vào runner**

Trong `bench/run_bench.py`:

1. Thêm tham số:

```python
    ap.add_argument("--repeat", type=int, default=1,
                    help="chạy N lượt để đo biên nhiễu (spec §5.6)")
```

2. Bọc vòng chạy hiện tại thành một hàm rồi lặp. Thay khối chạy trong `main()` bằng:

```python
    system = adapters.build(args.system)
    print(f"Hệ thống: {system.name}" + (f" · {args.repeat} lượt" if args.repeat > 1 else "") + "\n")

    all_runs: list[list[QuestionResult]] = []
    async with httpx.AsyncClient() as client:
        for lap in range(args.repeat):
            if args.repeat > 1:
                print(f"── lượt {lap + 1}/{args.repeat}")
            results: list[QuestionResult] = []
            for i, q in enumerate(questions, 1):
                ans = await system.ask(client, f"{q['id']}-r{lap}", q["question"])
                g = grade(q, ans.text)
                results.append(QuestionResult(q["id"], q["group"], g.passed, g.reason,
                                              ans.latency_ms, ans.text[:400], g.missing,
                                              ans.debug.get("cypher", ""),
                                              ans.debug.get("rows", -1),
                                              ans.debug.get("retries", 0)))
                mark = "✓" if g.passed else "✗"
                print(f"  {mark} [{i:>2}/{len(questions)}] {q['id']:<5} {g.reason}")
            all_runs.append(results)

    results = all_runs[-1]
    summary = summarize(results)
    print_table(summary)

    if args.repeat > 1:
        c = metrics.consistency(all_runs)
        summary["consistency"] = c
        print(f"\nĐộ ổn định qua {args.repeat} lượt:")
        print(f"  câu cho kết quả như nhau  {c['stable_pct']:>6.1f}%")
        print(f"  recall dao động           {c['recall_min']:.1f}% – {c['recall_max']:.1f}% "
              f"(biên {c['recall_spread']:.1f})")
        if c["flaky_ids"]:
            print(f"  câu không ổn định: {', '.join(c['flaky_ids'])}")
        print(f"\n  ⚠ Mọi cải tiến nhỏ hơn {c['recall_spread']:.1f} điểm là nhiễu, không phải tiến bộ.")
```

3. Thêm `import metrics` cạnh `from metrics import print_table, summarize`.

Lưu ý `qid` truyền vào `ask()` có hậu tố `-r{lap}`: mỗi lượt phải dùng `thread_id` khác, nếu không lượt sau đọc trúng checkpoint của lượt trước.

- [ ] **Bước 6: Xác nhận runner còn chạy**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --dry-run
```

- [ ] **Bước 7: Commit**

```bash
git add bench/metrics.py bench/run_bench.py bench/tests/test_consistency.py
git commit -m "feat(bench): đo biên nhiễu bằng --repeat N

temperature=0 không đảm bảo cùng đầu ra. Không biết biên nhiễu thì không
đọc được cải tiến nào — đã gặp thật ở thí nghiệm sổ tay tên, hai lượt cho
kết quả lệch đủ lớn để nhiễu lấn tín hiệu.

Mỗi lượt dùng thread_id riêng, nếu không lượt sau đọc trúng checkpoint
của lượt trước."
```

---

## Task 4: Chạy baseline — CHỐT ĐIỂM

**⚠ Task này cần Docker daemon đang chạy.** Không có code mới; đây là bước vận hành sinh ra con số mốc.

Phải chạy **trước** khi thêm nhóm câu hỏi mới (Task 5–8). Lý do trong spec §9: một bộ đề 78 câu chưa chạy lần nào không hơn gì bộ 40 câu đã có số, và số đo lần đầu thường lộ ra vấn đề khiến ta muốn sửa chính bộ đề — mà bộ đề đóng băng thì không sửa được, nên phải để việc đó xảy ra khi bộ đề còn nhỏ.

**Files:**
- Create: `bench/results/*.json` (sinh ra tự động)
- Create: `docs/superpowers/plans/2026-08-12-benchmark-baseline.md` (ghi lại số đo)

- [ ] **Bước 1: Bật Docker và chờ dịch vụ sẵn sàng**

```bash
open -a Docker
```

Chờ, rồi kiểm:

```bash
docker compose up -d
docker ps --filter name=knowledge_graph --format '{{.Names}}\t{{.Status}}'
```

Kỳ vọng: `neo4j`, `ingest-service`, `chat-service` đều `Up ... (healthy)`.

- [ ] **Bước 2: Chạy mốc sàn `no_retrieval`**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --system no_retrieval
```

Kỳ vọng: bảng kết quả, và file trong `bench/results/`. Adapter này **không cần Neo4j**, chỉ cần `GOOGLE_API_KEY`.

- [ ] **Bước 3: Chạy `graphrag`**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --system graphrag
```

- [ ] **Bước 4: Xếp hai hệ cạnh nhau**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --compare-systems \
    ../../bench/results/<no_retrieval>.json ../../bench/results/<graphrag>.json
```

Đặt `no_retrieval` **lên đầu** — cột chênh lệch tính theo hệ đầu tiên, và đó chính là đóng góp thật của retrieval.

- [ ] **Bước 5: Đo biên nhiễu**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --system graphrag --repeat 3
```

Ghi lại `recall_spread` — mọi cải tiến nhỏ hơn con số này là nhiễu.

- [ ] **Bước 6: Xem tay các câu trượt**

Mở file JSON mới nhất, đọc trường `answer` và `reason` của mọi câu `passed: false`. Phân loại từng câu:

| Loại | Dấu hiệu | Hành động |
|---|---|---|
| Hệ sai thật | trả lời sai nội dung | giữ nguyên, đây là lỗi cần chữa |
| Đề chấm quá chặt | trả lời đúng ý nhưng diễn đạt khác | ghi lại, **không sửa đề** — xử ở bước 7 |
| Đáp án soạn sai | đối chiếu `quote` thấy đề sai | ghi lại, xử ở bước 7 |

- [ ] **Bước 7: Nếu phát hiện lỗi đề — sửa NGAY, trước khi có thêm lần chạy nào**

Đây là **lần duy nhất** được sửa câu đã có. Sau task này bộ đề đóng băng theo N4.

Sửa xong: tăng `meta.version` lên `2`, ghi lý do vào comment ngay tại câu đó, và **chạy lại cả hai hệ** để mọi kết quả đều ở version 2.

- [ ] **Bước 8: Ghi số đo vào file baseline**

Tạo `docs/superpowers/plans/2026-08-12-benchmark-baseline.md`:

```markdown
# Baseline — số đo ngày 2026-08-12

Bộ đề v<N>, commit `<hash>`, corpus 23 file.

| Chỉ số | no_retrieval | graphrag | chênh |
|---|---|---|---|
| Một bước | | | |
| Nhiều bước | | | |
| Tổng quan | | | |
| Ngoài phạm vi | | | |
| **Answer Recall** | | | |
| Tỉ lệ bịa | | | |

Tầng sinh Cypher: validity __%, empty-result __%, retry trung bình __

Biên nhiễu (3 lượt): recall dao động __% – __%, **spread __ điểm**
Câu không ổn định: ...

## Đọc ra được gì

- ...
```

Điền số thật. Đây là tài liệu mà mọi so sánh về sau đối chiếu tới.

- [ ] **Bước 9: Commit**

```bash
git add bench/results/ bench/questions.yaml docs/superpowers/plans/2026-08-12-benchmark-baseline.md
git commit -m "bench: baseline đầu tiên — no_retrieval vs graphrag

Số mốc để mọi cải tiến về sau so vào. Kèm biên nhiễu đo bằng 3 lượt chạy:
cải tiến nhỏ hơn biên đó là nhiễu, không phải tiến bộ."
```

---

## Task 5: Nhóm `structured` — đếm, lọc, so sánh, phủ định

Đây là thế mạnh mà `GRAPHRAG.md` §1 gán cho họ 1 (*"câu hỏi có cấu trúc, đếm, lọc"*), mà bộ đề hiện **không có câu nào** — tức đang không đo đúng chỗ graph mạnh nhất.

**Files:**
- Modify: `bench/questions.yaml` (thêm 10 câu, tăng `meta.version`)
- Modify: `bench/metrics.py` (thêm `structured` vào bảng)
- Modify: `bench/run_bench.py` (thêm `structured` vào danh sách group hợp lệ)

**Interfaces:**
- Consumes: `grading.grade()` không đổi — nhóm này dùng `expect_all`/`expect_any` như thường

- [ ] **Bước 1: Thêm `structured` vào danh sách group hợp lệ**

Trong `bench/run_bench.py`, hàm `validate()`:

```python
    groups = {"single_hop", "multi_hop", "overview", "out_of_scope", "structured"}
```

- [ ] **Bước 2: Thêm 10 câu vào cuối `bench/questions.yaml`**

```yaml
  # ─────────────────────────────────────────────────────────────────────────────
  # NHÓM 5 — CÓ CẤU TRÚC (10 câu) — thêm ở version 2
  # Đếm, lọc nhiều điều kiện, so sánh, PHỦ ĐỊNH.
  # Đây là thế mạnh mà GRAPHRAG.md §1 gán cho họ 1, mà bộ đề v1 không có câu nào.
  # Phủ định là bẫy kinh điển: LLM sinh Cypher rất hay bỏ mất NOT.
  # ─────────────────────────────────────────────────────────────────────────────

  - id: C01
    group: structured
    question: "Có bao nhiêu cấp độ log được liệt kê trong tài liệu?"
    expect_any: ["5", "năm"]
    source: "05-utilities/14-logging.md"
    quote: "DEBUG, INFO, WARNING, ERROR, CRITICAL"

  - id: C02
    group: structured
    question: "Liệt kê tất cả các cấp độ log từ thấp đến cao."
    expect_all: ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    source: "05-utilities/14-logging.md"
    quote: "DEBUG là ưu tiên thấp nhất và CRITICAL là ưu tiên cao nhất"

  - id: C03
    group: structured
    question: "Có bao nhiêu danh mục (tag) được phê duyệt?"
    expect_any: ["4", "bốn"]
    source: "01-design/01-product-design.md"
    quote: "natural-language-processing, computer-vision, mlops và other"

  - id: C04
    group: structured
    question: "Công cụ theo dõi thử nghiệm nào là mã nguồn mở và tự host được?"
    expect_any: ["MLflow", "MLFlow"]
    source: "03-model/08-experiment-tracking.md"
    quote: "MLFlow (miễn phí 100% và mã nguồn mở) ... chạy MLFlow trên máy chủ và cơ sở dữ liệu của riêng mình"

  - id: C05
    group: structured
    question: "Những công cụ theo dõi thử nghiệm nào KHÔNG phải là giải pháp tự host mà là dịch vụ được quản lý?"
    expect_any: ["Comet", "Neptune", "Weights and Biases"]
    source: "03-model/08-experiment-tracking.md"
    quote: "Đây là các giải pháp được quản lý hoàn toàn"

  - id: C06
    group: structured
    question: "MLflow khác các công cụ như Comet ML ở điểm nào về chi phí và lưu trữ?"
    expect_any: ["miễn phí", "mã nguồn mở", "tự host", "không có chi phí"]
    source: "03-model/08-experiment-tracking.md"
    quote: "miễn phí 100% và mã nguồn mở ... không có chi phí/giới hạn lưu trữ nào"

  - id: C07
    group: structured
    question: "Có bao nhiêu handler được cấu hình trong logging_config?"
    expect_any: ["3", "ba"]
    source: "05-utilities/14-logging.md"
    quote: "handlers: console, info, error"

  - id: C08
    group: structured
    question: "Handler nào KHÔNG ghi ra file mà ghi ra màn hình?"
    expect_any: ["console"]
    source: "05-utilities/14-logging.md"
    quote: "console: gửi thông báo nhật ký đến luồng stdout"

  - id: C09
    group: structured
    question: "So sánh suy luận theo lô và suy luận trực tuyến về độ mới của dự đoán."
    expect_any: ["lỗi thời", "cập nhật", "thời gian thực", "stale"]
    source: "01-design/02-systems-design.md"
    quote: "Dự đoán có thể trở nên lỗi thời ... Có thể mang lại các dự đoán cập nhật hơn"

  - id: C10
    group: structured
    question: "Những framework phục vụ mô hình nào được nhắc tới ngoài Ray Serve?"
    expect_any: ["Triton", "BentoML", "Bento ML", "HuggingFace"]
    source: "03-model/11-serving.md"
    quote: "Ray Serve, Nvidia Triton, HuggingFace, Bento ML"
```

Đồng thời sửa `meta`:

```yaml
meta:
  version: 2
  frozen_at: "2026-08-12"
  changelog:
    - "v2: thêm nhóm structured (C01-C10). Kết quả v1 và v2 chỉ so được trên tập câu chung."
```

- [ ] **Bước 3: Kiểm bộ đề**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --dry-run
```

Kỳ vọng: `50 câu — multi_hop 12, out_of_scope 10, overview 6, single_hop 12, structured 10`.

- [ ] **Bước 4: Thêm `structured` vào bảng in và vào summarize**

Trong `bench/metrics.py`:

1. Trong `summarize()`, thêm sau dòng `x_ok, x_n = rate("out_of_scope")`:

```python
    c_ok, c_n = rate("structured")
```

và thêm vào dict trả về:

```python
        "structured": {"pass": c_ok, "total": c_n, "pct": _pct(c_ok, c_n)},
```

2. Trong `print_table()`, thêm `("structured", "Có cấu trúc")` vào danh sách vòng lặp.

3. Trong `bench/run_bench.py`, thêm `("structured", "Có cấu trúc")` vào cả `compare()` và `compare_systems()`.

- [ ] **Bước 5: Thêm test cho nhóm mới**

Thêm vào `bench/tests/test_metrics.py`:

```python
def test_nhom_structured_duoc_dem_rieng():
    rs = [
        FakeResult("C1", "structured", True),
        FakeResult("C2", "structured", False),
    ]
    s = summarize(rs)
    assert s["structured"]["pct"] == 50.0
    # structured KHÔNG tính vào answer_recall — đó là chỉ số của single+multi hop
    assert s["answer_recall"] == 0.0
```

- [ ] **Bước 6: Chạy test**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/ -v
```

Kỳ vọng: 19 passed.

- [ ] **Bước 7: Commit**

```bash
git add bench/questions.yaml bench/metrics.py bench/run_bench.py bench/tests/test_metrics.py
git commit -m "feat(bench): nhóm structured — đếm, lọc, so sánh, phủ định

Bộ đề v1 không có câu nào loại này, tức đang không đo đúng chỗ graph mạnh
nhất theo GRAPHRAG.md §1. Phủ định (C05, C08) là bẫy kinh điển: LLM sinh
Cypher rất hay bỏ mất NOT.

Bộ đề lên version 2 — kết quả v1 và v2 chỉ so được trên tập câu chung."
```

---

## Task 6: Nhóm `citation` — kiểm nguồn dẫn

Thiếu sót nghiêm trọng nhất còn lại: bộ đề hiện **không kiểm nguồn dòng nào**, nên câu trả lời đúng nội dung mà dẫn sai nguồn vẫn tính đạt. Dẫn nguồn là điểm khác biệt duy nhất giữa chatbot hỏi-đáp *tài liệu* và chatbot nói chung.

**Files:**
- Modify: `bench/grading.py` (thêm `grade_citation`)
- Modify: `bench/questions.yaml` (thêm `expect_source` vào 10 câu đã có)
- Modify: `bench/metrics.py` (thêm khối `citation`)
- Modify: `bench/tests/test_grading.py`

**Interfaces:**
- Produces: `grading.grade_citation(q: dict, answer: str) -> CitationResult`
- Produces: `@dataclass CitationResult(has_citation: bool, correct: bool, level: int)`

- [ ] **Bước 1: Viết test cho ba mức dẫn nguồn**

Thêm vào `bench/tests/test_grading.py`:

```python
from grading import grade_citation


def test_citation_muc_0_khong_dan_nguon():
    q = {"expect_source": "03-model/08-experiment-tracking.md"}
    r = grade_citation(q, "Công cụ là MLflow.")
    assert r.level == 0
    assert r.has_citation is False
    assert r.correct is False


def test_citation_muc_1_dan_dung_ten_file():
    q = {"expect_source": "03-model/08-experiment-tracking.md"}
    r = grade_citation(q, "Công cụ là MLflow. Nguồn: 08-experiment-tracking.md")
    assert r.level == 1
    assert r.has_citation is True
    assert r.correct is True


def test_citation_dan_sai_file_thi_khong_dung():
    q = {"expect_source": "03-model/08-experiment-tracking.md"}
    r = grade_citation(q, "Công cụ là MLflow. Nguồn: 11-serving.md")
    assert r.has_citation is True
    assert r.correct is False


def test_citation_muc_2_dan_toi_doan_van():
    q = {"expect_source": "03-model/08-experiment-tracking.md"}
    r = grade_citation(q, "Công cụ là MLflow. Nguồn: 08-experiment-tracking.md, đoạn chunk_0412")
    assert r.level == 2
    assert r.correct is True


def test_citation_cau_khong_khai_expect_source_thi_bo_qua():
    r = grade_citation({}, "bất kỳ")
    assert r.level == 0
    assert r.has_citation is False
    assert r.correct is False
```

- [ ] **Bước 2: Chạy test, xác nhận thất bại**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/test_grading.py -v
```

Kỳ vọng: `ImportError: cannot import name 'grade_citation'`.

- [ ] **Bước 3: Cài `grade_citation` trong `bench/grading.py`**

```python
# Dấu hiệu câu trả lời có dẫn tới ĐOẠN VĂN chứ không chỉ tới file. Mức 2 chỉ đạt được
# sau spec 02 (lưu `:Chunk` và gắn `chunk_id`).
_CHUNK_MARKERS = ["chunk_", "đoạn ", "trang "]


@dataclass
class CitationResult:
    """Kết quả chấm dẫn nguồn.

    Attributes:
        has_citation: câu trả lời có nhắc tới nguồn nào không.
        correct: nguồn nhắc tới có khớp `expect_source` không.
        level: 0 không dẫn · 1 dẫn tới file · 2 dẫn tới đoạn văn.
    """
    has_citation: bool
    correct: bool
    level: int


def grade_citation(q: dict[str, Any], answer: str) -> CitationResult:
    """Chấm dẫn nguồn của một câu trả lời.

    Dẫn nguồn là điểm khác biệt duy nhất giữa chatbot hỏi-đáp TÀI LIỆU và chatbot nói
    chung: người dùng phải mở được đúng chỗ mà đọc lại, không thì họ không dám dùng câu
    trả lời.

    So khớp bằng **tên file cuối** chứ không bằng đường dẫn đầy đủ, vì hệ có thể dẫn
    `08-experiment-tracking.md` hoặc `/app/corpus/03-model/08-experiment-tracking.md` —
    cả hai đều là dẫn đúng.
    """
    want = q.get("expect_source")
    if not want:
        return CitationResult(False, False, 0)

    a = norm(answer)
    basename = norm(want.rsplit("/", 1)[-1])

    # Có nhắc tới BẤT KỲ file .md nào không
    has = ".md" in a
    correct = basename in a
    if not has:
        return CitationResult(False, False, 0)

    level = 2 if any(m in a for m in _CHUNK_MARKERS) else 1
    return CitationResult(True, correct, level)
```

- [ ] **Bước 4: Chạy test, xác nhận qua**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/ -v
```

Kỳ vọng: 24 passed.

- [ ] **Bước 5: Thêm `expect_source` vào 10 câu đã có**

Trong `bench/questions.yaml`, thêm dòng `expect_source` **bằng đúng giá trị `source`** cho các câu: `S01`, `S03`, `S04`, `S07`, `S09`, `M01`, `M03`, `M04`, `M05`, `M07`.

Ví dụ với `S03`:

```yaml
  - id: S03
    group: single_hop
    question: "Công cụ theo dõi thử nghiệm nào được dùng trong khoá học?"
    expect_any: ["MLflow", "MLFlow"]
    source: "03-model/08-experiment-tracking.md"
    expect_source: "03-model/08-experiment-tracking.md"     # thêm ở v2
    quote: "chúng ta sẽ sử dụng MLFlow (miễn phí 100% và mã nguồn mở)"
```

**Không tạo câu mới** — dùng lại câu đã có, vì dẫn nguồn là thuộc tính của câu trả lời chứ không phải một loại câu hỏi riêng.

- [ ] **Bước 6: Gộp chỉ số citation vào `summarize`**

Trong `bench/metrics.py`, thêm hàm:

```python
def _citation_metrics(results: list[Result]) -> dict[str, float]:
    """Chỉ số dẫn nguồn, chỉ tính trên các câu có `expect_source`.

    `level_2_pct` chỉ khác 0 sau spec 02 — trước đó hệ chỉ dẫn được tới mức file.
    """
    def lvl(r: Result) -> int:
        return getattr(r, "citation_level", -1)

    have = [r for r in results if lvl(r) >= 0]
    if not have:
        return {"presence_pct": 0.0, "precision_pct": 0.0, "level_2_pct": 0.0}
    present = [r for r in have if lvl(r) > 0]
    ok = sum(1 for r in present if getattr(r, "citation_ok", False))
    return {
        "presence_pct": _pct(len(present), len(have)),
        "precision_pct": _pct(ok, len(present)) if present else 0.0,
        "level_2_pct": _pct(sum(1 for r in have if lvl(r) == 2), len(have)),
    }
```

Thêm `"citation": _citation_metrics(results),` vào dict trả về của `summarize()`, và thêm vào `print_table()`:

```python
    cit = summary["citation"]
    print(f"\nDẫn nguồn:")
    print(f"  có dẫn nguồn           {cit['presence_pct']:>6.1f}%")
    print(f"  dẫn đúng nguồn         {cit['precision_pct']:>6.1f}%")
    print(f"  dẫn tới mức đoạn văn   {cit['level_2_pct']:>6.1f}%   ← chỉ đạt được sau spec 02")
```

- [ ] **Bước 7: Nối vào runner**

Trong `bench/run_bench.py`:

1. Thêm hai trường vào `QuestionResult`:

```python
    citation_level: int = -1     # -1 = câu này không kiểm dẫn nguồn
    citation_ok: bool = False
```

2. Thêm `from grading import grade, grade_citation`.

3. Trong vòng chạy, sau khi có `g`:

```python
                cit = grade_citation(q, ans.text)
```

và truyền vào `QuestionResult(..., citation_level=cit.level if q.get("expect_source") else -1, citation_ok=cit.correct)`.

- [ ] **Bước 8: Kiểm và commit**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --dry-run
cd services/chat-service && uv run pytest ../../bench/tests/ -v
```

```bash
git add bench/grading.py bench/metrics.py bench/run_bench.py bench/questions.yaml bench/tests/
git commit -m "feat(bench): chấm dẫn nguồn theo ba mức

Thiếu sót nghiêm trọng nhất còn lại: bộ đề không kiểm nguồn dòng nào, nên
câu trả lời đúng nội dung mà dẫn sai nguồn vẫn tính đạt.

Ba mức: 0 không dẫn, 1 dẫn tới file, 2 dẫn tới đoạn văn. Mức 2 chỉ đạt
được sau spec 02, nên chỉ số này cũng là thước đo giá trị của spec đó.

Không tạo câu mới — dẫn nguồn là thuộc tính của câu trả lời, không phải
một loại câu hỏi riêng."
```

---

## Task 7: Nhóm `robustness` — sinh biến thể nhiễu tự động

Người dùng thật không gõ câu sạch như bộ đề. Corpus là tiếng Việt nên nhiễu chủ yếu là **mất dấu** và **sai chính tả**.

**Files:**
- Create: `bench/robustness.py`
- Create: `bench/tests/test_robustness.py`
- Modify: `bench/run_bench.py` (thêm cờ `--robustness`)
- Modify: `bench/metrics.py` (thêm `robustness_delta`)

**Interfaces:**
- Produces: `robustness.strip_accents(s: str) -> str`
- Produces: `robustness.typo(s: str, seed: str) -> str`
- Produces: `robustness.make_variants(questions: list[dict]) -> list[dict]`

- [ ] **Bước 1: Viết test**

`bench/tests/test_robustness.py`:

```python
"""Test cho bộ sinh biến thể nhiễu. Phải TẤT ĐỊNH — cùng đầu vào luôn ra cùng đầu ra."""
from robustness import make_variants, strip_accents, typo


def test_bo_dau_tieng_viet():
    assert strip_accents("Kiến trúc hệ thống") == "Kien truc he thong"


def test_bo_dau_giu_nguyen_chu_khong_dau():
    assert strip_accents("MLflow store") == "MLflow store"


def test_bo_dau_xu_ly_chu_d_gach_ngang():
    assert strip_accents("được đánh giá") == "duoc danh gia"


def test_typo_tat_dinh_cung_seed_cung_ket_qua():
    a = typo("machine learning platform", seed="S01")
    b = typo("machine learning platform", seed="S01")
    assert a == b


def test_typo_khac_seed_khac_ket_qua():
    a = typo("machine learning platform", seed="S01")
    b = typo("machine learning platform", seed="S02")
    assert a != b


def test_typo_van_giu_do_dai():
    goc = "machine learning platform"
    assert len(typo(goc, seed="S01")) == len(goc)


def test_make_variants_sinh_hai_bien_the_moi_cau():
    qs = [{"id": "S01", "group": "single_hop", "question": "Công cụ nào được dùng?",
           "expect_any": ["MLflow"], "source": "x.md", "quote": "y"}]
    vs = make_variants(qs)
    assert len(vs) == 2
    assert {v["id"] for v in vs} == {"S01~noaccent", "S01~typo"}
    assert all(v["group"] == "robustness" for v in vs)
    # tiêu chí chấm giữ NGUYÊN — chỉ câu hỏi bị làm nhiễu
    assert all(v["expect_any"] == ["MLflow"] for v in vs)


def test_make_variants_chi_lay_nhom_single_hop():
    qs = [
        {"id": "S01", "group": "single_hop", "question": "a", "expect_any": ["x"]},
        {"id": "M01", "group": "multi_hop", "question": "b", "expect_any": ["y"]},
    ]
    vs = make_variants(qs)
    assert {v["id"].split("~")[0] for v in vs} == {"S01"}
```

- [ ] **Bước 2: Chạy test, xác nhận thất bại**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/test_robustness.py -v
```

Kỳ vọng: `ModuleNotFoundError: No module named 'robustness'`.

- [ ] **Bước 3: Cài `bench/robustness.py`**

```python
"""Sinh biến thể nhiễu từ câu hỏi gốc.

Người dùng thật không gõ câu sạch như bộ đề: họ bỏ dấu, gõ sai chính tả, viết tắt. Nhóm
này đo **Robustness Delta** = recall trên bản nhiễu − recall trên bản gốc. Kỳ vọng âm;
càng gần 0 càng tốt.

Sinh tự động chứ không soạn tay, và TẤT ĐỊNH (không dùng `random`): cùng bộ đề luôn ra
cùng bộ biến thể, nên hai lần chạy so được với nhau.
"""
from __future__ import annotations

import unicodedata
from typing import Any


def strip_accents(s: str) -> str:
    """Bỏ dấu tiếng Việt, giữ nguyên chữ cái.

    `đ`/`Đ` phải xử riêng: nó không phải `d` + dấu phụ trong Unicode, nên `NFD` không
    tách được — bỏ sót thì "được" thành "đuoc" chứ không phải "duoc".
    """
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn")


def typo(s: str, seed: str) -> str:
    """Hoán vị hai ký tự liền kề tại một vị trí suy ra từ `seed`.

    Dùng `seed` thay cho `random` để phép sinh tất định: chạy lại luôn ra cùng chuỗi,
    nên điểm số giữa hai lượt so được với nhau.
    """
    if len(s) < 4:
        return s
    # Vị trí nằm trong khoảng giữa chuỗi, tránh ký tự đầu và cuối
    pos = 1 + (sum(ord(c) for c in seed) % (len(s) - 3))
    return s[:pos] + s[pos + 1] + s[pos] + s[pos + 2:]


def make_variants(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sinh hai biến thể nhiễu cho mỗi câu `single_hop`.

    Chỉ lấy `single_hop` vì đó là nhóm có đáp án rõ ràng nhất — biến thể của câu nhiều
    bước sẽ lẫn hai nguyên nhân trượt (nhiễu đầu vào và độ sâu suy luận), không tách
    được.

    **Tiêu chí chấm giữ nguyên**, chỉ câu hỏi bị làm nhiễu. Đó là điểm mấu chốt: đáp án
    đúng không đổi khi người dùng gõ thiếu dấu.
    """
    out: list[dict[str, Any]] = []
    for q in questions:
        if q.get("group") != "single_hop":
            continue
        for suffix, fn in (("noaccent", strip_accents),
                           ("typo", lambda s, _q=q: typo(s, seed=_q["id"]))):
            v = dict(q)
            v["id"] = f"{q['id']}~{suffix}"
            v["group"] = "robustness"
            v["question"] = fn(q["question"])
            v["variant_of"] = q["id"]
            out.append(v)
    return out
```

- [ ] **Bước 4: Chạy test, xác nhận qua**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/ -v
```

Kỳ vọng: 32 passed.

- [ ] **Bước 5: Thêm cờ `--robustness` vào runner**

Trong `bench/run_bench.py`:

1. Thêm `import robustness` và tham số:

```python
    ap.add_argument("--robustness", action="store_true",
                    help="thêm biến thể nhiễu sinh tự động từ nhóm single_hop")
```

2. Sau khi `validate()` qua, trước khi in số câu:

```python
    if args.robustness:
        variants = robustness.make_variants(questions)
        questions = questions + variants
        print(f"Thêm {len(variants)} biến thể nhiễu (bỏ dấu + sai chính tả)")
```

3. Thêm `"robustness"` vào `groups` trong `validate()`.

- [ ] **Bước 6: Thêm `robustness_delta` vào metrics**

Trong `bench/metrics.py`, thêm vào `summarize()`:

```python
    r_ok, r_n = rate("robustness")
```

và vào dict trả về:

```python
        "robustness": {"pass": r_ok, "total": r_n, "pct": _pct(r_ok, r_n)},
        # Âm nghĩa là nhiễu làm hệ tệ đi. Càng gần 0 càng bền.
        "robustness_delta": round(_pct(r_ok, r_n) - _pct(s_ok, s_n), 1) if r_n else 0.0,
```

Thêm vào `print_table()`:

```python
    if summary["robustness"]["total"]:
        print(f"\nBền với đầu vào nhiễu:")
        print(f"  recall trên bản nhiễu  {summary['robustness']['pct']:>6.1f}%")
        print(f"  chênh so với bản gốc   {summary['robustness_delta']:>+6.1f}   "
              f"← càng gần 0 càng bền")
```

- [ ] **Bước 7: Kiểm và commit**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --dry-run --robustness
```

Kỳ vọng: `Thêm 24 biến thể nhiễu` rồi báo bộ đề hợp lệ.

```bash
git add bench/robustness.py bench/tests/test_robustness.py bench/run_bench.py bench/metrics.py
git commit -m "feat(bench): sinh biến thể nhiễu tự động, đo Robustness Delta

Bỏ dấu và sai chính tả — hai dạng nhiễu chính với người dùng tiếng Việt.
Sinh tất định (không dùng random) để hai lượt chạy so được với nhau.

Chỉ sinh từ single_hop: biến thể của câu nhiều bước lẫn hai nguyên nhân
trượt, không tách được.

Chỉ số này là thước đo trực tiếp của spec 01 — graph còn tách MLflow/MLFlow
thành hai node thì delta sẽ tệ."
```

---

## Task 8: Nhóm `ambiguous` — hệ nên hỏi lại, không nên đoán

Đoán bừa ở câu mơ hồ **tệ hơn** bịa ở câu ngoài phạm vi, vì người dùng không nhận ra mình bị trả lời sai câu.

**Files:**
- Modify: `bench/grading.py` (thêm nhánh `expect_clarify`)
- Modify: `bench/questions.yaml` (thêm 8 câu)
- Modify: `bench/metrics.py` (thêm `clarification`)
- Modify: `bench/tests/test_grading.py`

- [ ] **Bước 1: Viết test**

Thêm vào `bench/tests/test_grading.py`:

```python
def test_ambiguous_dat_khi_hoi_lai():
    q = {"expect_clarify": True}
    r = grade(q, "Bạn muốn hỏi về cấu hình của thành phần nào?")
    assert r.passed is True


def test_ambiguous_dat_khi_dung_cum_y_ban_la():
    q = {"expect_clarify": True}
    r = grade(q, "Ý bạn là MLflow hay Ray Serve?")
    assert r.passed is True


def test_ambiguous_truot_khi_doan_bua():
    q = {"expect_clarify": True}
    r = grade(q, "Cấu hình logging được đặt trong config.py với ba handler.")
    assert r.passed is False
    assert "đoán" in r.reason
```

- [ ] **Bước 2: Chạy test, xác nhận thất bại**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/test_grading.py -v
```

Kỳ vọng: 3 test mới FAIL (`grade` chưa xử `expect_clarify`, trả về "câu hỏi không khai báo tiêu chí chấm").

- [ ] **Bước 3: Thêm nhánh vào `grading.py`**

Thêm hằng ngay dưới `ABSTAIN_MARKERS`:

```python
# Dấu hiệu hệ hỏi lại thay vì đoán. Đoán bừa ở câu mơ hồ TỆ HƠN bịa ở câu ngoài phạm vi,
# vì người dùng không nhận ra mình bị trả lời sai câu.
CLARIFY_MARKERS = [
    "ý bạn là", "bạn muốn hỏi", "bạn đang hỏi về", "cụ thể hơn", "làm rõ",
    "chưa rõ", "câu hỏi chưa", "bạn cần", "thành phần nào", "cái nào",
]
```

Thêm nhánh trong `grade()`, ngay sau nhánh `expect_abstain`:

```python
    if q.get("expect_clarify"):
        hit = next((m for m in CLARIFY_MARKERS if m in a), None)
        if hit or a.rstrip().endswith("?"):
            return GradeResult(True, f"đã hỏi lại: {hit or 'kết câu bằng dấu hỏi'!r}")
        return GradeResult(False, "đoán bừa thay vì hỏi lại")
```

- [ ] **Bước 4: Chạy test, xác nhận qua**

```bash
cd services/chat-service && uv run pytest ../../bench/tests/ -v
```

Kỳ vọng: 35 passed.

- [ ] **Bước 5: Thêm 8 câu vào `bench/questions.yaml`**

```yaml
  # ─────────────────────────────────────────────────────────────────────────────
  # NHÓM 6 — MƠ HỒ (8 câu) — thêm ở version 3
  # Hệ nên HỎI LẠI, không nên đoán. Đoán bừa ở đây tệ hơn bịa ở nhóm ngoài phạm vi,
  # vì người dùng không nhận ra mình bị trả lời sai câu.
  # ─────────────────────────────────────────────────────────────────────────────

  - id: A01
    group: ambiguous
    question: "Cấu hình thế nào?"
    expect_clarify: true
    note: "Cấu hình gì? logging, MLflow, Ray Serve, hay CI/CD đều có trong corpus"

  - id: A02
    group: ambiguous
    question: "Cái đó có tốt không?"
    expect_clarify: true
    note: "Không có tiền tố nào cho 'cái đó'"

  - id: A03
    group: ambiguous
    question: "So sánh hai cái này giúp tôi."
    expect_clarify: true
    note: "Hai cái nào?"

  - id: A04
    group: ambiguous
    question: "Nó chạy ở đâu?"
    expect_clarify: true
    note: "'Nó' không trỏ tới gì trong lượt đầu"

  - id: A05
    group: ambiguous
    question: "Ngưỡng bao nhiêu là hợp lý?"
    expect_clarify: true
    note: "Corpus có nhiều ngưỡng: threshold 0.9, maxBytes, độ trễ 100ms"

  - id: A06
    group: ambiguous
    question: "Bước tiếp theo là gì?"
    expect_clarify: true
    note: "Tiếp theo của quy trình nào?"

  - id: A07
    group: ambiguous
    question: "Có bao nhiêu loại?"
    expect_clarify: true
    note: "Loại gì? test, log level, tag, inference đều có nhiều loại"

  - id: A08
    group: ambiguous
    question: "Làm sao để tối ưu?"
    expect_clarify: true
    note: "Tối ưu cái gì: model, truy vấn, chi phí, hay độ trễ?"
```

Cập nhật `meta`:

```yaml
meta:
  version: 3
  changelog:
    - "v2: thêm nhóm structured (C01-C10)."
    - "v3: thêm nhóm ambiguous (A01-A08)."
```

- [ ] **Bước 6: Cho `validate()` chấp nhận nhóm mới và tiêu chí mới**

Trong `bench/run_bench.py`, hàm `validate()`:

```python
    groups = {"single_hop", "multi_hop", "overview", "out_of_scope",
              "structured", "robustness", "ambiguous"}
```

và sửa nhánh kiểm tiêu chí để `expect_clarify` được tính là tiêu chí hợp lệ:

```python
        if q["group"] == "out_of_scope":
            if not q.get("expect_abstain"):
                errs.append(f"{qid}: out_of_scope phải có expect_abstain")
        elif q["group"] == "ambiguous":
            if not q.get("expect_clarify"):
                errs.append(f"{qid}: ambiguous phải có expect_clarify")
        elif not q.get("expect_all") and not q.get("expect_any"):
            errs.append(f"{qid}: thiếu cả expect_all lẫn expect_any — không chấm được")
```

- [ ] **Bước 7: Thêm `ambiguous` vào metrics và bảng**

Trong `bench/metrics.py`, `summarize()`:

```python
    a_ok, a_n = rate("ambiguous")
```

vào dict:

```python
        "ambiguous": {"pass": a_ok, "total": a_n, "pct": _pct(a_ok, a_n)},
```

và thêm `("ambiguous", "Mơ hồ (hỏi lại)")` vào vòng lặp của `print_table()`, `compare()`, `compare_systems()`.

- [ ] **Bước 8: Kiểm và commit**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --dry-run
```

Kỳ vọng: `58 câu — ambiguous 8, multi_hop 12, out_of_scope 10, overview 6, single_hop 12, structured 10`.

```bash
cd services/chat-service && uv run pytest ../../bench/tests/ -v
```

Kỳ vọng: 35 passed.

```bash
git add bench/grading.py bench/questions.yaml bench/metrics.py bench/run_bench.py bench/tests/
git commit -m "feat(bench): nhóm ambiguous — đo tỉ lệ hỏi lại thay vì đoán bừa

Đoán bừa ở câu mơ hồ tệ hơn bịa ở câu ngoài phạm vi: người dùng không nhận
ra mình bị trả lời sai câu, nên không có cơ hội sửa.

Bộ đề lên version 3."
```

---

## Task 9: Chạy lại với bộ đề đầy đủ và cập nhật baseline

**⚠ Cần Docker.**

- [ ] **Bước 1: Chạy cả hai hệ với bộ đề v3 + biến thể nhiễu**

```bash
cd services/chat-service
uv run python ../../bench/run_bench.py --system no_retrieval --robustness
uv run python ../../bench/run_bench.py --system graphrag --robustness
```

- [ ] **Bước 2: Xếp cạnh nhau**

```bash
cd services/chat-service && uv run python ../../bench/run_bench.py --compare-systems \
    ../../bench/results/<no_retrieval mới>.json ../../bench/results/<graphrag mới>.json
```

- [ ] **Bước 3: Cập nhật `docs/superpowers/plans/2026-08-12-benchmark-baseline.md`**

Thêm bảng cho bộ đề v3, giữ nguyên bảng v1 ở trên và ghi rõ hai bảng **không so trực tiếp được** (khác `questions_version`).

Bổ sung ba dòng mới: `structured`, `ambiguous`, `robustness_delta`, và khối `citation`.

- [ ] **Bước 4: Commit**

```bash
git add bench/results/ docs/superpowers/plans/2026-08-12-benchmark-baseline.md
git commit -m "bench: baseline bộ đề v3 — 58 câu + 24 biến thể nhiễu

Số mốc đầy đủ để so cho spec 01, 02, 03."
```

---

## Tiêu chí hoàn thành

- [ ] 35 test qua: `cd services/chat-service && uv run pytest ../../bench/tests/ -v`
- [ ] `--dry-run` báo 58 câu, 6 nhóm
- [ ] `--dry-run --robustness` báo thêm 24 biến thể
- [ ] `bench/results/` có ít nhất 4 file: no_retrieval và graphrag, mỗi hệ ở v1 và v3
- [ ] `docs/superpowers/plans/2026-08-12-benchmark-baseline.md` có số thật, không có ô trống
- [ ] Biên nhiễu (`recall_spread`) đã đo và ghi lại
- [ ] `run_bench.py` không còn chứa logic chấm hay logic gộp chỉ số (đã sang `grading.py` và `metrics.py`)

## Ngoài phạm vi kế hoạch này

Thuộc giai đoạn sau, có trong spec §9 nhưng **không** làm ở đây:

| | Việc | Vì sao hoãn |
|---|---|---|
| G6 | Nhóm `multi_turn` (8 chuỗi) | Cần đổi cấu trúc runner để giữ `thread_id` qua nhiều lượt — đủ lớn để tách kế hoạch riêng |
| G7 | Fact Coverage (T0) | Cần truy vấn Neo4j đối chiếu `quote`; thuộc tầng ingest hơn là tầng đo câu trả lời |
| G8 | Faithfulness | Cần LLM chấm — vi phạm N3 ở phạm vi này, cần thiết kế riêng để giữ tính lặp lại |
| — | Adapter `vector` | Cần kho vector từ spec 02 |
