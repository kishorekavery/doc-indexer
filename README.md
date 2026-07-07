# Document Indexer Service

A production-ready, modular service that converts PDF documents into searchable vector embeddings stored in PostgreSQL (`pgvector`). The pipeline uses **Docling** for accurate PDF-to-Markdown conversion, **chonkie** for semantic chunking, and **Amazon Bedrock Titan** for embedding generation.

> **v2 Update** — This release introduces an **S3 Markdown Cache Layer** that eliminates redundant Docling computation on re-indexing. After the first conversion, the Markdown and chunk structure are persisted in S3. Subsequent re-indexing only runs the embedding model — Docling is never called again.

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [How the Markdown Cache Works](#how-the-markdown-cache-works)
3. [Project Structure](#project-structure)
4. [Database Schema](#database-schema)
5. [API Reference](#api-reference)
6. [Configuration](#configuration)
7. [Setup & Installation](#setup--installation)
8. [Running the Service](#running-the-service)
9. [Chunking Strategy](#chunking-strategy)
10. [S3 Layout](#s3-layout)
11. [Delete & Re-index Flows](#delete--re-index-flows)
12. [Testing](#testing)
13. [Changelog](#changelog)

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                       POST /index (upload PDF)                  │
└───────────────────────────┬─────────────────────────────────────┘
                            │
                    ┌───────▼────────┐
                    │  Hash PDF      │  SHA-256 → doc_id
                    │  (doc_id)      │
                    └───────┬────────┘
                            │
              ┌─────────────▼──────────────┐
              │  S3 Markdown Cache Check   │
              │  MARKDOWN_CACHE_ENABLED?   │
              └──────┬──────────┬──────────┘
                     │          │
               Cache HIT    Cache MISS
                     │          │
         ┌───────────▼─┐   ┌───▼──────────────────┐
         │ Load .md +  │   │ Docling Conversion    │
         │ .json from  │   │ PDF → Markdown        │
         │ S3 (fast)   │   │ + Table/Image extract │
         └───────┬─────┘   └─────────┬─────────────┘
                 │                   │
                 │              ┌────▼──────────────┐
                 │              │ Save to S3 Cache  │
                 │              │ {doc_id}.md       │
                 │              │ {doc_id}.json     │
                 │              └────┬──────────────┘
                 │                   │
         ┌───────▼───────────────────▼──────┐
         │     Chunking (chonkie)           │
         │   Text → RecursiveChunker        │
         │   Tables → TableChunker (10 rows)│
         └───────────────┬──────────────────┘
                         │
         ┌───────────────▼──────────────────┐
         │   Embedding (Bedrock Titan v2)   │
         └───────────────┬──────────────────┘
                         │
         ┌───────────────▼──────────────────┐
         │     pgvector (PostgreSQL)        │
         │  text_chunks / table_chunks /    │
         │  image_chunks / pdf_sections     │
         └──────────────────────────────────┘
```

---

## How the Markdown Cache Works

The Markdown Cache is the key performance optimization in v2. It completely decouples **conversion** (Docling — slow) from **indexing** (embedding — fast).

### First-Time Index
```
PDF upload → SHA-256 hash → doc_id
→ Cache MISS (nothing in S3 yet)
→ Docling runs full conversion (OCR, table extraction, image captioning)
→ Markdown exported → saved to S3 as  {prefix}/{doc_id}.md
→ Chunk metadata (no embeddings) → saved to S3 as  {prefix}/{doc_id}.json
→ Embeddings generated → saved to pgvector
```

### Re-Index (same PDF after vector DB delete)
```
PDF upload (or POST /reindex/{doc_id})
→ Cache HIT (found {doc_id}.md + {doc_id}.json in S3)
→ Docling is SKIPPED entirely ✅
→ Chunk metadata loaded from S3 JSON
→ Embeddings regenerated → saved to pgvector
```

### Why two cache files?

| File | Content | Purpose |
|---|---|---|
| `{doc_id}.md` | Full Markdown text | Human-readable, auditable, re-usable for future chunking strategies |
| `{doc_id}.json` | Pre-chunked data (text, tables, images) — **no embeddings** | Enables exact re-indexing without re-chunking |

> **Embeddings are never cached.** They are always re-generated so you can swap embedding models freely.

---

## Project Structure

```text
document_indexer/
├── src/
│   ├── config/
│   │   ├── settings.py          # All env-backed configuration (DB, AWS, chunking, cache)
│   │   ├── log.py               # Structured logging setup
│   │   ├── db_queries.yml       # SQL insert templates per chunk type
│   │   └── prompts.yml          # LLM prompt templates
│   │
│   ├── db/
│   │   └── connection.py        # asyncpg connection factory
│   │
│   ├── services/
│   │   ├── ingestion/
│   │   │   ├── parser_standard.py   # Core PDF→chunk pipeline (Docling + chonkie)
│   │   │   ├── manager.py           # pgvector insert + delete functions
│   │   │   └── markdown_cache.py    # ★ NEW: S3 Markdown cache (save/load/delete)
│   │   │
│   │   └── llm/
│   │       ├── llm_service.py       # Bedrock embedding + LLM calls
│   │       ├── s3_utils.py          # Authenticated boto3 S3 client factory
│   │       └── prompt_factory.py    # Prompt builder
│   │
│   ├── utils/
│   │   └── yaml_loader.py
│   │
│   └── web/
│       └── api.py               # ★ UPDATED: FastAPI endpoints (5 new routes)
│
├── tests/
│   ├── test_unit.py
│   ├── test_table_chunker.py
│   └── test_integration.py
│
├── .env                         # Local environment variables
├── dockerfile
├── requirements.txt
└── README.md
```

---

## Database Schema

Four dedicated tables separate chunk types — no nullable filler columns:

### `ai.text_chunks`
| Column | Type | Description |
|---|---|---|
| `id` | SERIAL | Primary key |
| `doc_id` | TEXT | SHA-256 hash of PDF content |
| `doc_name` | TEXT | Original filename |
| `page_number` | INTEGER | Source page |
| `chunk_number` | INTEGER | Sequential chunk index |
| `section_id` | TEXT | SHA-256 of section heading |
| `topic_keywords` | JSONB | Headings associated with chunk |
| `text` | TEXT | Chunk content |
| `parent_id` | TEXT | Parent chunk ID (small-to-big retrieval) |
| `parent_text` | TEXT | Parent chunk text |
| `embedding` | VECTOR(1024) | Titan v2 embedding |

### `ai.table_chunks`
| Column | Type | Description |
|---|---|---|
| `markdown_text` | TEXT | GitHub-flavoured markdown table |
| `json_data` | JSONB | Raw tabular data (for structured queries) |
| `embedding` | VECTOR(1024) | Embedding of markdown_text |

### `ai.image_chunks`
| Column | Type | Description |
|---|---|---|
| `caption` | TEXT | VLM-generated image description |
| `image_s3_path` | TEXT | S3 URI of the image |
| `embedding` | VECTOR(1024) | Embedding of caption |

### `ai.pdf_sections`
Section-level summary embeddings for hierarchical retrieval (one row per document section).

---

## API Reference

Base URL: `http://localhost:8000` (dev) · `http://<host>:8000` (prod)

### `GET /health`
Liveness probe.
```json
{ "status": "ok", "markdown_cache_enabled": true }
```

---

### `POST /index`
Upload and index a PDF. Automatically detects if a Markdown cache exists and skips Docling if so.

**Form fields:**

| Field | Type | Default | Description |
|---|---|---|---|
| `file` | File | required | PDF to index |
| `db_name` | string | `DB_NAME` env | Tenant / database name |
| `s3_bucket` | string | `maintwizai` | S3 bucket for raw PDF storage |
| `s3_prefix` | string | `processed_pdfs` | S3 key prefix for raw PDFs |

**Response `202 Accepted`:**
```json
{
  "message": "Indexing started in background.",
  "doc_id": "a3f7b2c...",
  "doc_name": "manual.pdf",
  "cache_hit": false,
  "note": "Running full Docling conversion."
}
```
> When `cache_hit: true`, the response note reads _"Re-embedding from cache (no Docling)."_

---

### `DELETE /index/{doc_id}`
Remove all vector embeddings from the database. **Markdown cache is kept in S3.**

**Query params:** `db_name` (optional)

**Response `200 OK`:**
```json
{
  "doc_id": "a3f7b2c...",
  "rows_deleted": 47,
  "markdown_cache_retained": true,
  "message": "Vector DB entries removed. Markdown cache is still available — call POST /reindex/{doc_id} to re-index cheaply."
}
```

---

### `POST /reindex/{doc_id}`
Re-embed and re-insert a document **from the S3 Markdown cache only — no Docling**. Use this after clearing the vector DB to repopulate cheaply.

**Query params:** `doc_name` (optional), `db_name` (optional)

**Response `202 Accepted`:**
```json
{
  "message": "Re-indexing from cache started in background.",
  "doc_id": "a3f7b2c...",
  "chunks_available": 83
}
```

> Returns `404` if no cache exists for the given `doc_id`. Run a full `/index` first.

---

### `DELETE /index/{doc_id}/full`
Permanently remove the document from **both** the vector database and the S3 Markdown cache.

**Response `200 OK`:**
```json
{
  "doc_id": "a3f7b2c...",
  "rows_deleted": 47,
  "markdown_cache_deleted": true,
  "message": "Document fully removed from vector DB and Markdown cache."
}
```

---

### `GET /cache/{doc_id}`
Check if an S3 Markdown cache exists for a document (HEAD request — no download).

**Response `200 OK`:**
```json
{
  "doc_id": "a3f7b2c...",
  "cache_enabled": true,
  "cache_exists": true,
  "s3_location": "s3://maintwizai/apollo/markdown_cache/a3f7b2c....md"
}
```

---

## Configuration

All settings are loaded from environment variables (`.env` / `.env.prod`).

### Required

| Variable | Description |
|---|---|
| `AWS_ACCESS_KEY_ID` | AWS access key |
| `AWS_SECRET_ACCESS_KEY` | AWS secret key |
| `AWS_S3_REGION` | S3 bucket region (e.g. `ap-south-1`) |
| `DB_HOST` | PostgreSQL host |
| `DB_PORT` | PostgreSQL port (default `5432`) |
| `DB_NAME` | Database name (also used as tenant prefix in S3) |
| `DB_USERNAME` | Database user |
| `DB_PASSWORD` | Database password |

### Optional — Embedding & Models

| Variable | Default | Description |
|---|---|---|
| `AWS_EMBEDDING_MODEL` | `amazon.titan-embed-text-v2:0` | Bedrock embedding model |
| `OPENAI_API_KEY` | — | Required for VLM image captioning via GPT-4o-mini |

### Optional — Chunking

| Variable | Default | Description |
|---|---|---|
| `CHUNK_MAX_TOKENS` | `512` | Max tokens per text chunk |
| `CHUNK_OVERLAP_TOKENS` | `50` | Overlap between consecutive chunks |
| `CHUNK_MIN_CHARS` | `40` | Drop chunks shorter than this |
| `CHUNK_FALLBACK_SIZE` | `1500` | Char-based chunk size for `.txt` files |
| `CHUNK_FALLBACK_OVERLAP` | `200` | Char-based overlap for `.txt` files |

### Optional — Markdown Cache *(new in v2)*

| Variable | Default | Description |
|---|---|---|
| `MARKDOWN_CACHE_ENABLED` | `true` | Set `false` to always run Docling |
| `MARKDOWN_CACHE_S3_BUCKET` | `maintwizai` | S3 bucket for cache files |
| `MARKDOWN_CACHE_PREFIX` | `{DB_NAME}/markdown_cache` | S3 key prefix (auto-derived from `DB_NAME`) |

> **Tip:** The cache prefix is automatically namespaced by `DB_NAME`, so different tenants (databases) have isolated caches. Override `MARKDOWN_CACHE_PREFIX` only if you need a custom path.

---

## Setup & Installation

### Prerequisites

- Python **3.11+**
- PostgreSQL with `pgvector` extension enabled
- AWS credentials with access to:
  - **Amazon Bedrock** (Titan Embeddings v2)
  - **Amazon S3** (read/write on your bucket)
- OpenAI API key (for image captioning via GPT-4o-mini)

### Installation

```bash
# 1. Clone
git clone <repo_url>
cd document_intelligent/document_indexer

# 2. Create virtual environment (using uv — recommended)
uv venv
source .venv/bin/activate

# — or with pip —
python3 -m venv .venv
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env   # or create manually from the table above
```

### `.env` file (minimal)

```env
# AWS
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
AWS_S3_REGION=ap-south-1

# Database
DB_HOST=your-db-host
DB_PORT=5432
DB_NAME=your_database
DB_USERNAME=your_user
DB_PASSWORD=your_password

# Embedding
AWS_EMBEDDING_MODEL=amazon.titan-embed-text-v2:0
OPENAI_API_KEY=sk-...

# Markdown Cache (v2)
MARKDOWN_CACHE_ENABLED=true
MARKDOWN_CACHE_S3_BUCKET=your-s3-bucket
# MARKDOWN_CACHE_PREFIX is auto-set to "{DB_NAME}/markdown_cache"
```

---

## Running the Service

### Development

```bash
# From document_indexer/
PYTHONPATH=src uvicorn web.api:app --reload --port 8000
```

### Docker

```bash
docker build -t document-indexer .
docker run --env-file .env -p 8000:8000 document-indexer
```

### Docker Compose

```bash
# From the repo root
docker-compose -f docker-compose.dev.yml up --build indexer
```

### Health check

```bash
curl http://localhost:8000/health
# {"status":"ok","markdown_cache_enabled":true}
```

---

## Chunking Strategy

### Text Chunks — `RecursiveChunker` (chonkie)

1. Docling exports the full document to **Markdown**.
2. Markdown table blocks are stripped (handled separately).
3. **chonkie `RecursiveChunker`** with the `"markdown"` recipe splits the text into `CHUNK_MAX_TOKENS`-sized chunks while respecting Markdown structure (headings, paragraphs, code blocks).
4. Each chunk is assigned a `section_id` (SHA-256 of the nearest heading).
5. Consecutive chunks within the same section are grouped into **parent chunks** (up to 1024 tokens) for small-to-big retrieval — each child chunk stores `parent_id` and `parent_text`.

### Table Chunks — `TableChunker` (chonkie)

1. Each `TableItem` from Docling is exported to a GitHub-flavored Markdown table via `tabulate`.
2. **chonkie `TableChunker`** splits large tables by **10 rows per chunk**, preserving column headers in every chunk.
3. The first chunk of each table also stores the full raw JSON (`json_data`) for structured queries.

### Image Chunks

1. Docling identifies `PictureItem` elements.
2. GPT-4o-mini generates a natural-language caption.
3. The caption is embedded and stored alongside the S3 path of the image.

---

## S3 Layout

```
{MARKDOWN_CACHE_S3_BUCKET}/
└── {DB_NAME}/
    ├── processed_pdfs/          # Original uploaded PDFs
    │   └── manual.pdf
    │
    └── markdown_cache/          # ★ NEW: Docling conversion cache
        ├── {doc_id}.md          # Full Markdown export
        └── {doc_id}.json        # Pre-chunked metadata (no embeddings)
```

**Example** (`DB_NAME=apollo`, `MARKDOWN_CACHE_S3_BUCKET=maintwizai`):
```
maintwizai/
└── apollo/
    ├── processed_pdfs/iRAM Manual HF.pdf
    └── markdown_cache/
        ├── a3f7b2c1d4e9...abcd.md
        └── a3f7b2c1d4e9...abcd.json
```

> **Cache files are never automatically deleted** when you remove a document from the vector DB. Use `DELETE /index/{doc_id}/full` or `GET /cache/{doc_id}` + manual S3 cleanup if needed.

---

## Delete & Re-index Flows

### Scenario 1: Clear index, re-index later (cheap)

```bash
# 1. Delete from vector DB only (keep Markdown cache)
curl -X DELETE http://localhost:8000/index/{doc_id}

# 2. (later) Re-index from cache — no Docling, embed-only
curl -X POST "http://localhost:8000/reindex/{doc_id}?db_name=apollo&doc_name=manual.pdf"
```

### Scenario 2: Full document removal

```bash
# Removes from vector DB AND S3 cache
curl -X DELETE http://localhost:8000/index/{doc_id}/full
```

### Scenario 3: Switch embedding models

```bash
# 1. Delete vector DB entries (keep cache)
curl -X DELETE http://localhost:8000/index/{doc_id}

# 2. Update AWS_EMBEDDING_MODEL in .env, restart service

# 3. Re-index all docs from cache
for doc_id in $(cat doc_ids.txt); do
  curl -X POST http://localhost:8000/reindex/$doc_id
done
```

### Cache lifecycle summary

| Action | Vector DB | S3 Markdown Cache |
|---|---|---|
| `POST /index` (first time) | ✅ Populated | ✅ Created |
| `POST /index` (same PDF again) | ✅ Re-populated | ✅ Already exists (no write) |
| `DELETE /index/{doc_id}` | 🗑️ Deleted | ✅ **Retained** |
| `POST /reindex/{doc_id}` | ✅ Re-populated | ✅ Unchanged |
| `DELETE /index/{doc_id}/full` | 🗑️ Deleted | 🗑️ Deleted |

---

## Testing

```bash
# Run all tests
PYTHONPATH=src pytest tests/ -v

# Unit tests only
PYTHONPATH=src pytest tests/test_unit.py -v

# Table chunker tests
PYTHONPATH=src pytest tests/test_table_chunker.py -v

# Integration tests (requires DB + AWS)
PYTHONPATH=src pytest tests/test_integration.py -v
```

---

## Changelog

### v2.0.0 — Markdown Cache Layer (April 2026)

**New**
- `src/services/ingestion/markdown_cache.py` — S3-backed cache with `save`, `load`, `delete`, and `exists` functions
- `src/web/api.py` — Full FastAPI layer with 5 endpoints: `/index`, `/index/{doc_id}` (DELETE), `/reindex/{doc_id}`, `/index/{doc_id}/full` (DELETE), `/cache/{doc_id}`
- `manager.py` — `delete_doc_from_postgres()` removes all chunk rows for a `doc_id` across all tables
- `config/settings.py` — `MARKDOWN_CACHE_ENABLED`, `MARKDOWN_CACHE_S3_BUCKET`, `MARKDOWN_CACHE_PREFIX` settings

**Changed**
- `parser_standard.py`:
  - `markdown_chunker()` now accepts a raw `markdown_text: str` instead of a Docling doc object
  - `process_local_pdf()` checks S3 cache before invoking Docling
  - `process_docling_result()` builds and saves cache metadata alongside page_data
  - New `_embed_from_cache()` function for cache-hit re-indexing path

### v1.2.0 — Table Chunking (March 2026)

- Replaced naive table truncation with **chonkie `TableChunker`** (10-row chunks with preserved headers)
- Separated chunk tables: `text_chunks`, `table_chunks`, `image_chunks`, `pdf_sections`

### v1.1.0 — Hierarchical Chunking (March 2026)

- Added parent-child chunk enrichment (`parent_id` / `parent_text`) for small-to-big retrieval
- Replaced `HybridChunker` with `RecursiveChunker` using the markdown recipe

### v1.0.0 — Initial Release (March 2026)

- Docling-based PDF ingestion pipeline
- Amazon Bedrock Titan v2 embeddings
- pgvector storage with section-level embeddings
