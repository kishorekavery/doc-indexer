"""
markdown_cache.py
-----------------
S3-backed cache for Docling-converted Markdown and extracted table/image
metadata. After the first (expensive) Docling conversion, the results are
stored in S3 so that subsequent re-indexing can skip Docling entirely.

Cache layout in S3
------------------
{prefix}/{doc_id}.md       — full markdown export (text + markdown tables)
{prefix}/{doc_id}.json     — structured chunk metadata without embeddings
                             (tables as JSON, image captions, section map)

The cache is intentionally NOT deleted when a document is removed from the
vector database, so re-indexing is always cheap (embed-only, no Docling).
A separate `delete_markdown_cache()` call is needed to purge it.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ #
#  S3 key helpers                                                     #
# ------------------------------------------------------------------ #

def _md_key(prefix: str, doc_id: str) -> str:
    return f"{prefix.rstrip('/')}/{doc_id}.md"


def _json_key(prefix: str, doc_id: str) -> str:
    return f"{prefix.rstrip('/')}/{doc_id}.json"


# ------------------------------------------------------------------ #
#  Save                                                               #
# ------------------------------------------------------------------ #

def save_markdown_cache(
    s3_client,
    doc_id: str,
    markdown_text: str,
    chunk_metadata: Dict[str, Any],
    s3_bucket: str,
    cache_prefix: str,
) -> None:
    """
    Persist the Markdown text and structured chunk metadata to S3.

    Parameters
    ----------
    s3_client      : boto3 S3 client
    doc_id         : deterministic document identifier (SHA-256 of file content)
    markdown_text  : full markdown string exported by Docling
    chunk_metadata : dict of pre-chunked data WITHOUT embeddings, keyed same as
                     process_docling_result's page_data but embedding=None.
                     This lets re-index skip Docling AND re-use the chunked structure.
    s3_bucket      : S3 bucket name
    cache_prefix   : S3 key prefix, e.g. "apollo/markdown_cache"
    """
    try:
        # 1. Upload Markdown
        s3_client.put_object(
            Bucket=s3_bucket,
            Key=_md_key(cache_prefix, doc_id),
            Body=markdown_text.encode("utf-8"),
            ContentType="text/markdown",
        )
        logger.info("Markdown cache saved: s3://%s/%s", s3_bucket, _md_key(cache_prefix, doc_id))

        # 2. Upload structured chunk metadata (JSON, no embeddings)
        s3_client.put_object(
            Bucket=s3_bucket,
            Key=_json_key(cache_prefix, doc_id),
            Body=json.dumps(chunk_metadata, ensure_ascii=False).encode("utf-8"),
            ContentType="application/json",
        )
        logger.info("Chunk metadata cache saved: s3://%s/%s", s3_bucket, _json_key(cache_prefix, doc_id))

    except ClientError as e:
        logger.error("Failed to save markdown cache for doc_id=%s: %s", doc_id, e, exc_info=True)
        raise


# ------------------------------------------------------------------ #
#  Load                                                               #
# ------------------------------------------------------------------ #

def load_markdown_cache(
    s3_client,
    doc_id: str,
    s3_bucket: str,
    cache_prefix: str,
) -> Optional[Dict[str, Any]]:
    """
    Try to load a previously cached markdown + chunk metadata from S3.

    Returns
    -------
    dict with keys:
        "markdown"       : str  — raw markdown text
        "chunk_metadata" : dict — pre-chunked data without embeddings
    Returns None if no cache exists for this doc_id.
    """
    md_key   = _md_key(cache_prefix, doc_id)
    json_key = _json_key(cache_prefix, doc_id)

    try:
        md_response = s3_client.get_object(Bucket=s3_bucket, Key=md_key)
        markdown_text = md_response["Body"].read().decode("utf-8")
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            logger.info("No markdown cache found for doc_id=%s (cache miss).", doc_id)
            return None
        logger.error("Error loading markdown cache for doc_id=%s: %s", doc_id, e, exc_info=True)
        return None

    try:
        json_response = s3_client.get_object(Bucket=s3_bucket, Key=json_key)
        chunk_metadata = json.loads(json_response["Body"].read().decode("utf-8"))
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            # Markdown exists but no JSON — partial cache, treat as miss
            logger.warning(
                "Partial cache (no JSON) for doc_id=%s. Treating as cache miss.", doc_id
            )
            return None
        logger.error("Error loading chunk JSON cache for doc_id=%s: %s", doc_id, e, exc_info=True)
        return None

    logger.info("Markdown cache HIT for doc_id=%s", doc_id)
    return {
        "markdown": markdown_text,
        "chunk_metadata": chunk_metadata,
    }


# ------------------------------------------------------------------ #
#  Delete (cache only)                                                #
# ------------------------------------------------------------------ #

def delete_markdown_cache(
    s3_client,
    doc_id: str,
    s3_bucket: str,
    cache_prefix: str,
) -> None:
    """
    Remove both the .md and .json cache files for a document.
    This is intentionally separate from vector DB deletion so the
    cache can be retained for cheap re-indexing.
    """
    keys_deleted = 0
    for key in (_md_key(cache_prefix, doc_id), _json_key(cache_prefix, doc_id)):
        try:
            s3_client.delete_object(Bucket=s3_bucket, Key=key)
            logger.info("Deleted cache object: s3://%s/%s", s3_bucket, key)
            keys_deleted += 1
        except ClientError as e:
            logger.warning(
                "Could not delete cache object s3://%s/%s: %s", s3_bucket, key, e
            )

    if keys_deleted == 0:
        logger.info("No cache objects found to delete for doc_id=%s.", doc_id)


# ------------------------------------------------------------------ #
#  Cache existence check                                              #
# ------------------------------------------------------------------ #

def markdown_cache_exists(
    s3_client,
    doc_id: str,
    s3_bucket: str,
    cache_prefix: str,
) -> bool:
    """Quick HEAD check — avoids downloading the full file."""
    try:
        s3_client.head_object(Bucket=s3_bucket, Key=_md_key(cache_prefix, doc_id))
        return True
    except ClientError:
        return False
