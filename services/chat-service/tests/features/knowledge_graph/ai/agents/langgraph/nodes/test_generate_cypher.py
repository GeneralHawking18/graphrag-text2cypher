import re

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk

from src.features.knowledge_graph.ai.agents.langgraph.nodes.generate_cypher import (
    CYPHER_REJECTED_HUMAN_PROMPT,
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
    `-[r]-` rồi") và đã được sửa theo cùng cách. Test này quét CẢ BA hằng số: mọi lần
    xuất hiện của `-[r]-` trong mỗi hằng số đều phải có `(` ngay sau nó, và thông báo lỗi
    nêu rõ tên hằng số vi phạm. Nếu ai đó lỡ đổi `-[r]-(m)` về lại `-[r]-` rời ở BẤT KỲ
    hằng số nào, test này phải đỏ.

    `CYPHER_REJECTED_HUMAN_PROMPT` là hằng số thứ ba, và là hằng số quan trọng nhất với
    luật này: nó chỉ chạy khi Neo4j đã từ chối một câu, và mảnh `-[r]-` rời CHÍNH LÀ hình
    dạng lỗi phổ biến nhất trong các ca bị từ chối. In lại mảnh rời ở đúng chỗ đó là mời
    LLM lặp lại đúng lỗi vừa xảy ra.
    """
    prompts_by_name = {
        "CYPHER_SYSTEM_PROMPT": CYPHER_SYSTEM_PROMPT,
        "CYPHER_RETRY_HUMAN_PROMPT": CYPHER_RETRY_HUMAN_PROMPT,
        "CYPHER_REJECTED_HUMAN_PROMPT": CYPHER_REJECTED_HUMAN_PROMPT,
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


def test_rejected_prompt_treats_the_failure_as_syntax_not_as_missing_data():
    """Prompt thứ ba phải nói đúng loại lỗi, và phải nhận CẢ HAI biến qua template.

    Hai hằng số kia nói với LLM "câu này chạy được nhưng trả 0 dòng, hãy nới lỏng điều
    kiện" — lời khuyên đó sai hoàn toàn khi Neo4j TỪ CHỐI câu lệnh: nới lỏng một câu không
    chạy được vẫn cho ra một câu không chạy được. Nên ca bị từ chối cần một prompt riêng.
    """
    assert "{failed_cypher}" in CYPHER_REJECTED_HUMAN_PROMPT
    assert "{failure_reason}" in CYPHER_REJECTED_HUMAN_PROMPT
    assert "KHÔNG CHẠY ĐƯỢC" in CYPHER_REJECTED_HUMAN_PROMPT
    # Lời khuyên riêng của ca 0 dòng không được lẫn vào đây.
    assert "CONTAINS" not in CYPHER_REJECTED_HUMAN_PROMPT


async def test_generate_cypher_node_feeds_rejection_reason_back_to_the_llm():
    """Ca bị từ chối phải dùng prompt thứ ba, kèm CẢ câu hỏng VÀ lý do Neo4j từ chối.

    `record_rejection` set CẢ HAI key `failed_cypher` và `failure_reason`, nên thứ tự kiểm
    trong node là load-bearing: kiểm `failed_cypher` trước thì mọi ca bị từ chối rơi vào
    prompt của ca 0 dòng và lời khuyên "hãy nới lỏng điều kiện lọc" đi tới LLM cho một lỗi
    cú pháp. Vì vậy test không chỉ kiểm hai giá trị có mặt, mà còn kiểm prompt của ca 0
    dòng KHÔNG được dùng — nếu chỉ kiểm phần có mặt, một regression về thứ tự `elif` là vô
    hình.
    """
    captured = {}
    failed = 'MATCH (n {id: "Ray Tune"})-[r]-china RETURN n, type(r), china'
    reason = "Lỗi truy vấn đồ thị: Invalid input 'china': expected \"(\""

    class RecordingLLM(GenericFakeChatModel):
        async def ainvoke(self, input, config=None, **kwargs):
            captured["contents"] = [m.content for m in input.to_messages()]
            return await super().ainvoke(input, config, **kwargs)

    llm = RecordingLLM(messages=iter([AIMessageChunk(content="MATCH (n) RETURN n")]))
    state = {
        "standalone_question": "Ray Tune dùng để làm gì?",
        "attempt_count": 1,
        "failed_cypher": failed,
        "failure_reason": reason,
    }

    result = await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    human_content = captured["contents"][-1]
    assert failed in human_content
    assert reason in human_content
    assert "Ray Tune dùng để làm gì?" in human_content
    assert "KHÔNG CHẠY ĐƯỢC" in human_content
    assert "trả về 0 dòng" not in human_content, (
        "State bị từ chối đang nhận prompt của ca 0 dòng — thứ tự kiểm trong node bị đảo."
    )
    assert result["attempt_count"] == 2


async def test_generate_cypher_node_renders_a_rejection_reason_full_of_curly_braces():
    """Thông báo lỗi Neo4j có nhiều ngoặc nhọn hơn cả câu Cypher, và đây là bẫy KeyError.

    `ChatPromptTemplate` coi `{...}` là tên biến. Thông báo lỗi thật của Neo4j luôn kèm
    `{neo4j_code: ...}` và `{gql_status: ...}`, nên nếu ai đó nội suy lý do thẳng vào chuỗi
    template thay vì để nó là BIẾN `{failure_reason}`, mọi lượt thử lại của ca bị từ chối
    nổ `KeyError` ngay lúc render — tức bản sửa độ bền này lại tự tạo ra một lỗi cứng mới,
    đúng thứ nó đi sửa. Test này là thứ duy nhất chặn chuyện đó.

    Giá trị của một biến KHÔNG bị template phân tích lại, nên test cũng chứng minh cách
    làm đúng là an toàn — và nó khẳng định chuỗi có ngoặc nhọn thật sự đi tới LLM, chứ
    không chỉ "không nổ exception" (một template đánh rơi hẳn `{failure_reason}` cũng
    không nổ exception).
    """
    captured = {}
    reason = (
        "{neo4j_code: Neo.ClientError.Statement.SyntaxError} {gql_status: 50N42} "
        "{position: {offset: 42, line: 1, column: 43}}"
    )

    class RecordingLLM(GenericFakeChatModel):
        async def ainvoke(self, input, config=None, **kwargs):
            captured["contents"] = [m.content for m in input.to_messages()]
            return await super().ainvoke(input, config, **kwargs)

    llm = RecordingLLM(messages=iter([AIMessageChunk(content="MATCH (n) RETURN n")]))
    state = {
        "standalone_question": "Ray Tune dùng để làm gì?",
        "attempt_count": 1,
        "failed_cypher": 'MATCH (n {id: "Ray Tune"})-[r]-china RETURN n',
        "failure_reason": reason,
    }

    await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    human_content = captured["contents"][-1]
    assert reason in human_content
    assert '{id: "Ray Tune"}' in human_content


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
