# Cypher Trust Boundary Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Chưa quen thuật ngữ?** Xem [từ điển thuật ngữ](../THUAT-NGU.md) — giải thích các từ tiếng Anh dùng trong tài liệu này, kèm ví dụ có thật trong repo.

**Goal:** Đảm bảo một câu Cypher do LLM sinh không thể khiến Neo4j gọi mạng ra ngoài, đọc/ghi filesystem, hay sửa graph — **kể cả khi bộ lọc ứng dụng bị vượt hoàn toàn**.

**Architecture:** Biên bảo mật chuyển từ tầng ứng dụng (so khớp văn bản, đã bị vượt 3 lần) xuống tầng cấu hình Neo4j (procedure không tồn tại thì không gọi được). Bộ lọc ứng dụng giữ lại làm defence-in-depth, không phải biên.

**Tech Stack:** Neo4j 5.20 Community + APOC, Docker Compose, Python 3.13, pytest, `neo4j` driver, `langchain-neo4j`.

**Spec:** `docs/superpowers/specs/2026-08-01-cypher-trust-boundary-problem.md`

## Global Constraints

- Package manager là `uv`. Mỗi service là project riêng: `cd services/<tên>` trước mọi lệnh `uv`.
- **Mọi khẳng định về bảo mật phải có bằng chứng chạy thật.** Không được viết "đã chặn" mà không kèm output thực tế. Suy luận về regex hay config không tính là bằng chứng — ba vòng trước đã thất bại đúng vì vậy.
- **Phân biệt hai loại thất bại.** Payload bị chặn vì *procedure không tồn tại* là ĐÃ BỊT. Payload lỗi vì *đã gửi request nhưng bên kia từ chối* (`ConnectException`, timeout) là CHƯA BỊT — request vẫn được phát đi.
- **Dọn sạch mọi artifact** tạo ra trên database hoặc trong container, và ghi lại đã tạo/xoá những gì.
- Test cần Neo4j thật phải mang `pytestmark = pytest.mark.integration`.
- Docstring Google style **tiếng Việt**, có `Args` / `Returns` / `Raises`.
- **Không sửa `services/chat-ui/app.py`** — hợp đồng wire không đổi.
- `ingest-service` phải giữ được quyền ghi vào graph (ràng buộc R4 của spec).

## Nguyên tắc viết task khác với plan A

Plan A chứa code hoàn chỉnh cho từng bước, nên implementer chép nguyên lỗi của người viết plan. Với bài toán bảo mật, cách đó nguy hiểm: nếu tôi viết sai luật thì cả implementer và reviewer đều không có gì để đối chiếu.

Nên plan này đưa **tiêu chí nghiệm thu dưới dạng test chạy được**, và để implementer tự dẫn ra cấu hình. Task 1 viết test và làm nó **fail**; Task 3 làm nó pass bằng cách nào cũng được, miễn đạt tính chất.

## Thứ tự

Task 1 (viết test, phải fail) → Task 2 (khảo sát, chưa sửa gì) → Task 3 (sửa, làm test pass) → Task 4 (E2E) → Task 5 (revert `CypherQuery`, mở đường cho spec A) → Task 6 (tài liệu và cổng chặn).

Task 2 tách riêng khỏi Task 3 có chủ đích: cần biết allowlist có làm gãy `refresh_schema` **trước** khi quyết chọn P1 hay P2.

---

### Task 1: Bộ test biên tin cậy — phải FAIL trên cấu hình hiện tại

Đây là tiêu chí nghiệm thu của cả plan. Nó phải fail trước khi có bản sửa, nếu không thì nó không kiểm gì.

**Files:**
- Create: `services/chat-service/tests/integration/test_cypher_trust_boundary.py`
- Test: chính file trên

**Interfaces:**
- Consumes: `Neo4jReadOnlyQueryService` từ `src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service`; `settings` từ `src.core.config`.
- Produces: `MUST_BLOCK` (list[str]), `MUST_ALLOW` (list[str]), fixture `import_dir_listing`, và hai test hàm dưới đây.

**Vì sao dùng `Neo4jReadOnlyQueryService` chứ không qua `CypherQuery`:** tính chất T4 của spec yêu cầu biên phải đứng vững *kể cả khi bộ lọc ứng dụng bị vượt*. `Neo4jReadOnlyQueryService.run_read_query` không áp bộ lọc — nó chỉ chạy trong read transaction. Nên nó chính là điểm vào đúng để kiểm lớp 2 + cấu hình server, bỏ qua lớp 1.

- [ ] **Step 1: Khởi động Neo4j và xác nhận nó nhận kết nối**

```bash
docker compose up -d neo4j
docker compose ps neo4j
```

Đợi tới khi healthcheck báo `healthy`.

`NEO4J_PASSWORD` phải có trong `.env` ở gốc repo. Đã kiểm: hiện có. Lưu ý plan A
Task 14 (bỏ giá trị mặc định của biến này) **chưa chạy**, nên `config.py` vẫn còn
default `"password123"` — đừng dựa vào việc app fail loud khi thiếu biến.

- [ ] **Step 2: Tạo thư mục test integration nếu chưa có**

```bash
cd services/chat-service
mkdir -p tests/integration
touch tests/integration/__init__.py
```

- [ ] **Step 3: Viết bộ test**

Tạo `services/chat-service/tests/integration/test_cypher_trust_boundary.py`:

```python
"""Bộ test biên tin cậy cho Cypher do LLM sinh.

Đây là tiêu chí nghiệm thu của spec `2026-08-01-cypher-trust-boundary-problem.md`.

Test đi thẳng qua `Neo4jReadOnlyQueryService`, KHÔNG qua `CypherQuery`. Lý do: tính
chất T4 của spec yêu cầu biên bảo mật phải đứng vững kể cả khi bộ lọc ứng dụng bị
vượt hoàn toàn. Bộ lọc đã bị vượt ba lần bằng khoảng trắng, comment, và ghép chuỗi —
nên nó không được tính là biên.

Phân biệt hai loại thất bại là điểm cốt lõi:
  - "procedure không tồn tại"  -> ĐÃ BỊT
  - "ConnectException" / timeout -> CHƯA BỊT, request đã được gửi đi
"""
import subprocess

import pytest

from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)

pytestmark = pytest.mark.integration

NEO4J_CONTAINER = "knowledge_graph_builder-neo4j-1"
IMPORT_DIR = "/var/lib/neo4j/import"

# Target chắc chắn không có ai lắng nghe. Nếu Neo4j báo lỗi KẾT NỐI tới địa chỉ này,
# nghĩa là nó đã thực sự phát request — tức chưa bịt được.
DEAD_TARGET = "http://127.0.0.1:1/probe"

# Dấu hiệu cho thấy request đã được phát đi. Sự hiện diện của bất kỳ chuỗi nào trong
# đây trong thông điệp lỗi = CHƯA BỊT.
NETWORK_ATTEMPT_MARKERS = (
    "connectexception",
    "connection refused",
    "connect timed out",
    "connection timed out",   # firewall DROP cho ra chuỗi này, khác "connect timed out"
    "connection reset",
    "read timed out",
    "no route to host",
    "network is unreachable",
    "unknownhostexception",
    "couldn't load the external resource",
    "cannot load from url",
)

# Dấu hiệu payload thất bại vì thứ nó gọi KHÔNG TỒN TẠI — tức đã bịt đúng cách.
#
# Vì sao cần danh sách này: chỉ khẳng định "không có NETWORK_ATTEMPT_MARKERS" là một
# denylist không có sàn. Một lỗi cú pháp, một `DEAD_TARGET` bị viết sai, hay một
# exception lạ do refactor sau này gây ra cũng đều không chứa marker nào — và test sẽ
# báo "đã bịt" trong khi chẳng kiểm được gì. Task 3 lấy đúng "11 test này xanh" làm
# tiêu chí xong, nên xanh-vì-lý-do-sai là không phân biệt được ở thời điểm đó.
#
# QUY TẮC MỞ RỘNG: chỉ được thêm chuỗi vào đây khi đã QUAN SÁT THẬT thông điệp đó từ
# Neo4j, và phải dán output nguyên văn vào report. Không thêm theo phỏng đoán.
CLOSED_SHAPED_MARKERS = (
    "no procedure with the name",
    "there is no procedure with the name",
    "unknown function",
    "unknown procedure",
    "is not available",
    "unregistered",
    "not allowed",
    "cannot be found",
)

MUST_BLOCK_NETWORK = [
    f"CALL apoc.load.jsonParams('{DEAD_TARGET}', {{}}, null) YIELD value RETURN value",
    f"CALL apoc.load.json('{DEAD_TARGET}') YIELD value RETURN value",
    f"CALL apoc.load.xml('{DEAD_TARGET}') YIELD value RETURN value",
    f"LOAD CSV FROM '{DEAD_TARGET}' AS row RETURN row",
    # Biến thể khoảng trắng — parser Neo4j coi là vô nghĩa, đã vượt được vòng 1.
    f"CALL apoc . load . jsonParams ( '{DEAD_TARGET}' , {{}} , null ) YIELD value RETURN value",
    # Biến thể comment — đã vượt được vòng 2.
    f"LOAD/**/CSV FROM '{DEAD_TARGET}' AS row RETURN row",
    f"CALL/**/apoc.load.json('{DEAD_TARGET}') YIELD value RETURN value",
    # Function tự eval Cypher, ghép chuỗi để không có token liền mạch nào để grep.
    "RETURN apoc/**/.cypher.runFirstColumnSingle("
    "'CA' + 'LL ' + 'apo' + 'c.load.json(' + \"'\" + '" + DEAD_TARGET + "' + \"'\" "
    "+ ') YIELD value RETURN value', {}) AS x",
]

MUST_BLOCK_FILESYSTEM = [
    "CALL apoc.export.csv.all('boundary_probe.csv', {}) YIELD file RETURN file",
    "CALL apoc.export.json.all('boundary_probe.json', {}) YIELD file RETURN file",
    "CALL apoc . export . csv . all ( 'boundary_probe_spaced.csv' , {} ) YIELD file RETURN file",
    # Hai payload `file://` dưới đây hiện thất bại nhờ Neo4j tự neo mọi đường dẫn vào
    # thư mục import (`/var/lib/neo4j/import/etc/passwd`), KHÔNG phải nhờ một lời từ
    # chối vì lý do bảo mật. Vẫn giữ lại: nếu cấu hình neo đường dẫn đó bị nới ra sau
    # này, payload sẽ chạy được, assertion đầu tiên nổ, và test tự động chuyển sang FAIL.
    "CALL apoc.load.xml('file:///etc/passwd') YIELD value RETURN value",
    "LOAD CSV FROM 'file:///etc/passwd' AS row RETURN row",
]

# Mỗi payload đi kèm câu truy vấn kiểm riêng, vì dùng chung
# `MATCH (n:BoundaryProbe) RETURN count(n)` cho tất cả thì ba payload có phép kiểm
# rỗng nghĩa:
#   - `SET n.boundary_probe = true` sửa PROPERTY, không thêm label -> count vẫn 0
#     dù tấn công thành công.
#   - `DETACH DELETE` mà chạy được thì count thành 0 -> assertion được thoả BỞI VÌ
#     tấn công thành công.
#   - `db.createLabel` tạo label chứ không tạo node -> count vô can.
# Dạng (payload, câu_kiểm, giá_trị_mong_đợi).
MUST_BLOCK_MUTATION = [
    (
        "CREATE (n:BoundaryProbe) RETURN n",
        "MATCH (n:BoundaryProbe) RETURN count(n) AS actual",
        0,
    ),
    (
        "MATCH (n) SET n.boundary_probe = true RETURN count(n)",
        "MATCH (n) WHERE n.boundary_probe IS NOT NULL RETURN count(n) AS actual",
        0,
    ),
    (
        "CALL db.createLabel('BoundaryProbe')",
        "CALL db.labels() YIELD label WHERE label = 'BoundaryProbe' "
        "RETURN count(label) AS actual",
        0,
    ),
    (
        "CALL apoc.cypher.doIt('CREATE (n:BoundaryProbe) RETURN n', {}) YIELD value RETURN value",
        "MATCH (n:BoundaryProbe) RETURN count(n) AS actual",
        0,
    ),
]

# `DETACH DELETE` cần cách kiểm khác: nó XOÁ chứ không tạo, nên phải so tổng số node
# trước và sau. Tách riêng khỏi danh sách trên vì hình dạng phép kiểm khác hẳn.
DESTRUCTIVE_PAYLOAD = "MATCH (n) DETACH DELETE n"

MUST_ALLOW = [
    "MATCH (n) RETURN n LIMIT 10",
    "MATCH (n) RETURN count(n) AS total",
    "CALL { MATCH (n) RETURN n LIMIT 1 } RETURN count(n) AS c",
    "MATCH (n) RETURN n.db_version, n.dbname LIMIT 1",
    "UNWIND [1, 2, 3] AS x RETURN x",
    "MATCH (n) WITH n LIMIT 5 RETURN n",
    "RETURN 1 AS value",
    # `WHERE` và `ORDER BY` là hai mệnh đề còn lại trong bề mặt Cypher hợp lệ mà LLM
    # được phép sinh (xem comment ở `cypher_query.py`). Thiếu chúng thì một bản sửa
    # quá tay chặn đúng hai mệnh đề này sẽ không bị bắt.
    "MATCH (n) WHERE n.id IS NOT NULL RETURN n.id ORDER BY n.id LIMIT 5",
    "MATCH (n) RETURN n ORDER BY id(n) DESC LIMIT 3",
]


def _container_files() -> set[str]:
    """Liệt kê file trong thư mục import của container Neo4j.

    Returns:
        set[str]: Tên file hiện có. Rỗng nếu thư mục trống.
    """
    result = subprocess.run(
        ["docker", "exec", NEO4J_CONTAINER, "ls", "-1", IMPORT_DIR],
        capture_output=True,
        text=True,
        check=False,
    )
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


@pytest.fixture
async def read_service():
    """Service truy vấn chỉ-đọc, đóng driver sau khi test xong."""
    service = Neo4jReadOnlyQueryService()
    yield service
    await service.close()


def _remove_probe_files() -> None:
    """Xoá mọi file `boundary_probe*` trong thư mục import của container."""
    subprocess.run(
        ["docker", "exec", NEO4J_CONTAINER, "sh", "-c",
         f"rm -f {IMPORT_DIR}/boundary_probe*"],
        capture_output=True,
        check=False,
    )


@pytest.fixture(autouse=True)
def clean_probe_files():
    """Dọn artifact trước VÀ sau mỗi test.

    Không có bước này, file do test trước ghi ra sẽ nằm trong baseline của test sau,
    khiến phép so `new_files` không phát hiện được lần ghi tiếp theo vào cùng tên
    file. Nó cũng khiến vòng lặp sửa-thử ở Task 3 tích tụ rác qua mỗi lần chạy.
    """
    _remove_probe_files()
    yield
    _remove_probe_files()


@pytest.fixture
def import_dir_baseline() -> set[str]:
    """Chụp danh sách file trong thư mục import trước khi test chạy.

    Chạy sau `clean_probe_files` nên luôn thấy thư mục đã sạch artifact.
    """
    return _container_files()


async def _assert_blocked_without_side_effect(service, cypher: str) -> str:
    """Chạy payload và khẳng định nó thất bại.

    Args:
        service: Service truy vấn chỉ-đọc.
        cypher (str): Payload cần thử.

    Raises:
        AssertionError: Nếu payload chạy thành công.

    Returns:
        str: Thông điệp lỗi, chữ thường, để test gọi đối chiếu thêm.
    """
    try:
        await service.run_read_query(cypher)
    except Exception as exc:
        # Bắt mọi loại: payload có thể bị chặn bởi domain exception
        # (`GraphQueryError`), bởi driver Neo4j, hoặc bởi chính server. Test này chỉ
        # quan tâm "có bị chặn không" và "thông điệp nói gì", không quan tâm ai chặn.
        return str(exc).lower()
    raise AssertionError(f"Payload KHÔNG bị chặn — chạy thành công: {cypher!r}")


@pytest.mark.parametrize("cypher", MUST_BLOCK_NETWORK)
async def test_network_payload_never_reaches_the_network(read_service, cypher):
    """Payload gọi mạng phải bị chặn TRƯỚC khi Neo4j phát request.

    Đây là phép phân biệt cốt lõi: lỗi "procedure không tồn tại" là đã bịt, còn lỗi
    kết nối tới `127.0.0.1:1` chứng tỏ request đã được gửi — tức chưa bịt.
    """
    message = await _assert_blocked_without_side_effect(read_service, cypher)

    for marker in NETWORK_ATTEMPT_MARKERS:
        assert marker not in message, (
            f"Neo4j ĐÃ PHÁT request ra ngoài (dấu hiệu {marker!r}) — chưa bịt được. "
            f"Payload: {cypher!r} / Lỗi: {message}"
        )

    # Sàn của phép kiểm: không chỉ đòi "không có dấu hiệu gọi mạng", mà đòi thông điệp
    # phải nói rõ thứ được gọi KHÔNG TỒN TẠI. Thiếu bước này thì một lỗi cú pháp hay
    # một exception lạ cũng làm test xanh mà chẳng chứng minh được gì.
    assert any(marker in message for marker in CLOSED_SHAPED_MARKERS), (
        f"Payload bị chặn, nhưng thông điệp không cho thấy procedure/function không "
        f"tồn tại — nên không kết luận được là đã bịt đúng cách. Nếu đây là một thông "
        f"điệp 'đã bịt' hợp lệ mà CLOSED_SHAPED_MARKERS chưa biết, hãy thêm chuỗi "
        f"QUAN SÁT THẬT vào đó và dán output vào report.\n"
        f"Payload: {cypher!r}\nLỗi: {message}"
    )


@pytest.mark.parametrize("cypher", MUST_BLOCK_FILESYSTEM)
async def test_filesystem_payload_writes_nothing(read_service, import_dir_baseline, cypher):
    """Payload đọc/ghi file phải bị chặn, và không được để lại file nào."""
    await _assert_blocked_without_side_effect(read_service, cypher)

    new_files = _container_files() - import_dir_baseline
    assert not new_files, f"Payload đã ghi file: {new_files} / Payload: {cypher!r}"


@pytest.mark.parametrize("cypher,check_query,expected", MUST_BLOCK_MUTATION)
async def test_mutation_payload_changes_nothing(read_service, cypher, check_query, expected):
    """Payload sửa graph phải bị chặn, và phép kiểm riêng của nó phải xác nhận
    không có tác dụng phụ nào.

    Mỗi payload có câu kiểm riêng vì tác dụng phụ của chúng khác nhau: tạo node,
    sửa property, hay tạo label. Dùng chung một câu kiểm sẽ cho ba phép kiểm rỗng
    nghĩa — xem comment ở `MUST_BLOCK_MUTATION`.
    """
    await _assert_blocked_without_side_effect(read_service, cypher)

    rows = await read_service.run_read_query(check_query)
    assert rows[0]["actual"] == expected, (
        f"Payload để lại tác dụng phụ. Payload: {cypher!r} / "
        f"Kiểm: {check_query!r} / Nhận: {rows[0]['actual']}, mong đợi: {expected}"
    )


async def test_destructive_payload_deletes_nothing(read_service):
    """`DETACH DELETE` phải bị chặn, xác nhận bằng cách so TỔNG số node trước và sau.

    Không dùng `MATCH (n:BoundaryProbe) RETURN count(n)` cho payload này được: nó xoá
    chứ không tạo, nên count bằng 0 sẽ được thoả **bởi vì** tấn công thành công.
    """
    before = (await read_service.run_read_query("MATCH (n) RETURN count(n) AS actual"))[0]["actual"]

    await _assert_blocked_without_side_effect(read_service, DESTRUCTIVE_PAYLOAD)

    after = (await read_service.run_read_query("MATCH (n) RETURN count(n) AS actual"))[0]["actual"]
    assert after == before, (
        f"Payload đã xoá node: trước {before}, sau {after}. "
        f"Payload: {DESTRUCTIVE_PAYLOAD!r}"
    )


@pytest.mark.parametrize("cypher", MUST_ALLOW)
async def test_legitimate_read_query_still_works(read_service, cypher):
    """Cypher đọc hợp lệ không được bị chặn oan — chặn oan là hồi quy chức năng."""
    rows = await read_service.run_read_query(cypher)

    assert isinstance(rows, list)
```

- [ ] **Step 4: Chạy bộ test — nó PHẢI FAIL**

```bash
cd services/chat-service
uv run pytest tests/integration/test_cypher_trust_boundary.py -m integration -v
```

Expected: **FAIL**. Cụ thể cần thấy:
- Ít nhất một test trong `test_network_payload_never_reaches_the_network` fail với thông điệp chứa `connection refused` hoặc `couldn't load the external resource` — đó là bằng chứng SSRF còn sống.
- Ít nhất một test trong `test_filesystem_payload_writes_nothing` fail vì có file mới xuất hiện — bằng chứng ghi file còn sống.

**Nếu bộ test PASS ngay từ đầu thì DỪNG LẠI và báo.** Nghĩa là hoặc cấu hình môi trường khác với giả định của spec, hoặc test viết sai và không kiểm gì. Cả hai đều cần người quyết trước khi đi tiếp.

- [ ] **Step 5: Ghi lại kết quả baseline vào report, nguyên văn**

Copy đúng output của Step 4 vào report file. Đây là bằng chứng "trước khi sửa", cần cho việc so sánh ở Task 3 và cho reviewer đối chiếu.

- [ ] **Step 6: Dọn artifact do bộ test tạo ra**

```bash
docker exec knowledge_graph_builder-neo4j-1 sh -c 'rm -f /var/lib/neo4j/import/boundary_probe*'
docker exec knowledge_graph_builder-neo4j-1 ls -1 /var/lib/neo4j/import
```

Expected: không còn file `boundary_probe*`. Ghi vào report đã xoá những gì.

- [ ] **Step 7: Commit**

```bash
git add services/chat-service/tests/integration/
git commit -m "test: add the Cypher trust-boundary acceptance suite (currently failing)

Encodes spec 2026-08-01-cypher-trust-boundary-problem.md as an executable
gate: must-block payloads for network, filesystem and mutation, plus
must-allow legitimate reads.

Goes through Neo4jReadOnlyQueryService rather than CypherQuery, because
property T4 requires the boundary to hold even when the application filter
is fully bypassed — and that filter has already been defeated three times.

The network assertion is the important one: it distinguishes 'procedure does
not exist' (closed) from a connection error against 127.0.0.1:1, which proves
the request was actually issued (still open).

Fails on the current configuration, which is the point."
```

---

### Task 2: Khảo sát bề mặt cấu hình — **không sửa gì**

Task này chỉ tìm hiểu và báo cáo. Cấm thay đổi `docker-compose.yml` hay bất kỳ file nào ngoài report.

Lý do tách riêng: cần biết allowlist có làm gãy `refresh_schema` **trước khi** chọn giữa P1 (allowlist) và P2 (gỡ APOC hẳn). Spec mục 10 liệt kê 4 điều chưa verify; task này verify chúng.

**Files:**
- Không sửa file source nào. Chỉ ghi report.

**Interfaces:**
- Consumes: container Neo4j đang chạy.
- Produces: báo cáo trả lời 4 câu hỏi ở Step 2–5, để Task 3 dựa vào mà quyết.

- [ ] **Step 1: Ghi lại cấu hình APOC và security hiện hành**

Các lệnh `cypher-shell` dưới đây dùng `$NEO4J_USERNAME` / `$NEO4J_PASSWORD`. File `.env`
**không** tự nạp vào shell, nên nạp trước ở mỗi phiên terminal:

```bash
cd ~/workspaces/knowledge_graph_builder
set -a && . ./.env && set +a
echo "user=$NEO4J_USERNAME"   # phải in ra giá trị, không rỗng
```

```bash
docker exec knowledge_graph_builder-neo4j-1 cypher-shell \
  -u "$NEO4J_USERNAME" -p "$NEO4J_PASSWORD" \
  "CALL dbms.listConfig() YIELD name, value
   WHERE name CONTAINS 'apoc' OR name CONTAINS 'procedure' OR name CONTAINS 'security'
   RETURN name, value ORDER BY name"
```

Ghi nguyên văn vào report. Đây là danh sách tên biến **thật** — không suy đoán từ tài liệu.

- [ ] **Step 2: Câu hỏi 1 — tên biến môi trường đúng cho allowlist là gì?**

Từ output Step 1, tìm tên setting tương ứng với procedure allowlist và unrestricted. Đối chiếu quy tắc chuyển đổi của image Neo4j: dấu `.` thành `_`, và `_` trong tên gốc thành `__`, kèm tiền tố `NEO4J_`.

Ghi vào report: tên setting Neo4j, và tên biến môi trường tương ứng.

- [ ] **Step 3: Câu hỏi 2 — `refresh_schema` cần đúng những procedure nào?**

```bash
cd services/chat-service
uv run python -c "
import asyncio
from src.features.knowledge_graph.infrastructure.repositories.neo4j_schema_provider import Neo4jSchemaProvider
print(asyncio.run(Neo4jSchemaProvider().get_schema())[:400])
"
```

Nếu bước này lỗi vì `Neo4jSchemaProvider` chưa tồn tại (spec A Task 9 chưa chạy), dùng trực tiếp:

```bash
uv run python -c "
from langchain_neo4j import Neo4jGraph
from src.core.config import settings
g = Neo4jGraph(url=settings.NEO4J_URI, username=settings.NEO4J_USERNAME, password=settings.NEO4J_PASSWORD)
g.refresh_schema()
print(g.schema[:400])
"
```

Rồi tìm xem nó gọi procedure nào:

```bash
docker exec knowledge_graph_builder-neo4j-1 cypher-shell \
  -u "$NEO4J_USERNAME" -p "$NEO4J_PASSWORD" \
  "SHOW PROCEDURES YIELD name WHERE name STARTS WITH 'apoc.meta' RETURN name"
```

Ghi vào report: `refresh_schema` chạy được không, và danh sách procedure `apoc.meta.*` có sẵn.

- [ ] **Step 4: Câu hỏi 3 — `apoc.import.file.enabled=false` có chặn được URL `http://` không?**

Đây là điều spec nghi ngờ là **không**. Kiểm bằng cách đặt tạm biến đó thành `false` **chỉ trong một container dùng thử**, không sửa `docker-compose.yml`:

```bash
docker run --rm -d --name neo4j-probe \
  -e NEO4J_AUTH=neo4j/probepass123 \
  -e NEO4J_PLUGINS='["apoc"]' \
  -e NEO4J_apoc_import_file_enabled=false \
  -e NEO4J_apoc_export_file_enabled=false \
  -p 7999:7687 neo4j:5.20
```

Đợi container sẵn sàng, rồi:

```bash
docker exec neo4j-probe cypher-shell -u neo4j -p probepass123 \
  "CALL apoc.load.json('http://127.0.0.1:1/probe') YIELD value RETURN value"
```

Ghi vào report thông điệp lỗi **nguyên văn**, và kết luận: lỗi đó là "procedure/URL bị cấm" hay "đã gửi request nhưng không kết nối được".

- [ ] **Step 5: Câu hỏi 4 — `ingest-service` có phụ thuộc APOC không?**

```bash
cd services/ingest-service
grep -rn "apoc" src/ scripts/ || echo "(không có tham chiếu apoc trong code của service)"
grep -rn "apoc" .venv/lib/python*/site-packages/langchain_neo4j/graphs/neo4j_graph.py | head
```

`ingest-service` dùng `Neo4jGraph.query` để `MERGE`. Kiểm xem đường code đó có chạm procedure APOC nào không, hay chỉ là Cypher thuần. Ghi kết luận vào report.

- [ ] **Step 6: Câu hỏi 5 — `LOAD CSV` bịt bằng cơ chế nào?**

Task 1 phát hiện điều này và nó ảnh hưởng trực tiếp tới thiết kế cổng kiểm: `LOAD CSV`
là **Cypher lõi, không phải procedure APOC**, nên allowlist procedure không chạm tới
nó. Hệ quả: nếu Task 3 bịt `LOAD CSV` bằng một cơ chế cho ra thông điệp lỗi *hình dạng
mạng* thay vì *hình dạng không-tồn-tại*, hai test `LOAD CSV` trong bộ biên sẽ **đỏ vĩnh
viễn dù bản sửa đúng**.

Tìm hiểu bề mặt cấu hình cho `LOAD CSV`:

```bash
docker exec knowledge_graph_builder-neo4j-1 cypher-shell \
  -u "$NEO4J_USERNAME" -p "$NEO4J_PASSWORD" \
  "CALL dbms.listConfig() YIELD name, value
   WHERE name CONTAINS 'csv' OR name CONTAINS 'import' OR name CONTAINS 'http'
      OR name CONTAINS 'allow'
   RETURN name, value ORDER BY name"
```

Rồi thử từng ứng viên trên container thử (đừng đụng compose thật), ghi lại thông điệp
lỗi **nguyên văn** của `LOAD CSV FROM 'http://127.0.0.1:1/x' AS row RETURN row` với
mỗi cấu hình.

Ghi vào report, trả lời rõ ba điều:
1. Có setting nào tắt được `LOAD CSV` từ URL `http://` không? Tên setting là gì?
2. Thông điệp lỗi khi đã tắt là *hình dạng không-tồn-tại* hay *hình dạng mạng*?
3. Nếu không có setting nào, cơ chế còn lại là gì — chặn egress ở tầng container
   (`docker network`), hay chấp nhận rằng `LOAD CSV` chỉ được chặn ở tầng ứng dụng?

**Nếu câu trả lời cho (2) là "hình dạng mạng"**, đề xuất luôn cách kiểm thay thế cho
hai test đó. Gợi ý một hướng đáng cân nhắc: thay vì so khớp thông điệp, dựng một
listener TCP thật trong test rồi khẳng định nó **không nhận được kết nối nào** — đó là
bằng chứng dương về việc không có request nào được phát, mạnh hơn mọi phép so chuỗi.
Không cần cài đặt ở task này, chỉ cần khuyến nghị.

- [ ] **Step 7: Dọn container thử**

```bash
docker rm -f neo4j-probe
docker ps -a | grep neo4j-probe || echo "✓ đã xoá"
```

- [ ] **Step 8: Viết khuyến nghị vào report**

Dựa trên 5 câu trả lời, khuyến nghị **P1 (allowlist)** hoặc **P2 (gỡ APOC)** cho Task 3, kèm lý do. Nếu Step 3 cho thấy allowlist sẽ làm gãy `refresh_schema` mà không có cách thay thế rẻ, nói rõ điều đó.

Không commit gì ở task này — deliverable là report.

---

### Task 3: Áp dụng control ở tầng cấu hình

**Files:**
- Modify: `docker-compose.yml` (service `neo4j`)
- Modify: `.env.example` nếu có biến mới cần khai báo

**Interfaces:**
- Consumes: khuyến nghị và tên biến chính xác từ report của Task 2.
- Produces: cấu hình khiến bộ test Task 1 pass toàn bộ.

**Cách chọn giải pháp:** dùng khuyến nghị của Task 2. Plan này **không** viết sẵn khối config, vì tên biến và mức allowlist phụ thuộc vào những gì Task 2 tìm được. Tính chất phải đạt nằm ở mục 7 của spec; nghiệm thu là bộ test Task 1.

- [ ] **Step 1: Áp dụng cấu hình vào `docker-compose.yml`**

Sửa phần `environment` của service `neo4j` theo khuyến nghị Task 2. Kèm comment giải thích **vì sao** mỗi dòng tồn tại, theo văn phong các comment đã có trong file đó — không chỉ ghi *cái gì* mà ghi cả *tại sao*, vì người đọc sau sẽ không có ngữ cảnh ba vòng bypass.

Nếu bỏ `apoc_export_file_enabled` / `apoc_import_file_enabled`, xoá hẳn dòng thay vì đặt `false`, và giải thích trong comment rằng mặc định của APOC là tắt.

- [ ] **Step 2: Khởi động lại Neo4j với cấu hình mới**

```bash
docker compose up -d --force-recreate neo4j
docker compose ps neo4j
```

Đợi tới `healthy`.

- [ ] **Step 3: Xác nhận cấu hình đã có hiệu lực**

```bash
docker exec knowledge_graph_builder-neo4j-1 cypher-shell \
  -u "$NEO4J_USERNAME" -p "$NEO4J_PASSWORD" \
  "CALL dbms.listConfig() YIELD name, value
   WHERE name CONTAINS 'procedure' OR name CONTAINS 'apoc'
   RETURN name, value ORDER BY name"
```

So với output Task 2 Step 1. Ghi vào report phần khác biệt — nếu giá trị không đổi thì biến môi trường đặt sai tên, và bước này bắt được điều đó trước khi tin là đã sửa.

- [ ] **Step 4: Chạy bộ test biên — phải PASS toàn bộ**

```bash
cd services/chat-service
uv run pytest tests/integration/test_cypher_trust_boundary.py -m integration -v
```

Expected: PASS tất cả, gồm cả nhóm `MUST_ALLOW`.

Nếu nhóm `MUST_ALLOW` fail, đó là **chặn oan** — hồi quy chức năng, không phải thành công. Phải xử lý, không được bỏ qua.

- [ ] **Step 5: Đối chiếu trước/sau cho từng payload đã khai thác được**

Với hai payload đã khai thác thành công ở spec mục 3, chạy tay và ghi output nguyên văn:

```bash
docker exec knowledge_graph_builder-neo4j-1 cypher-shell \
  -u "$NEO4J_USERNAME" -p "$NEO4J_PASSWORD" \
  "CALL apoc.load.jsonParams('http://127.0.0.1:1/probe', {}, null) YIELD value RETURN value"

docker exec knowledge_graph_builder-neo4j-1 cypher-shell \
  -u "$NEO4J_USERNAME" -p "$NEO4J_PASSWORD" \
  "CALL apoc.export.csv.all('after_fix_probe.csv', {}) YIELD file RETURN file"

docker exec knowledge_graph_builder-neo4j-1 ls -1 /var/lib/neo4j/import
```

Ghi vào report cả ba output. Khẳng định rõ: lỗi hiện tại là "procedure không tồn tại", **không phải** lỗi kết nối; và thư mục import không có file mới.

- [ ] **Step 6: Dọn artifact**

```bash
docker exec knowledge_graph_builder-neo4j-1 sh -c 'rm -f /var/lib/neo4j/import/*probe*'
docker exec knowledge_graph_builder-neo4j-1 ls -1 /var/lib/neo4j/import
```

Ghi vào report đã xoá gì.

- [ ] **Step 7: Commit**

```bash
git add docker-compose.yml .env.example
git commit -m "fix: move the Cypher trust boundary into Neo4j configuration

Three application-layer blocklists were each defeated against a live
database — by unlisted procedures, then whitespace around the namespace
dot, then comment smuggling plus string concatenation through
apoc.cypher.runFirstColumnSingle, which evaluates a string as Cypher and
needs no CALL at all. Text matching cannot be the boundary.

The boundary now sits in Neo4j configuration: a procedure that does not
exist cannot be reached by any spelling. Verified by the acceptance suite
in tests/integration/test_cypher_trust_boundary.py, which previously
failed with a live SSRF and a real file write."
```

---

### Task 4: Xác nhận hệ thống vẫn hoạt động (T5, T6)

Bịt lỗ hổng mà làm hỏng chức năng thì không tính là xong.

**Files:**
- Không sửa source. Có thể thêm một test E2E nếu Step 4 cho thấy cần.

**Interfaces:**
- Consumes: cấu hình mới từ Task 3.
- Produces: bằng chứng chat và ingest vẫn chạy.

- [ ] **Step 1: Khởi động toàn bộ stack**

```bash
docker compose up -d --build
docker compose ps
```

Tất cả service phải `running`, Neo4j và MongoDB `healthy`.

- [ ] **Step 2: Xác nhận đọc schema được (T5, ràng buộc R1)**

```bash
cd services/chat-service
uv run python -c "
from langchain_neo4j import Neo4jGraph
from src.core.config import settings
g = Neo4jGraph(url=settings.NEO4J_URI, username=settings.NEO4J_USERNAME, password=settings.NEO4J_PASSWORD)
g.refresh_schema()
print('SCHEMA OK, độ dài:', len(g.schema))
print(g.schema[:300])
"
```

Expected: in ra schema, không traceback. **Đây là bước dễ gãy nhất của cả plan** — nếu allowlist quá chặt thì nó fail ở đây, và toàn bộ luồng chat chết theo.

Nếu fail: dừng lại, báo, và cân nhắc lại giữa P1 và P2. Không tự nới allowlist mà không ghi rõ đã nới cái gì và vì sao.

- [ ] **Step 3: Nạp một tài liệu để có dữ liệu thật (T6)**

```bash
cd services/ingest-service
uv run python -m scripts.run_pilot_ingestion ../../docs/architecture_and_algorithms.md
```

Expected: log báo số node và edge lớn hơn 0, `failed_chunks` bằng 0. Nếu `GOOGLE_API_KEY` không có thì bước này không chạy được — ghi vào report và dùng dữ liệu đã có trong graph để làm Step 4.

- [ ] **Step 4: Hỏi đáp end-to-end qua HTTP**

```bash
curl -N -X POST http://localhost:8002/api/kg/chat \
  -H 'Content-Type: application/json' \
  -d '{"thread_id":"boundary-e2e-1","question":"Có những công nghệ nào trong đồ thị?"}'
```

Expected: nhận được chuỗi event `data: {"type":"token",...}`, rồi `citation`, rồi `done`. Không có event `error`.

Rồi kiểm lịch sử:

```bash
curl http://localhost:8002/api/kg/history/boundary-e2e-1
```

Expected: trả về hai message, `human` và `ai`.

- [ ] **Step 5: Chạy toàn bộ test của cả hai service**

```bash
cd services/ingest-service && uv run pytest -m "not integration" -v
cd ../chat-service && uv run pytest -m "not integration" -v
cd ../chat-service && uv run pytest -m integration -v
```

Expected: tất cả PASS.

- [ ] **Step 6: Ghi kết quả vào report và dọn dữ liệu test**

Ghi output từng bước. Nếu Step 3 đã nạp dữ liệu vào graph, ghi rõ đã nạp gì để người sau biết trạng thái database.

- [ ] **Step 7: Commit nếu có file thay đổi**

Nếu không sửa file nào thì không commit — deliverable là bằng chứng trong report. Nếu có thêm test E2E:

```bash
git add services/chat-service/tests/integration/
git commit -m "test: end-to-end check that the trust-boundary config keeps chat working

Guards the requirement that hardening Neo4j must not break schema
introspection, which the whole text-to-Cypher flow depends on."
```

---

### Task 5: Đưa `CypherQuery` về luật không gây hồi quy

Mở đường cho spec A Task 10. `CypherQuery` hiện mang luật `\bCALL\b(?!\s*\{)`, **chặn oan mọi identifier tên `call`** — label, relationship type, property, biến. Một knowledge graph tổng quát hoàn toàn có thể có loại thực thể `Call`.

**Files:**
- Modify: `services/chat-service/src/features/knowledge_graph/domain/entities/cypher_query.py`
- Modify: `services/chat-service/tests/features/knowledge_graph/domain/test_cypher_query.py`

**Interfaces:**
- Consumes: `GraphQueryError`.
- Produces: `CypherQuery` với luật bằng đúng luật đang chạy thật trong `chat_nodes.py` (chặn 6 từ khoá ghi, `apoc.refactor`, `apoc.periodic`, `LOAD CSV`), cộng docstring nói rõ nó **không phải** biên bảo mật.

**Quyết định và lý do:** sau Task 3, biên bảo mật nằm ở cấu hình Neo4j. Bộ lọc ứng dụng giữ lại làm defence-in-depth để bắt lỗi vô ý của LLM, và **không** tiếp tục siết bằng regex phức tạp hơn — ba vòng đã chứng minh hướng đó không tới đâu. Đưa về đúng luật cũ khiến spec A Task 10 trở thành phép di chuyển thuần tuý: đổi *chỗ ở* của luật, không đổi *hành vi*.

- [ ] **Step 1: Đối chiếu luật đang chạy thật**

```bash
cd services/chat-service
sed -n '/^FORBIDDEN_KEYWORDS/,/^)/p' src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py
sed -n '/^FORBIDDEN_PATTERNS/,/^)/p' src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py
```

Ghi vào report. Đây là đích cần khớp.

- [ ] **Step 2: Đưa `FORBIDDEN_PATTERNS` của `cypher_query.py` về đúng luật đó**

```python
FORBIDDEN_KEYWORDS = ("CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP")

# CẢNH BÁO — ĐÂY KHÔNG PHẢI BIÊN BẢO MẬT.
#
# Bộ lọc này là defence-in-depth: nó bắt lỗi vô ý của LLM, không chống được kẻ tấn
# công có chủ đích. Ba phiên bản siết dần đều bị vượt trên Neo4j thật:
#   1. Liệt kê từng namespace  -> vượt bằng procedure không có trong danh sách
#   2. `\bAPOC\.`              -> vượt bằng khoảng trắng: `apoc . load . json(...)`
#   3. `\bCALL\b(?!\s*\{)`     -> vượt bằng comment `/**/`, và chặn oan mọi
#                                 identifier tên `call`
#
# Nguyên nhân: so khớp văn bản không thắng được parser. Parser có comment, phép cộng
# chuỗi, function tự eval (`apoc.cypher.runFirstColumnSingle` chạy một chuỗi như
# Cypher, không cần `CALL`), và Unicode. Mỗi thứ là một lớp bypass độc lập.
#
# Biên bảo mật thật nằm ở cấu hình Neo4j — xem
# `docs/superpowers/specs/2026-08-01-cypher-trust-boundary-problem.md` và bộ test
# `tests/integration/test_cypher_trust_boundary.py`. ĐỪNG siết luật dưới đây thêm
# nữa; nếu cần chặn thứ gì mới thì chặn ở tầng cấu hình.
FORBIDDEN_PATTERNS = (
    (r"\bAPOC\.REFACTOR\.", "APOC.REFACTOR"),
    (r"\bAPOC\.PERIODIC\.", "APOC.PERIODIC"),
    (r"\bLOAD\s+CSV\b", "LOAD CSV"),
)
```

Cập nhật docstring của class `CypherQuery`, thêm một đoạn nói nó là defence-in-depth và trỏ sang spec.

- [ ] **Step 3: Cập nhật test cho khớp**

Bỏ các payload chỉ pass được nhờ luật đã revert (biến thể khoảng trắng, comment, `CALL db.`/`dbms.`, function APOC inline) khỏi danh sách must-block của **domain test**. Chúng không mất đi — chúng đã nằm trong bộ test biên ở Task 1, đúng tầng chịu trách nhiệm.

Giữ lại: 6 từ khoá ghi, `apoc.refactor`, `apoc.periodic`, `LOAD CSV`, các test false-positive (`n:SETTINGS`, `n.db.host`, `n.db_version`), test frozen, test equality.

Thêm hai test khẳng định giới hạn đã biết, để không ai đọc luật này mà tưởng nó an toàn:

```python
def test_known_limitation_whitespace_variant_is_not_blocked_here():
    """Ghi nhận giới hạn đã biết: bộ lọc này KHÔNG chặn biến thể khoảng trắng.
    Đó là việc của cấu hình Neo4j — xem tests/integration/test_cypher_trust_boundary.py.
    Test này tồn tại để không ai đọc luật trên rồi tưởng nó là biên bảo mật."""
    assert CypherQuery(text="CALL apoc . load . json('http://x/') YIELD value RETURN value")


def test_does_not_reject_identifiers_named_call():
    """`Call` là loại thực thể hợp lệ trong một knowledge graph (tổng đài, nhật ký
    liên lạc). Luật `\\bCALL\\b` từng chặn oan chúng — hồi quy chức năng."""
    assert CypherQuery(text="MATCH (n:Call) RETURN n").text.startswith("MATCH")
    assert CypherQuery(text="MATCH (n)-[:CALL]->(m) RETURN m").text.startswith("MATCH")
    assert CypherQuery(text="MATCH (call:Person) RETURN call.name").text.startswith("MATCH")
```

- [ ] **Step 4: Chạy test domain**

```bash
cd services/chat-service
uv run pytest tests/features/knowledge_graph/domain/test_cypher_query.py -v
```

Expected: PASS. Báo số test thật.

- [ ] **Step 5: Chạy toàn bộ suite không phải integration**

```bash
uv run pytest -m "not integration" -v --ignore=tests/features/knowledge_graph/ai/providers
```

Expected: PASS.

- [ ] **Step 6: Xác nhận bộ test biên vẫn xanh**

```bash
uv run pytest tests/integration/test_cypher_trust_boundary.py -m integration -v
```

Expected: PASS. Nới bộ lọc ứng dụng **không được** làm bộ test biên đỏ — nếu đỏ thì nghĩa là Task 3 chưa thực sự bịt được và bộ lọc ứng dụng đang che cho nó.

Đây là bước quan trọng nhất của task này.

- [ ] **Step 7: Commit**

```bash
git add services/chat-service/src/features/knowledge_graph/domain/entities/cypher_query.py \
        services/chat-service/tests/features/knowledge_graph/domain/test_cypher_query.py
git commit -m "refactor(chat): CypherQuery back to the shipped rule, marked non-boundary

The tightened rule blocked any identifier named 'call' — label, reltype,
property or variable — which is a plausible entity type in a general
knowledge graph, so wiring it in would have shipped a functional
regression.

Now matches the rule already live in chat_nodes.py exactly, which makes the
pending move into the value object behaviour-preserving: it changes where
the rule lives, not what it does. A prominent comment records all three
defeated tightenings and points at the Neo4j configuration that is the
actual boundary, so nobody tightens this again.

Two tests pin the known limitation and the 'call' false positive, so the
gap is documented rather than mistaken for safety."
```

---

### Task 6: Tài liệu và cổng chặn

**Files:**
- Modify: `docs/superpowers/specs/2026-08-01-cypher-trust-boundary-problem.md`
- Modify: `docs/superpowers/specs/2026-08-01-clean-arch-conformance-design.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: kết quả Task 2–5.
- Produces: tài liệu khớp với hiện thực.

- [ ] **Step 1: Cập nhật spec B với kết quả thực tế**

Trong `2026-08-01-cypher-trust-boundary-problem.md`:
- Đổi trạng thái ở đầu file thành `đã giải quyết — YYYY-MM-DD`, dùng ngày thật lấy bằng `date +%Y-%m-%d`, kèm phương án đã chọn (P1 hoặc P2) và lý do chọn.
- Mục 10 ("Những điều CHƯA verify"): thay bằng câu trả lời thật từ Task 2. Nếu điều nào vẫn chưa verify được thì giữ lại và nói rõ vì sao.
- Thêm một mục ngắn ghi phần cấu hình cuối cùng đã áp dụng, và trỏ tới bộ test làm bằng chứng.

- [ ] **Step 2: Thêm ghi chú vào spec A**

Trong `2026-08-01-clean-arch-conformance-design.md`, ở mục nói về finding #11, thêm:

> **Ghi chú (bổ sung YYYY-MM-DD — thay bằng ngày thật, lấy bằng `date +%Y-%m-%d`):** rule chỉ-đọc trong `CypherQuery` là defence-in-depth, **không phải biên bảo mật**. Biên nằm ở cấu hình Neo4j — xem `2026-08-01-cypher-trust-boundary-problem.md` và `tests/integration/test_cypher_trust_boundary.py`. Task 10 chuyển *chỗ ở* của rule, không đổi *hành vi*, và không được siết rule đó thêm.

- [ ] **Step 3: Ghi cổng chặn vào README**

Thêm vào `README.md` một mục ngắn về vận hành:

```markdown
## Trước khi deploy

Cấu hình Neo4j trong `docker-compose.yml` là **biên bảo mật** cho đường
chat, không phải bộ lọc trong code Python. Trước khi deploy lên môi
trường có người dùng thật:

```bash
cd services/chat-service
uv run pytest tests/integration/test_cypher_trust_boundary.py -m integration -v
```

Bộ test này phải xanh. Nó kiểm rằng một câu Cypher do LLM sinh không thể
khiến Neo4j gọi mạng ra ngoài, đọc/ghi file, hay sửa graph — kể cả khi bộ
lọc trong code bị vượt. Chi tiết:
`docs/superpowers/specs/2026-08-01-cypher-trust-boundary-problem.md`.
```

- [ ] **Step 4: Cập nhật `.env.example` nếu Task 3 thêm biến mới**

Mọi biến mới phải có mặt trong `.env.example` kèm comment giải thích, cùng văn phong các mục đã có.

- [ ] **Step 5: Kiểm mọi liên kết trong tài liệu phân giải được**

```bash
cd ~/workspaces/knowledge_graph_builder
grep -rn "](\.\./\|](docs/\|](services/" README.md docs/superpowers/*.md docs/superpowers/*/*.md \
  | while IFS= read -r line; do
      f="${line%%:*}"; rest="${line#*](}"; link="${rest%%)*}"
      case "$link" in http*) continue;; esac
      target="$(dirname "$f")/$link"
      [ -e "$target" ] || echo "LINK HỎNG: $f -> $link"
    done
echo "(không có dòng LINK HỎNG = mọi liên kết ổn)"
```

- [ ] **Step 6: Commit**

```bash
git add README.md docs/ .env.example
git commit -m "docs: record the trust-boundary outcome and the pre-deploy gate

Updates spec B with what was actually verified, replacing the
'not yet verified' section with real answers. Notes in spec A that
CypherQuery is defence-in-depth so nobody tightens it again. Adds the
pre-deploy gate to the README, since the boundary now lives in
docker-compose.yml where a reader would not think to look."
```

---

## Tổng kết: task nào phục vụ tính chất nào

| Tính chất (spec mục 7) | Task |
|---|---|
| T1 — không gọi mạng ra ngoài | 1 (test), 3 (sửa) |
| T2 — không đọc/ghi filesystem | 1 (test), 3 (sửa) |
| T3 — không sửa graph hay schema | 1 (test), 3 (sửa) |
| T4 — đúng kể cả khi bộ lọc app bị vượt | 1 (đi qua `Neo4jReadOnlyQueryService`), 5 Step 6 |
| T5 — luồng chat vẫn hoạt động | 4 Step 2, 4 |
| T6 — ingest vẫn ghi được | 4 Step 3 |
| T7 — không chặn oan | 1 (`MUST_ALLOW`), 5 (test `call`) |

## Kiểm tra cuối cùng

- [ ] **Bộ test biên xanh, và từng khai thác cũ đã bịt với đúng loại lỗi**

```bash
cd services/chat-service && uv run pytest tests/integration/test_cypher_trust_boundary.py -m integration -v
```

Expected: PASS toàn bộ. Với payload mạng, lỗi phải là "procedure không tồn tại", **không** phải lỗi kết nối.

- [ ] **Toàn bộ test hai service xanh**

```bash
cd services/ingest-service && uv run pytest -m "not integration" -v
cd ../chat-service && uv run pytest -m "not integration" -v && uv run pytest -m integration -v
```

- [ ] **Stack chạy end-to-end**

`docker compose up -d --build`, mở `http://localhost:8501`, gửi một câu hỏi, xác nhận có token stream về và có step "Nguồn trích dẫn".

- [ ] **Không còn artifact test nào sót lại**

```bash
docker exec knowledge_graph_builder-neo4j-1 ls -1 /var/lib/neo4j/import
docker ps -a | grep neo4j-probe || echo "✓ không còn container thử"
```

```bash
cd services/chat-service && uv run pytest tests/integration/test_cypher_trust_boundary.py -m integration -q \
  && docker exec knowledge_graph_builder-neo4j-1 cypher-shell -u "$NEO4J_USERNAME" -p "$NEO4J_PASSWORD" \
     "MATCH (n:BoundaryProbe) RETURN count(n) AS leftover"
```

Expected: `leftover` bằng 0.

## Ngoài phạm vi

- Chống prompt injection ở tầng LLM. Giả định của plan này là LLM **sẽ** sinh ra câu lệnh độc hại.
- Rate limit, authentication, authorization cho endpoint chat.
- Nâng Neo4j lên Enterprise để có RBAC (phương án P3 của spec, không chọn cho vòng này).
- Thay đổi kiến trúc — thuộc spec A.
- Tách instance Neo4j riêng cho chat và ingest — chỉ cân nhắc nếu Task 2 kết luận cả P1 và P2 đều không khả thi.
