"""
api.py — Document Indexer FastAPI
-----------------------------------
Exposes endpoints to:
  - Index a PDF (with automatic Markdown cache check)
  - Delete vector DB entries only (keep Markdown cache for cheap re-index)
  - Re-index a document from its Markdown cache (no Docling)
  - Full delete (vector DB + Markdown cache)
  - Health check
"""

import os
import tempfile
import hashlib
from typing import Optional

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from config.log import get_logger
from config.settings import (
    DB_NAME,
    MARKDOWN_CACHE_ENABLED,
    MARKDOWN_CACHE_S3_BUCKET,
    MARKDOWN_CACHE_PREFIX,
)
from services.ingestion.parser_standard import process_local_pdf, _embed_from_cache
from services.ingestion.manager import (
    save_pdf_to_postgres,
    delete_doc_from_postgres,
)
from services.ingestion.markdown_cache import (
    load_markdown_cache,
    delete_markdown_cache,
    markdown_cache_exists,
)
from services.llm.s3_utils import s3client

logger = get_logger(__name__)
app = FastAPI(title="Document Indexer API", version="1.0.0")

s3 = s3client()


# ------------------------------------------------------------------ #
#  Helpers                                                            #
# ------------------------------------------------------------------ #

def _resolve_cache_location(db_name: Optional[str]):
    """Return (bucket, prefix) for the markdown cache given a db/tenant name."""
    bucket = MARKDOWN_CACHE_S3_BUCKET
    prefix = f"{db_name}/markdown_cache" if db_name else MARKDOWN_CACHE_PREFIX
    return bucket, prefix


def _resolve_db(db_name: Optional[str]) -> str:
    return db_name or DB_NAME or "default"


# ------------------------------------------------------------------ #
#  Background task: index and save                                    #
# ------------------------------------------------------------------ #

async def _run_index(local_pdf_path: str, doc_name: str, s3_bucket: str, s3_prefix: str, db_name: str):
    try:
        page_data = process_local_pdf(
            local_pdf_path=local_pdf_path,
            s3_bucket=s3_bucket,
            s3_output_prefix=s3_prefix,
            doc_name=doc_name,
            db_name=db_name,
        )
        if not page_data:
            logger.warning("No chunks produced for %s — nothing saved.", doc_name)
            return
        await save_pdf_to_postgres(page_data, db_name)
        logger.info("Indexing complete for %s (%d chunks).", doc_name, len(page_data))
    except Exception as e:
        logger.error("Indexing failed for %s: %s", doc_name, e, exc_info=True)
    finally:
        # Clean up temp file
        try:
            os.remove(local_pdf_path)
        except OSError:
            pass


# ------------------------------------------------------------------ #
#  Endpoints                                                          #
# ------------------------------------------------------------------ #

@app.get("/health", tags=["System"])
async def health():
    """Liveness / readiness probe."""
    return {"status": "ok", "markdown_cache_enabled": MARKDOWN_CACHE_ENABLED}


# ── Index ──────────────────────────────────────────────────────────

@app.post("/index", tags=["Indexing"], summary="Upload and index a PDF")
async def index_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="PDF file to index"),
    db_name: Optional[str] = Form(None, description="Tenant / database name (defaults to DB_NAME env)"),
    s3_bucket: str = Form("maintwizai", description="S3 bucket for raw file storage"),
    s3_prefix: str = Form("processed_pdfs", description="S3 key prefix for raw files"),
):
    """
    Upload a PDF and index it into the vector database.

    - On **first upload**: Docling converts the PDF → Markdown → chunks → embeddings.
      The Markdown and chunk metadata are cached in S3.
    - On **subsequent uploads of the same file**: the S3 Markdown cache is used directly,
      skipping the expensive Docling computation.
    """
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    resolved_db = _resolve_db(db_name)

    # Save upload to a temp file so process_local_pdf can hash + read it
    suffix = f"_{file.filename}"
    content: bytes = await file.read()
    with tempfile.NamedTemporaryFile(mode="wb", delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    doc_name = file.filename
    background_tasks.add_task(_run_index, tmp_path, doc_name, s3_bucket, s3_prefix, resolved_db)

    # Compute doc_id so we can tell the caller immediately
    doc_id = hashlib.sha256(content).hexdigest()
    cache_bucket, cache_prefix = _resolve_cache_location(resolved_db)
    cache_hit = MARKDOWN_CACHE_ENABLED and markdown_cache_exists(s3, doc_id, cache_bucket, cache_prefix)

    return JSONResponse(
        status_code=202,
        content={
            "message": "Indexing started in background.",
            "doc_id": doc_id,
            "doc_name": doc_name,
            "cache_hit": cache_hit,
            "note": "Re-embedding from cache (no Docling)." if cache_hit else "Running full Docling conversion.",
        },
    )


# ── Delete (vector DB only — keep Markdown cache) ─────────────────

@app.delete(
    "/index/{doc_id}",
    tags=["Indexing"],
    summary="Delete vector DB entries, keep Markdown cache",
)
async def delete_index(
    doc_id: str,
    db_name: Optional[str] = None,
):
    """
    Remove all vector embeddings for `doc_id` from the database.

    The **Markdown cache in S3 is kept intact** — you can call
    `POST /reindex/{doc_id}` later to re-embed without re-running Docling.
    """
    resolved_db = _resolve_db(db_name)
    try:
        rows_deleted = await delete_doc_from_postgres(doc_id, resolved_db)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB delete failed: {e}")

    cache_bucket, cache_prefix = _resolve_cache_location(resolved_db)
    cache_present = MARKDOWN_CACHE_ENABLED and markdown_cache_exists(s3, doc_id, cache_bucket, cache_prefix)

    return {
        "doc_id": doc_id,
        "rows_deleted": rows_deleted,
        "markdown_cache_retained": cache_present,
        "message": (
            "Vector DB entries removed. Markdown cache is still available — "
            "call POST /reindex/{doc_id} to re-index cheaply."
            if cache_present
            else "Vector DB entries removed. No Markdown cache found."
        ),
    }


# ── Re-index from cache (no Docling) ──────────────────────────────

@app.post(
    "/reindex/{doc_id}",
    tags=["Indexing"],
    summary="Re-index from Markdown cache (no Docling)",
)
async def reindex_from_cache(
    doc_id: str,
    background_tasks: BackgroundTasks,
    doc_name: Optional[str] = None,
    db_name: Optional[str] = None,
):
    """
    Re-embed and re-insert a previously indexed document using the **Markdown
    cache** stored in S3 — no Docling conversion is needed.

    This is the fast path for scenarios like:
    - Switching embedding models
    - Clearing the vector DB and re-populating
    - Testing chunking changes without re-processing PDFs
    """
    resolved_db = _resolve_db(db_name)
    cache_bucket, cache_prefix = _resolve_cache_location(resolved_db)

    if not MARKDOWN_CACHE_ENABLED:
        raise HTTPException(status_code=400, detail="MARKDOWN_CACHE_ENABLED is false. Cannot reindex from cache.")

    cached = load_markdown_cache(s3, doc_id, cache_bucket, cache_prefix)
    if cached is None:
        raise HTTPException(
            status_code=404,
            detail=f"No Markdown cache found for doc_id={doc_id}. Run a full index first.",
        )

    resolved_name = doc_name or f"doc_{doc_id[:8]}"

    async def _do_reindex():
        try:
            page_data = _embed_from_cache(cached["chunk_metadata"], doc_id, resolved_name)
            if not page_data:
                logger.warning("Re-index produced 0 chunks for doc_id=%s.", doc_id)
                return
            await save_pdf_to_postgres(page_data, resolved_db)
            logger.info("Re-index complete for doc_id=%s (%d chunks).", doc_id, len(page_data))
        except Exception as e:
            logger.error("Re-index failed for doc_id=%s: %s", doc_id, e, exc_info=True)

    background_tasks.add_task(_do_reindex)

    return JSONResponse(
        status_code=202,
        content={
            "message": "Re-indexing from cache started in background.",
            "doc_id": doc_id,
            "chunks_available": len(cached["chunk_metadata"]),
        },
    )


# ── Full delete (vector DB + Markdown cache) ───────────────────────

@app.delete(
    "/index/{doc_id}/full",
    tags=["Indexing"],
    summary="Full delete: vector DB + Markdown cache",
)
async def full_delete(
    doc_id: str,
    db_name: Optional[str] = None,
):
    """
    Permanently remove a document from both:
    1. The **pgvector database** (all chunk tables)
    2. The **S3 Markdown cache** (.md and .json files)

    After this, re-indexing the same PDF will require a full Docling conversion.
    """
    resolved_db = _resolve_db(db_name)
    cache_bucket, cache_prefix = _resolve_cache_location(resolved_db)

    # 1. Delete from vector DB
    try:
        rows_deleted = await delete_doc_from_postgres(doc_id, resolved_db)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB delete failed: {e}")

    # 2. Delete Markdown cache
    cache_deleted = False
    if MARKDOWN_CACHE_ENABLED:
        try:
            delete_markdown_cache(s3, doc_id, cache_bucket, cache_prefix)
            cache_deleted = True
        except Exception as e:
            logger.warning("Failed to delete markdown cache for doc_id=%s: %s", doc_id, e)

    return {
        "doc_id": doc_id,
        "rows_deleted": rows_deleted,
        "markdown_cache_deleted": cache_deleted,
        "message": "Document fully removed from vector DB and Markdown cache.",
    }


# ── Cache status ───────────────────────────────────────────────────

@app.get(
    "/cache/{doc_id}",
    tags=["Cache"],
    summary="Check if a Markdown cache exists for a document",
)
async def cache_status(doc_id: str, db_name: Optional[str] = None):
    """
    Quick check whether a Markdown cache exists in S3 for the given doc_id.
    Useful before deciding whether to call /reindex or /index.
    """
    resolved_db = _resolve_db(db_name)
    cache_bucket, cache_prefix = _resolve_cache_location(resolved_db)

    if not MARKDOWN_CACHE_ENABLED:
        return {"doc_id": doc_id, "cache_enabled": False, "cache_exists": False}

    exists = markdown_cache_exists(s3, doc_id, cache_bucket, cache_prefix)
    return {
        "doc_id": doc_id,
        "cache_enabled": True,
        "cache_exists": exists,
        "s3_location": f"s3://{cache_bucket}/{cache_prefix}/{doc_id}.md" if exists else None,
    }
