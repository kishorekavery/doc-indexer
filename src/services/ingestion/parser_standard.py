# import os
# import uuid
# import hashlib
# import re
# import tempfile
# import torch
# import pandas as pd
# from typing import Dict, Any, List, Optional
# from tabulate import tabulate
# from langchain_text_splitters import RecursiveCharacterTextSplitter

# from config.log import get_logger
# from config.settings import OPENAI_API_KEY

# from docling.chunking import HybridChunker
# from transformers import AutoTokenizer
# from docling_core.types.doc import PictureItem, TableItem, TextItem
# from docling.datamodel.base_models import InputFormat
# from docling.datamodel.pipeline_options import (
#     PdfPipelineOptions,
#     TableFormerMode,
#     PictureDescriptionApiOptions,
# )
# from docling.document_converter import DocumentConverter, PdfFormatOption
# from docling.chunking import HybridChunker
# from transformers import AutoTokenizer

# from services.llm.s3_utils import s3client
# from services.llm.llm_service import LLMService

# logger = get_logger(__name__)
# s3 = s3client()
# llm = LLMService()

# # ----------------------------------------
# # VLM Options for Picture Description
# # ----------------------------------------
# def get_picture_desc_options():
#     try:
#         if not OPENAI_API_KEY:
#             logger.warning("OPENAI_API_KEY not found in settings, picture description will fail if enabled.")
#     except Exception:
#         pass

#     return PictureDescriptionApiOptions(
#         url="https://api.openai.com/v1/chat/completions",
#         headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
#         params={"model": "gpt-4o-mini"},
#         prompt="Please describe the contents of this image in detail.",
#         timeout=90
#     )

# # ----------------------------------------
# # Semantic Chunking
# # ----------------------------------------
# def _clean_text(text: str) -> str:
#     return text.strip()


# def hybrid_chunker(doc) -> List[Dict[str, Any]]:
#     """
#     Groups text into semantic units (sections) using docling's HybridChunker.
#     Returns a list of chunks, including header information as topic_keywords.
#     """
#     logger.info("Initializing HybridChunker...")
    
#     # We load the tokenizer explicitly as recommended
#     tokenizer = AutoTokenizer.from_pretrained("BAAI/bge-small-en-v1.5")
#     chunker = HybridChunker(
#         tokenizer=tokenizer,
#         max_tokens=512,
#         overlap_tokens=50,
#         merge_peers=True,
#     )
    
#     chunks: List[Dict[str, Any]] = []
#     chunk_iter = chunker.chunk(doc)
    
#     for c in chunk_iter:
#         text = c.text.strip()
#         if not text:
#             continue
            
#         page_no = 1
#         # Try extracting the page numbers from prov
#         if hasattr(c, "meta") and getattr(c.meta, "doc_items", []):
#             for item in c.meta.doc_items:
#                 if hasattr(item, "prov") and item.prov:
#                     page_no = item.prov[0].page_no
#                     break
                    
#         # Extract headings for sections and keywords
#         headings = getattr(c.meta, "headings", []) if hasattr(c, "meta") else []
#         if headings:
#             header_text = headings[-1]
#             current_section_id = hashlib.sha256(header_text.encode("utf-8")).hexdigest()
#             current_keywords = [header_text]
#         else:
#             current_section_id = "root"
#             current_keywords = []
            
#         chunks.append({
#             "page_no": page_no,
#             "text": text,
#             "section_id": current_section_id,
#             "topic_keywords": current_keywords
#         })
        
#     return chunks



# # ----------------------------------------
# # Document Processing
# # ----------------------------------------
# def get_docling_document(local_pdf_path: str):
#     """
#     Returns the Docling Document object for the given PDF path,
#     configured with ACCURATE table extraction and VLM image descriptions.
#     """
#     pipeline_options = PdfPipelineOptions()

#     # Table structure
#     pipeline_options.do_table_structure = True
#     pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
#     pipeline_options.table_structure_options.do_cell_matching = False

#     # Picture description
#     pipeline_options.do_picture_description = True
#     pipeline_options.picture_description_options = get_picture_desc_options()
#     pipeline_options.enable_remote_services = True

#     converter = DocumentConverter(
#         format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
#     )
#     result = converter.convert(local_pdf_path)
#     return result.document


# def process_local_pdf(
#     local_pdf_path: str,
#     s3_bucket: str,
#     s3_output_prefix: str,
#     doc_name: Optional[str] = None
# ) -> Dict[str, Dict[str, Any]]:
    
#     if doc_name is None:
#         doc_name = os.path.basename(local_pdf_path)

#     # Generate deterministic doc_id based on file content
#     try:
#         with open(local_pdf_path, 'rb') as f:
#             file_hash = hashlib.sha256(f.read()).hexdigest()
#         doc_id = file_hash
#     except Exception as e:
#         logger.warning(f"Could not hash {local_pdf_path}, falling back to UUID. Error: {e}")
#         doc_id = str(uuid.uuid4())

#     try:
#         doc = get_docling_document(local_pdf_path)
#         return process_docling_result(doc, doc_name, doc_id, s3_bucket, s3_output_prefix)
#     except Exception as e:
#         logger.error(f"Error in process_local_pdf: {e}", exc_info=True)
#         return {}


# def process_docling_result(
#     doc,
#     doc_name: str,
#     doc_id: str,
#     s3_bucket: str,
#     s3_output_prefix: str,
# ) -> Dict[str, Dict[str, Any]]:
    
#     page_data: Dict[str, Dict[str, Any]] = {}
#     sections = {} # tracker for section summaries
    
#     try:
#         # First pass: parse text chunks using docling's HybridChunker (which also builds section info)
#         text_chunks = hybrid_chunker(doc)
        
#         for i, ch in enumerate(text_chunks, start=1):
#             emb = llm.bedrock_embedding(ch["text"])
            
#             # Record section index info
#             sec_id = ch["section_id"]
#             if sec_id not in sections:
#                  sections[sec_id] = {
#                      "text_summary": ch["text"][:1500], # Take first 1500 chars as section summary map
#                      "topic_keywords": ch["topic_keywords"]
#                  }

#             page_data[f"text_{i}"] = {
#                 "doc_id": doc_id,
#                 "doc_name": doc_name,
#                 "page_number": ch["page_no"],
#                 "chunk_number": i,
#                 "text": ch["text"],
#                 "json_table": "",
#                 "image_path": [],
#                 "embedding": emb,
#                 "content_type": "text",
#                 "section_id": sec_id,
#                 "topic_keywords": ch["topic_keywords"]
#             }

#         # Second pass: Process Images and Tables specifically
#         table_count = 0
#         img_count = 0

#         # Since Docling's iterate_items() parses in document order, we can track the "current section" 
#         # based on headers to associate tables and images with the correct section context.
#         current_section_id = "root"
#         current_keywords = []

#         for element, level in doc.iterate_items():
            
#             # Update current section context if we hit a header
#             if isinstance(element, TextItem) and element.label in ["title", "section_header", "page_header"]:
#                 current_keywords = [element.text.strip()]
#                 current_section_id = hashlib.sha256(element.text.strip().encode("utf-8")).hexdigest()

#             prov = element.prov[0] if element.prov else None
#             page_num = prov.page_no if prov else 0

#             if isinstance(element, TableItem):
#                 table_count += 1
#                 try:
#                     df = element.export_to_dataframe()
#                     markdown_table = tabulate(df, headers='keys', tablefmt='github')
                    
#                     emb_text = markdown_table
#                     if len(emb_text) > 20000:
#                         logger.warning(f"Truncating table {table_count} for embedding (size {len(emb_text)})")
#                         emb_text = emb_text[:20000]
                        
#                     emb = llm.bedrock_embedding(emb_text)
                    
#                     page_data[f"table_{table_count}"] = {
#                         "doc_id": doc_id,
#                         "doc_name": doc_name,
#                         "page_number": page_num,
#                         "chunk_number": 1000 + table_count, 
#                         "text": markdown_table,
#                         "json_table": df.to_json(orient="records"),
#                         "image_path": [], 
#                         "embedding": emb,
#                         "content_type": "table",
#                         "section_id": current_section_id,
#                         "topic_keywords": current_keywords
#                     }
#                 except Exception as e:
#                     logger.error(f"Failed to process table {table_count}: {e}")

#             elif isinstance(element, PictureItem):
#                 img_count += 1
#                 try:
#                     caption = element.caption_text(doc=doc)
#                     if not caption:
#                         caption = "Image with no description."
                        
#                     emb_text = caption
#                     if len(emb_text) > 20000:
#                         logger.warning(f"Truncating image caption {img_count} for embedding (size {len(emb_text)})")
#                         emb_text = emb_text[:20000]
                        
#                     emb = llm.bedrock_embedding(emb_text)
                    
#                     page_data[f"img_{img_count}"] = {
#                         "doc_id": doc_id,
#                         "doc_name": doc_name,
#                         "page_number": page_num,
#                         "chunk_number": 2000 + img_count, 
#                         "text": caption,
#                         "json_table": "",
#                         "image_path": [], # Ideally we map S3 URI if uploaded, else empty
#                         "embedding": emb,
#                         "content_type": "dense",
#                         "section_id": current_section_id,
#                         "topic_keywords": current_keywords
#                     }
#                 except Exception as e:
#                      logger.error(f"Failed to process picture {img_count}: {e}")

#         # 3. Add Section Embeddings
#         # We inject special markers into page_data to be processed by manager.py
#         for sec_id, data in sections.items():
#             if sec_id != "root":
#                 emb = llm.bedrock_embedding(data["text_summary"])
#                 page_data[f"section_{sec_id}"] = {
#                     "type": "section",
#                     "doc_id": doc_id,
#                     "section_id": sec_id,
#                     "embedding": emb,
#                     "metadata": {
#                         "topic_keywords": data["topic_keywords"],
#                         "summary": data["text_summary"][:500] 
#                     }
#                 }

#     except Exception as e:
#         logger.error(f"Error in process_docling_result: {e}", exc_info=True)
#         return {}

#     return page_data

# # ----------------------------------------
# # TXT Handler
# # ----------------------------------------
# def txt_handler(s3_bucket, s3_key):
#     file_name = os.path.basename(s3_key)

#     doc_id = str(uuid.uuid4())
#     with tempfile.TemporaryDirectory() as tmpdir:
#         local_path = os.path.join(tmpdir, file_name)

#         try:
#             # FIX: Use `s3` instance, not `s3_client`
#             s3.download_file(Bucket=s3_bucket, Key=s3_key, Filename=local_path)
#         except Exception as e:
#             raise RuntimeError(f"Failed to download {s3_key} from s3://{s3_bucket}: {e}")

#         with open(local_path, "r", encoding="utf-8") as f:
#             content = f.read().strip()

#         # Split text into chunks on double newlines
#         chunks = re.split(r'\n\s*\n', content)

#         results = []
#         for i, chunk in enumerate(chunks, start=1):
#             chunk = chunk.strip()
#             if chunk:
#                 # Text files don't have rich sections/tables, so mapped generally
#                 results.append({
#                     "file_id": doc_id,
#                     "file_name": file_name,
#                     "chunk_number": i,
#                     "text": chunk,
#                     "json_table": "",
#                     "embedding": llm.bedrock_embedding(chunk),
#                     "content_type": "text",
#                     "section_id": "txt_root",
#                     "topic_keywords": []
#                 })  

#         return results


# import os
# import uuid
# import hashlib
# import re
# import tempfile
# import torch
# import pandas as pd
# from typing import Dict, Any, List, Optional, Tuple
# from tabulate import tabulate
# from langchain_text_splitters import RecursiveCharacterTextSplitter

# from config.log import get_logger
# from config.settings import (
#     OPENAI_API_KEY,
#     CHUNK_MAX_TOKENS,
#     CHUNK_OVERLAP_TOKENS,
#     CHUNK_MIN_CHARS,
#     CHUNK_FALLBACK_SIZE,
#     CHUNK_FALLBACK_OVERLAP,
# )

# from docling.chunking import HybridChunker
# from transformers import AutoTokenizer
# from docling_core.types.doc import PictureItem, TableItem, TextItem
# from docling.datamodel.base_models import InputFormat
# from docling.datamodel.pipeline_options import (
#     PdfPipelineOptions,
#     TableFormerMode,
#     PictureDescriptionApiOptions,
# )
# from docling.document_converter import DocumentConverter, PdfFormatOption

# from services.llm.s3_utils import s3client
# from services.llm.llm_service import LLMService

# logger = get_logger(__name__)
# s3 = s3client()
# llm = LLMService()


# # ----------------------------------------
# # VLM Options for Picture Description
# # ----------------------------------------
# def get_picture_desc_options():
#     try:
#         if not OPENAI_API_KEY:
#             logger.warning("OPENAI_API_KEY not found in settings, picture description will fail if enabled.")
#     except Exception:
#         pass

#     return PictureDescriptionApiOptions(
#         url="https://api.openai.com/v1/chat/completions",
#         headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
#         params={"model": "gpt-4o-mini"},
#         prompt="Please describe the contents of this image in detail.",
#         timeout=90
#     )


# # ----------------------------------------
# # Text Cleaning
# # ----------------------------------------
# def _clean_text(text: str) -> str:
#     """Normalize whitespace and strip leading/trailing spaces."""
#     text = re.sub(r'\n{3,}', '\n\n', text)   # collapse 3+ newlines to 2
#     text = re.sub(r'[ \t]+', ' ', text)       # collapse horizontal whitespace
#     return text.strip()


# def _token_count(text: str, tokenizer) -> int:
#     """Return number of tokens in text using the provided tokenizer."""
#     return len(tokenizer.encode(text, add_special_tokens=False))


# # ----------------------------------------
# # Hierarchical Chunking (Parent + Child)
# # ----------------------------------------
# def _build_parent_chunk(chunks: List[Dict[str, Any]]) -> str:
#     """Combine a group of child chunks into a single parent text."""
#     return "\n\n".join(c["text"] for c in chunks)


# def _assign_parent_ids(
#     chunks: List[Dict[str, Any]],
#     tokenizer,
#     parent_max_tokens: int = 1024,
# ) -> List[Dict[str, Any]]:
#     """
#     Group consecutive child chunks that share the same section_id into
#     parent chunks (up to parent_max_tokens).  Adds 'parent_id' and
#     'parent_text' fields to every child chunk for later retrieval
#     (small-to-big / parent-document retrieval pattern).
#     """
#     if not chunks:
#         return chunks

#     enriched: List[Dict[str, Any]] = []
#     group: List[Dict[str, Any]] = []
#     group_token_count = 0
#     parent_counter = 0

#     def _flush_group(group: List[Dict[str, Any]], parent_id: str) -> None:
#         parent_text = _build_parent_chunk(group)
#         for ch in group:
#             ch["parent_id"] = parent_id
#             ch["parent_text"] = parent_text
#             enriched.append(ch)

#     for ch in chunks:
#         ch_tokens = _token_count(ch["text"], tokenizer)

#         # Start a new parent group when section changes or token budget exceeded
#         if group and (
#             ch["section_id"] != group[-1]["section_id"]
#             or group_token_count + ch_tokens > parent_max_tokens
#         ):
#             parent_id = f"parent_{parent_counter}"
#             parent_counter += 1
#             _flush_group(group, parent_id)
#             group = []
#             group_token_count = 0

#         group.append(ch)
#         group_token_count += ch_tokens

#     if group:
#         parent_id = f"parent_{parent_counter}"
#         _flush_group(group, parent_id)

#     return enriched


# # ----------------------------------------
# # Sliding-Window Fallback Splitter
# # ----------------------------------------
# def _sliding_window_split(
#     text: str,
#     tokenizer,
#     max_tokens: int,
#     overlap_tokens: int,
# ) -> List[str]:
#     """
#     Split long text into overlapping token-aware windows.
#     Used as a safety net when a chunk is still oversized after sentence merging.
#     """
#     token_ids = tokenizer.encode(text, add_special_tokens=False)
#     total = len(token_ids)

#     if total <= max_tokens:
#         return [text]

#     windows: List[str] = []
#     start = 0
#     while start < total:
#         end = min(start + max_tokens, total)
#         window_ids = token_ids[start:end]
#         window_text = tokenizer.decode(window_ids, skip_special_tokens=True).strip()
#         if window_text:
#             windows.append(window_text)
#         if end >= total:
#             break
#         start += max_tokens - overlap_tokens   # stride = max - overlap

#     return windows


# # ----------------------------------------
# # Sentence-Boundary Merge
# # ----------------------------------------
# _SENTENCE_ENDINGS = re.compile(r'(?<=[.!?])\s+')


# def _split_sentences(text: str) -> List[str]:
#     """Split text into sentences, preserving sentence-ending punctuation."""
#     parts = _SENTENCE_ENDINGS.split(text)
#     return [p.strip() for p in parts if p.strip()]


# def _merge_sentences_to_target(
#     sentences: List[str],
#     tokenizer,
#     target_tokens: int,
#     overlap_tokens: int,
# ) -> List[str]:
#     """
#     Greedily merge sentences into chunks of up to target_tokens, with
#     overlap_tokens worth of trailing sentences carried into the next chunk.
#     This avoids mid-sentence cuts even when HybridChunker returns large units.
#     """
#     chunks: List[str] = []
#     current: List[str] = []
#     current_tokens = 0

#     for sent in sentences:
#         sent_tokens = _token_count(sent, tokenizer)

#         if current_tokens + sent_tokens > target_tokens and current:
#             chunks.append(" ".join(current))
#             # carry-over: keep trailing sentences that fit in the overlap budget
#             overlap_sents: List[str] = []
#             overlap_budget = overlap_tokens
#             for s in reversed(current):
#                 t = _token_count(s, tokenizer)
#                 if overlap_budget - t >= 0:
#                     overlap_sents.insert(0, s)
#                     overlap_budget -= t
#                 else:
#                     break
#             current = overlap_sents
#             current_tokens = sum(_token_count(s, tokenizer) for s in current)

#         current.append(sent)
#         current_tokens += sent_tokens

#     if current:
#         chunks.append(" ".join(current))

#     return chunks


# # ----------------------------------------
# # Improved Hybrid Chunker
# # ----------------------------------------
# def hybrid_chunker(doc) -> List[Dict[str, Any]]:
#     """
#     Improved chunking strategy with four enhancements over the original:

#     1. Sentence-boundary awareness -- chunks never cut in the middle of a
#        sentence.  After Docling's HybridChunker produces semantic units,
#        each unit is re-split on sentence boundaries and re-merged to the
#        token target so every final chunk ends on a complete sentence.

#     2. Sliding-window overflow protection -- if a unit still exceeds
#        CHUNK_MAX_TOKENS after sentence merging (e.g. a single very long
#        sentence), it is further split with a token-aware sliding window
#        with configurable overlap.

#     3. Minimum-size filtering -- tiny fragments (< CHUNK_MIN_CHARS chars)
#        are dropped rather than stored as noise.

#     4. Hierarchical parent-child enrichment -- every child chunk receives a
#        `parent_id` and `parent_text` spanning up to 1024 tokens across
#        sibling chunks in the same section.  This enables small-to-big
#        retrieval: embed the small chunk for precision, but return the larger
#        parent context to the LLM for richer answers.

#     Returns a list of chunk dicts, each with:
#         page_no, text, section_id, topic_keywords,
#         parent_id, parent_text
#     """
#     logger.info("Initializing improved HybridChunker...")

#     tokenizer = AutoTokenizer.from_pretrained("BAAI/bge-small-en-v1.5")
#     chunker = HybridChunker(
#         tokenizer=tokenizer,
#         max_tokens=CHUNK_MAX_TOKENS,
#         overlap_tokens=CHUNK_OVERLAP_TOKENS,
#         merge_peers=True,
#     )

#     raw_chunks: List[Dict[str, Any]] = []

#     for c in chunker.chunk(doc):
#         raw_text = c.text.strip()
#         if not raw_text:
#             continue

#         # Page number extraction
#         page_no = 1
#         if hasattr(c, "meta") and getattr(c.meta, "doc_items", []):
#             for item in c.meta.doc_items:
#                 if hasattr(item, "prov") and item.prov:
#                     page_no = item.prov[0].page_no
#                     break

#         # Section / keyword extraction
#         headings = getattr(c.meta, "headings", []) if hasattr(c, "meta") else []
#         if headings:
#             header_text = headings[-1]
#             section_id = hashlib.sha256(header_text.encode("utf-8")).hexdigest()
#             keywords = [header_text]
#         else:
#             section_id = "root"
#             keywords = []

#         cleaned = _clean_text(raw_text)

#         # Enhancement 1 & 2: sentence-boundary split + overflow guard
#         token_count = _token_count(cleaned, tokenizer)

#         if token_count <= CHUNK_MAX_TOKENS:
#             sub_chunks = _merge_sentences_to_target(
#                 _split_sentences(cleaned),
#                 tokenizer,
#                 CHUNK_MAX_TOKENS,
#                 CHUNK_OVERLAP_TOKENS,
#             )
#         else:
#             sentence_chunks = _merge_sentences_to_target(
#                 _split_sentences(cleaned),
#                 tokenizer,
#                 CHUNK_MAX_TOKENS,
#                 CHUNK_OVERLAP_TOKENS,
#             )
#             sub_chunks = []
#             for sc in sentence_chunks:
#                 if _token_count(sc, tokenizer) > CHUNK_MAX_TOKENS:
#                     sub_chunks.extend(
#                         _sliding_window_split(sc, tokenizer, CHUNK_MAX_TOKENS, CHUNK_OVERLAP_TOKENS)
#                     )
#                 else:
#                     sub_chunks.append(sc)

#         for sub in sub_chunks:
#             # Enhancement 3: minimum-size filter
#             if len(sub) < CHUNK_MIN_CHARS:
#                 logger.debug(f"Dropping tiny chunk ({len(sub)} chars): {sub[:60]!r}")
#                 continue

#             raw_chunks.append({
#                 "page_no": page_no,
#                 "text": sub,
#                 "section_id": section_id,
#                 "topic_keywords": keywords,
#             })

#     # Enhancement 4: hierarchical parent-child enrichment
#     enriched = _assign_parent_ids(raw_chunks, tokenizer, parent_max_tokens=1024)

#     logger.info(f"Chunking complete: {len(enriched)} child chunks produced.")
#     return enriched


# # ----------------------------------------
# # TXT Chunker (also improved)
# # ----------------------------------------
# def _chunk_txt_content(content: str) -> List[str]:
#     """
#     Improved TXT chunking: uses RecursiveCharacterTextSplitter with
#     sentence-aware separators instead of a naive double-newline split.
#     """
#     splitter = RecursiveCharacterTextSplitter(
#         chunk_size=CHUNK_FALLBACK_SIZE,
#         chunk_overlap=CHUNK_FALLBACK_OVERLAP,
#         separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""],
#         length_function=len,
#     )
#     return [c.strip() for c in splitter.split_text(content) if len(c.strip()) >= CHUNK_MIN_CHARS]


# # ----------------------------------------
# # Document Processing
# # ----------------------------------------
# def get_docling_document(local_pdf_path: str):
#     """
#     Returns the Docling Document object for the given PDF path,
#     configured with ACCURATE table extraction and VLM image descriptions.
#     """
#     pipeline_options = PdfPipelineOptions()

#     pipeline_options.do_table_structure = True
#     pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
#     pipeline_options.table_structure_options.do_cell_matching = False

#     pipeline_options.do_picture_description = True
#     pipeline_options.picture_description_options = get_picture_desc_options()
#     pipeline_options.enable_remote_services = True

#     converter = DocumentConverter(
#         format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
#     )
#     result = converter.convert(local_pdf_path)
#     return result.document


# def process_local_pdf(
#     local_pdf_path: str,
#     s3_bucket: str,
#     s3_output_prefix: str,
#     doc_name: Optional[str] = None
# ) -> Dict[str, Dict[str, Any]]:

#     if doc_name is None:
#         doc_name = os.path.basename(local_pdf_path)

#     try:
#         with open(local_pdf_path, 'rb') as f:
#             file_hash = hashlib.sha256(f.read()).hexdigest()
#         doc_id = file_hash
#     except Exception as e:
#         logger.warning(f"Could not hash {local_pdf_path}, falling back to UUID. Error: {e}")
#         doc_id = str(uuid.uuid4())

#     try:
#         doc = get_docling_document(local_pdf_path)
#         return process_docling_result(doc, doc_name, doc_id, s3_bucket, s3_output_prefix)
#     except Exception as e:
#         logger.error(f"Error in process_local_pdf: {e}", exc_info=True)
#         return {}


# def process_docling_result(
#     doc,
#     doc_name: str,
#     doc_id: str,
#     s3_bucket: str,
#     s3_output_prefix: str,
# ) -> Dict[str, Dict[str, Any]]:

#     page_data: Dict[str, Dict[str, Any]] = {}
#     sections = {}

#     try:
#         # First pass: improved chunking
#         text_chunks = hybrid_chunker(doc)

#         for i, ch in enumerate(text_chunks, start=1):
#             emb = llm.bedrock_embedding(ch["text"])

#             sec_id = ch["section_id"]
#             if sec_id not in sections:
#                 sections[sec_id] = {
#                     "text_summary": ch["text"][:1500],
#                     "topic_keywords": ch["topic_keywords"]
#                 }

#             page_data[f"text_{i}"] = {
#                 "doc_id": doc_id,
#                 "doc_name": doc_name,
#                 "page_number": ch["page_no"],
#                 "chunk_number": i,
#                 "text": ch["text"],
#                 "json_table": "",
#                 "image_path": [],
#                 "embedding": emb,
#                 "content_type": "text",
#                 "section_id": sec_id,
#                 "topic_keywords": ch["topic_keywords"],
#                 # Hierarchical retrieval fields
#                 "parent_id": ch.get("parent_id"),
#                 "parent_text": ch.get("parent_text"),
#             }

#         # Second pass: tables and images
#         table_count = 0
#         img_count = 0
#         current_section_id = "root"
#         current_keywords = []

#         for element, level in doc.iterate_items():

#             if isinstance(element, TextItem) and element.label in ["title", "section_header", "page_header"]:
#                 current_keywords = [element.text.strip()]
#                 current_section_id = hashlib.sha256(element.text.strip().encode("utf-8")).hexdigest()

#             prov = element.prov[0] if element.prov else None
#             page_num = prov.page_no if prov else 0

#             if isinstance(element, TableItem):
#                 table_count += 1
#                 try:
#                     df = element.export_to_dataframe()
#                     markdown_table = tabulate(df, headers='keys', tablefmt='github')

#                     emb_text = markdown_table
#                     if len(emb_text) > 20000:
#                         logger.warning(f"Truncating table {table_count} for embedding (size {len(emb_text)})")
#                         emb_text = emb_text[:20000]

#                     emb = llm.bedrock_embedding(emb_text)

#                     page_data[f"table_{table_count}"] = {
#                         "doc_id": doc_id,
#                         "doc_name": doc_name,
#                         "page_number": page_num,
#                         "chunk_number": 1000 + table_count,
#                         "text": markdown_table,
#                         "json_table": df.to_json(orient="records"),
#                         "image_path": [],
#                         "embedding": emb,
#                         "content_type": "table",
#                         "section_id": current_section_id,
#                         "topic_keywords": current_keywords,
#                         "parent_id": None,
#                         "parent_text": None,
#                     }
#                 except Exception as e:
#                     logger.error(f"Failed to process table {table_count}: {e}")

#             elif isinstance(element, PictureItem):
#                 img_count += 1
#                 try:
#                     caption = element.caption_text(doc=doc)
#                     if not caption:
#                         caption = "Image with no description."

#                     emb_text = caption
#                     if len(emb_text) > 20000:
#                         logger.warning(f"Truncating image caption {img_count} for embedding (size {len(emb_text)})")
#                         emb_text = emb_text[:20000]

#                     emb = llm.bedrock_embedding(emb_text)

#                     page_data[f"img_{img_count}"] = {
#                         "doc_id": doc_id,
#                         "doc_name": doc_name,
#                         "page_number": page_num,
#                         "chunk_number": 2000 + img_count,
#                         "text": caption,
#                         "json_table": "",
#                         "image_path": [],
#                         "embedding": emb,
#                         "content_type": "dense",
#                         "section_id": current_section_id,
#                         "topic_keywords": current_keywords,
#                         "parent_id": None,
#                         "parent_text": None,
#                     }
#                 except Exception as e:
#                     logger.error(f"Failed to process picture {img_count}: {e}")

#         # Third pass: section-level embeddings
#         for sec_id, data in sections.items():
#             if sec_id != "root":
#                 emb = llm.bedrock_embedding(data["text_summary"])
#                 page_data[f"section_{sec_id}"] = {
#                     "type": "section",
#                     "doc_id": doc_id,
#                     "section_id": sec_id,
#                     "embedding": emb,
#                     "metadata": {
#                         "topic_keywords": data["topic_keywords"],
#                         "summary": data["text_summary"][:500]
#                     }
#                 }

#     except Exception as e:
#         logger.error(f"Error in process_docling_result: {e}", exc_info=True)
#         return {}

#     return page_data


# # ----------------------------------------
# # TXT Handler
# # ----------------------------------------
# def txt_handler(s3_bucket, s3_key):
#     file_name = os.path.basename(s3_key)
#     doc_id = str(uuid.uuid4())

#     with tempfile.TemporaryDirectory() as tmpdir:
#         local_path = os.path.join(tmpdir, file_name)

#         try:
#             s3.download_file(Bucket=s3_bucket, Key=s3_key, Filename=local_path)
#         except Exception as e:
#             raise RuntimeError(f"Failed to download {s3_key} from s3://{s3_bucket}: {e}")

#         with open(local_path, "r", encoding="utf-8") as f:
#             content = f.read().strip()

#         # Improved: sentence-aware splitter instead of naive double-newline split
#         chunks = _chunk_txt_content(content)

#         results = []
#         for i, chunk in enumerate(chunks, start=1):
#             results.append({
#                 "file_id": doc_id,
#                 "file_name": file_name,
#                 "chunk_number": i,
#                 "text": chunk,
#                 "json_table": "",
#                 "embedding": llm.bedrock_embedding(chunk),
#                 "content_type": "text",
#                 "section_id": "txt_root",
#                 "topic_keywords": []
#             })

#         return results


import os
import uuid
import hashlib
import re
import tempfile
import torch
import pandas as pd
from typing import Dict, Any, List, Optional, Tuple
from tabulate import tabulate
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config.log import get_logger
from config.settings import (
    OPENAI_API_KEY,
    CHUNK_MAX_TOKENS,
    CHUNK_OVERLAP_TOKENS,
    CHUNK_MIN_CHARS,
    CHUNK_FALLBACK_SIZE,
    CHUNK_FALLBACK_OVERLAP,
)

from chonkie import RecursiveChunker, TableChunker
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
from services.ingestion.markdown_cache import (
    save_markdown_cache,
    load_markdown_cache,
    delete_markdown_cache,
    markdown_cache_exists,
)
from config.settings import (
    MARKDOWN_CACHE_ENABLED,
    MARKDOWN_CACHE_S3_BUCKET,
    MARKDOWN_CACHE_PREFIX,
)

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
# Text Cleaning
# ----------------------------------------
def _clean_text(text: str) -> str:
    """Normalize whitespace and strip leading/trailing spaces."""
    text = re.sub(r'\n{3,}', '\n\n', text)   # collapse 3+ newlines to 2
    text = re.sub(r'[ \t]+', ' ', text)       # collapse horizontal whitespace
    return text.strip()





# ----------------------------------------
# Hierarchical Chunking (Parent + Child)
# ----------------------------------------
def _build_parent_chunk(chunks: List[Dict[str, Any]]) -> str:
    """Combine a group of child chunks into a single parent text."""
    return "\n\n".join(c["text"] for c in chunks)


def _assign_parent_ids(
    chunks: List[Dict[str, Any]],
    parent_max_tokens: int = 1024,
) -> List[Dict[str, Any]]:
    """
    Group consecutive child chunks that share the same section_id into
    parent chunks (up to parent_max_tokens).  Adds 'parent_id' and
    'parent_text' fields to every child chunk for later retrieval
    (small-to-big / parent-document retrieval pattern).

    Token count is approximated as len(text) // 4  (1 token ≈ 4 chars),
    avoiding a full tokenizer load in this lightweight path.
    """
    if not chunks:
        return chunks

    def _approx_tokens(text: str) -> int:
        return max(1, len(text) // 4)

    enriched: List[Dict[str, Any]] = []
    group: List[Dict[str, Any]] = []
    group_token_count = 0
    parent_counter = 0

    def _flush_group(group: List[Dict[str, Any]], parent_id: str) -> None:
        parent_text = _build_parent_chunk(group)
        for ch in group:
            ch["parent_id"] = parent_id
            ch["parent_text"] = parent_text
            enriched.append(ch)

    for ch in chunks:
        ch_tokens = _approx_tokens(ch["text"])

        # Start a new parent group when section changes or token budget exceeded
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





# ----------------------------------------
# Table-strip helper
# ----------------------------------------
_TABLE_LINE_RE = re.compile(r'^\s*(\|.*\||-{3,}.*-{3,})\s*$')


def _strip_tables_from_markdown(md_text: str) -> str:
    """
    Remove markdown table blocks from the exported markdown text.
    Tables are separated into their own chunks by TableChunker, so they
    must not appear in the text that is fed into the MarkdownChunker.

    A table block is any run of consecutive lines that match the pipe-table
    pattern (header, separator, and data rows).
    """
    out_lines: List[str] = []
    in_table = False

    for line in md_text.splitlines():
        if _TABLE_LINE_RE.match(line):
            in_table = True          # swallow this line
        else:
            if in_table:
                in_table = False     # table just ended
            out_lines.append(line)

    cleaned = "\n".join(out_lines)
    # Collapse runs of 3+ blank lines left by removed tables
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
    return cleaned.strip()


# ----------------------------------------
# ----------------------------------------
# Markdown Chunker  (replaces HybridChunker)
# ----------------------------------------
def markdown_chunker(markdown_text: str) -> List[Dict[str, Any]]:
    """
    Accepts a raw Markdown string (already exported from Docling, or loaded
    from the S3 cache) and produces semantically clean text chunks via
    chonkie's RecursiveChunker with the "markdown" recipe.

    Tables are stripped before chunking (they are handled separately) and
    chunks are enriched with parent-child IDs for small-to-big retrieval.

    Returns a list of chunk dicts, each with:
        page_no, text, section_id, topic_keywords, parent_id, parent_text
    """
    logger.info("Initializing MarkdownChunker (chonkie RecursiveChunker markdown recipe)...")

    # Strip table blocks — TableChunker owns those
    text_only_md = _strip_tables_from_markdown(markdown_text)

    if not text_only_md:
        logger.warning("No text content left after stripping tables from markdown export.")
        return []

    # Chunk with the markdown recipe
    chunker = RecursiveChunker.from_recipe(
        "markdown",
        chunk_size=CHUNK_MAX_TOKENS,
    )
    raw_chonkie_chunks = chunker.chunk(text_only_md)

    raw_chunks: List[Dict[str, Any]] = []

    for c in raw_chonkie_chunks:
        text = _clean_text(c.text)
        if len(text) < CHUNK_MIN_CHARS:
            logger.debug(f"Dropping tiny chunk ({len(text)} chars): {text[:60]!r}")
            continue

        # Derive a section_id from the first heading found in the chunk
        heading_match = re.search(r'^#{1,6}\s+(.+)$', text, re.MULTILINE)
        if heading_match:
            header_text = heading_match.group(1).strip()
            section_id = hashlib.sha256(header_text.encode("utf-8")).hexdigest()
            keywords = [header_text]
        else:
            section_id = "root"
            keywords = []

        raw_chunks.append({
            "page_no": 1,        # markdown export loses per-element page info
            "text": text,
            "section_id": section_id,
            "topic_keywords": keywords,
        })

    # Hierarchical parent-child enrichment (small-to-big retrieval)
    enriched = _assign_parent_ids(raw_chunks, parent_max_tokens=1024)

    logger.info(f"MarkdownChunker complete: {len(enriched)} child chunks produced.")
    return enriched


# ----------------------------------------
# TXT Chunker (also improved)
# ----------------------------------------
def _chunk_txt_content(content: str) -> List[str]:
    """
    Improved TXT chunking: uses RecursiveCharacterTextSplitter with
    sentence-aware separators instead of a naive double-newline split.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_FALLBACK_SIZE,
        chunk_overlap=CHUNK_FALLBACK_OVERLAP,
        separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""],
        length_function=len,
    )
    return [c.strip() for c in splitter.split_text(content) if len(c.strip()) >= CHUNK_MIN_CHARS]


# ----------------------------------------
# Document Processing
# ----------------------------------------
def get_docling_document(local_pdf_path: str):
    """
    Returns the Docling Document object for the given PDF path,
    configured with ACCURATE table extraction and VLM image descriptions.
    """
    pipeline_options = PdfPipelineOptions()

    pipeline_options.do_table_structure = True
    pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
    pipeline_options.table_structure_options.do_cell_matching = False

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
    doc_name: Optional[str] = None,
    db_name: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    """
    Main entry point for indexing a PDF.

    Flow:
      1. Hash the PDF to compute a deterministic doc_id.
      2. Check S3 Markdown cache (if MARKDOWN_CACHE_ENABLED).
         - Cache HIT  → load markdown + chunk metadata, skip Docling entirely.
         - Cache MISS → run Docling, export markdown + table JSON, save to cache.
      3. Chunk, embed, and return structured page_data dict.
    """
    if doc_name is None:
        doc_name = os.path.basename(local_pdf_path)

    # Step 1: deterministic doc_id
    try:
        with open(local_pdf_path, 'rb') as f:
            file_hash = hashlib.sha256(f.read()).hexdigest()
        doc_id = file_hash
    except Exception as e:
        logger.warning(f"Could not hash {local_pdf_path}, falling back to UUID. Error: {e}")
        doc_id = str(uuid.uuid4())

    # Resolve cache bucket/prefix (per-tenant when db_name is provided)
    cache_bucket = MARKDOWN_CACHE_S3_BUCKET
    cache_prefix = (
        f"{db_name}/markdown_cache" if db_name
        else MARKDOWN_CACHE_PREFIX
    )

    # Step 2: cache check
    if MARKDOWN_CACHE_ENABLED:
        cached = load_markdown_cache(s3, doc_id, cache_bucket, cache_prefix)
        if cached is not None:
            logger.info(
                "Cache HIT for doc_id=%s — skipping Docling, re-embedding from cache.",
                doc_id,
            )
            return _embed_from_cache(
                cached["chunk_metadata"], doc_id, doc_name
            )

    # Step 3: cache miss — run Docling
    logger.info("Cache MISS for doc_id=%s — running Docling conversion.", doc_id)
    try:
        doc = get_docling_document(local_pdf_path)
        result = process_docling_result(
            doc, doc_name, doc_id, s3_bucket, s3_output_prefix,
            cache_bucket=cache_bucket, cache_prefix=cache_prefix,
        )
        return result
    except Exception as e:
        logger.error(f"Error in process_local_pdf: {e}", exc_info=True)
        return {}


def process_docling_result(
    doc,
    doc_name: str,
    doc_id: str,
    s3_bucket: str,
    s3_output_prefix: str,
    cache_bucket: Optional[str] = None,
    cache_prefix: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    """
    Convert a Docling document into structured chunk data, embed everything,
    and (if caching is enabled) persist the Markdown + pre-chunked metadata
    to S3 before returning.
    """

    page_data: Dict[str, Dict[str, Any]] = {}
    # chunk_meta stores the same data WITHOUT embeddings for the cache.
    chunk_meta: Dict[str, Any] = {}
    sections = {}

    try:
        # ── Pass 1: Markdown text chunking ─────────────────────────────
        full_md = doc.export_to_markdown()
        text_chunks = markdown_chunker(full_md)

        for i, ch in enumerate(text_chunks, start=1):
            emb = llm.bedrock_embedding(ch["text"])

            sec_id = ch["section_id"]
            if sec_id not in sections:
                sections[sec_id] = {
                    "text_summary": ch["text"][:1500],
                    "topic_keywords": ch["topic_keywords"]
                }

            entry = {
                "doc_id": doc_id,
                "doc_name": doc_name,
                "page_number": ch["page_no"],
                "chunk_number": i,
                "text": ch["text"],
                "json_table": "",
                "image_path": [],
                "content_type": "text",
                "section_id": sec_id,
                "topic_keywords": ch["topic_keywords"],
                "parent_id": ch.get("parent_id"),
                "parent_text": ch.get("parent_text"),
            }
            # cache entry (no embedding)
            chunk_meta[f"text_{i}"] = entry.copy()
            # live entry (with embedding)
            entry["embedding"] = emb
            page_data[f"text_{i}"] = entry

        # ── Pass 2: Tables & Images ──────────────────────────────────
        table_count = 0
        img_count = 0
        current_section_id = "root"
        current_keywords = []

        for element, level in doc.iterate_items():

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

                    chunker = TableChunker(chunk_size=10)
                    chunks = chunker.chunk(markdown_table)

                    for chunk_idx, chunk in enumerate(chunks, start=1):
                        emb = llm.bedrock_embedding(chunk.text)

                        chunk_key = f"table_{table_count}_{chunk_idx}"
                        entry = {
                            "doc_id": doc_id,
                            "doc_name": doc_name,
                            "page_number": page_num,
                            "chunk_number": 1000 + table_count * 100 + chunk_idx,
                            "text": chunk.text,
                            "json_table": df.to_json(orient="records") if chunk_idx == 1 else "",
                            "image_path": [],
                            "content_type": "table",
                            "section_id": current_section_id,
                            "topic_keywords": current_keywords,
                            "parent_id": None,
                            "parent_text": None,
                        }
                        chunk_meta[chunk_key] = entry.copy()
                        entry["embedding"] = emb
                        page_data[chunk_key] = entry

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

                    entry = {
                        "doc_id": doc_id,
                        "doc_name": doc_name,
                        "page_number": page_num,
                        "chunk_number": 2000 + img_count,
                        "text": caption,
                        "json_table": "",
                        "image_path": [],
                        "content_type": "dense",
                        "section_id": current_section_id,
                        "topic_keywords": current_keywords,
                        "parent_id": None,
                        "parent_text": None,
                    }
                    chunk_meta[f"img_{img_count}"] = entry.copy()
                    entry["embedding"] = emb
                    page_data[f"img_{img_count}"] = entry

                except Exception as e:
                    logger.error(f"Failed to process picture {img_count}: {e}")

        # ── Pass 3: Section-level embeddings ────────────────────────────
        for sec_id, data in sections.items():
            if sec_id != "root":
                emb = llm.bedrock_embedding(data["text_summary"])
                section_entry = {
                    "type": "section",
                    "doc_id": doc_id,
                    "section_id": sec_id,
                    "metadata": {
                        "topic_keywords": data["topic_keywords"],
                        "summary": data["text_summary"][:500]
                    }
                }
                chunk_meta[f"section_{sec_id}"] = section_entry.copy()
                section_entry["embedding"] = emb
                page_data[f"section_{sec_id}"] = section_entry

    except Exception as e:
        logger.error(f"Error in process_docling_result: {e}", exc_info=True)
        return {}

    # ── Persist Markdown cache to S3 (async-safe: boto3 is sync) ────────
    if MARKDOWN_CACHE_ENABLED and cache_bucket and cache_prefix:
        try:
            save_markdown_cache(
                s3_client=s3,
                doc_id=doc_id,
                markdown_text=full_md,
                chunk_metadata=chunk_meta,
                s3_bucket=cache_bucket,
                cache_prefix=cache_prefix,
            )
        except Exception as e:
            # Cache write failure must NOT break indexing
            logger.warning("Failed to write markdown cache for doc_id=%s: %s", doc_id, e)

    return page_data


# ------------------------------------------------------------------ #
#  Re-embed from cache (no Docling)                                   #
# ------------------------------------------------------------------ #

def _embed_from_cache(
    chunk_meta: Dict[str, Any],
    doc_id: str,
    doc_name: str,
) -> Dict[str, Dict[str, Any]]:
    """
    Given pre-chunked metadata loaded from the S3 cache, re-embed every
    chunk and return a complete page_data dict ready for pgvector insertion.

    This path completely avoids Docling — only the embedding model is called.
    """
    logger.info("Re-embedding %d chunks from cache for doc_id=%s", len(chunk_meta), doc_id)
    page_data: Dict[str, Dict[str, Any]] = {}

    for key, entry in chunk_meta.items():
        ctype = entry.get("type") or entry.get("content_type", "text")

        if ctype == "section":
            # Re-embed from the section summary stored in metadata
            summary = entry.get("metadata", {}).get("summary", "")
            if summary:
                emb = llm.bedrock_embedding(summary)
                page_data[key] = {**entry, "embedding": emb}
            continue

        text_to_embed = entry.get("text", "")
        if not text_to_embed:
            logger.warning("Skipping cache chunk %s: empty text.", key)
            continue

        try:
            emb = llm.bedrock_embedding(text_to_embed[:20000])
        except Exception as e:
            logger.error("Embedding failed for cache chunk %s: %s", key, e)
            continue

        page_data[key] = {**entry, "embedding": emb}

    logger.info("Re-embedding complete: %d chunks embedded from cache.", len(page_data))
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
            s3.download_file(Bucket=s3_bucket, Key=s3_key, Filename=local_path)
        except Exception as e:
            raise RuntimeError(f"Failed to download {s3_key} from s3://{s3_bucket}: {e}")

        with open(local_path, "r", encoding="utf-8") as f:
            content = f.read().strip()

        # Improved: sentence-aware splitter instead of naive double-newline split
        chunks = _chunk_txt_content(content)

        results = []
        for i, chunk in enumerate(chunks, start=1):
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
