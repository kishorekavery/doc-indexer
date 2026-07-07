# ============================================================================
# Imports
# ============================================================================
import os
import uuid
import hashlib
import re
import tempfile
import pandas as pd
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor
from tabulate import tabulate
from langchain_text_splitters import RecursiveCharacterTextSplitter
from tqdm import tqdm

# Force-initialize tqdm lock before multi-threaded huggingface hub downloads start
tqdm(disable=True, total=0)

from config.log import get_logger
from config.settings import (
    CHUNK_MAX_TOKENS,
    CHUNK_OVERLAP_TOKENS,
    CHUNK_MIN_CHARS,
    CHUNK_FALLBACK_SIZE,
    CHUNK_FALLBACK_OVERLAP,
    OPENAI_API_KEY,
    MIN_PICTURE_SIZE_PT,
    PICTURE_CAPTION_PROMPT,
)
from chonkie import RecursiveChunker, TableChunker, OverlapRefinery
from transformers import AutoTokenizer
from docling_core.types.doc import PictureItem, TableItem, TextItem
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    PdfPipelineOptions,
    TableFormerMode,
    PictureDescriptionApiOptions,
)
from docling.document_converter import DocumentConverter, PdfFormatOption

from services.llm.s3_utils import s3client
from services.llm.llm_service import LLMService

# ============================================================================
# Global Services
# ============================================================================

logger = get_logger(__name__)
s3 = s3client()

try:
    _tokenizer = AutoTokenizer.from_pretrained("BAAI/bge-small-en-v1.5")
except Exception as e:
    logger.error(f"Failed to load tokenizer: {e}")
    _tokenizer = None

# ============================================================================
# Models
# ============================================================================

@dataclass
class Chunk:
    doc_id: str
    doc_name: str
    page_number: int
    chunk_number: int
    text: str
    embedding: Optional[List[float]] = None
    json_table: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    image_path: List[str] = field(default_factory=list)
    content_type: str = "text"
    section_id: Optional[str] = None
    topic_keywords: List[str] = field(default_factory=list)
    parent_id: Optional[str] = None
    parent_text: Optional[str] = None

# ============================================================================
# Utility Functions
# ============================================================================

class Utils:

    @staticmethod
    def clean_text(text: str) -> str:
        """Normalize whitespace and strip leading/trailing spaces."""
        text = re.sub(r'\n{3,}', '\n\n', text)   # collapse 3+ newlines to 2
        text = re.sub(r'[ \t]+', ' ', text)       # collapse horizontal whitespace
        return text.strip()

    @staticmethod
    def is_icon_sized_picture(element, min_size_pt: float = MIN_PICTURE_SIZE_PT) -> bool:
        """
        True if a PictureItem's bounding box is smaller than min_size_pt in
        either dimension (PDF points) — i.e. it's an icon/logo/bullet rather
        than a meaningful figure. Images without provenance/bbox data can't
        be measured, so they're kept (fail open) rather than dropped.
        """
        if not element.prov:
            return False
        bbox = element.prov[0].bbox
        if bbox is None:
            return False
        return bbox.width < min_size_pt or bbox.height < min_size_pt

    @staticmethod
    def build_doc_id(path: str) -> str:
        """Deterministic SHA-256 hash of PDF content"""
        try:
            with open(path, 'rb') as f:
                file_hash = hashlib.sha256(f.read()).hexdigest()
            return file_hash
        except Exception as e:
            logger.warning(f"Could not hash {path}, falling back to UUID. Error: {e}")
            return str(uuid.uuid4())

    @staticmethod
    def chunk_txt_content(content: str) -> List[str]:
        """Sentence-aware text splitter"""
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_FALLBACK_SIZE,
            chunk_overlap=CHUNK_FALLBACK_OVERLAP,
            separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""],
            length_function=len,
        )
        return [c.strip() for c in splitter.split_text(content) if len(c.strip()) >= CHUNK_MIN_CHARS]

    @staticmethod
    def strip_tables_from_markdown(md_text: str) -> str:
        """
        Remove markdown table blocks from the exported markdown text if they have > 20 tokens.
        Smaller tables (<= 20 tokens) are kept in the text flow.
        """
        _TABLE_LINE_RE = re.compile(r'^\s*(\|.*\||-{3,}.*-{3,})\s*$')
        out_lines: List[str] = []
        in_table = False
        current_table: List[str] = []

        for line in md_text.splitlines():
            if _TABLE_LINE_RE.match(line):
                in_table = True
                current_table.append(line)
            else:
                if in_table:
                    in_table = False
                    table_text = "\n".join(current_table)
                    tokens = len(_tokenizer.encode(table_text, add_special_tokens=False)) if _tokenizer else 0
                    if tokens <= 20:
                        out_lines.extend(current_table)
                    current_table = []
                out_lines.append(line)

        if in_table:
            table_text = "\n".join(current_table)
            tokens = len(_tokenizer.encode(table_text, add_special_tokens=False)) if _tokenizer else 0
            if tokens <= 20:
                out_lines.extend(current_table)

        cleaned = "\n".join(out_lines)
        cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
        return cleaned.strip()

# ============================================================================
# Docling Service
# ============================================================================

class DoclingService:

    def __init__(self):
        pass

    @staticmethod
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

    def convert(self, pdf_path: str):
        pipeline_options = PdfPipelineOptions()

        pipeline_options.do_table_structure = True
        pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
        pipeline_options.table_structure_options.do_cell_matching = False

        # Picture captioning is done ourselves via Bedrock after conversion
        # (see ContentProcessor.process_images), not by Docling's built-in
        # OpenAI-based picture-description stage. We still need the cropped
        # picture image bytes, which requires generate_picture_images.
        pipeline_options.do_picture_description = False
        pipeline_options.generate_picture_images = True

        converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
        )
        result = converter.convert(pdf_path)
        return result.document

# ============================================================================
# Embedding Service
# ============================================================================

class EmbeddingService:

    def __init__(self):
        self.llm = LLMService()

    def embed(self, text: str) -> List[float]:
        return self.llm.bedrock_embedding(text)

    def embed_batch(self, texts: List[str], max_workers: int = 16) -> List[List[float]]:
        if not texts:
            return []
        truncated_texts = [t[:20000] for t in texts]
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            return list(executor.map(self.embed, truncated_texts))

# ============================================================================
# Chunking Service
# ============================================================================

class ChunkingService:

    def __init__(self):
        self.chunker = RecursiveChunker(
            tokenizer=_tokenizer if _tokenizer else "character",
            chunk_size=CHUNK_MAX_TOKENS
        )
        self.refinery = OverlapRefinery(
            tokenizer=_tokenizer if _tokenizer else "character",
            context_size=CHUNK_OVERLAP_TOKENS,
            method="prefix"
        )

    def heading_aware_chunk(self, doc, doc_name: str) -> List[Dict[str, Any]]:
        logger.info("Running Heading-Aware Chunker...")
        
        sections_content = []
        current_headings = {}
        current_section_items = []
        
        for element, level in doc.iterate_items():
            if isinstance(element, TextItem):
                text = element.text.strip()
                if not text:
                    continue
                    
                prov = element.prov[0] if element.prov else None
                page_num = prov.page_no if prov else 1
                
                # Treat title, section_header, and page_header as headings
                if element.label in ["title", "section_header", "page_header"]:
                    if current_section_items:
                        sections_content.append({
                            "headings": list(current_headings.values()),
                            "items": current_section_items
                        })
                        current_section_items = []
                    
                    current_headings[level] = text
                    # Clean up any deeper headings
                    for l in list(current_headings.keys()):
                        if l > level:
                            current_headings.pop(l)
                else:
                    # Normal paragraph text
                    current_section_items.append({
                        "text": text,
                        "page_no": page_num
                    })
                    
        if current_section_items:
            sections_content.append({
                "headings": list(current_headings.values()),
                "items": current_section_items
            })
            
        chunks_out = []
        
        for section in sections_content:
            headings = section["headings"]
            items = section["items"]
            
            if not items:
                continue
                
            chapter_name = headings[0] if len(headings) >= 1 else "General Information"
            section_name = headings[-1] if len(headings) >= 1 else "General Information"
            
            # Combine text
            section_text = "\n\n".join(item["text"] for item in items)
            
            # Run chunker
            chonkie_chunks = self.chunker.chunk(section_text)
            if len(chonkie_chunks) > 1:
                try:
                    chonkie_chunks = self.refinery.refine(chonkie_chunks)
                except Exception as e:
                    logger.warning(f"Failed to refine overlap: {e}")
            
            for idx, chunk in enumerate(chonkie_chunks):
                # Clean chunk text
                cleaned_text = Utils.clean_text(chunk.text)
                if len(cleaned_text) < CHUNK_MIN_CHARS:
                    continue

                # Locate page number for the start of the chunk
                start_offset = section_text.find(chunk.text)
                if start_offset == -1:
                    start_offset = 0
                    
                # Find which item contains this offset
                curr_len = 0
                page_no = items[0]["page_no"]
                for item in items:
                    item_len = len(item["text"])
                    if curr_len <= start_offset <= curr_len + item_len:
                        page_no = item["page_no"]
                        break
                    curr_len += item_len + 2 # account for \n\n
                    
                # Prepend context to the text for vector search
                context_header = f"Document: {doc_name}\nChapter: {chapter_name}\nSection: {section_name}\n\n"
                text_with_context = context_header + cleaned_text
                
                section_id = hashlib.sha256(section_name.encode("utf-8")).hexdigest()
                
                metadata = {
                    "document": doc_name,
                    "chapter": chapter_name,
                    "section": section_name,
                    "page": page_no
                }
                
                chunks_out.append({
                    "page_no": page_no,
                    "text": text_with_context,
                    "section_id": section_id,
                    "topic_keywords": headings,
                    "metadata": metadata
                })
                
        logger.info(f"Heading-Aware Chunker complete: {len(chunks_out)} chunks produced.")
        return chunks_out

    def assign_parent_ids(
        self,
        chunks: List[Dict[str, Any]],
        parent_max_tokens: int = 1024,
    ) -> List[Dict[str, Any]]:
        """
        Group consecutive child chunks that share the same section_id into
        parent chunks (up to parent_max_tokens).
        """
        if not chunks:
            return chunks

        def _approx_tokens(text: str) -> int:
            return max(1, len(text) // 4)

        enriched: List[Dict[str, Any]] = []
        group: List[Dict[str, Any]] = []
        group_token_count = 0
        parent_counter = 0

        def _build_parent_chunk(chunks_list: List[Dict[str, Any]]) -> str:
            return "\n\n".join(c["text"] for c in chunks_list)

        def _flush_group(group_list: List[Dict[str, Any]], parent_id: str) -> None:
            parent_text = _build_parent_chunk(group_list)
            for ch in group_list:
                ch["parent_id"] = parent_id
                ch["parent_text"] = parent_text
                enriched.append(ch)

        for ch in chunks:
            ch_tokens = _approx_tokens(ch["text"])

            if group and (
                ch["section_id"] != group[-1]["section_id"]
                or group_token_count + ch_tokens > parent_max_tokens
            ):
                parent_id = f"parent_{parent_counter}"
                parent_counter += 1
                _flush_group(group, parent_id)
                group = []
                group_token_count = 0

            group.append(ch)
            group_token_count += ch_tokens

        if group:
            parent_id = f"parent_{parent_counter}"
            _flush_group(group, parent_id)

        return enriched

# ============================================================================
# Content Processor
# ============================================================================

class ContentProcessor:

    def __init__(self):
        self.embedder = EmbeddingService()
        self.chunking = ChunkingService()
        self.llm = LLMService()

    def process_text(
        self,
        doc,
        doc_name,
        doc_id
    ) -> Dict[str, Dict[str, Any]]:
        text_chunks = self.chunking.heading_aware_chunk(doc, doc_name)
        text_chunks = self.chunking.assign_parent_ids(text_chunks)
        
        page_data = {}
        for i, ch in enumerate(text_chunks, start=1):
            entry = {
                "doc_id": doc_id,
                "doc_name": doc_name,
                "page_number": ch["page_no"],
                "chunk_number": i,
                "text": ch["text"],
                "json_table": "",
                "metadata": ch["metadata"],
                "image_path": [],
                "content_type": "text",
                "section_id": ch["section_id"],
                "topic_keywords": ch["topic_keywords"],
                "parent_id": ch.get("parent_id"),
                "parent_text": ch.get("parent_text"),
            }
            page_data[f"text_{i}"] = entry
        return page_data

    def process_tables(
        self,
        doc,
        doc_name,
        doc_id
    ) -> Dict[str, Dict[str, Any]]:
        table_count = 0
        current_keywords = []
        current_headings_path = {}
        page_data = {}

        for element, level in doc.iterate_items():
            if isinstance(element, TextItem) and element.label in ["title", "section_header", "page_header"]:
                current_keywords = [element.text.strip()]
                current_headings_path[level] = element.text.strip()
                for l in list(current_headings_path.keys()):
                    if l > level:
                        current_headings_path.pop(l)

            if isinstance(element, TableItem):
                table_count += 1
                try:
                    df = element.export_to_dataframe()
                    markdown_table = tabulate(df, headers='keys', tablefmt='github')

                    tokens = len(_tokenizer.encode(markdown_table, add_special_tokens=False)) if _tokenizer else 0
                    if tokens <= 20:
                        continue

                    chunk_size = 20
                    section_title = current_keywords[0] if current_keywords else doc_name
                    columns_str = " | ".join(str(c) for c in df.columns)
                    
                    chunks = []
                    for i in range(0, len(df), chunk_size):
                        chunk_df = df.iloc[i:i+chunk_size]
                        rows_str = []
                        for _, row in chunk_df.iterrows():
                            row_vals = [str(x).strip() if pd.notna(x) else "" for x in row.values]
                            rows_str.append(" | ".join(row_vals))
                        
                        chunk_text = f"Section: {section_title}\n\nColumns:\n{columns_str}\n\nRows:\n" + "\n".join(rows_str)
                        chunks.append(chunk_text)

                    prov = element.prov[0] if element.prov else None
                    page_num = prov.page_no if prov else 1

                    chapter_name = list(current_headings_path.values())[0] if current_headings_path else "General Information"
                    section_name = list(current_headings_path.values())[-1] if current_headings_path else "General Information"
                    
                    metadata = {
                        "document": doc_name,
                        "chapter": chapter_name,
                        "section": section_name,
                        "page": page_num
                    }

                    for chunk_idx, chunk_text in enumerate(chunks, start=1):
                        context_header = f"Document: {doc_name}\nChapter: {chapter_name}\nSection: {section_name}\n\n"
                        chunk_text_with_context = context_header + chunk_text

                        chunk_key = f"table_{table_count}_{chunk_idx}"
                        entry = {
                            "doc_id": doc_id,
                            "doc_name": doc_name,
                            "page_number": page_num,
                            "chunk_number": 1000 + table_count * 100 + chunk_idx,
                            "text": chunk_text_with_context,
                            "json_table": df.to_json(orient="records") if chunk_idx == 1 else "",
                            "metadata": metadata,
                            "image_path": [],
                            "content_type": "table",
                            "section_id": hashlib.sha256(section_name.encode("utf-8")).hexdigest() if section_name else "root",
                            "topic_keywords": current_keywords,
                            "parent_id": None,
                            "parent_text": None,
                        }
                        page_data[chunk_key] = entry

                except Exception as e:
                    logger.error(f"Failed to process table {table_count}: {e}")
        return page_data

    def _caption_picture_with_bedrock(self, element, doc) -> str:
        """
        Describe a PictureItem via Bedrock vision (Converse API), replacing
        Docling's built-in OpenAI-based picture-description stage (which is
        disabled in DoclingService.convert()).
        """
        pil_image = element.get_image(doc)
        if pil_image is None:
            return "Image with no description."

        tmp_path = None
        try:
            fd, tmp_path = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            pil_image.save(tmp_path, format="PNG")

            caption = self.llm.bedrock_invoke(PICTURE_CAPTION_PROMPT, image_path=tmp_path)
            return caption or "Image with no description."
        except Exception as e:
            logger.error(f"Failed to caption picture via Bedrock: {e}")
            return "Image with no description."
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    def process_images(
        self,
        doc,
        doc_name,
        doc_id
    ) -> Dict[str, Dict[str, Any]]:
        img_count = 0
        current_keywords = []
        current_headings_path = {}
        page_data = {}

        for element, level in doc.iterate_items():
            if isinstance(element, TextItem) and element.label in ["title", "section_header", "page_header"]:
                current_keywords = [element.text.strip()]
                current_headings_path[level] = element.text.strip()
                for l in list(current_headings_path.keys()):
                    if l > level:
                        current_headings_path.pop(l)

            if isinstance(element, PictureItem):
                if Utils.is_icon_sized_picture(element):
                    logger.debug(
                        "Skipping icon-sized picture on page %s (below %.0fpt threshold).",
                        element.prov[0].page_no if element.prov else "?",
                        MIN_PICTURE_SIZE_PT,
                    )
                    continue

                img_count += 1
                try:
                    caption = self._caption_picture_with_bedrock(element, doc)
                    if not caption:
                        caption = "Image with no description."

                    prov = element.prov[0] if element.prov else None
                    page_num = prov.page_no if prov else 1

                    chapter_name = list(current_headings_path.values())[0] if current_headings_path else "General Information"
                    section_name = list(current_headings_path.values())[-1] if current_headings_path else "General Information"
                    
                    metadata = {
                        "document": doc_name,
                        "chapter": chapter_name,
                        "section": section_name,
                        "page": page_num
                    }

                    context_header = f"Document: {doc_name}\nChapter: {chapter_name}\nSection: {section_name}\n\n"
                    caption_with_context = context_header + caption

                    entry = {
                        "doc_id": doc_id,
                        "doc_name": doc_name,
                        "page_number": page_num,
                        "chunk_number": 2000 + img_count,
                        "text": caption_with_context,
                        "json_table": "",
                        "metadata": metadata,
                        "image_path": [],
                        "content_type": "dense",
                        "section_id": hashlib.sha256(section_name.encode("utf-8")).hexdigest() if section_name else "root",
                        "topic_keywords": current_keywords,
                        "parent_id": None,
                        "parent_text": None,
                    }
                    page_data[f"img_{img_count}"] = entry

                except Exception as e:
                    logger.error(f"Failed to process picture {img_count}: {e}")
        return page_data

    def process_sections(
        self,
        sections: Dict[str, Any],
        doc_id: str
    ) -> Dict[str, Dict[str, Any]]:
        page_data = {}
        for sec_id, data in sections.items():
            if sec_id != "root":
                section_entry = {
                    "type": "section",
                    "doc_id": doc_id,
                    "section_id": sec_id,
                    "metadata": {
                        "topic_keywords": data["topic_keywords"],
                        "summary": data["text_summary"][:500]
                    }
                }
                page_data[f"section_{sec_id}"] = section_entry
        return page_data

# ============================================================================
# Main Document Processor
# ============================================================================

class DocumentProcessor:

    def __init__(self):
        self.docling = DoclingService()
        self.processor = ContentProcessor()

    def process_pdf(
        self,
        pdf_path,
        s3_bucket,
        s3_output_prefix,
        doc_name=None
    ) -> Dict[str, Dict[str, Any]]:

        if not doc_name:
            doc_name = os.path.basename(pdf_path)

        doc_id = Utils.build_doc_id(pdf_path)

        doc = self.docling.convert(pdf_path)

        page_data = {}

        page_data.update(
            self.processor.process_text(
                doc,
                doc_name,
                doc_id
            )
        )

        page_data.update(
            self.processor.process_tables(
                doc,
                doc_name,
                doc_id
            )
        )

        page_data.update(
            self.processor.process_images(
                doc,
                doc_name,
                doc_id
            )
        )

        sections_data = {}
        for key, ch in page_data.items():
            if ch.get("content_type") == "text":
                sec_id = ch["section_id"]
                if sec_id not in sections_data:
                    sections_data[sec_id] = {
                        "text_summary": ch["text"][:1500],
                        "topic_keywords": ch["topic_keywords"]
                    }

        page_data.update(
            self.processor.process_sections(
                sections_data,
                doc_id
            )
        )

        # ── Concurrent batch embedding optimization ─────────────────────
        chunks_to_embed = []
        keys_to_embed = []
        for key, chunk in page_data.items():
            if chunk.get("type") == "section":
                text = chunk.get("metadata", {}).get("summary", "")
            else:
                text = chunk.get("text", "")
            
            if text:
                chunks_to_embed.append(text)
                keys_to_embed.append(key)

        logger.info(f"Concurrently embedding {len(chunks_to_embed)} chunks for {doc_name}...")
        embeddings = self.processor.embedder.embed_batch(chunks_to_embed)

        for key, emb in zip(keys_to_embed, embeddings):
            page_data[key]["embedding"] = emb

        return page_data

# ============================================================================
# TXT Handler
# ============================================================================

class TXTHandler:

    def __init__(self):
        self.embedder = EmbeddingService()

    def process(
        self,
        s3_bucket,
        s3_key
    ) -> List[Dict[str, Any]]:
        file_name = os.path.basename(s3_key)
        doc_id = str(uuid.uuid4())

        with tempfile.TemporaryDirectory() as tmpdir:
            local_path = os.path.join(tmpdir, file_name)

            try:
                s3.download_file(Bucket=s3_bucket, Key=s3_key, Filename=local_path)
            except Exception as e:
                raise RuntimeError(f"Failed to download {s3_key} from s3://{s3_bucket}: {e}")

            with open(local_path, "r", encoding="utf-8") as f:
                content = f.read().strip()

            chunks = Utils.chunk_txt_content(content)
            embeddings = self.embedder.embed_batch(chunks)

            results = []
            for i, (chunk, emb) in enumerate(zip(chunks, embeddings), start=1):
                results.append({
                    "file_id": doc_id,
                    "file_name": file_name,
                    "chunk_number": i,
                    "text": chunk,
                    "json_table": "",
                    "embedding": emb,
                    "content_type": "text",
                    "section_id": "txt_root",
                    "topic_keywords": []
                })

            return results

# ============================================================================
# Module-level Wrapper Functions (Backwards Compatibility)
# ============================================================================

def process_local_pdf(
    local_pdf_path: str,
    s3_bucket: str,
    s3_output_prefix: str,
    doc_name: Optional[str] = None,
    db_name: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    processor = DocumentProcessor()
    return processor.process_pdf(
        pdf_path=local_pdf_path,
        s3_bucket=s3_bucket,
        s3_output_prefix=s3_output_prefix,
        doc_name=doc_name
    )

def txt_handler(s3_bucket, s3_key) -> List[Dict[str, Any]]:
    handler = TXTHandler()
    return handler.process(s3_bucket, s3_key)


def get_docling_document(local_pdf_path: str):
    return DoclingService().convert(local_pdf_path)