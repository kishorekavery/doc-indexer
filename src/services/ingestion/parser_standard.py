# import os
# import uuid
# import math
# import fitz
# from PIL import Image, ImageDraw, ImageFont
# from config.log import get_logger
# from services.llm.llm_service import LLMService
# from docling.document_converter import DocumentConverter
# from langchain_text_splitters import MarkdownHeaderTextSplitter
# import tempfile
# import re
# import torch
# import time
# from huggingface_hub import snapshot_download
# from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
# from docling.document_converter import DocumentConverter, InputFormat, PdfFormatOption
# from typing import Dict, Any, List
# from services.llm.utils import s3client

# logger = get_logger(__name__)
# llm = LLMService()

# s3_client = s3client()

# ##minimal overlapping chunks
# # def semantic_chunking(page_contents, max_words=350, overlap_words=50):
# #     splitter = MarkdownHeaderTextSplitter(headers_to_split_on=[
# #         ("#", "Header 1"), 
# #         ("##", "Header 2")
# #     ])
    
# #     chunks = []

# #     for page_num, page in enumerate(page_contents, start=1):
# #         split_chunks = splitter.split_text(page['text'])

# #         current_chunk_words = []
# #         current_header = None

# #         for item in split_chunks:
# #             header = item.metadata.get("Header 2", "")
# #             content_words = item.page_content.strip().split()

# #             # Add header only when it changes
# #             if header and header != current_header:
# #                 if current_chunk_words:
# #                     chunks.append({
# #                         "page_no": page_num,
# #                         "text": f"{current_header}\n{' '.join(current_chunk_words)}" if current_header else ' '.join(current_chunk_words)
# #                     })
# #                 current_chunk_words = []
# #                 current_header = header

# #             for word in content_words:
# #                 current_chunk_words.append(word)
# #                 if len(current_chunk_words) >= max_words:
# #                     chunk_text = f"{current_header}\n{' '.join(current_chunk_words)}" if current_header else ' '.join(current_chunk_words)
# #                     chunks.append({
# #                         "page_no": page_num,
# #                         "text": chunk_text.strip()
# #                     })
# #                     # Start new chunk with overlap
# #                     current_chunk_words = current_chunk_words[-overlap_words:] if overlap_words else []

# #         # Final leftover chunk
# #         if current_chunk_words:
# #             chunk_text = f"{current_header}\n{' '.join(current_chunk_words)}" if current_header else ' '.join(current_chunk_words)
# #             chunks.append({
# #                 "page_no": page_num,
# #                 "text": chunk_text.strip()
# #             })

# #     return chunks

# ## overlapping chunks advance
# # def semantic_chunking(page_contents, 
# #                       absolute_min_words=50, 
# #                       overlap_words=70,
# #                       max_words=1500):  

# #     splitter = MarkdownHeaderTextSplitter(headers_to_split_on=[
# #         ("#", "Header 1"),
# #         ("##", "Header 2")
# #     ])

# #     chunks = []

# #     for page_num, page in enumerate(page_contents, start=1):
# #         split_chunks = splitter.split_text(page['text'])

# #         current_chunk_words = []
# #         current_header = None

# #         for idx, item in enumerate(split_chunks):
# #             header = item.metadata.get("Header 2", "")
# #             content_words = item.page_content.strip().split()

# #             # Flush when header changes
# #             if header and header != current_header:
# #                 if len(current_chunk_words) >= absolute_min_words:
# #                     chunk_text = f"{current_header}\n{' '.join(current_chunk_words)}" if current_header else ' '.join(current_chunk_words)
# #                     chunks.append({
# #                         "page_no": page_num,
# #                         "text": chunk_text.strip()
# #                     })
# #                     current_chunk_words = current_chunk_words[-overlap_words:]

# #                 current_header = header

# #             # Append words
# #             for word in content_words:
# #                 current_chunk_words.append(word)

# #                 if len(current_chunk_words) >= max_words:
# #                     chunk_text = f"{current_header}\n{' '.join(current_chunk_words)}" if current_header else ' '.join(current_chunk_words)
# #                     chunks.append({
# #                         "page_no": page_num,
# #                         "text": chunk_text.strip()
# #                     })
# #                     current_chunk_words = current_chunk_words[-overlap_words:]

# #         # Flush leftover chunk
# #         if current_chunk_words:
# #             chunk_text = f"{current_header}\n{' '.join(current_chunk_words)}" if current_header else ' '.join(current_chunk_words)
# #             chunks.append({
# #                 "page_no": page_num,
# #                 "text": chunk_text.strip()
# #             })

# #     return chunks

# def semantic_chunking(page_contents, absolute_min_words=50, overlap_words=70):
#     splitter = MarkdownHeaderTextSplitter(headers_to_split_on=[
#         ("#", "Header 1"),
#         ("##", "Header 2")
#     ])

#     chunks = []

#     for page_num, page in enumerate(page_contents, start=1):
#         split_chunks = splitter.split_text(page['text'])

#         current_chunk_words = []
#         current_header = None

#         for idx, item in enumerate(split_chunks):
#             header = item.metadata.get("Header 2", "")
#             content_words = item.page_content.strip().split()

#             # If header changed, flush previous chunk if >= absolute_min_words,
#             # else accumulate to avoid tiny chunks
#             if header and header != current_header:
#                 if len(current_chunk_words) >= absolute_min_words:
#                     chunk_text = f"{current_header}\n{' '.join(current_chunk_words)}" if current_header else ' '.join(current_chunk_words)
#                     chunks.append({
#                         "page_no": page_num,
#                         "text": chunk_text.strip()
#                     })
#                     # Keep overlap words for context (optional, you can remove overlap logic here)
#                     current_chunk_words = current_chunk_words[-overlap_words:] if overlap_words else []
#                 # If chunk smaller than absolute_min_words, do not flush, keep accumulating
#                 current_header = header

#             current_chunk_words.extend(content_words)

#         # Flush leftover chunk at end of page
#         if current_chunk_words:
#             chunk_text = f"{current_header}\n{' '.join(current_chunk_words)}" if current_header else ' '.join(current_chunk_words)
#             chunks.append({
#                 "page_no": page_num,
#                 "text": chunk_text.strip()
#             })

#     return chunks


# def create_collage_with_tags(image_paths, output_path, padding=10, bg_color=(255, 255, 255), font_size=20):
#     if not image_paths:
#         return None

#     images = [Image.open(p).convert("RGB") for p in image_paths]
#     img_width, img_height = images[0].size
#     images = [img.resize((img_width, img_height)) for img in images]

#     cols = math.ceil(math.sqrt(len(images)))
#     rows = math.ceil(len(images) / cols)

#     collage_width = cols * img_width + (cols + 1) * padding
#     collage_height = rows * img_height + (rows + 1) * padding

#     collage = Image.new("RGB", (collage_width, collage_height), color=bg_color)

#     try:
#         font = ImageFont.truetype("arial.ttf", font_size)
#     except IOError:
#         font = ImageFont.load_default()

#     for idx, img in enumerate(images):
#         draw = ImageDraw.Draw(img)
#         label = f"Image {idx + 1}"
#         draw.rectangle([5, 5, 5 + font_size * len(label) // 1.8, 5 + font_size + 4], fill=(255, 255, 255))
#         draw.text((8, 8), label, fill=(0, 0, 0), font=font)

#         row = idx // cols
#         col = idx % cols
#         x = padding + col * (img_width + padding)
#         y = padding + row * (img_height + padding)
#         collage.paste(img, (x, y))

#     collage.save(output_path)
#     return output_path

# def txt_handler(s3_bucket, s3_key):
#     file_name = os.path.basename(s3_key)

#     doc_id = str(uuid.uuid4())
#     with tempfile.TemporaryDirectory() as tmpdir:
#         local_path = os.path.join(tmpdir, file_name)

#         try:
#             s3_client.download_file(Bucket=s3_bucket, Key=s3_key, Filename=local_path)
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
#                 results.append({
#                     "file_id": doc_id,
#                     "file_name": file_name,
#                     "chunk_number": i,
#                     "text": chunk,
#                     "embedding":llm.invoke_embedding_model(chunk)
#                 })

#         return results

# def download_rapidocr_models():
#     print(" --- Downloading RapidOCR models from Hugging Face... --- ")
#     start_time = time.time()

#     model_dir = snapshot_download(repo_id="SWHL/RapidOCR")
#     det_model = os.path.join(model_dir, "PP-OCRv4", "en_PP-OCRv3_det_infer.onnx")
#     rec_model = os.path.join(model_dir, "PP-OCRv4", "ch_PP-OCRv4_rec_server_infer.onnx")
#     cls_model = os.path.join(model_dir, "PP-OCRv3", "ch_ppocr_mobile_v2.0_cls_train.onnx")

#     elapsed = time.time() - start_time
#     print(f"--- Model download completed in {elapsed:.2f} seconds. ---\n")

#     return {
#         "det_model": det_model,
#         "rec_model": rec_model,
#         "cls_model": cls_model,
#     }

# def convert_with_rapidocr(pdf_path: str, models: dict):

#     print(f" Running Rapid OCR on: {pdf_path} ")
#     start_time = time.time()

#     ocr_opts = RapidOcrOptions(
#         det_model_path=models["det_model"],
#         rec_model_path=models["rec_model"],
#         cls_model_path=models["cls_model"],
#     )

#     pipeline_opts = PdfPipelineOptions(ocr_options=ocr_opts)

#     converter = DocumentConverter(
#         format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_opts)}
#     )

#     result = converter.convert(source=pdf_path)

#     return result

# def process_local_pdf(local_pdf_path, s3_bucket, s3_output_prefix, doc_name=None):
#     if doc_name is None:
#         doc_name = os.path.basename(local_pdf_path)
    
#     doc_id = str(uuid.uuid4())
#     page_data = {}

#     try:
#         if torch.cuda.is_available():
#             print(" --- Running in Cuda --- ")
#             models = download_rapidocr_models()
#             result = convert_with_rapidocr(local_pdf_path,models)    
#         else:
#             print(f" Running EasyOCR on: {local_pdf_path}")
#             start_time = time.time()
#             converter = DocumentConverter()
#             result = converter.convert(local_pdf_path)
#             elapsed = time.time() - start_time
#             print(f" --- EasyOCR completed in {elapsed:.2f} seconds. ---\n")

#         doc = result.document
#         pdf_doc = fitz.open(local_pdf_path)

#         markdown_by_page = [doc.export_to_markdown(page_no=i).replace("<!-- image -->","") for i in range(1, len(doc.pages) + 1)]

#         images_by_page = {}

#         # Capture Full Page Image
#         for i in range(len(pdf_doc)):
#             page_num = i + 1
#             page = pdf_doc.load_page(i)
            
#             # Generate full page screenshot
#             pix = page.get_pixmap(dpi=150)
#             output_filename = f"{doc_name}_FullPage_{page_num}.png"
            
#             # Determine temp path
#             temp_output_folder = os.path.dirname(local_pdf_path)
#             local_img_path = os.path.join(temp_output_folder, output_filename)
            
#             # Save locally
#             pix.save(local_img_path)
            
#             # Upload to S3
#             s3_img_key = os.path.join(s3_output_prefix, f"images/{output_filename}")
#             s3_client.upload_file(local_img_path, s3_bucket, s3_img_key)
            
#             # Add to index
#             images_by_page.setdefault(page_num, []).append(f"s3://{s3_bucket}/{s3_img_key}")
#         for pic_item in doc.pictures:
#             prov = pic_item.prov[0]
#             # Docling page numbers are 1-based, but we iterate 0-based for list access if needed, 
#             # or just use prov.page_no directly. prov.page_no is 1-based.
#             # However, when using fitz load_page, it expects 0-based index.
#             page_index = prov.page_no - 1 
#             bbox = prov.bbox

#             if page_index >= len(pdf_doc):
#                 continue
                
#             page = pdf_doc.load_page(page_index)
#             height = page.mediabox_size.y
#             fitz_bbox = (bbox.l, height - bbox.t, bbox.r, height - bbox.b)

#             pixmap = page.get_pixmap(clip=fitz.Rect(fitz_bbox), dpi=300)
#             image_index = len(images_by_page.get(page_index + 1, [])) + 1
#             output_filename = f"{doc_name}_Page{page_index + 1}_{image_index}.png"

#             # Use the directory of the local_pdf_path for temp images
#             temp_output_folder = os.path.dirname(local_pdf_path)
#             local_img_path = os.path.join(temp_output_folder, output_filename)

#             # Convert Pixmap to PIL Image
#             img = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)

#             # Draw label
#             draw = ImageDraw.Draw(img)
#             label = f"{doc_name} - Page {page_index + 1}"

#             # Dynamically calculate font size relative to image width
#             base_font_size = max(12, img.width // 40)  # Adjust divisor as needed

#             try:
#                 font = ImageFont.truetype("arial.ttf", base_font_size)
#             except IOError:
#                 font = ImageFont.load_default()

#             # Measure text box size
#             text_bbox = font.getbbox(label)
#             text_width = text_bbox[2] - text_bbox[0]
#             text_height = text_bbox[3] - text_bbox[1]

#             padding = 10
#             draw.rectangle(
#                 [padding, padding, padding + text_width + 10, padding + text_height + 10],
#                 fill=(255, 255, 255)
#             )
#             draw.text((padding + 5, padding + 5), label, fill=(0, 0, 0), font=font)

#             # Save labeled image
#             img.save(local_img_path)

#             s3_img_key = os.path.join(s3_output_prefix, f"images/{output_filename}")
#             s3_client.upload_file(local_img_path, s3_bucket, s3_img_key)

#             images_by_page.setdefault(page_index + 1, []).append(f"s3://{s3_bucket}/{s3_img_key}")

#         chunked_pages = {
#             i: semantic_chunking([{"page": i, "text": md}])
#             for i, md in enumerate(markdown_by_page)
#         }

#         embeddings_by_page = {
#             i: [llm.invoke_embedding_model(chunk['text']) for chunk in chunked_pages[i]]
#             for i in chunked_pages
#         }

#         for i in chunked_pages:
#             for j, chunk in enumerate(chunked_pages[i], start=1):
#                 page_data[f"{i+1}_{j}"] = {
#                     "doc_id": doc_id,
#                     "doc_name": doc_name,
#                     "page_number": i+1,
#                     "chunk_number": j,
#                     "text": chunk['text'],
#                     "image_path": images_by_page.get(i+1, []),
#                     "embedding": embeddings_by_page[i][j-1] if embeddings_by_page[i] else None
#                 }

#     except Exception as e:
#         logger.error(f"Error in process_local_pdf: {e}", exc_info=True)
#         return {}

#     return page_data

# def docling_pdf_s3(s3_bucket, s3_pdf_key, s3_output_prefix, temp_output_folder="/tmp/docling"):
#     os.makedirs(temp_output_folder, exist_ok=True)

#     doc_name = os.path.basename(s3_pdf_key)
#     local_pdf_path = os.path.join(temp_output_folder, doc_name)

#     try:
#         with open(local_pdf_path, "wb") as f:
#             s3_client.download_fileobj(s3_bucket, s3_pdf_key, f)
            
#         return process_local_pdf(local_pdf_path, s3_bucket, s3_output_prefix)

#     except Exception as e:
#         logger.error(f"Error in docling_pdf_s3: {e}", exc_info=True)
#         return {}



# parser_standard.py

import os
import uuid
import math
import fitz
from PIL import Image, ImageDraw, ImageFont
from config.log import get_logger
from docling.document_converter import DocumentConverter
from langchain_text_splitters import MarkdownHeaderTextSplitter
import tempfile
import re
import torch
import time
from huggingface_hub import snapshot_download
from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions, TableFormerMode
from docling.document_converter import InputFormat, PdfFormatOption
from typing import Dict, Any, List, Optional

from services.llm.s3_utils import s3client
from services.llm.llm_service import LLMService
# from services.llm.aws import invoke_embedding_model, get_bedrock_client  # ensure available in your codebase

logger = get_logger(__name__)
s3 = s3client()
llm = LLMService()

#chunking
def chunk_text(
    page_num: int,
    text: str,
    *,
    strategy: str = "markdown_headers",
    absolute_min_words: int = 50,
    overlap_words: int = 70,
) -> List[Dict[str, Any]]:
    """
    Returns: [{"page_no": int, "text": str}, ...]
    """
    if not text or not text.strip():
        return []

    if strategy == "markdown_headers":
        splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[("#", "Header 1"), ("##", "Header 2")]
        )

        # The splitter returns objects with .page_content and .metadata
        split_chunks = splitter.split_text(text)

        chunks: List[Dict[str, Any]] = []
        current_chunk_words: List[str] = []
        current_header: Optional[str] = None

        for item in split_chunks:
            header = item.metadata.get("Header 2", "") or item.metadata.get("Header 1", "")
            content_words = item.page_content.strip().split()

            # header change => flush (if enough words)
            if header and header != current_header:
                if len(current_chunk_words) >= absolute_min_words:
                    chunk_txt = (
                        f"{current_header}\n" + " ".join(current_chunk_words)
                        if current_header else " ".join(current_chunk_words)
                    )
                    chunks.append({"page_no": page_num, "text": chunk_txt.strip()})

                    current_chunk_words = current_chunk_words[-overlap_words:] if overlap_words else []

                current_header = header

            current_chunk_words.extend(content_words)

        # final flush
        if current_chunk_words:
            chunk_txt = (
                f"{current_header}\n" + " ".join(current_chunk_words)
                if current_header else " ".join(current_chunk_words)
            )
            chunks.append({"page_no": page_num, "text": chunk_txt.strip()})

        return chunks

    elif strategy == "double_newline":
        parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        return [{"page_no": page_num, "text": p} for p in parts]

    else:
        raise ValueError(f"Unknown chunking strategy: {strategy}")


def process_local_pdf(
    local_pdf_path: str,
    s3_bucket: str,
    s3_output_prefix: str,
    doc_name: Optional[str] = None,
    *,
    doc_id: Optional[str] = None,                 
    chunk_strategy: str = "markdown_headers",      
    chunk_kwargs: Optional[dict] = None,           
) -> Dict[str, Dict[str, Any]]:
    if doc_name is None:
        doc_name = os.path.basename(local_pdf_path)

    if doc_id is None:
        doc_id = str(uuid.uuid4())

    if chunk_kwargs is None:
        chunk_kwargs = {}

    page_data: Dict[str, Dict[str, Any]] = {}

    try:
        # OCR / conversion
        pipeline_options = PdfPipelineOptions(do_table_structure=True)
        pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
        pipeline_options.table_structure_options.do_cell_matching = False

        if torch.cuda.is_available():
             converter = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
            )
             result = converter.convert(local_pdf_path)
        else:
            converter = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
            )
            result = converter.convert(local_pdf_path)

        doc = result.document
        return process_docling_result(doc, doc_name or os.path.basename(local_pdf_path), doc_id, s3_bucket, s3_output_prefix, chunk_strategy, chunk_kwargs)

    except Exception as e:
        logger.error(f"Error in process_local_pdf: {e}", exc_info=True)
        return {}


def get_docling_document(local_pdf_path: str):
    """
    Returns the Docling Document object for the given PDF path,
    configured with ACCURATE table extraction.
    """
    pipeline_options = PdfPipelineOptions(do_table_structure=True)
    pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
    pipeline_options.table_structure_options.do_cell_matching = False

    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
    )
    result = converter.convert(local_pdf_path)
    return result.document


def process_docling_result(
    doc,
    doc_name: str,
    doc_id: str,
    s3_bucket: str,
    s3_output_prefix: str,
    chunk_strategy: str = "markdown_headers",
    chunk_kwargs: Optional[dict] = None,
) -> Dict[str, Dict[str, Any]]:
    
    if chunk_kwargs is None:
        chunk_kwargs = {}

    page_data: Dict[str, Dict[str, Any]] = {}

    try:
        # 1. Text Chunks (Page by Page)
        markdown_by_page = [
            doc.export_to_markdown(page_no=i).replace("<!-- image -->", "")
            for i in range(1, len(doc.pages) + 1)
        ]

        # Images (simplified for this refactor, relying on existing logic if needed or skipping if handled by caller)
        # Note: In the smart parser flow, image handling might be split. 
        # For now, we assume this function populates standard text chunks.

        for i, md in enumerate(markdown_by_page, start=1):
            chunks = chunk_text(i, md, strategy=chunk_strategy, **chunk_kwargs)
            for j, ch in enumerate(chunks, start=1):
                emb = llm.bedrock_embedding(ch["text"])
                page_data[f"{i}_{j}"] = {
                    "doc_id": doc_id,
                    "doc_name": doc_name,
                    "page_number": i,
                    "chunk_number": j,
                    "text": ch["text"],
                    "image_path": [], # Caller or separate process handles images if needed
                    "embedding": emb,
                    "page_type": "standard",
                }

        # 2. Separate Tables
        from tabulate import tabulate
        for i, table in enumerate(doc.tables, 1):
             # Identify page number for the table
             # Docling tables have location provenance
             prov = table.prov[0] if table.prov else None
             page_num = prov.page_no if prov else 0
             
             df = table.export_to_dataframe()
             markdown_table = tabulate(df, headers='keys', tablefmt='github')
             
             # Create a specialized chunk for the table
             table_uuid = str(uuid.uuid4())
             emb = llm.bedrock_embedding(markdown_table)
             
             # Use a distinct key prefix 't'
             page_data[f"t_{i}"] = {
                "doc_id": doc_id,
                "doc_name": doc_name,
                "page_number": page_num,
                "chunk_number": 1000 + i, # arbitrary offset to avoid collision or denote type
                "text": markdown_table,
                "image_path": [], 
                "embedding": emb,
                "page_type": "table"
             }

    except Exception as e:
        logger.error(f"Error in process_docling_result: {e}", exc_info=True)
        return {}

    return page_data


def txt_handler(s3_bucket, s3_key):
    file_name = os.path.basename(s3_key)

    doc_id = str(uuid.uuid4())
    with tempfile.TemporaryDirectory() as tmpdir:
        local_path = os.path.join(tmpdir, file_name)

        try:
            s3_client.download_file(Bucket=s3_bucket, Key=s3_key, Filename=local_path)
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
                results.append({
                    "file_id": doc_id,
                    "file_name": file_name,
                    "chunk_number": i,
                    "text": chunk,
                    "embedding":llm.bedrock_embedding(chunk)
                })  

        return results
