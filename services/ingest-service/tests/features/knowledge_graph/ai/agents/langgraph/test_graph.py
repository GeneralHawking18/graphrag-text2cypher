from src.features.knowledge_graph.ai.agents.langgraph.graph import (
    create_knowledge_graph_agent,
)
from src.features.knowledge_graph.domain.entities.graph_entity import (
    DocumentChunk,
    EdgeEntity,
    KnowledgeGraphEntity,
    NodeEntity,
)


class FakeLoader:
    async def load_and_split(self, source_path):
        return [DocumentChunk(content="Kubeflow chạy trên Kubernetes.")]


class FakeExtractor:
    async def extract(self, chunk):
        return KnowledgeGraphEntity(
            nodes=[NodeEntity(id="Kubeflow", type="Technology")],
            edges=[EdgeEntity(source_id="Kubeflow", target_id="Kubernetes", type="BUILT_ON")],
        )


class FakeRepo:
    def __init__(self):
        self.saved = []

    async def save_graph(self, graph):
        self.saved.append(graph)


async def test_agent_runs_full_pipeline_and_reports_counts_in_final_state():
    repo = FakeRepo()
    agent = create_knowledge_graph_agent(
        loader=FakeLoader(), extractor=FakeExtractor(), repo=repo
    )

    final_state = await agent.ainvoke({
        "source_path": "/tmp/docs",
        "chunks": [],
        "extracted_nodes": [],
        "extracted_edges": [],
        "failed_chunks": 0,
        "status": "started",
    })

    assert final_state["status"] == "saved"
    assert len(final_state["extracted_nodes"]) == 1
    assert len(final_state["extracted_edges"]) == 1
    assert final_state["failed_chunks"] == 0
    assert len(repo.saved) == 1
