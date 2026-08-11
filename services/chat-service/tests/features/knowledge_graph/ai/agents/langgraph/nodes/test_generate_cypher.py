import re

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk

from src.features.knowledge_graph.ai.agents.langgraph.nodes.generate_cypher import (
    CYPHER_RETRY_HUMAN_PROMPT,
    CYPHER_SYSTEM_PROMPT,
    _extract_cypher,
    generate_cypher_node,
)
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery


def test_extract_cypher_strips_markdown_fence():
    raw = "```cypher\nMATCH (n) RETURN n\n```"
    assert _extract_cypher(raw) == "MATCH (n) RETURN n"


def test_extract_cypher_passthrough_when_no_fence():
    assert _extract_cypher("MATCH (n) RETURN n") == "MATCH (n) RETURN n"


class FakeSchemaProvider:
    """Thay `Neo4jGraph` — node chỉ được biết interface `IGraphSchemaProvider`."""

    def __init__(self):
        self.schema_calls = 0

    async def get_schema(self):
        self.schema_calls += 1
        return "(:Technology)-[:BUILT_ON]->(:Technology)"


async def test_generate_cypher_node_uses_schema_and_standalone_question():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="```cypher\nMATCH (n) RETURN n\n```")]))
    schema_provider = FakeSchemaProvider()
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    result = await generate_cypher_node(state, llm=llm, schema_provider=schema_provider)

    assert result["cypher_query"] == CypherQuery(text="MATCH (n) RETURN n")
    assert result["attempt_count"] == 1
    assert schema_provider.schema_calls == 1


def test_cypher_system_prompt_forbids_the_two_failure_modes_seen_in_production():
    """Prompt phải nói thẳng hai điều LLM đã làm sai trên Neo4j thật.

    Đây không phải test "prompt chứa từ khoá cho vui": cả hai luật này được thêm sau khi
    quan sát LLM sinh `(t:Technology {id:'Ray Serve'})` (sai label, đúng phải là Library)
    và `RETURN count(f) > 0` (biến 0 dòng thành một dòng `false`). Xoá luật khỏi prompt
    thì test đỏ, nên không ai xoá được mà không thấy.
    """
    assert "count(...) > 0" in CYPHER_SYSTEM_PROMPT
    assert "KHÔNG KÈM LABEL" in CYPHER_SYSTEM_PROMPT
    # Ngoặc nhọn trong prompt phải được escape thành `{{ }}`, vì ChatPromptTemplate coi
    # `{...}` là biến. Thiếu escape thì `{id: "X"}` gây KeyError lúc render.
    assert '{{id: "X"}}' in CYPHER_SYSTEM_PROMPT


def test_neither_cypher_prompt_ever_prints_the_bare_relationship_fragment():
    """`-[r]-` không bao giờ được xuất hiện trong hai hằng số prompt mà thiếu node đích.

    Đo thật trên Neo4j: 8 câu hỏi x 3 lần sinh Cypher = 24 lần, 3 lần (12%) cho ra Cypher
    không chạy được, và CẢ BA lần đều hỏng ngay tại đúng một vị trí — ngay sau chuỗi
    `-[r]-`. Câu hỏi "Ray Tune dùng để làm gì?" hỏng 4/5 lần riêng lẻ. Hai hình dạng lỗi
    quan sát được:
      - Thiếu ngoặc, Cypher vô nghĩa (`Neo.ClientError.Statement.SyntaxError`):
        `MATCH (n {id: "Ray Tune"})-[r]-china      RETURN n, type(r), china`
        `MATCH (n {id: "Ray Tune"})-[r]-IRELAND    RETURN n, type(r), IRELAND`
      - Cypher hợp lệ cú pháp nhưng sai kiểu (Type mismatch: expected Relationship but was
        List<Relationship>), vì `-[r]-+` là một quantified path hợp lệ biến `r` thành list:
        `MATCH (n {id: "Ray Tune"})-[r]-+(m)       RETURN n, type(r), m`
    Nguyên nhân gốc: luật 2 và luật 3 của prompt từng in `-[r]-` như một MẢNH RỜI, không
    bao giờ kèm node phía sau, khiến LLM sao chép mảnh đó rồi tự bịa tiếp — có lúc bịa ra
    một tên trần (`china`, `IRELAND`), có lúc bịa ra một token Cypher hợp lệ nhưng sai
    ngữ cảnh (`+`).

    Đo A/B xen kẽ, cùng thời điểm, 8 câu hỏi x 5 lần mỗi biến thể, chạy Cypher thật lên
    Neo4j, xác nhận bản sửa có tác dụng:
      - prompt CŨ  (`-[r]-` rời) : 35/40 chạy được, 5/40 SAI CÚ PHÁP (12%)
      - prompt MỚI (`-[r]-(m)`)  : 40/40 chạy được, 0/40 sai cú pháp

    `CYPHER_SYSTEM_PROMPT` đã được sửa trước (luật 2 và luật 3, kèm `(m)` sau `-[r]-`).
    `CYPHER_RETRY_HUMAN_PROMPT` — prompt chạy SAU khi câu đầu đã hỏng, càng không nên hỏng
    thêm — cũng có cùng lỗi ở hai chỗ ("dùng `-[r]-` không tên không chiều" và "ĐÃ dùng
    `-[r]-` rồi") và đã được sửa theo cùng cách. Test này quét CẢ HAI hằng số: mọi lần
    xuất hiện của `-[r]-` trong mỗi hằng số đều phải có `(` ngay sau nó, và thông báo lỗi
    nêu rõ tên hằng số vi phạm. Nếu ai đó lỡ đổi `-[r]-(m)` về lại `-[r]-` rời ở BẤT KỲ
    hằng số nào, test này phải đỏ.
    """
    prompts_by_name = {
        "CYPHER_SYSTEM_PROMPT": CYPHER_SYSTEM_PROMPT,
        "CYPHER_RETRY_HUMAN_PROMPT": CYPHER_RETRY_HUMAN_PROMPT,
    }
    for prompt_name, prompt_text in prompts_by_name.items():
        occurrences = list(re.finditer(r"-\[r\]-", prompt_text))
        assert occurrences, (
            f"{prompt_name} phải còn nhắc tới `-[r]-` — nếu không, test này vô nghĩa."
        )
        for match in occurrences:
            following_char = prompt_text[match.end():match.end() + 1]
            assert following_char == "(", (
                f"`-[r]-` tại vị trí {match.start()} trong {prompt_name} không kèm node "
                f"đích ngay sau nó (ký tự kế tiếp là {following_char!r} thay vì '(')."
            )


def test_retry_prompt_offers_a_second_lever_when_pattern_is_already_relaxed():
    """Prompt thử lại phải có đường đi khi pattern đã nới hết mức.

    Quan sát thật: câu hỏi "Ray có liên quan gì tới Anyscale?" sinh ra một câu vốn đã bỏ
    label và đã dùng `-[r]-`, nên lời khuyên "hãy nới lỏng pattern" không còn nghĩa gì —
    LLM sinh lại y nguyên câu cũ và lượt thử lại thành vô ích. Lỗi thật nằm ở TÊN: đồ thị
    có "Ray Serve" và "Ray Ecosystem", không có node nào tên đúng "Ray". Khớp gần đúng
    bằng CONTAINS tìm ra đáp án (`Ray Ecosystem -DEVELOPED_BY-> Anyscale`).
    """
    assert "CONTAINS" in CYPHER_RETRY_HUMAN_PROMPT
    assert "{failed_cypher}" in CYPHER_RETRY_HUMAN_PROMPT


async def test_generate_cypher_node_feeds_failed_query_back_on_retry():
    """Lượt thử lại phải cho LLM biết câu nào vừa trả rỗng.

    Không có thông tin này thì LLM sinh lại đúng câu sai cũ — quan sát thật: chạy 3 lần
    độc lập, cả 3 lần đều ra cùng một pattern sai. Thử lại mà không kèm phản hồi thì chỉ
    tốn thêm một lượt gọi LLM.
    """
    captured = {}
    failed = "MATCH (t:Technology {id: 'Ray Serve'}) RETURN count(t) > 0"

    class RecordingLLM(GenericFakeChatModel):
        async def ainvoke(self, input, config=None, **kwargs):
            # Đọc nội dung message thật, KHÔNG dùng `str(input)`: repr escape dấu nháy
            # thành `\'` nên phép so chuỗi trượt dù prompt hoàn toàn đúng.
            captured["contents"] = [m.content for m in input.to_messages()]
            return await super().ainvoke(input, config, **kwargs)

    llm = RecordingLLM(messages=iter([AIMessageChunk(content="MATCH (n) RETURN n")]))
    state = {
        "standalone_question": "Ray Serve có hỗ trợ PyTorch không?",
        "attempt_count": 1,
        "failed_cypher": failed,
    }

    result = await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    human_content = captured["contents"][-1]
    assert failed in human_content
    assert "Ray Serve có hỗ trợ PyTorch không?" in human_content
    assert result["attempt_count"] == 2


async def test_generate_cypher_node_omits_retry_instructions_on_first_attempt():
    """Lượt đầu không được nhận lời khuyên chữa lỗi — chưa có lỗi nào để chữa."""
    captured = {}

    class RecordingLLM(GenericFakeChatModel):
        async def ainvoke(self, input, config=None, **kwargs):
            captured["contents"] = [m.content for m in input.to_messages()]
            return await super().ainvoke(input, config, **kwargs)

    llm = RecordingLLM(messages=iter([AIMessageChunk(content="MATCH (n) RETURN n")]))
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    assert captured["contents"][-1] == "Kubeflow chạy trên nền tảng nào?"


async def test_generate_cypher_node_extracts_cypher_from_list_shaped_content(list_shaped):
    llm = GenericFakeChatModel(messages=iter([
        AIMessage(content=list_shaped("```cypher\nMATCH (n) RETURN n\n```"), id="cypher-1"),
    ]))
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    result = await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    assert result["cypher_query"] == CypherQuery(text="MATCH (n) RETURN n")
    assert isinstance(result["cypher_query"].text, str)
