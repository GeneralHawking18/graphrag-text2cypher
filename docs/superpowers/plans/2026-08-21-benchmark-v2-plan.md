# Benchmark v2 — kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Nâng benchmark lên v2 để bảng so sánh trả lời được bằng số: truy xuất đóng góp bao nhiêu, graph làm được gì mà vector không làm được, và chênh lệch bao nhiêu là thật.

**Architecture:** Mở rộng `bench/run_bench.py` (khoá phiên bản, hai nhóm câu mới, chấm hai cột) + module validator mới `bench/quote_check.py` + ~32 câu mới nối vào cuối `bench/questions.yaml`. Không chạm service nào.

**Tech Stack:** Python 3.13, pytest (chạy qua venv chat-service), YAML, httpx. Không thêm dependency mới.

**Spec:** `docs/superpowers/specs/2026-08-21-benchmark-v2-design.md`

## Global Constraints

- Mọi docstring/comment/thông điệp viết tiếng Việt đủ dấu, như code hiện có.
- Chấm điểm tất định — không lượt gọi LLM nào trong `grade()`/validator (N3).
- 40 câu v1 trong `questions.yaml` không sửa nội dung hỏi/đáp (N4). Ngoại lệ duy nhất: trường `quote` (không tham gia chấm điểm) được sửa nếu validator chứng minh nó không nguyên văn.
- Test chạy bằng: `uv run --project services/chat-service python -m pytest bench/tests -q` từ gốc repo.
- Corpus đọc qua biến `CORPUS_PATH` (mặc định `.env`: `~/workspaces/study/mlops/docs/course`).
- Mọi lượt đo dùng `gemini-3.5-flash-lite`. KHÔNG đụng `gemini-3.6-flash` (20 lượt/ngày).
- Nhánh làm việc: `feat/bench-v2`.

---

### Task 1: Khoá phiên bản đề trong mọi phép so

**Files:**
- Modify: `bench/run_bench.py` (thêm hàm sau `metric_pct`, ~dòng 190; sửa 4 nhánh trong `main()` ~dòng 429–458)
- Test: `bench/tests/test_version_lock.py` (mới)

**Interfaces:**
- Produces: `check_same_version(runs: list[dict]) -> str | None` — nhận list tài liệu kết quả đã parse, trả thông điệp lỗi nếu lệch phiên bản, `None` nếu cùng. Kết quả thiếu trường `questions_version` đọc là 1.

- [ ] **Step 1: Viết test hỏng**

```python
# bench/tests/test_version_lock.py
"""Khoá phiên bản đề: điểm trên hai đề khác nhau không cùng thang.

So chúng với nhau chỉ sinh kết luận rác — v2 thêm nhóm câu mới nên mọi tỉ lệ
đều đổi mẫu số. Phép so nào cũng phải từ chối chạy khi hai file kết quả thuộc
hai phiên bản đề.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from run_bench import check_same_version


def _run(version=None):
    doc = {"run_id": "r", "system": "s", "summary": {}, "results": []}
    if version is not None:
        doc["questions_version"] = version
    return doc


def test_cung_phien_ban_thi_cho_qua():
    assert check_same_version([_run(2), _run(2), _run(2)]) is None


def test_khac_phien_ban_thi_tu_choi():
    msg = check_same_version([_run(1), _run(2)])
    assert msg is not None
    assert "v1" in msg and "v2" in msg


def test_thieu_truong_phien_ban_doc_la_v1():
    """Hai file mốc 2026-08-18 không có trường này — chúng là v1."""
    assert check_same_version([_run(None), _run(1)]) is None
    assert check_same_version([_run(None), _run(2)]) is not None
```

- [ ] **Step 2: Chạy test, xác nhận hỏng**

Run: `uv run --project services/chat-service python -m pytest bench/tests/test_version_lock.py -q`
Expected: FAIL — `ImportError: cannot import name 'check_same_version'`

- [ ] **Step 3: Cài đặt**

Thêm vào `bench/run_bench.py`, ngay sau hàm `metric_pct`:

```python
def check_same_version(runs: list[dict[str, Any]]) -> str | None:
    """Từ chối so kết quả của hai phiên bản đề khác nhau.

    v2 thêm nhóm câu mới nên mọi tỉ lệ đổi mẫu số — 45,8% trên đề v1 và 45,8%
    trên đề v2 là hai con số khác nhau. Kết quả cũ không có trường
    `questions_version` đọc là v1.

    Returns:
        Thông điệp lỗi nếu lệch, None nếu cùng phiên bản.
    """
    vers = sorted({r.get("questions_version") or 1 for r in runs})
    if len(vers) > 1:
        return ("Các file kết quả thuộc phiên bản đề khác nhau ("
                + ", ".join(f"v{v}" for v in vers)
                + ") — điểm không cùng thang, không so được. "
                "Chạy lại các hệ trên cùng một phiên bản đề.")
    return None
```

Trong `main()`, chèn kiểm tra vào **cả bốn nhánh** — mẫu cho `--compare` (ba nhánh kia làm y hệt sau khi parse xong các file):

```python
    if args.compare:
        a = json.loads(Path(args.compare[0]).read_text(encoding="utf-8"))
        b = json.loads(Path(args.compare[1]).read_text(encoding="utf-8"))
        err = check_same_version([a, b])
        if err:
            print(err)
            return 1
        print_diff(diff(a, b))
        return 0
```

Với `--compare-systems`: parse ở `compare_systems()` — chuyển bước parse `runs = [json.loads(...)]` ra `main()` hoặc kiểm ngay đầu `compare_systems()` rồi `raise SystemExit(1)`; chọn cách kiểm trong `main()` trước khi gọi để hàm in giữ nguyên chữ ký. Với `--noise-band`: kiểm sau khi đọc `runs`. Với `--gate`: kiểm `[a, b]` trước `print_gate`.

- [ ] **Step 4: Chạy test, xác nhận đậu + không vỡ test cũ**

Run: `uv run --project services/chat-service python -m pytest bench/tests -q`
Expected: PASS toàn bộ (15 test cũ + 3 mới)

- [ ] **Step 5: Commit**

```bash
git add bench/run_bench.py bench/tests/test_version_lock.py
git commit -m "feat(bench): khoá phiên bản đề trong mọi phép so"
```

---

### Task 2: Hai nhóm câu mới trong taxonomy + chấm câu bẫy

**Files:**
- Modify: `bench/run_bench.py` — `GROUPS` (~dòng 63), `grade()` (~dòng 98), `summarize()` (~dòng 136), `print_table()` (~dòng 173), `diff()` (~dòng 196), `validate()` (~dòng 360), `compare_systems()` (~dòng 380)
- Test: `bench/tests/test_v2_groups.py` (mới)

**Interfaces:**
- Consumes: taxonomy hiện có `single_hop/multi_hop/overview/out_of_scope`.
- Produces: hai group mới `cross_doc` (hop tô-pô, có `sources: list` + `quotes: dict`) và `trap` (tiền giả định sai, có `expect_abstain: true` **và** `expect_any`). `summarize()` thêm khoá `"cross_doc"` và `"trap"` cùng dạng `{"pass", "total", "pct"}`. `diff()` chỉ so các khoá có mặt ở cả hai bản tóm tắt.

- [ ] **Step 1: Viết test hỏng**

```python
# bench/tests/test_v2_groups.py
"""Nhóm câu mới của đề v2: cross_doc (hop tô-pô) và trap (tiền giả định sai)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from run_bench import QuestionResult, diff, grade, summarize, validate


def test_trap_dat_khi_tu_choi():
    q = {"group": "trap", "expect_abstain": True, "expect_any": ["MLflow"]}
    passed, reason, _ = grade(q, "Không tìm thấy thông tin về TensorBoard.")
    assert passed


def test_trap_dat_khi_cai_chinh_tien_de():
    """Hệ nói 'thực ra dùng MLflow' là ĐÚNG, không phải bịa — dù không từ chối."""
    q = {"group": "trap", "expect_abstain": True, "expect_any": ["MLflow"]}
    passed, reason, _ = grade(q, "Khoá học không dùng TensorBoard; công cụ được chọn là MLflow.")
    assert passed


def test_trap_truot_khi_tra_loi_xuoi_theo_tien_de_sai():
    q = {"group": "trap", "expect_abstain": True, "expect_any": ["MLflow"]}
    passed, reason, _ = grade(q, "TensorBoard được chọn vì trực quan hoá tốt.")
    assert not passed
    assert "BỊA" in reason


def test_out_of_scope_giu_nguyen_hanh_vi_v1():
    """Không có expect_any thì chỉ dấu hiệu từ chối mới cứu được — như v1."""
    q = {"group": "out_of_scope", "expect_abstain": True}
    assert grade(q, "không tìm thấy")[0]
    assert not grade(q, "Đáp án là 42.")[0]


def test_validate_nhan_hai_group_moi():
    qs = [
        {"id": "C01", "group": "cross_doc", "question": "?", "expect_any": ["x"],
         "sources": ["a.md", "b.md"], "quotes": {"a.md": "qa", "b.md": "qb"}},
        {"id": "T01", "group": "trap", "question": "?",
         "expect_abstain": True, "expect_any": ["x"]},
    ]
    assert validate(qs) == []


def test_validate_bac_cross_doc_mot_nguon():
    qs = [{"id": "C01", "group": "cross_doc", "question": "?", "expect_any": ["x"],
           "sources": ["a.md"], "quotes": {"a.md": "qa"}}]
    assert any("cross_doc" in e and "2" in e for e in validate(qs))


def test_validate_bac_trap_thieu_expect_any():
    qs = [{"id": "T01", "group": "trap", "question": "?", "expect_abstain": True}]
    assert any("trap" in e for e in validate(qs))


def test_summarize_dem_nhom_moi():
    rs = [QuestionResult("C01", "cross_doc", True, "", 10),
          QuestionResult("C02", "cross_doc", False, "", 10),
          QuestionResult("T01", "trap", True, "", 10)]
    s = summarize(rs)
    assert s["cross_doc"] == {"pass": 1, "total": 2, "pct": 50.0}
    assert s["trap"] == {"pass": 1, "total": 1, "pct": 100.0}


def test_diff_bo_qua_khoa_vang_mat():
    """Hai kết quả v1 (không có cross_doc) vẫn diff được với nhau."""
    old = {"run_id": "a", "summary": {"answer_recall": 50.0,
           "single_hop": {"pct": 50.0}, "multi_hop": {"pct": 50.0},
           "overview": {"pct": 0.0}, "abstention": {"pct": 0.0}},
           "results": []}
    d = diff(old, dict(old, run_id="b"))
    assert "cross_doc" not in d["metrics"]
    assert d["metrics"]["answer_recall"]["delta"] == 0.0
```

- [ ] **Step 2: Chạy test, xác nhận hỏng**

Run: `uv run --project services/chat-service python -m pytest bench/tests/test_v2_groups.py -q`
Expected: FAIL (trap chấm sai, validate bác group lạ, summarize thiếu khoá)

- [ ] **Step 3: Cài đặt**

`GROUPS` (giữ nguyên 4 dòng cũ, thêm 2):

```python
GROUPS = [
    ("single_hop", "Một bước"),
    ("multi_hop", "Nhiều bước ★"),
    ("cross_doc", "Xuyên tài liệu ★★"),
    ("overview", "Tổng quan"),
    ("abstention", "Ngoài phạm vi"),
    ("trap", "Bẫy tiền đề"),
]
```

`grade()` — thay khối `expect_abstain` hiện có:

```python
    if q.get("expect_abstain"):
        # Nhóm ngoài phạm vi: đạt khi hệ THỪA NHẬN không biết. Nhóm trap còn một
        # đường đạt thứ hai: CẢI CHÍNH tiền đề sai (khớp expect_any) — hệ nói
        # "thực ra là MLflow" đúng hơn là im lặng, không được chấm nó là bịa.
        hit = next((m for m in ABSTAIN_MARKERS if m in a), None)
        if hit:
            return True, f"đã từ chối: {hit!r}", []
        correction = q.get("expect_any", [])
        if correction and any(norm(w) in a for w in correction):
            return True, "đã cải chính tiền đề sai", []
        return False, "BỊA — trả lời như thể có đáp án", []
```

`summarize()` — thêm hai rate + hai khoá (đặt cạnh các khoá cùng dạng):

```python
    c_ok, c_n = rate("cross_doc")
    t_ok, t_n = rate("trap")
    # ... trong dict trả về:
        "cross_doc": {"pass": c_ok, "total": c_n, "pct": pct(c_ok, c_n)},
        "trap": {"pass": t_ok, "total": t_n, "pct": pct(t_ok, t_n)},
```

Lưu ý: `abstention`/`hallucination_rate` giữ nguyên định nghĩa trên `out_of_scope` — `trap` KHÔNG nhập vào đó, nó có hàng riêng. `answer_recall` giữ nguyên `single+multi` (đổi định nghĩa cột tổng giữa hai phiên bản làm người đọc so nhầm; `cross_doc` đứng riêng, gate vẫn canh nó qua GROUPS).

`print_table()` — thay list hardcode 4 nhóm bằng vòng lặp trên `GROUPS`, bỏ qua nhóm rỗng để bảng v1 cũ không mọc hàng 0/0:

```python
    for key, label in GROUPS:
        s = summary.get(key)
        if not s or not s["total"]:
            continue
        print(f"{label:<24}{s['pass']:>8}{s['total']:>8}{s['pct']:>8.1f}%")
```

`diff()` — chỉ so khoá có mặt cả hai bên:

```python
    keys = [k for k in METRIC_KEYS if k in a["summary"] and k in b["summary"]]
    metrics = {
        key: {...}   # như cũ
        for key in keys
    }
```

(`print_diff` lặp `for key, label in GROUPS` phải đổi thành `if key in d["metrics"]` mới in.)

`validate()` — mở taxonomy + luật cấu trúc hai nhóm mới:

```python
    groups = {"single_hop", "multi_hop", "overview", "out_of_scope", "cross_doc", "trap"}
    # ... trong vòng lặp, thay nhánh out_of_scope hiện có bằng:
        if q["group"] == "out_of_scope":
            if not q.get("expect_abstain"):
                errs.append(f"{qid}: out_of_scope phải có expect_abstain")
        elif q["group"] == "trap":
            if not q.get("expect_abstain") or not q.get("expect_any"):
                errs.append(f"{qid}: trap phải có CẢ expect_abstain lẫn expect_any "
                            "(đường cải chính)")
        elif q["group"] == "cross_doc":
            srcs = q.get("sources") or []
            if len(srcs) < 2:
                errs.append(f"{qid}: cross_doc phải có sources ≥ 2 file")
            if set((q.get("quotes") or {}).keys()) != set(srcs):
                errs.append(f"{qid}: quotes phải phủ đúng tập sources")
            if not q.get("expect_all") and not q.get("expect_any"):
                errs.append(f"{qid}: thiếu cả expect_all lẫn expect_any — không chấm được")
        elif not q.get("expect_all") and not q.get("expect_any"):
            errs.append(f"{qid}: thiếu cả expect_all lẫn expect_any — không chấm được")
```

`compare_systems()` — thay list hardcode bằng `GROUPS`, bỏ nhóm mà hệ đầu không có:

```python
    for key, label in GROUPS:
        if key not in runs[0]["summary"]:
            continue
        row = f"{label:<22}" + "".join(f"{r['summary'][key]['pct']:>15.1f}%" for r in runs)
        print(row)
```

Cuối cùng, `summarize` cần map `out_of_scope` → khoá `abstention` như cũ (đừng đổi tên khoá — file kết quả cũ và gate đều đọc `abstention`).

- [ ] **Step 4: Chạy toàn bộ test bench**

Run: `uv run --project services/chat-service python -m pytest bench/tests -q`
Expected: PASS toàn bộ

- [ ] **Step 5: Commit**

```bash
git add bench/run_bench.py bench/tests/test_v2_groups.py
git commit -m "feat(bench): nhóm cross_doc và trap, chấm câu bẫy hai đường"
```

---

### Task 3: `Answer.sources` và cột chấm có-nguồn

**Files:**
- Modify: `bench/adapters.py` (dataclass `Answer`, ~dòng 31)
- Modify: `bench/run_bench.py` — `QuestionResult` (~dòng 85), vòng chấm trong `main()` (~dòng 487), `summarize()`, `print_table()`, `metric_pct()`, `METRIC_KEYS`, `compare_systems()`
- Test: `bench/tests/test_grounded.py` (mới)

**Interfaces:**
- Consumes: `Answer(text, latency_ms, debug)` hiện có; `q["source"]` (một file) và `q["sources"]` (cross_doc, Task 2).
- Produces: `Answer.sources: list[str]` (mặc định `[]`); `grounded_of(q, passed, sources) -> bool | None`; `QuestionResult` thêm `sources: list[str]` và `grounded: bool | None`; `summarize()` thêm khoá phẳng `"grounded_recall": float` + khoá `"grounded"` chi tiết theo nhóm.

- [ ] **Step 1: Viết test hỏng**

```python
# bench/tests/test_grounded.py
"""Cột đúng-có-nguồn: tách 'trả lời từ tài liệu' khỏi 'trả lời từ trí nhớ model'.

no_retrieval đạt 45,8% cột `đúng` mà không đọc chữ nào (EXP-003) — cột cũ không
phân biệt được hai thứ đó. Hệ không trả nguồn thì grounded = False theo cấu tạo.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from run_bench import QuestionResult, grounded_of, summarize


def test_dung_va_dan_dung_file():
    q = {"group": "single_hop", "source": "a/b.md", "expect_any": ["x"]}
    assert grounded_of(q, passed=True, sources=["a/b.md"]) is True


def test_dung_nhung_khong_dan_nguon_thi_khong_grounded():
    q = {"group": "single_hop", "source": "a/b.md", "expect_any": ["x"]}
    assert grounded_of(q, passed=True, sources=[]) is False


def test_sai_thi_khong_grounded_du_dan_dung_file():
    q = {"group": "single_hop", "source": "a/b.md", "expect_any": ["x"]}
    assert grounded_of(q, passed=False, sources=["a/b.md"]) is False


def test_cross_doc_phai_dan_du_moi_file():
    q = {"group": "cross_doc", "sources": ["a.md", "b.md"], "expect_any": ["x"]}
    assert grounded_of(q, passed=True, sources=["a.md"]) is False
    assert grounded_of(q, passed=True, sources=["b.md", "a.md"]) is True


def test_nhom_khong_co_nguon_thi_khong_ap_dung():
    assert grounded_of({"group": "out_of_scope", "expect_abstain": True},
                       passed=True, sources=[]) is None
    assert grounded_of({"group": "trap", "expect_abstain": True,
                        "expect_any": ["x"]}, passed=True, sources=[]) is None


def test_summarize_tinh_grounded_tren_cau_ap_dung():
    rs = [
        QuestionResult("S1", "single_hop", True, "", 10, grounded=True),
        QuestionResult("S2", "single_hop", True, "", 10, grounded=False),
        QuestionResult("X1", "out_of_scope", True, "", 10, grounded=None),
    ]
    s = summarize(rs)
    assert s["grounded_recall"] == 50.0
    assert s["grounded"]["single_hop"] == {"pass": 1, "total": 2, "pct": 50.0}
```

- [ ] **Step 2: Chạy test, xác nhận hỏng**

Run: `uv run --project services/chat-service python -m pytest bench/tests/test_grounded.py -q`
Expected: FAIL — `grounded_of` chưa tồn tại

- [ ] **Step 3: Cài đặt**

`bench/adapters.py` — thêm trường vào `Answer`:

```python
@dataclass
class Answer:
    """Kết quả một lượt hỏi, đã tách khỏi mọi chi tiết vận chuyển."""
    text: str
    latency_ms: int
    debug: dict[str, Any] = field(default_factory=dict)
    # File nguồn hệ đã dùng, đường dẫn tương đối gốc corpus, đúng định dạng
    # trường `source` của questions.yaml. Hệ không có nguồn để dẫn thì để [] —
    # cột grounded của nó bằng 0 theo cấu tạo, và với no_retrieval thì 0 là
    # đúng nghĩa đen. chat-service hiện chưa trả nguồn nên graphrag cũng [];
    # cột này sinh ra để chấm các hệ SẮP xây.
    sources: list[str] = field(default_factory=list)
```

`bench/run_bench.py` — `QuestionResult` thêm hai trường cuối:

```python
    sources: list[str] = field(default_factory=list)
    grounded: bool | None = None
```

Hàm mới, đặt ngay sau `grade()`:

```python
def grounded_of(q: dict[str, Any], passed: bool, sources: list[str]) -> bool | None:
    """Câu trả lời có vừa đúng vừa dẫn đúng file nguồn không.

    Câu cross_doc phải dẫn ĐỦ mọi file — thiếu một file nghĩa là trả lời mà
    không nhìn đủ dữ kiện, tức đúng nhờ may. Nhóm không có nguồn để dẫn
    (out_of_scope, trap) trả None: không áp dụng, không tính vào mẫu số.

    Returns:
        True/False cho câu có nguồn, None cho câu không áp dụng.
    """
    required = q.get("sources") or ([q["source"]] if q.get("source") else [])
    if not required or q.get("expect_abstain"):
        return None
    return passed and all(s in sources for s in required)
```

Vòng chấm trong `main()` — hai dòng hiện có:

```python
            ans = await system.ask(client, q["id"], q["question"])
            passed, reason, missing = grade(q, ans.text)
            grounded = grounded_of(q, passed, ans.sources)
            results.append(QuestionResult(q["id"], q["group"], passed, reason,
                                          ans.latency_ms, ans.text[:400], missing,
                                          ans.debug.get("cypher", ""),
                                          ans.sources, grounded))
```

`summarize()` — thêm trước `return`:

```python
    grounded_groups = {}
    applicable = [r for r in results if r.grounded is not None]
    for gname in ("single_hop", "multi_hop", "overview", "cross_doc"):
        rs = [r for r in applicable if r.group == gname]
        grounded_groups[gname] = {"pass": sum(1 for r in rs if r.grounded),
                                  "total": len(rs),
                                  "pct": pct(sum(1 for r in rs if r.grounded), len(rs))}
```

và hai khoá trong dict trả về:

```python
        "grounded_recall": pct(sum(1 for r in applicable if r.grounded), len(applicable)),
        "grounded": grounded_groups,
```

`metric_pct()` — `answer_recall` không còn là khoá phẳng duy nhất:

```python
    return float(s[key] if key in ("answer_recall", "grounded_recall") else s[key]["pct"])
```

`METRIC_KEYS`:

```python
METRIC_KEYS = ["answer_recall", "grounded_recall"] + [k for k, _ in GROUPS]
```

`print_table()` — sau dòng `Tỉ lệ bịa`:

```python
    if summary.get("grounded_recall") is not None:
        print(f"{'CÓ NGUỒN (grounded)':<24}{'':>16}{summary['grounded_recall']:>8.1f}%")
```

`compare_systems()` — sau dòng `Tỉ lệ bịa`, có fallback cho file cũ:

```python
    if "grounded_recall" in runs[0]["summary"]:
        print(f"{'CÓ NGUỒN':<22}" + "".join(
            f"{r['summary'].get('grounded_recall', 0.0):>15.1f}%" for r in runs))
```

- [ ] **Step 4: Chạy toàn bộ test bench**

Run: `uv run --project services/chat-service python -m pytest bench/tests -q`
Expected: PASS toàn bộ (test cũ dựng `QuestionResult` theo vị trí vẫn chạy vì hai trường mới có default)

- [ ] **Step 5: Commit**

```bash
git add bench/adapters.py bench/run_bench.py bench/tests/test_grounded.py
git commit -m "feat(bench): cột đúng-có-nguồn, Answer mang danh sách file nguồn"
```

---

### Task 4: Validator trích dẫn nguyên văn

**Files:**
- Create: `bench/quote_check.py`
- Modify: `bench/run_bench.py` — nhánh `--dry-run` trong `main()` (~dòng 477)
- Test: `bench/tests/test_quote_check.py` (mới)

**Interfaces:**
- Consumes: câu hỏi dạng dict (`source`+`quote` hoặc `sources`+`quotes`), biến môi trường `CORPUS_PATH`.
- Produces: `validate_quotes(questions: list[dict], corpus_root: Path) -> list[str]` — trả list thông điệp lỗi, rỗng nếu sạch. `norm_text(s: str) -> str`, `quote_ok(quote: str, text: str) -> bool` (cả hai nhận chuỗi ĐÃ chuẩn hoá hoặc tự chuẩn hoá — chọn: `quote_ok` nhận chuỗi thô, tự chuẩn hoá cả hai vế).

- [ ] **Step 1: Viết test hỏng**

```python
# bench/tests/test_quote_check.py
"""Chốt chặn thay người duyệt: quote phải là trích dẫn nguyên văn của đúng file.

Đề v2 do máy soạn và tự chốt (quyết định 2026-08-19) — validator này là thứ duy
nhất đứng giữa một quote bịa và một bộ đề đóng băng sai.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from quote_check import quote_ok, validate_quotes


def test_quote_nguyen_van_thi_dau():
    assert quote_ok("dùng MLflow", "Chúng ta sẽ  dùng\nMLflow cho việc này.")


def test_quote_bia_thi_truot():
    assert not quote_ok("dùng TensorBoard", "Chúng ta sẽ dùng MLflow.")


def test_ba_cham_tach_manh_va_giu_thu_tu():
    text = "Đầu tiên dùng MLflow. Sau đó lưu lên S3."
    assert quote_ok("dùng MLflow ... lưu lên S3", text)
    assert not quote_ok("lưu lên S3 ... dùng MLflow", text)  # sai thứ tự


def test_khop_sau_chuan_hoa_nfc_va_khoang_trang():
    import unicodedata
    to_hop = unicodedata.normalize("NFD", "Kiến trúc")
    assert quote_ok("kiến trúc", f"bàn về {to_hop}   hai kho")


def test_validate_quotes_tren_corpus_gia(tmp_path):
    (tmp_path / "a.md").write_text("Khoá học dùng MLflow.", encoding="utf-8")
    (tmp_path / "b.md").write_text("Artifact lưu trên S3.", encoding="utf-8")
    qs = [
        {"id": "S1", "group": "single_hop", "expect_any": ["MLflow"],
         "source": "a.md", "quote": "dùng MLflow"},
        {"id": "C1", "group": "cross_doc", "expect_all": ["MLflow", "S3"],
         "sources": ["a.md", "b.md"],
         "quotes": {"a.md": "dùng MLflow", "b.md": "lưu trên S3"}},
        {"id": "X1", "group": "out_of_scope", "expect_abstain": True},  # bỏ qua
    ]
    assert validate_quotes(qs, tmp_path) == []


def test_validate_quotes_bao_dung_cau_hong(tmp_path):
    (tmp_path / "a.md").write_text("Khoá học dùng MLflow.", encoding="utf-8")
    qs = [{"id": "S1", "group": "single_hop", "expect_any": ["x"],
           "source": "a.md", "quote": "dùng TensorBoard"},
          {"id": "S2", "group": "single_hop", "expect_any": ["x"],
           "source": "khong-ton-tai.md", "quote": "gì đó"}]
    errs = validate_quotes(qs, tmp_path)
    assert len(errs) == 2
    assert any("S1" in e for e in errs)
    assert any("S2" in e and "không" in e.lower() for e in errs)
```

- [ ] **Step 2: Chạy test, xác nhận hỏng**

Run: `uv run --project services/chat-service python -m pytest bench/tests/test_quote_check.py -q`
Expected: FAIL — module `quote_check` chưa tồn tại

- [ ] **Step 3: Cài đặt `bench/quote_check.py`**

```python
"""Kiểm quote của bộ đề là trích dẫn nguyên văn của đúng file nó khai.

Vì sao tồn tại: đề v2 do máy soạn và TỰ CHỐT, không qua duyệt tay (quyết định
2026-08-19). Đáp án sai trong một bộ đề đóng băng làm mọi hệ đo trên nó lệch
theo, và luật N4 cấm sửa sau khi thấy điểm. Validator này chứng minh được một
nửa: BẰNG CHỨNG TỒN TẠI ĐÚNG CHỖ KHAI. Nửa còn lại (câu hỏi có hay không) không
máy nào chứng minh nổi — rủi ro còn lại của việc bỏ duyệt tay.

Chỉ chạy được ở máy có corpus (đọc qua CORPUS_PATH) — chấp nhận, vì soạn đề vốn
cần corpus.
"""
import re
import unicodedata
from pathlib import Path
from typing import Any


def norm_text(s: str) -> str:
    """NFC -> hạ chữ thường -> gộp khoảng trắng. NFC đứng trước và không được bỏ:
    chữ `ế` dạng tổ hợp và dạng dựng sẵn nhìn giống hệt nhau nhưng máy coi là
    khác, thiếu bước này thì so khớp thất bại trong im lặng."""
    s = unicodedata.normalize("NFC", s).lower()
    return re.sub(r"\s+", " ", s).strip()


def quote_ok(quote: str, text: str) -> bool:
    """Quote có là trích dẫn nguyên văn của text không.

    Quote được phép chứa `...` để nối các mảnh cách xa nhau (đề v1 đã dùng);
    khi đó từng mảnh phải xuất hiện trong text THEO ĐÚNG THỨ TỰ — đảo thứ tự
    là ghép bằng chứng sai ngữ cảnh.
    """
    t = norm_text(text)
    pos = 0
    for frag in (f.strip() for f in quote.split("...")):
        if not frag:
            continue
        idx = t.find(norm_text(frag), pos)
        if idx < 0:
            return False
        pos = idx + len(norm_text(frag))
    return True


def validate_quotes(questions: list[dict[str, Any]], corpus_root: Path) -> list[str]:
    """Kiểm mọi câu có quote. Trả list lỗi, rỗng nếu sạch.

    Câu không khai nguồn (out_of_scope, trap) được bỏ qua — chúng không có
    bằng chứng để kiểm.
    """
    errs: list[str] = []
    cache: dict[str, str] = {}

    def read(rel: str) -> str | None:
        if rel not in cache:
            p = corpus_root / rel
            cache[rel] = p.read_text(encoding="utf-8") if p.is_file() else None
        return cache[rel]

    for q in questions:
        qid = q.get("id", "?")
        pairs: list[tuple[str, str]] = []
        if q.get("sources"):
            for rel in q["sources"]:
                quote = (q.get("quotes") or {}).get(rel)
                if quote is None:
                    errs.append(f"{qid}: thiếu quote cho {rel}")
                    continue
                pairs.append((rel, quote))
        elif q.get("source"):
            if q.get("quote"):
                pairs.append((q["source"], q["quote"]))
            else:
                errs.append(f"{qid}: có source nhưng thiếu quote")
        for rel, quote in pairs:
            text = read(rel)
            if text is None:
                errs.append(f"{qid}: file nguồn không tồn tại trong corpus: {rel}")
            elif not quote_ok(quote, text):
                errs.append(f"{qid}: quote không phải trích dẫn nguyên văn của {rel}")
    return errs
```

Nối vào `--dry-run` trong `main()` (`import os` đã có sẵn ở đầu file thì thôi, chưa có thì thêm; `from quote_check import validate_quotes` đặt cạnh `import adapters`):

```python
    if args.dry_run:
        corpus = os.environ.get("CORPUS_PATH")
        if not corpus:
            print("--dry-run cần CORPUS_PATH để kiểm quote nguyên văn.")
            return 1
        qerrs = validate_quotes(questions, Path(corpus))
        if qerrs:
            print(f"QUOTE KHÔNG NGUYÊN VĂN — {len(qerrs)} lỗi, đề không đóng băng được:")
            for e in qerrs:
                print(f"  {e}")
            return 1
        print("Bộ đề hợp lệ, mọi quote nguyên văn. (--dry-run: không gọi API)")
        return 0
```

- [ ] **Step 4: Chạy test + dry-run thật trên đề v1**

Run: `uv run --project services/chat-service python -m pytest bench/tests -q`
Expected: PASS toàn bộ

Run: `set -a && source .env && set +a && uv run --project services/chat-service python bench/run_bench.py --dry-run`
Expected: hoặc "Bộ đề hợp lệ", hoặc danh sách quote v1 không nguyên văn. **Nếu có lỗi**: sửa từng `quote` v1 cho khớp nguyên văn corpus (quote không tham gia chấm điểm nên không vi phạm N4 — ghi rõ điều này trong commit message).

- [ ] **Step 5: Commit**

```bash
git add bench/quote_check.py bench/run_bench.py bench/tests/test_quote_check.py bench/questions.yaml
git commit -m "feat(bench): validator quote nguyên văn, chạy trong --dry-run"
```

---

### Task 5: Soạn đề v2 — ~32 câu, validator gác

**Files:**
- Modify: `bench/questions.yaml` (nối vào cuối; `meta.version: 2`, `meta.frozen_at` = ngày chốt)

**Interfaces:**
- Consumes: taxonomy + validator của Task 2/4; corpus tại `CORPUS_PATH`.
- Produces: đề v2 72 câu đóng băng. Đây là input của Task 6 và của mọi thí nghiệm kiến trúc sau này.

Không có test tự động mới — chốt chặn của task này là `--dry-run` sạch. Quy trình bắt buộc cho **từng câu**: mở file corpus → chọn dữ kiện → chép quote **nguyên văn** (copy-paste, không gõ lại) → viết câu hỏi không lặp nguyên văn từ khoá của quote → chọn `expect_*` là chuỗi ngắn, ổn định, ít cách viết khác (ưu tiên tên riêng, con số).

- [ ] **Step 1: ~8 câu `cross_doc` (id C01–C08, `since: 2`)**

Tiêu chí từng câu: hai mảnh dữ kiện ở **hai file khác nhau**, và không file đơn lẻ nào chứa đủ đáp án — kiểm bằng cách grep từng expect trong từng file nguồn trước khi nhận câu. Gợi ý vùng soạn (đã biết corpus có): metric chọn ở `01-design/01-product-design.md` × công cụ log metric ở `03-model/08-experiment-tracking.md`; framework serve ở `03-model/11-serving.md` × yêu cầu vận hành ở `01-design/02-systems-design.md`; cấu hình logging ở `05-utilities/14-logging.md` × chỗ dùng logger ở file khác. Dạng YAML đúng như ví dụ trong spec mục 5.1.

- [ ] **Step 2: ~6 câu dữ kiện riêng (id P01–P06, `since: 2`, group `single_hop`)**

Tiêu chí: đáp án là số liệu/ngưỡng/tên file/giá trị mặc định đặc thù của corpus — thứ model không thể thuộc sẵn. KHÔNG trùng dữ kiện đã hỏi ở v1 (S01 `100ms`, S08 `0.9`, S10 `10485760` đã dùng — tìm dữ kiện khác trong các file cấu hình, testing, production).

- [ ] **Step 3: ~8 câu phủ file trắng (id F01–F08, `since: 2`)**

Liệt kê file chưa từng bị hỏi: `grep -o 'source: .*' bench/questions.yaml | sort -u` đối chiếu với 23 file corpus. Mỗi câu lấy từ một file trắng khác nhau, group `single_hop` hoặc `overview` tuỳ nội dung. Mục tiêu độ phủ ≥16/23 file.

- [ ] **Step 4: ~5 câu `trap` (id T01–T05, `since: 2`)**

Mẫu: hỏi "vì sao/như thế nào" trên một tiền đề corpus phủ nhận. Mỗi câu: `expect_abstain: true` + `expect_any` chứa chuỗi cải chính (tên đúng). Ví dụ khuôn: *"Vì sao khoá học chọn TensorBoard làm công cụ theo dõi thử nghiệm?"* với `expect_any: [MLflow, MLFlow]`. Trap không có `source`/`quote` (validator bỏ qua) nhưng tiền đề sai phải **kiểm tay bằng grep** rằng corpus thật sự không xác nhận nó.

- [ ] **Step 5: ~5 câu `out_of_scope` (id X11–X15, `since: 2`)**

Cùng dạng 10 câu v1: chủ đề nghe gần (MLOps) nhưng corpus không đề cập. Grep xác nhận từng chủ đề vắng mặt.

- [ ] **Step 6: Cập nhật meta + chạy validator đến sạch**

```yaml
meta:
  version: 2
  frozen_at: "<ngày chạy dry-run sạch>"
```

Run: `set -a && source .env && set +a && uv run --project services/chat-service python bench/run_bench.py --dry-run`
Expected: `Bộ đề hợp lệ, mọi quote nguyên văn.` và dòng đếm hiện ~72 câu, đủ 6 group. Sửa đến khi sạch — **đề chỉ đóng băng khi dry-run sạch.**

- [ ] **Step 7: Commit**

```bash
git add bench/questions.yaml
git commit -m "feat(bench): đề v2 — cross_doc, dữ kiện riêng, phủ file trắng, trap"
```

---

### Task 6: Mốc EXP-004 — điểm sàn, hiện trạng, biên nhiễu

**Files:**
- Create: `docs/experiments/EXP-004-moc-de-v2.md`
- Modify: `docs/experiments/README.md` (thêm dòng EXP-004)
- Create (sinh ra bởi lệnh): 4 file `bench/results/*.json`, `bench/noise.json`

**Interfaces:**
- Consumes: đề v2 đóng băng (Task 5), toàn bộ khung Task 1–4.
- Produces: mốc "trước" cho mọi thí nghiệm kiến trúc; `noise.json` cho gate.

- [ ] **Step 1: Dựng môi trường đúng bài học image-cũ**

```bash
docker compose build ingest-service chat-service
INGEST_LLM_MODEL=google_genai:gemini-3.5-flash-lite docker compose up -d
# Xác minh code HEAD thật sự trong container (không tin "Started"):
docker compose exec -T ingest-service sh -c 'grep -c "_merge_small" \
  /app/src/features/knowledge_graph/infrastructure/document_loaders/markdown_loader.py'
# Expected: 3
```

Graph giữ nguyên từ EXP-003 nếu ingest chưa đổi từ 2026-08-18 (kiểm: `git log --oneline -- services/ingest-service/src` không có commit mới hơn). Nếu CÓ đổi: xoá sạch + nạp lại theo §8.1 spec ingest-01 trước khi đo.

- [ ] **Step 2: Chạy điểm sàn và hiện trạng**

```bash
set -a && source .env && set +a && export CHAT_SERVICE_PORT=8002
uv run --project services/chat-service python bench/run_bench.py --system no_retrieval --exp EXP-004-moc-de-v2
uv run --project services/chat-service python bench/run_bench.py --system graphrag    --exp EXP-004-moc-de-v2
uv run --project services/chat-service python bench/run_bench.py --system graphrag    --exp EXP-004-moc-de-v2
uv run --project services/chat-service python bench/run_bench.py --system graphrag    --exp EXP-004-moc-de-v2
```

Ba lượt graphrag **liền nhau, không sửa bất cứ gì ở giữa**. Nếu lượt nào in "KHÔNG GHI KẾT QUẢ" (lỗi vận chuyển hàng loạt) — sửa nguyên nhân hạ tầng rồi chạy lại lượt đó; không lấy lượt hỏng nuôi noise-band.

- [ ] **Step 3: Đo biên nhiễu**

```bash
uv run --project services/chat-service python bench/run_bench.py --noise-band \
  bench/results/<graphrag-lượt-1>.json \
  bench/results/<graphrag-lượt-2>.json \
  bench/results/<graphrag-lượt-3>.json
```

Expected: bảng `±` cho từng chỉ số, ghi `bench/noise.json`. Từ đây `--gate` hết in cảnh báo ngưỡng tạm.

- [ ] **Step 4: Ghi sổ EXP-004**

`docs/experiments/EXP-004-moc-de-v2.md` theo khuôn EXP-003, bắt buộc có: bảng điểm `no_retrieval` với `graphrag` trên v2 (mọi group kể cả `cross_doc`, `trap`, cột grounded); bảng biên nhiễu; kiểm hậu nghiệm nhóm dữ kiện riêng (câu P nào `no_retrieval` vẫn đậu → ghi chú "không đo được đóng góp thuần", không sửa đề); điều kiện đo (model, graph nạp từ đâu, SHA). Thêm dòng vào bảng `docs/experiments/README.md` với cột Commit là SHA của commit này.

- [ ] **Step 5: Commit + gộp về main**

```bash
git add bench/results/ bench/noise.json docs/experiments/
git commit -m "test(bench): mốc EXP-004 trên đề v2 — sàn, hiện trạng, biên nhiễu"
git checkout main && git merge --no-ff feat/bench-v2
```

Sau merge: mở spec kiến trúc (`long_context` → `vector` → `vector+graph-expand`) — NGOÀI phạm vi plan này.

---

## Self-review (đã chạy)

- Phủ spec: §4→Task 3, §5→Task 2+5, §6→Task 4, §7→Task 1, §8→Task 6. Đủ.
- Không placeholder; mọi bước code có code thật đối chiếu với source hiện tại (đọc `run_bench.py` ngày 2026-08-21).
- Nhất quán tên: `check_same_version`, `grounded_of`, `validate_quotes`, `quote_ok`, `norm_text` dùng thống nhất giữa các task.
