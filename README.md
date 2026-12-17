# graphrag-text2cypher

English · [Tiếng Việt](README.vi.md)

This is a Vietnamese document-QA chatbot built the "GraphRAG" way, together with the benchmark I wrote to find out whether that approach works. The ingest service reads Markdown documents, extracts entities and relations with Gemini, and loads them into Neo4j. The chat service turns each question into a read-only Cypher query, runs it, and has an LLM write the answer from the rows. All of it runs as a small Docker Compose stack.

The benchmark gave a negative result. On my questions, Text-to-Cypher GraphRAG answered **fewer** questions correctly than the same LLM with no documents at all. Putting the whole corpus in the prompt answered all of them, and a plain top-k vector RAG reference got close to that ceiling. Most of the work in this repo went into making that comparison trustworthy, so the measurement setup is what I'd point to first.

## Results

The corpus is my Vietnamese translation of the [Made With ML](https://github.com/GokuMohandas/Made-With-ML) MLOps course (23 Markdown lessons). Questions are hand-written with a verbatim supporting quote from the corpus. Answers are graded by **deterministic string matching** (no LLM judge for the headline numbers). "Answer recall" is the share of graded questions whose answer contains the expected strings. Every system answers with `gemini-3.5-flash-lite`.

The four systems are:

- `no_retrieval`, the floor: the LLM with no documents.
- `long_context`, the ceiling: all 23 files in the prompt, about 100k tokens.
- `graphrag`/`chatbot`: the system under test, i.e. this repo's services.
- `vector`: a self-contained top-k vector RAG baseline that lives inside the bench. It is a reference point, not the product.

Question sets are versioned. Numbers from different versions are not comparable, so they are grouped below.

| Question set | System | Answer recall | Notes | Source |
|---|---|---|---|---|
| v1, 40 questions | no_retrieval (floor) | 45.8% | hallucinated on 40% of out-of-scope questions | [EXP-003](docs/experiments/EXP-003-moc-he-thong.md) |
| | GraphRAG (Text-to-Cypher) | **29.2%** | multi-hop 41.7% vs 66.7% for the floor; 0% hallucination | |
| v2, 72 questions | no_retrieval (floor) | 23.7% | hallucinated on 53.3% of out-of-scope questions | [EXP-004](docs/experiments/EXP-004-moc-de-v2.md) |
| | GraphRAG (Text-to-Cypher) | **15.8%** | 3 runs: 15.8 / 15.8 / 21.1, noise band ±5.3; cross-document 0/8 | |
| | long_context (ceiling) | 100.0% | 71/71 gradable; the one miss was a transport error | [EXP-005](docs/experiments/EXP-005-long-context.md) |
| | vector, top-5 | 92.1% | grounded (correct and cites the right file) 88.0%; cross-document 62.5% | [EXP-006](docs/experiments/EXP-006-vector-baseline.md) |
| | vector, top-10 | 100.0% | v2 is saturated from here on | [EXP-007](docs/experiments/EXP-007-k-sweep.md) |
| v3, 90 questions, ~5x corpus | no_retrieval (floor) | 29.5% | corpus v3 adds 119 same-domain distractor files | [EXP-008](docs/experiments/EXP-008-moc-de-v3.md) |
| | vector, top-10 | 88.6% | 3 runs: 88.6 / 90.9 / 90.9, noise band ±2.3; the 18 new v3 questions: 61.9% | |
| v4 | | | assembled, **not frozen**, no results yet | [EXP-009](docs/experiments/EXP-009-moc-de-v4.md) |

GraphRAG and long_context were not re-run on v3. Raw per-question results for every row are in [`bench/results/`](bench/results/). The file name carries the commit the run was made at.

What I take from this:

- On this corpus, the graph lost information instead of connecting it. GraphRAG trailed the no-documents floor on both v1 and v2, by the widest margin on multi-hop questions (the questions a graph is supposed to help with), and it scored 0/8 on cross-document questions in v2.
- The one thing it did well was refuse. It never answered an out-of-scope question as if it knew the answer, while the bare LLM hallucinated on 40–53% of them.
- The gap from 15.8% to 100% is pure retrieval loss: the same model answers everything once it can see the text. A plain cosine top-5 retriever over 145 chunks reached 92.1% on the same questions.
- The chatbot service itself still runs Text-to-Cypher. The vector numbers come from the bench's reference adapter (`bench/adapters.py`). Moving the product to vector or hybrid retrieval is the obvious next step and is not done.

## How the measurements are kept honest

The harness is in [`bench/`](bench/) (technical README: [`bench/README.md`](bench/README.md); a plain-language guide in Vietnamese: [`docs/bench-cam-nang.md`](docs/bench-cam-nang.md)). These are the parts that took the most effort:

- **Floor and ceiling on every question set.** A score only means something relative to "LLM with no documents" and "LLM with all documents". Questions that the floor already passes measure the model's prior knowledge, not reading.
- **Noise bands from repeated runs.** Three identical runs per baseline give a ± band per metric (`bench/noise.json`). The `--gate` command only calls a change an improvement when it clears the band.
- **Frozen, held-out questions.** The system being optimized can only be run once the question set is frozen (`meta.frozen_at`). Hold-out IDs (`bench/splits.json`) are hidden from it and only reported as counts.
- **Corpus checksums.** The corpus is rebuilt from a SHA-256 manifest (`bench/corpus_v3.manifest.json`, `bench/corpus_v4.manifest.json`). The runner refuses to run if the corpus differs, and it stores the manifest hash in each result so that runs on different corpora cannot be compared by accident.
- **Grader versioning.** Each result stores a hash of the questions and one of the grading rules. Two runs graded by different rules are refused until both are re-graded with `--regrade`.
- **Infrastructure errors are not answers.** Timeouts and HTTP errors are logged as transport errors and never counted as hallucinations. If 20% or more of a run is transport errors, nothing is written.
- **Verbatim evidence.** Each question carries a quote that `--dry-run` checks exists word for word in the corpus. Audits (`bench/audit_v3.py`, `bench/audit_v4.py`) list other files that could also answer a question, so correct citations are not marked wrong.
- **Experiment log.** Each change gets an ID, a hypothesis written before the run, before/after numbers and a verdict, including the hypotheses that turned out false ([`docs/experiments/`](docs/experiments/README.md)). The working procedure is in [`.claude/skills/measured-improvement/SKILL.md`](.claude/skills/measured-improvement/SKILL.md).

## Security note: LLM-generated Cypher

The chat service runs Cypher written by an LLM. `CypherQuery` validates it (a blocklist plus a read transaction), but **that validation is not a security boundary**. In testing it was bypassed with whitespace and comment tricks and with string concatenation through `apoc.cypher.runFirstColumnSingle`. That opens SSRF through `apoc.load.json` / `LOAD CSV` to internal or metadata URLs. The only boundary I trust is Neo4j server configuration. The problem and the required properties are written up in [`docs/design/2026-08-01-cypher-trust-boundary-problem.md`](docs/design/2026-08-01-cypher-trust-boundary-problem.md).

`services/chat-service/tests/integration/test_cypher_trust_boundary.py` is the acceptance test for that fix and is **red on purpose**. When this was last recorded (August 2026), 11 of the 31 chat-service integration tests were failing for this reason. I did not re-run them for this release because they need the Neo4j container. The unit tests (`-m "not integration"`) pass. Running the stack on localhost is fine. Do not expose it to a network as-is.

## Architecture

```
                 ┌──────────────────┐   POST /api/kg/ingest   ┌────────┐
  Markdown  ───► │  ingest-service  │ ──────────────────────► │        │
  corpus         │  chunk → Gemini  │  entities, relations    │ Neo4j  │
                 │  extract → merge │  (closed relation vocab)│        │
                 └──────────────────┘                         └───▲────┘
                                                                  │ read-only Cypher
  ┌─────────┐  SSE  ┌──────────────────────────────────────────┐  │
  │ chat-ui │ ◄───► │ chat-service (LangGraph)                 │──┘
  │Chainlit │       │ condense_question → generate_cypher →    │
  └─────────┘       │ execute_cypher → synthesize_answer       │──► MongoDB
                    └──────────────────────────────────────────┘    (chat history /
                                                                     checkpoints)
```

- Both services use FastAPI and follow a feature-based clean architecture (`domain / application / ai / infrastructure / presentation`) with dependency injection. Each has its own `uv` project and Dockerfile.
- LLMs are Gemini through LangChain `init_chat_model`. Ingest defaults to `gemini-3.6-flash` and chat to `gemini-3.5-flash-lite`; the model choice was measured (see `.env.example`).
- Algorithm and operations notes, in Vietnamese: [`docs/architecture_and_algorithms.md`](docs/architecture_and_algorithms.md), [`docs/GRAPHRAG.md`](docs/GRAPHRAG.md), [`docs/vector-rag-pipeline.md`](docs/vector-rag-pipeline.md). Glossary: [`docs/THUAT-NGU.md`](docs/THUAT-NGU.md).

## Running it

Requirements: Docker with Compose, a Google AI Studio API key, and [uv](https://docs.astral.sh/uv/) for tests and the bench.

```bash
cp .env.example .env          # set GOOGLE_API_KEY and NEO4J_PASSWORD
docker compose up --build     # chat-ui :8501, chat-service :8002, ingest-service :8001, Neo4j :7474/:7687
curl -X POST localhost:8001/api/kg/ingest -H 'Content-Type: application/json' \
     -d '{"source_path": "/app/corpus"}'
```

`/app/corpus` is whatever `CORPUS_PATH` points to. The loader picks up `.md` files recursively. If `CORPUS_PATH` is empty, Compose mounts `./data` instead, so the stack still starts; point `CORPUS_PATH` at a folder of Markdown files to ingest something real. Every host port can be overridden (`NEO4J_HTTP_PORT`, `CHAT_SERVICE_PORT`, ...).

Unit tests, all offline:

```bash
export NEO4J_PASSWORD=anything   # required by the settings class, not used by unit tests
(cd services/chat-service   && uv run pytest -m "not integration")
(cd services/ingest-service && uv run pytest -m "not integration")
uv run --project services/chat-service pytest bench/tests
```

The integration suites need the Compose stack running. The trust-boundary test expects the Neo4j container to be named `knowledge_graph_builder-neo4j-1`, so use `docker compose -p knowledge_graph_builder up` for it.

**Reproducing the benchmark.** The corpus is not distributed. It is my translation of course material, so only the manifests are committed. Anyone can read the result files and the grading code. Re-running a system end to end needs a corpus that matches the manifest checksums. With a matching corpus the steps are in [`bench/README.md`](bench/README.md); in short:

```bash
export CORPUS_PATH=$PWD/bench/corpus_v4
uv run --project services/chat-service python bench/run_bench.py --dry-run          # validate questions + corpus
uv run --project services/chat-service python bench/run_bench.py --system no_retrieval --split all
```

## Data and licensing

- **Code**: MIT, see [`LICENSE`](LICENSE).
- **Corpus**: a Vietnamese translation of the [Made With ML](https://github.com/GokuMohandas/Made-With-ML) MLOps course by Goku Mohandas. It is not included. `bench/questions.yaml`, the experiment notes and the files in `bench/results/` contain short quotes from it, used as grading evidence. The upstream repository is MIT licensed. Attribution is in [`NOTICE.md`](NOTICE.md).
- The v3 corpus also used some of my own study notes as distractor documents. The notes are not included, but their file names appear in the v3 manifest. EXP-008 and the system answers in the three v3 vector result files contain short excerpts or paraphrases of them.

## Status

This was a research and learning project. I stopped after the negative result and the v4 question set.

- Working: the Compose stack, ingest, and Text-to-Cypher chat with history.
- Measured: question sets v1 to v3 (EXP-001 to EXP-008). v4 has 150 items, including multi-turn conversations, robustness variants and a split between headline and diagnostic units. It is assembled but not frozen, and nothing has been run on it.
- Not done: replacing Text-to-Cypher in the product with the vector/hybrid retriever the bench points to, and the Neo4j-side hardening described in the trust-boundary doc.

## Repository layout

```
services/
  ingest-service/     FastAPI + LangGraph ingestion, Gemini extractor, Neo4j repository
                      bench_chunk_model.py / bench_out/: extraction-layer measurements (EXP-002)
  chat-service/       FastAPI + LangGraph Text-to-Cypher chat, MongoDB checkpointer
  chat-ui/            Chainlit front end
bench/
  run_bench.py        runner: systems, splits, compare, gate, noise band, regrade
  adapters.py         chatbot / no_retrieval / long_context / vector systems
  questions.yaml      versioned question sets (v1–v4) with verbatim quotes
  corpus_v*.manifest.json, splits.json, noise.json
  results/            raw results of every recorded run
  tests/              tests for the runner
docs/
  experiments/        experiment log, EXP-001 … EXP-009
  design/             trust-boundary problem, benchmark v4 design
  knowledge/          short lessons learned (Vietnamese)
docker-compose.yml    neo4j, mongodb, ingest-service, chat-service, chat-ui
```
