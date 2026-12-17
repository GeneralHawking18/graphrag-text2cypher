# Notice and attribution

## Made With ML

The benchmark corpus is a Vietnamese translation, made by me, of the MLOps course lessons from **Made With ML** by Goku Mohandas:

- https://madewithml.com
- https://github.com/GokuMohandas/Made-With-ML (MIT License, "Copyright (c) 2023 Made With ML")

The translated corpus itself is **not** included in this repository. Only SHA-256 manifests of the files are committed (`bench/corpus_v3.manifest.json`, `bench/corpus_v4.manifest.json`).

These files contain short quotations from the translated lessons, including code snippets, paths and identifiers that appear in the course (for example `madewithml/...` module names and the IAM role name used in its CI workflow):

- `bench/questions.yaml`: questions with the verbatim quote that supports each expected answer
- `docs/experiments/*.md`, `docs/vector-rag-pipeline.md`, `docs/bench-cam-nang.md`, `docs/design/2026-11-14-benchmark-v4-chatbot-design.md`: excerpts used as examples
- `bench/results/*.json` and `services/ingest-service/bench_out/*.json`: system answers, cited file names and extracted entities

They are included as grading evidence and examples, with credit to the original course. All rights to the original course material remain with its authors.

## Third-party software

The services use Neo4j, MongoDB, LangChain/LangGraph, FastAPI, Chainlit and the Google Gemini API under their respective licenses. Exact dependency versions are listed in each service's `uv.lock`.
