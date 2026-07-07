# CLAUDE.md — Document RAG Indexer

This file gives Claude Code persistent context for this repository. Read it before making any change.

## 1. Project Purpose

A production-grade **document indexing pipeline** for Retrieval-Augmented Generation (RAG). It ingests heterogeneous documents (PDFs, images), extracts and normalizes content, chunks it intelligently, embeds it, and writes it to a vector store with rich metadata for downstream retrieval and reranking.

This is NOT the retrieval/inference service — that is a separate consumer. This repo owns **ingestion → extraction → chunking → embedding → indexing**.

## 2. Tech Stack (do not swap without asking)

- **Language:** Python 3.12+
- **Document parsing / OCR:** Docling (`docling`, `docling-core`, `docling-parse`)
- **Chunking:** Chonkie (`chonkie`)
- **Embeddings:** OpenAI, Sentence Transformers, and LangChain wrappers
- **Vector store:** pluggable — currently targets `pgvector` and `sqlite-vec` via `asyncpg` and `aiosqlite`. Never hardcode a vector DB assumption into business logic.
- **API layer:** FastAPI (async), Uvicorn. Pydantic v2 models for all request/response and internal DTOs
- **Orchestration:** LangGraph (`langgraph`, `langgraph-checkpoint`)
- **Observability:** Arize Phoenix (`arize-phoenix-otel`), LangSmith (`langsmith`), OpenInference (`openinference-*`)
- **Infra:** S3 (`boto3`) for raw + processed document storage
- **Package/env management:** `uv` (must use `uv sync` / `uv add` etc.)

## 3. Architecture (target shape)

```text
src/
  config/           # Application configuration and logger setup
  db/               # Database connection logic (connection.py)
  docs/             # Documentation
  logs/             # Log files
  notebooks/        # Jupyter notebooks for experimentation
  scripts/          # Operational and one-off scripts
  services/         # Core business logic
    ingestion/      # Document parsing, chunking (manager.py, parser_standard.py)
    llm/            # LLM service wrappers, prompt factory, S3 utils
  utils/            # Shared utilities
  web/              # FastAPI routers and UI (api.py, ui.py)
tests/              # Unit and integration tests (test_integration.py, llm_invoke_test.py)
testfiles/          # Test artifacts and sample files
helper.py           # Top-level helper functions
```

Every pipeline stage should be independently testable — no stage should reach into another stage's internals. Pass data between stages via typed dataclasses/Pydantic models, not raw dicts.

## 4. Core Design Rules

1. **Idempotency first.** Re-indexing the same document (same hash/version) must not create duplicate vectors. Use a stable `document_id` + `content_hash` and upsert semantics.
2. **Chunk metadata is not optional.** Every chunk must carry relevant metadata for retrieval quality.
3. **Fail loud, degrade gracefully per-document.** If one document in a batch fails parsing/OCR, log it, mark it failed in the tracking store, and continue the batch — never let one bad file kill the whole run.
4. **No silent truncation.** If a chunker or embedder truncates content due to token limits, that must be logged and surfaced, not swallowed.
5. **Everything async where it touches I/O** (S3 fetch, embedding API calls, vector store writes) — use `asyncio` and `httpx`.
6. **Config over hardcoding.** Parameters like chunk size, overlap, embedding model, and vector store target come from environment variables or Pydantic `BaseSettings`.
7. **Observability is not an afterthought.** Track runs via Arize Phoenix / OpenTelemetry and LangSmith.

## 5. Coding Conventions

- Type hints on every function signature. No bare `dict`/`list` — use `dict[str, Any]` or a proper model.
- Docstrings on public functions/classes: one-line summary + Args/Returns for anything non-trivial.
- Prefer composition over inheritance for parser/chunker strategies.
- Logging via configured standard `logging` (`src.config.get_logger`) — never bare `print`.
- No bare `except:` — catch specific exceptions, and always log with context before re-raising or handling.
- Keep functions modular; if a function is doing "parse AND chunk AND embed," split it.

## 6. Testing Expectations

- Every new module gets a unit test. You can write embedded unit tests at the bottom of the files that run if `__name__ == "__main__"` (see `src/web/api.py` and `src/web/ui.py`).
- Run `pytest` before considering any change complete.

## 7. Commands

```bash
# install
uv sync

# run tests
pytest tests/

# lint / format
ruff check .
ruff format .

# run API locally
uvicorn src.web.api:app --reload --port 8000

# run UI locally
uvicorn src.web.ui:app --reload --port 8001
```

## 8. What Claude Should Always Do Here

- Check `pyproject.toml` for actual installed versions before assuming an API shape (Docling and Chonkie APIs change between versions).
- When adding a new document type or chunking strategy, follow the existing structure in `src/services/ingestion/`.
- Surface trade-offs when relevant (e.g., SemanticChunker vs TokenChunker for a given doc type) instead of silently picking one.
- Ask before introducing a new third-party dependency. Use `uv add` to manage dependencies.

## 9. What Claude Should Never Do Here

- Never commit secrets, AWS keys, or API keys — use environment variables.
- Never remove chunk metadata fields to "simplify" without checking what the retrieval service depends on.
- Never assume a single embedding model — the pipeline must support swapping models via config.
