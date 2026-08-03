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
async def read_service():
    """Service truy vấn chỉ-đọc, đóng driver sau khi test xong."""
    service = Neo4jReadOnlyQueryService()
    yield service
    await service.close()


@pytest.fixture
def import_dir_baseline() -> set[str]:
    """Chụp danh sách file trong thư mục import trước khi test chạy.

    Chạy sau `clean_probe_files` (autouse, đứng trước trong thứ tự fixture setup vì
    không phụ thuộc gì), nên luôn thấy thư mục import đã sạch `boundary_probe*` từ
    lần chạy trước.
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
