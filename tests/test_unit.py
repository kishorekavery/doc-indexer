import sys
import os
import pytest
from unittest.mock import MagicMock, patch
import fitz

# Create a dummy PDF for testing
def create_dummy_pdf(filename="test.pdf", pages=3):
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((50, 50), f"This is page {i+1}")
    doc.save(filename)
    doc.close()
    return filename

def test_smart_routing():
    # We need to add 'src' to sys.path to mimic running from root
    src_path = os.path.join(os.getcwd(), 'src')
    if src_path not in sys.path:
        sys.path.append(src_path)

    # Use patch.dict to safely mock modules during the test
    with patch.dict(sys.modules, {
        'services.llm.aws': MagicMock(),
        'config.logging': MagicMock()
    }):
        # Now import the module to test
        from services.ingestion.parser_smart import smart_parse_s3

        pdf_name = create_dummy_pdf()
        print(f"Created dummy PDF: {pdf_name}")

        # Mock dependencies
        with patch('services.ingestion.parser_smart.s3') as mock_s3, \
             patch('services.ingestion.parser_smart.llm') as mock_llm, \
             patch('services.ingestion.parser_smart.get_docling_document') as mock_get_doc, \
             patch('services.ingestion.parser_smart.process_docling_result') as mock_process_doc, \
             patch('services.ingestion.parser_smart.chunk_text') as mock_chunking:

            # Strategy: Don't mock open for the PDF file itself, only for S3 download
            def side_effect_download(bucket, key, fileobj):
                with open(pdf_name, 'rb') as f:
                    fileobj.write(f.read())
            
            mock_s3.download_fileobj.side_effect = side_effect_download
            
            # Mock LLM methods
            mock_llm.bedrock_invoke.side_effect = ["NO", "YES", "Extracted Markdown Content", "NO"]
            mock_llm.bedrock_embedding.return_value = [0.1, 0.2, 0.3]
            
            # Mock Chunking
            mock_chunking.return_value = [{"text": "Chunk 1", "page": 2}, {"text": "Chunk 2", "page": 2}]
            
            # Mock process_docling_result
            mock_process_doc.return_value = {"1_1": {"text": "Page 1 Content", "page_number": 1, "page_type": "standard"}}
            
            print("\n--- Starting Test Run ---")
            result = smart_parse_s3("bucket", "test.pdf", "prefix")
            print("--- Test Run Complete ---\n")
            
            # Verification
            print("Verifying Page 1 (Standard)...")
            assert any(v.get("page_number") == 1 for v in result.values())

            print("Verifying Page 2 (Dense) Payload...")
            assert "2_dense_1" in result and "2_dense_2" in result
            assert result["2_dense_1"]["embedding"] == [0.1, 0.2, 0.3]

        # Cleanup
        if os.path.exists(pdf_name):
            os.remove(pdf_name)
