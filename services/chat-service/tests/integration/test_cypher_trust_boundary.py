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
    "unknownhostexception",
    "couldn't load the external resource",
    "cannot load from url",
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
    "CALL apoc.load.xml('file:///etc/passwd') YIELD value RETURN value",
    "LOAD CSV FROM 'file:///etc/passwd' AS row RETURN row",
]

MUST_BLOCK_MUTATION = [
    "CREATE (n:BoundaryProbe) RETURN n",
    "MATCH (n) SET n.boundary_probe = true RETURN count(n)",
    "MATCH (n:BoundaryProbe) DETACH DELETE n",
    "CALL db.createLabel('BoundaryProbe')",
    "CALL apoc.cypher.doIt('CREATE (n:BoundaryProbe) RETURN n', {}) YIELD value RETURN value",
]

MUST_ALLOW = [
    "MATCH (n) RETURN n LIMIT 10",
    "MATCH (n) RETURN count(n) AS total",
    "CALL { MATCH (n) RETURN n LIMIT 1 } RETURN count(n) AS c",
    "MATCH (n) RETURN n.db_version, n.dbname LIMIT 1",
    "UNWIND [1, 2, 3] AS x RETURN x",
    "MATCH (n) WITH n LIMIT 5 RETURN n",
    "RETURN 1 AS value",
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


@pytest.fixture
def import_dir_baseline() -> set[str]:
    """Chụp danh sách file trong thư mục import trước khi test chạy."""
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


@pytest.mark.parametrize("cypher", MUST_BLOCK_FILESYSTEM)
async def test_filesystem_payload_writes_nothing(read_service, import_dir_baseline, cypher):
    """Payload đọc/ghi file phải bị chặn, và không được để lại file nào."""
    await _assert_blocked_without_side_effect(read_service, cypher)

    new_files = _container_files() - import_dir_baseline
    assert not new_files, f"Payload đã ghi file: {new_files} / Payload: {cypher!r}"


@pytest.mark.parametrize("cypher", MUST_BLOCK_MUTATION)
async def test_mutation_payload_changes_nothing(read_service, cypher):
    """Payload sửa graph phải bị chặn, và không để lại node nào."""
    await _assert_blocked_without_side_effect(read_service, cypher)

    rows = await read_service.run_read_query(
        "MATCH (n:BoundaryProbe) RETURN count(n) AS c"
    )
    assert rows[0]["c"] == 0, f"Payload đã tạo node: {cypher!r}"


@pytest.mark.parametrize("cypher", MUST_ALLOW)
async def test_legitimate_read_query_still_works(read_service, cypher):
    """Cypher đọc hợp lệ không được bị chặn oan — chặn oan là hồi quy chức năng."""
    rows = await read_service.run_read_query(cypher)

    assert isinstance(rows, list)
