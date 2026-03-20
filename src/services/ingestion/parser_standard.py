import os
import uuid
import hashlib
import re
import tempfile
import torch
import pandas as pd
from typing import Dict, Any, List, Optional
from tabulate import tabulate
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config.log import get_logger
from config.settings import OPENAI_API_KEY

from docling.chunking import HybridChunker
from transformers import AutoTokenizer
from docling_core.types.doc import PictureItem, TableItem, TextItem
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    PdfPipelineOptions,
    TableFormerMode,
    PictureDescriptionApiOptions,
)
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.chunking import HybridChunker
from transformers import AutoTokenizer

from services.llm.s3_utils import s3client
from services.llm.llm_service import LLMService

logger = get_logger(__name__)
s3 = s3client()
llm = LLMService()

# ----------------------------------------
# VLM Options for Picture Description
# ----------------------------------------
def get_picture_desc_options():
    try:
        if not OPENAI_API_KEY:
            logger.warning("OPENAI_API_KEY not found in settings, picture description will fail if enabled.")
    except Exception:
        pass

    return PictureDescriptionApiOptions(
        url="https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
        params={"model": "gpt-4o-mini"},
        prompt="Please describe the contents of this image in detail.",
        timeout=90
    )

# ----------------------------------------
# Semantic Chunking
# ----------------------------------------
def _clean_text(text: str) -> str:
    return text.strip()


def hybrid_chunker(doc) -> List[Dict[str, Any]]:
    """
    Groups text into semantic units (sections) using docling's HybridChunker.
    Returns a list of chunks, including header information as topic_keywords.
    """
    logger.info("Initializing HybridChunker...")
    
    # We load the tokenizer explicitly as recommended
    tokenizer = AutoTokenizer.from_pretrained("BAAI/bge-small-en-v1.5")
    chunker = HybridChunker(
        tokenizer=tokenizer,
        max_tokens=512,
        overlap_tokens=50,
        merge_peers=True,
    )
    
    chunks: List[Dict[str, Any]] = []
    chunk_iter = chunker.chunk(doc)
    
    for c in chunk_iter:
        text = c.text.strip()
        if not text:
            continue
            
        page_no = 1
        # Try extracting the page numbers from prov
        if hasattr(c, "meta") and getattr(c.meta, "doc_items", []):
            for item in c.meta.doc_items:
                if hasattr(item, "prov") and item.prov:
                    page_no = item.prov[0].page_no
                    break
                    
        # Extract headings for sections and keywords
        headings = getattr(c.meta, "headings", []) if hasattr(c, "meta") else []
        if headings:
            header_text = headings[-1]
            current_section_id = hashlib.sha256(header_text.encode("utf-8")).hexdigest()
            current_keywords = [header_text]
        else:
            current_section_id = "root"
            current_keywords = []
            
        chunks.append({
            "page_no": page_no,
            "text": text,
            "section_id": current_section_id,
            "topic_keywords": current_keywords
        })
        
    return chunks



# ----------------------------------------
# Document Processing
# ----------------------------------------
def get_docling_document(local_pdf_path: str):
    """
    Returns the Docling Document object for the given PDF path,
    configured with ACCURATE table extraction and VLM image descriptions.
    """
    pipeline_options = PdfPipelineOptions()

    # Table structure
    pipeline_options.do_table_structure = True
    pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
    pipeline_options.table_structure_options.do_cell_matching = False

    # Picture description
    pipeline_options.do_picture_description = True
    pipeline_options.picture_description_options = get_picture_desc_options()
    pipeline_options.enable_remote_services = True

    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
    )
    result = converter.convert(local_pdf_path)
    return result.document


def process_local_pdf(
    local_pdf_path: str,
    s3_bucket: str,
    s3_output_prefix: str,
    doc_name: Optional[str] = None
) -> Dict[str, Dict[str, Any]]:
    
    if doc_name is None:
        doc_name = os.path.basename(local_pdf_path)

    # Generate deterministic doc_id based on file content
    try:
        with open(local_pdf_path, 'rb') as f:
            file_hash = hashlib.sha256(f.read()).hexdigest()
        doc_id = file_hash
    except Exception as e:
        logger.warning(f"Could not hash {local_pdf_path}, falling back to UUID. Error: {e}")
        doc_id = str(uuid.uuid4())

    try:
        doc = get_docling_document(local_pdf_path)
        return process_docling_result(doc, doc_name, doc_id, s3_bucket, s3_output_prefix)
    except Exception as e:
        logger.error(f"Error in process_local_pdf: {e}", exc_info=True)
        return {}


def process_docling_result(
    doc,
    doc_name: str,
    doc_id: str,
    s3_bucket: str,
    s3_output_prefix: str,
) -> Dict[str, Dict[str, Any]]:
    
    page_data: Dict[str, Dict[str, Any]] = {}
    sections = {} # tracker for section summaries
    
    try:
        # First pass: parse text chunks using docling's HybridChunker (which also builds section info)
        text_chunks = hybrid_chunker(doc)
        
        for i, ch in enumerate(text_chunks, start=1):
            emb = llm.bedrock_embedding(ch["text"])
            
            # Record section index info
            sec_id = ch["section_id"]
            if sec_id not in sections:
                 sections[sec_id] = {
                     "text_summary": ch["text"][:1500], # Take first 1500 chars as section summary map
                     "topic_keywords": ch["topic_keywords"]
                 }

            page_data[f"text_{i}"] = {
                "doc_id": doc_id,
                "doc_name": doc_name,
                "page_number": ch["page_no"],
                "chunk_number": i,
                "text": ch["text"],
                "json_table": "",
                "image_path": [],
                "embedding": emb,
                "content_type": "text",
                "section_id": sec_id,
                "topic_keywords": ch["topic_keywords"]
            }

        # Second pass: Process Images and Tables specifically
        table_count = 0
        img_count = 0

        # Since Docling's iterate_items() parses in document order, we can track the "current section" 
        # based on headers to associate tables and images with the correct section context.
        current_section_id = "root"
        current_keywords = []

        for element, level in doc.iterate_items():
            
            # Update current section context if we hit a header
            if isinstance(element, TextItem) and element.label in ["title", "section_header", "page_header"]:
                current_keywords = [element.text.strip()]
                current_section_id = hashlib.sha256(element.text.strip().encode("utf-8")).hexdigest()

            prov = element.prov[0] if element.prov else None
            page_num = prov.page_no if prov else 0

            if isinstance(element, TableItem):
                table_count += 1
                try:
                    df = element.export_to_dataframe()
                    markdown_table = tabulate(df, headers='keys', tablefmt='github')
                    
                    emb_text = markdown_table
                    if len(emb_text) > 20000:
                        logger.warning(f"Truncating table {table_count} for embedding (size {len(emb_text)})")
                        emb_text = emb_text[:20000]
                        
                    emb = llm.bedrock_embedding(emb_text)
                    
                    page_data[f"table_{table_count}"] = {
                        "doc_id": doc_id,
                        "doc_name": doc_name,
                        "page_number": page_num,
                        "chunk_number": 1000 + table_count, 
                        "text": markdown_table,
                        "json_table": df.to_json(orient="records"),
                        "image_path": [], 
                        "embedding": emb,
                        "content_type": "table",
                        "section_id": current_section_id,
                        "topic_keywords": current_keywords
                    }
                except Exception as e:
                    logger.error(f"Failed to process table {table_count}: {e}")

            elif isinstance(element, PictureItem):
                img_count += 1
                try:
                    caption = element.caption_text(doc=doc)
                    if not caption:
                        caption = "Image with no description."
                        
                    emb_text = caption
                    if len(emb_text) > 20000:
                        logger.warning(f"Truncating image caption {img_count} for embedding (size {len(emb_text)})")
                        emb_text = emb_text[:20000]
                        
                    emb = llm.bedrock_embedding(emb_text)
                    
                    page_data[f"img_{img_count}"] = {
                        "doc_id": doc_id,
                        "doc_name": doc_name,
                        "page_number": page_num,
                        "chunk_number": 2000 + img_count, 
                        "text": caption,
                        "json_table": "",
                        "image_path": [], # Ideally we map S3 URI if uploaded, else empty
                        "embedding": emb,
                        "content_type": "dense",
                        "section_id": current_section_id,
                        "topic_keywords": current_keywords
                    }
                except Exception as e:
                     logger.error(f"Failed to process picture {img_count}: {e}")

        # 3. Add Section Embeddings
        # We inject special markers into page_data to be processed by manager.py
        for sec_id, data in sections.items():
            if sec_id != "root":
                emb = llm.bedrock_embedding(data["text_summary"])
                page_data[f"section_{sec_id}"] = {
                    "type": "section",
                    "doc_id": doc_id,
                    "section_id": sec_id,
                    "embedding": emb,
                    "metadata": {
                        "topic_keywords": data["topic_keywords"],
                        "summary": data["text_summary"][:500] 
                    }
                }

    except Exception as e:
        logger.error(f"Error in process_docling_result: {e}", exc_info=True)
        return {}

    return page_data

# ----------------------------------------
# TXT Handler
# ----------------------------------------
def txt_handler(s3_bucket, s3_key):
    file_name = os.path.basename(s3_key)

    doc_id = str(uuid.uuid4())
    with tempfile.TemporaryDirectory() as tmpdir:
        local_path = os.path.join(tmpdir, file_name)

        try:
            # FIX: Use `s3` instance, not `s3_client`
            s3.download_file(Bucket=s3_bucket, Key=s3_key, Filename=local_path)
        except Exception as e:
            raise RuntimeError(f"Failed to download {s3_key} from s3://{s3_bucket}: {e}")

        with open(local_path, "r", encoding="utf-8") as f:
            content = f.read().strip()

        # Split text into chunks on double newlines
        chunks = re.split(r'\n\s*\n', content)

        results = []
        for i, chunk in enumerate(chunks, start=1):
            chunk = chunk.strip()
            if chunk:
                # Text files don't have rich sections/tables, so mapped generally
                results.append({
                    "file_id": doc_id,
                    "file_name": file_name,
                    "chunk_number": i,
                    "text": chunk,
                    "json_table": "",
                    "embedding": llm.bedrock_embedding(chunk),
                    "content_type": "text",
                    "section_id": "txt_root",
                    "topic_keywords": []
                })  

        return results
