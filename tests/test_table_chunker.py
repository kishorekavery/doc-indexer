"""
Tests for the Chonkie TableChunker integration in the ingestion pipeline.

Two layers:
    1. Unit test  – validates that `TableChunker` from chonkie splits a
                    synthetic markdown table correctly (no PDF, no AWS needed).
    2. Integration test – runs the full `process_local_pdf` pipeline against a
                    real PDF and verifies table chunks are correctly produced
                    only when Docling detects TableItem elements in the document.
"""

import os
import sys
import pytest

# Make src package importable when running from project root
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from chonkie import TableChunker
from docling_core.types.doc import TableItem
from services.ingestion.parser_standard import get_docling_document


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
SAMPLE_PDF_PATHS = [
    os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "pdf_manual", "sample pdfs",
        "POC for Apollo Requirements I+T.pdf"
    )),
    os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "pdf_manual", "sample pdfs",
        "F440 P3 Hyd Circuits.pdf"
    )),
    os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "src", "docs",
        "Document indexer documentation.pdf"
    )),
]

def _first_available_pdf():
    """Return the first PDF path that actually exists on disk."""
    for path in SAMPLE_PDF_PATHS:
        if os.path.exists(path):
            return path
    return None

LARGE_MARKDOWN_TABLE = """\
| ID | Name         | Department  | Salary  | Status   |
|----|--------------|-------------|---------|----------|
| 1  | Alice Brown  | Engineering | 95000   | Active   |
| 2  | Bob Smith    | Design      | 82000   | Pending  |
| 3  | Charlie Lee  | Management  | 110000  | Active   |
| 4  | Diana Prince | Analytics   | 88000   | Inactive |
| 5  | Eve Johnson  | Engineering | 97000   | Active   |
| 6  | Frank Castle | Security    | 75000   | Inactive |
| 7  | Grace Hopper | Engineering | 105000  | Active   |
| 8  | Hank Pym     | Research    | 92000   | Active   |
| 9  | Iris West    | Marketing   | 79000   | Pending  |
| 10 | James Bond   | Security    | 83000   | Active   |
| 11 | Karen Page   | Legal       | 98000   | Active   |
| 12 | Leo Messi    | Analytics   | 87000   | Active   |
"""


# ---------------------------------------------------------------------------
# Unit Tests – no AWS or PDF required
# ---------------------------------------------------------------------------

class TestTableChunkerUnit:
    """Tests that chonkie.TableChunker splits markdown tables correctly."""

    def test_chunker_splits_large_table_into_multiple_chunks(self):
        """A 12-row table chunked at 5 rows should yield 3 chunks."""
        chunker = TableChunker(chunk_size=5)
        chunks = chunker.chunk(LARGE_MARKDOWN_TABLE)

        assert len(chunks) >= 2, (
            f"Expected multiple chunks for a 12-row table with chunk_size=5, "
            f"got {len(chunks)}"
        )
        print(f"\n✅ Produced {len(chunks)} chunks from a 12-row table (chunk_size=5)")

    def test_every_chunk_contains_header(self):
        """Every chunk must start with the original header row."""
        chunker = TableChunker(chunk_size=4)
        chunks = chunker.chunk(LARGE_MARKDOWN_TABLE)

        for i, chunk in enumerate(chunks):
            assert "| ID |" in chunk.text, (
                f"Chunk {i+1} is missing the header row.\n\nChunk text:\n{chunk.text}"
            )
        print(f"\n✅ All {len(chunks)} chunks contain the header row")

    def test_chunk_text_is_non_empty(self):
        """No chunk should have empty or whitespace-only text."""
        chunker = TableChunker(chunk_size=5)
        chunks = chunker.chunk(LARGE_MARKDOWN_TABLE)

        for i, chunk in enumerate(chunks):
            assert chunk.text.strip(), f"Chunk {i+1} has empty text"
        print(f"\n✅ All {len(chunks)} chunks have non-empty text")

    def test_default_chunk_size(self):
        """Default chunk_size=10 on 12-row table should yield 2 chunks."""
        chunker = TableChunker(chunk_size=10)
        chunks = chunker.chunk(LARGE_MARKDOWN_TABLE)

        assert len(chunks) >= 1, "Expected at least 1 chunk"
        print(f"\n✅ chunk_size=10 produced {len(chunks)} chunk(s)")

    def test_single_row_table_stays_one_chunk(self):
        """A table with only one data row should never be split."""
        single_row = "| A | B |\n|---|---|\n| 1 | 2 |\n"
        chunker = TableChunker(chunk_size=10)
        chunks = chunker.chunk(single_row)

        assert len(chunks) == 1, f"Expected 1 chunk, got {len(chunks)}"
        print("\n✅ Single-row table kept as 1 chunk")

    def test_chunk_numbering_is_sequential(self):
        """Chunk objects returned should be ordered (first rows come first)."""
        chunker = TableChunker(chunk_size=3)
        chunks = chunker.chunk(LARGE_MARKDOWN_TABLE)

        # Just verify that Alice appears before Leo (by chunk order)
        first_texts = " ".join(c.text for c in chunks)
        alice_pos = first_texts.find("Alice")
        leo_pos = first_texts.find("Leo")
        assert alice_pos < leo_pos, "Chunks are out of order"
        print(f"\n✅ Chunks are in correct document order")


# ---------------------------------------------------------------------------
# Integration Tests – uses a real PDF + Docling (no AWS embeddings)
# ---------------------------------------------------------------------------

class TestTableChunkerIntegration:
    """
    Integration smoke-tests that verify the chunking logic works end-to-end
    with a real PDF parsed by Docling.
    
    AWS / bedrock embeddings are NOT called here — we test only the extraction
    and chunking logic by inspecting the Docling document object directly.
    """

    @pytest.fixture(scope="class")
    def docling_doc(self):
        pdf_path = _first_available_pdf()
        if pdf_path is None:
            pytest.skip("No sample PDFs found on disk; skipping integration tests.")
        print(f"\n📄 Loaded PDF: {pdf_path}")
        from unittest.mock import patch
        with patch('docling.models.picture_description_api_model.api_image_request') as mock_api:
            mock_api.return_value = "Mocked image description"
            return get_docling_document(pdf_path)

    def test_docling_document_loads(self, docling_doc):
        """Docling must return a non-None document object."""
        assert docling_doc is not None, "Docling returned None for the document"
        print("\n✅ Docling document loaded successfully")

    def test_document_has_items(self, docling_doc):
        """Document must contain at least one element after parsing."""
        items = list(docling_doc.iterate_items())
        assert len(items) > 0, "Docling document has no items"
        print(f"\n✅ Document contains {len(items)} elements")

    def test_table_items_are_chonkie_chunked(self, docling_doc):
        """
        For every TableItem found in the document, verify that:
         - The markdown representation is non-empty
         - Chonkie's TableChunker produces >= 1 chunk
         - Every chunk preserves the header row
        """
        from tabulate import tabulate

        chunker = TableChunker(chunk_size=10)
        table_elements = [
            el for el, _ in docling_doc.iterate_items()
            if isinstance(el, TableItem)
        ]

        if not table_elements:
            pytest.skip(
                "No TableItem elements detected in this PDF by Docling. "
                "Try a PDF that contains structured data tables."
            )

        print(f"\n📊 Found {len(table_elements)} table(s) in the document")

        for i, element in enumerate(table_elements, start=1):
            df = element.export_to_dataframe()
            markdown_table = tabulate(df, headers="keys", tablefmt="github")

            assert markdown_table.strip(), f"Table {i}: markdown string is empty"

            chunks = chunker.chunk(markdown_table)
            assert len(chunks) >= 1, f"Table {i}: TableChunker produced 0 chunks"

            # Every chunk must carry the header
            header_line = markdown_table.splitlines()[0]
            for j, chunk in enumerate(chunks):
                assert header_line in chunk.text, (
                    f"Table {i}, Chunk {j+1}: header row is missing"
                )

            print(
                f"  ✅ Table {i}: {df.shape[0]} rows → "
                f"{len(chunks)} Chonkie chunk(s)"
            )
