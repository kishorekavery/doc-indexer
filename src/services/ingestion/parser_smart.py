# # parser_smart.py (only showing the patched parts)

# from config.settings import LLAMA_MINI_MODEL
# import os
# import uuid
# import hashlib
# import fitz
# from typing import Dict

# from config.log import get_logger
# from services.ingestion.parser_standard import process_local_pdf  # now accepts doc_id + chunk options

# from services.llm.llm_service import LLMService
# from services.llm.utils import s3client
# from services.llm.prompts import (
#     DENSE_PAGE_CHECK_PROMPT,
#     DENSE_PAGE_EXTRACTION_PROMPT,
#     parse_llm_json
# )
# from config.settings import LLAMA_MINI_MODEL

# llm = LLMService()
# logger = get_logger(__name__)
# s3 = s3client()

# def embed_with_cache(text: str, cache: Dict[str, list]):
#     key = hashlib.sha256(text.encode()).hexdigest()
#     if key in cache:
#         return cache[key]
#     embedding = llm.bedrock_embedding(text)
#     cache[key] = embedding
#     return embedding

# def upload_page_image(local_path, bucket, prefix, doc_id, page_num):
#     key = f"{prefix}/{doc_id}/pages/page_{page_num}.png"
#     s3.upload_file(local_path, bucket, key)
#     return f"s3://{bucket}/{key}"

# def heuristic_dense_check(page):
#     drawings = page.get_drawings()
#     text_blocks = page.get_text("blocks")
#     return len(drawings) > 30 or len(text_blocks) < 5

# def check_page_complexity(image_path):
#     try:
#         response = llm.bedrock_invoke(DENSE_PAGE_CHECK_PROMPT, image_path)
#         parsed = parse_llm_json(response)
#         return parsed.is_diagram and parsed.confidence >= 0.4
#     except Exception:
#         logger.error("Dense page check failed", exc_info=True)
#         return False

# def extract_dense_page_text(image_path):
#     return llm.bedrock_invoke(DENSE_PAGE_EXTRACTION_PROMPT, image_path)

# def process_dense_page(page_num, image_path, doc_id, doc_name, s3_bucket, s3_prefix, embedding_cache):
#     extracted_text = extract_dense_page_text(image_path)
#     if not extracted_text:
#         return {}

#     # reuse standard chunking by calling process_local_pdf? (not needed)
#     # here we keep your existing approach but normalize record schema
#     # If you want same chunking: import chunk_text from parser_standard and use it.
#     from services.ingestion.parser_standard import chunk_text  # uses DEFINE BLOCK
#     chunks = chunk_text(page_num, extracted_text, strategy="markdown_headers", absolute_min_words=50, overlap_words=70)

#     # image_s3_path = upload_page_image(image_path, s3_bucket, s3_prefix, doc_id, page_num)

#     page_data = {}
#     for i, chunk in enumerate(chunks, 1):
#         text = chunk["text"]
#         embedding = embed_with_cache(text, embedding_cache)
#         key = f"{page_num}_{i}"
#         page_data[key] = {
#             "doc_id": doc_id,
#             "doc_name": doc_name,
#             "page_number": page_num,
#             "chunk_number": i,
#             "text": text,
#             "image_path": [],   # keep list shape like standard
#             "embedding": embedding,
#             "page_type": "dense",
#         }
#     return page_data

# def smart_parse_s3(
#     s3_bucket,
#     s3_pdf_key,
#     s3_output_prefix,
#     temp_output_folder="/tmp/smart_docling",
#     progress_callback=None,
#     *,
#     chunk_strategy: str = "markdown_headers",      # expose so you can tweak later
#     chunk_kwargs: dict | None = None,
# ):
#     from services.ingestion.parser_standard import get_docling_document, process_docling_result, chunk_text
    
#     os.makedirs(temp_output_folder, exist_ok=True)
#     doc_name = os.path.basename(s3_pdf_key)
#     local_pdf_path = os.path.join(temp_output_folder, doc_name)

#     doc_id = str(uuid.uuid4())  # ONE doc id for whole PDF
#     aggregated_data = {}
#     embedding_cache = {}
#     if chunk_kwargs is None:
#         chunk_kwargs = {}

#     def report(page_idx, total, msg):
#         if progress_callback:
#             progress_callback(int((page_idx / total) * 100), msg)

#     # 1. Download PDF
#     report(0, 100, "Downloading PDF...")
#     with open(local_pdf_path, "wb") as f:
#         s3.download_fileobj(s3_bucket, s3_pdf_key, f)

#     # 2. Local Parsing (Docling) - Full Document
#     report(10, 100, "Running Local Parsing (Docling)...")
#     try:
#         doc = get_docling_document(local_pdf_path)
#         # Process standard results (Text + Tables)
#         # This gives us the baseline for ALL pages and separate tables
#         standard_data = process_docling_result(
#             doc, doc_name, doc_id, s3_bucket, s3_output_prefix, chunk_strategy, chunk_kwargs
#         )
#         aggregated_data.update(standard_data)
#         logger.info(f"Local parsing complete. Extracted {len(standard_data)} chunks/tables.")
#     except Exception as e:
#         logger.error(f"Docling failed: {e}", exc_info=True)
#         # Fallback? If Docling fails completely, we might need to rely purely on fitz/LLM loop.
#         # For now, assume it works or we proceed with empty standard_data
#         standard_data = {}

#     # 3. Dense Page Analysis & Override
#     report(30, 100, "Analyzing Pages for Dense Content...")
#     pdf_doc = fitz.open(local_pdf_path)
#     total_pages = len(pdf_doc)

#     for i in range(total_pages):
#         page_num = i + 1
#         page = pdf_doc.load_page(i)

#         # Generate Image for Analysis/Upload
#         pix = page.get_pixmap(dpi=150)
#         img_path = os.path.join(temp_output_folder, f"{doc_name}_{page_num}.png")
#         pix.save(img_path)

#         # Upload Image (needed for both standard image ref and dense analysis)
#         image_s3_path = upload_page_image(img_path, s3_bucket, s3_output_prefix, doc_id, page_num)

#         # Update standard data with image path (since process_docling_result didn't handle images)
#         for key, val in aggregated_data.items():
#             if val.get("page_number") == page_num and val.get("page_type") == "standard":
#                 val["image_path"] = [image_s3_path]

#         # Check Density
#         report(page_num, total_pages, f"Checking dense content page {page_num}")
#         is_dense = heuristic_dense_check(page)
#         if not is_dense:
#             is_dense = check_page_complexity(img_path)

#         if is_dense:
#             logger.info(f"Page {page_num} detected as DENSE. Running LLM extraction...")
#             report(page_num, total_pages, f"LLM Parsing Page {page_num}...")
            
#             # Run LLM Extraction
#             extracted_text = extract_dense_page_text(img_path)
            
#             if extracted_text:
#                 # Chunk the LLM text
#                 chunks = chunk_text(page_num, extracted_text, strategy=chunk_strategy, **chunk_kwargs)
                
#                 # Remove STANDARD chunks for this page (keep Tables, replace Text)
#                 # We want to keep "page_type": "table" but remove "page_type": "standard" for this page
#                 keys_to_remove = [
#                     k for k, v in aggregated_data.items() 
#                     if v.get("page_number") == page_num and v.get("page_type") == "standard"
#                 ]
#                 for k in keys_to_remove:
#                     del aggregated_data[k]
                
#                 # Insert LLM Chunks
#                 for j, chunk in enumerate(chunks, 1):
#                     emb = embed_with_cache(chunk["text"], embedding_cache)
#                     key = f"{page_num}_dense_{j}"
#                     aggregated_data[key] = {
#                         "doc_id": doc_id,
#                         "doc_name": doc_name,
#                         "page_number": page_num,
#                         "chunk_number": 2000 + j, # Offset for dense chunks
#                         "text": chunk["text"],
#                         "image_path": [image_s3_path],
#                         "embedding": emb,
#                         "page_type": "dense",
#                     }
#             else:
#                 logger.warning(f"LLM extraction returned empty for dense page {page_num}")

#         try:
#             os.remove(img_path)
#         except OSError:
#             pass

#     pdf_doc.close()
    
#     report(total_pages, total_pages, "PDF ingestion completed")
#     return aggregated_data


# parser_smart.py

# =========================
# Standard Library Imports
# =========================
import os
import uuid
import hashlib
from typing import Dict, Optional
import fitz  # PyMuPDF

from config.settings import LLAMA_MINI_MODEL
from config.log import get_logger

from services.llm.llm_service import LLMService
from services.llm.s3_utils import s3client

from services.llm.prompt_factory import(
    DENSE_PAGE_CHECK_PROMPT,
    DENSE_PAGE_EXTRACTION_PROMPT,
    parse_llm_json,
)

from services.ingestion.parser_standard import (
    get_docling_document,
    process_docling_result,
    chunk_text,
)

# =========================
# Globals / Singletons
# =========================
logger = get_logger(__name__)
llm = LLMService()
s3 = s3client()


# ============================================================
# Embedding Utilities
# ============================================================
def embed_with_cache(text: str, cache: Dict[str, list]) -> list:
    """
    Generate embeddings with SHA256 cache to avoid recomputation.
    """
    key = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if key in cache:
        return cache[key]

    embedding = llm.bedrock_embedding(text)
    cache[key] = embedding
    return embedding


# ============================================================
# S3 Utilities
# ============================================================
def upload_page_image(
    local_path: str,
    bucket: str,
    prefix: str,
    doc_id: str,
    page_num: int,
) -> str:
    """
    Upload page image to S3 and return s3:// URI
    """
    key = f"{prefix}/{doc_id}/pages/page_{page_num}.png"
    s3.upload_file(local_path, bucket, key)
    return f"s3://{bucket}/{key}"


# ============================================================
# Dense Page Detection
# ============================================================
def heuristic_dense_check(page: fitz.Page) -> bool:
    """
    Fast heuristic for detecting diagram-heavy or low-text pages.
    """
    drawings = page.get_drawings()
    text_blocks = page.get_text("blocks")
    return len(drawings) > 30 or len(text_blocks) < 5


def check_page_complexity(image_path: str) -> bool:
    """
    Vision LLM based dense-page check.
    """
    try:
        response = llm.bedrock_invoke(DENSE_PAGE_CHECK_PROMPT, image_path)
        parsed = parse_llm_json(response)
        return bool(parsed.is_diagram and parsed.confidence >= 0.4)
    except Exception:
        logger.error("Dense page LLM check failed", exc_info=True)
        return False


# ============================================================
# Dense Page Extraction
# ============================================================
def extract_dense_page_text(image_path: str) -> Optional[str]:
    """
    Extract text from dense/diagram-heavy page using LLM.
    """
    try:
        return llm.bedrock_invoke(DENSE_PAGE_EXTRACTION_PROMPT, image_path)
    except Exception:
        logger.error("Dense page extraction failed", exc_info=True)
        return None


# ============================================================
# Dense Page Processor
# ============================================================
def process_dense_page(
    *,
    page_num: int,
    image_path: str,
    image_s3_path: str,
    doc_id: str,
    doc_name: str,
    embedding_cache: Dict[str, list],
    chunk_strategy: str,
    chunk_kwargs: dict,
) -> Dict[str, dict]:
    """
    Run LLM extraction → chunk → embed → normalize schema.
    """
    extracted_text = extract_dense_page_text(image_path)
    if not extracted_text:
        return {}

    chunks = chunk_text(
        page_num,
        extracted_text,
        strategy=chunk_strategy,
        **chunk_kwargs,
    )

    dense_data = {}
    for idx, chunk in enumerate(chunks, 1):
        embedding = embed_with_cache(chunk["text"], embedding_cache)
        key = f"{page_num}_dense_{idx}"

        dense_data[key] = {
            "doc_id": doc_id,
            "doc_name": doc_name,
            "page_number": page_num,
            "chunk_number": 2000 + idx,  # offset to avoid collision
            "text": chunk["text"],
            "image_path": [image_s3_path],
            "embedding": embedding,
            "page_type": "dense",
        }

    return dense_data


# ============================================================
# Main Orchestrator
# ============================================================
def smart_parse_s3(
    s3_bucket: str,
    s3_pdf_key: str,
    s3_output_prefix: str,
    temp_output_folder: str = "/tmp/smart_docling",
    progress_callback=None,
    *,
    chunk_strategy: str = "markdown_headers",
    chunk_kwargs: Optional[dict] = None,
) -> Dict[str, dict]:
    """
    Hybrid PDF ingestion pipeline:
    - Docling for standard text + tables
    - Vision LLM for dense/diagram pages
    """

    os.makedirs(temp_output_folder, exist_ok=True)
    chunk_kwargs = chunk_kwargs or {}

    doc_name = os.path.basename(s3_pdf_key)
    local_pdf_path = os.path.join(temp_output_folder, doc_name)
    doc_id = str(uuid.uuid4())

    aggregated_data: Dict[str, dict] = {}
    embedding_cache: Dict[str, list] = {}

    def report(progress: int, message: str):
        if progress_callback:
            progress_callback(progress, message)

    # --------------------------------------------------------
    # Step 1: Download PDF
    # --------------------------------------------------------
    report(0, "Downloading PDF...")
    with open(local_pdf_path, "wb") as f:
        s3.download_fileobj(s3_bucket, s3_pdf_key, f)

    # --------------------------------------------------------
    # Step 2: Standard Parsing (Docling)
    # --------------------------------------------------------
    report(10, "Running Docling parsing...")
    try:
        doc = get_docling_document(local_pdf_path)
        standard_data = process_docling_result(
            doc=doc,
            doc_name=doc_name,
            doc_id=doc_id,
            s3_bucket=s3_bucket,
            s3_output_prefix=s3_output_prefix,
            chunk_strategy=chunk_strategy,
            chunk_kwargs=chunk_kwargs,
        )
        aggregated_data.update(standard_data)
        logger.info("Docling parsing completed successfully")
    except Exception:
        logger.error("Docling parsing failed", exc_info=True)

    # --------------------------------------------------------
    # Step 3: Page-wise Dense Processing
    # --------------------------------------------------------
    report(30, "Analyzing pages for dense content...")
    pdf_doc = fitz.open(local_pdf_path)
    total_pages = len(pdf_doc)

    for i in range(total_pages):
        page_num = i + 1
        page = pdf_doc.load_page(i)

        # Render page image
        pix = page.get_pixmap(dpi=150)
        img_path = os.path.join(
            temp_output_folder, f"{doc_name}_page_{page_num}.png"
        )
        pix.save(img_path)

        # Upload page image
        image_s3_path = upload_page_image(
            img_path,
            s3_bucket,
            s3_output_prefix,
            doc_id,
            page_num,
        )

        # Attach image to standard chunks
        for v in aggregated_data.values():
            if (
                v.get("page_number") == page_num
                and v.get("page_type") == "standard"
            ):
                v["image_path"] = [image_s3_path]

        # Dense detection
        report(
            int((page_num / total_pages) * 100),
            f"Checking page {page_num}/{total_pages}",
        )

        is_dense = heuristic_dense_check(page)
        # if not is_dense:
        #     is_dense = check_page_complexity(img_path)

        if is_dense:
            logger.info(f"Page {page_num} marked as DENSE")

            # Remove standard text chunks (keep tables)
            keys_to_remove = [
                k
                for k, v in aggregated_data.items()
                if v.get("page_number") == page_num
                and v.get("page_type") == "standard"
            ]
            for k in keys_to_remove:
                del aggregated_data[k]

            # Insert dense chunks
            dense_chunks = process_dense_page(
                page_num=page_num,
                image_path=img_path,
                image_s3_path=image_s3_path,
                doc_id=doc_id,
                doc_name=doc_name,
                embedding_cache=embedding_cache,
                chunk_strategy=chunk_strategy,
                chunk_kwargs=chunk_kwargs,
            )
            aggregated_data.update(dense_chunks)

        # Cleanup
        try:
            os.remove(img_path)
        except OSError:
            pass

    pdf_doc.close()
    report(100, "PDF ingestion completed")

    return aggregated_data
