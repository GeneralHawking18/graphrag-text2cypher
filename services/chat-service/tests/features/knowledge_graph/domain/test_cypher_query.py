import pytest

from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError


def test_accepts_plain_read_query():
    query = CypherQuery(text="MATCH (n) RETURN n")

    assert query.text == "MATCH (n) RETURN n"


def test_is_frozen_so_a_validated_query_cannot_be_mutated_afterwards():
    query = CypherQuery(text="MATCH (n) RETURN n")

    with pytest.raises(Exception):
        query.text = "DELETE (n)"


def test_two_queries_with_same_text_are_equal():
    assert CypherQuery(text="MATCH (n) RETURN n") == CypherQuery(text="MATCH (n) RETURN n")


@pytest.mark.parametrize("keyword", ["CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP"])
def test_rejects_write_keywords(keyword):
    with pytest.raises(GraphQueryError) as exc_info:
        CypherQuery(text=f"{keyword} (n:Test) RETURN n")

    assert keyword in str(exc_info.value)


@pytest.mark.parametrize("keyword", ["create", "Merge", "dElEtE"])
def test_rejects_write_keywords_regardless_of_case(keyword):
    with pytest.raises(GraphQueryError):
        CypherQuery(text=f"{keyword} (n:Test) RETURN n")


@pytest.mark.parametrize(
    "cypher",
    [
        "CALL apoc.refactor.mergeNodes([n1, n2]) YIELD node RETURN node",
        "CALL apoc.periodic.iterate('MATCH (n) RETURN n', 'DETACH DELETE n', {}) YIELD batches RETURN batches",
        "LOAD CSV FROM 'file:///etc/passwd' AS row RETURN row",
        "LOAD CSV WITH HEADERS FROM 'https://evil.example.com/x.csv' AS row RETURN row",
        # Hai payload dưới đây đã được kiểm chứng là KHAI THÁC ĐƯỢC trên Neo4j thật
        # trước khi namespace APOC bị chặn toàn bộ.
        "CALL apoc.load.jsonParams('http://169.254.169.254/latest/meta-data/', {}, null) YIELD value RETURN value",
        "CALL apoc.export.csv.all('exfil.csv', {}) YIELD file RETURN file",
        "CALL apoc.load.xml('file:///etc/passwd') YIELD value RETURN value",
        "CALL db.createLabel('Injected')",
        "CALL dbms.listConfig() YIELD name RETURN name",
        # Biến thể có khoảng trắng quanh dấu chấm: parser Neo4j chấp nhận y như
        # thường, và nó đã vượt được bản blocklist `\bAPOC\.` trước đó.
        "CALL apoc . load . jsonParams ( 'http://127.0.0.1:1' , {} , null ) YIELD value RETURN value",
        "CALL apoc . export . csv . all ( 'x.csv' , {} ) YIELD file RETURN file",
        "CALL dbms . listConfig() YIELD name RETURN name",
        "CALL db . labels()",
        "CALL/**/apoc.load.json('http://x/') YIELD value RETURN value",
        "RETURN apoc.text.join(['a','b'], ',')",
        "RETURN apoc . text . join(['a'], ',')",
    ],
)
def test_rejects_procedure_calls_and_load_csv(cypher):
    """Fail-closed rule: chặn mọi procedure call (CALL <namespace>.<procedure>)
    trừ subquery CALL { ... }. Khoảng trắng quanh dấu chấm trong namespace cũng
    bị chặn. `LOAD CSV` chặn để ngăn SSRF và đọc file cục bộ từ container."""
    with pytest.raises(GraphQueryError):
        CypherQuery(text=cypher)


def test_does_not_reject_read_query_that_merely_contains_keyword_as_substring():
    """`\\b` word boundary phải ngăn false positive — `SETTINGS` không phải `SET`."""
    query = CypherQuery(text="MATCH (n:SETTINGS) RETURN n.createdBy")

    assert query.text.startswith("MATCH")


def test_rejects_write_keyword_hidden_after_a_newline():
    with pytest.raises(GraphQueryError):
        CypherQuery(text="MATCH (n)\nDETACH DELETE n")


def test_does_not_reject_nested_map_property_access():
    """`n.db.host` là Cypher đọc hợp lệ. Một blocklist chặn `db.` trần sẽ chặn oan
    nó — đây là payload phân biệt được hai cách viết luật, khác với `n.db_version`
    (có gạch dưới nên không khớp `db.` ở cả hai cách)."""
    query = CypherQuery(text="MATCH (n) RETURN n.db.host, n.db_version, n.dbname")

    assert query.text.startswith("MATCH")


def test_allows_call_subquery_which_is_legitimate_read_cypher():
    """`CALL { ... }` là subquery đọc hợp lệ và phải được cho qua — luật fail-closed
    chỉ chặn `CALL <procedure>`, không chặn mọi chữ CALL."""
    assert CypherQuery(text="CALL { MATCH (n) RETURN n } RETURN n").text.startswith("CALL")
    assert CypherQuery(text="CALL {\n  MATCH (n) RETURN n\n} RETURN count(n)").text.startswith("CALL")
