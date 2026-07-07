"""
api.py — Document Indexer FastAPI
-----------------------------------
Exposes endpoints to:
  - Index a PDF
  - Delete a document from the vector database
  - Health check
"""

import os
import tempfile
import hashlib
from typing import Optional

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, BackgroundTasks
from fastapi.responses import JSONResponse

from config.log import get_logger
from config.settings import DB_NAME
from services.ingestion.parser_standard import process_local_pdf
from services.ingestion.manager import (
    save_pdf_to_postgres,
    delete_doc_from_postgres,
)
from services.llm.s3_utils import s3client

logger = get_logger(__name__)
app = FastAPI(title="Document Indexer API", version="1.0.0")

s3 = s3client()


# ------------------------------------------------------------------ #
#  Helpers                                                            #
# ------------------------------------------------------------------ #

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
    return {"status": "ok"}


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

    return JSONResponse(
        status_code=202,
        content={
            "message": "Indexing started in background.",
            "doc_id": doc_id,
            "doc_name": doc_name,
        },
    )


# ── Delete ─────────────────────────────────────────────────────────

@app.delete(
    "/index/{doc_id}",
    tags=["Indexing"],
    summary="Delete document from vector DB",
)
async def delete_index(
    doc_id: str,
    db_name: Optional[str] = None,
):
    """
    Remove all vector embeddings for `doc_id` from the database.
    """
    resolved_db = _resolve_db(db_name)
    try:
        rows_deleted = await delete_doc_from_postgres(doc_id, resolved_db)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB delete failed: {e}")

    return {
        "doc_id": doc_id,
        "rows_deleted": rows_deleted,
        "message": "Vector DB entries removed successfully.",
    }
