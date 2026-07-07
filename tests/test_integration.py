import sys
import asyncio
import json
import os
import pytest
from unittest.mock import MagicMock, AsyncMock, patch

# -----------------------------------------------------------------------------
# Test Cases
# -----------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_save_pdf_to_postgres():
    print("Testing save_pdf_to_postgres...")

    # Mock Data
    db_name = "test_db"
    data_dict = {
        1: {
            "doc_id": "doc_123",
            "doc_name": "test_doc.pdf",
            "text": "Sample text content",
            "image_path": ["img1.png", "img2.png"],
            "page_number": 1,
            "embedding": [0.1, 0.2, 0.3],
            "chunk_number": 0
        },
         2: {
            # Missing embedding, should be skipped
            "doc_id": "doc_124",
            "embedding": None 
        }
    }

    # Setup connection mock
    mock_db_connection = MagicMock()
    mock_db_connection.get_postgres_connection = AsyncMock()
    
    # Mock 'config.settings'
    mock_settings = MagicMock()
    mock_settings.TABLE_NAME = "knowledge_base_document"
    mock_settings.SCHEMA = "ai"

    # Mock 'config.log'
    mock_log = MagicMock()

    # Mock 'utils.yaml_loader' to return expected queries
    mock_yaml_loader = MagicMock()
    mock_queries = {
        "db": {
            "insert": {
                "text_chunk": {"query": "INSERT INTO {schema}.text_chunks (doc_id, doc_name, page_number, chunk_number, section_id, topic_keywords, text, parent_id, parent_text, embedding) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)"},
                "txt": {"query": "INSERT INTO {schema}.{table_name} (doc_id, doc_name, text, embedding, chunk_number) VALUES ($1, $2, $3, $4, $5)"}
            }
        }
    }
    mock_yaml_loader.load_yaml.return_value = mock_queries

    # We need to add 'src' to sys.path to mimic running from root
    src_path = os.path.join(os.getcwd(), 'src')
    if src_path not in sys.path:
        sys.path.append(src_path)

    # Use patch.dict to safely mock modules during the test
    with patch.dict(sys.modules, {
        "db.connection": mock_db_connection,
        "config.settings": mock_settings,
        "config.log": mock_log,
        "utils.yaml_loader": mock_yaml_loader
    }):
        # Import manager inside the patch context
        from services.ingestion import manager # type: ignore

        # Setup connection mock
        mock_conn = MagicMock()
        mock_conn.execute = AsyncMock()
        mock_conn.close = AsyncMock()
        mock_conn.fetchval = AsyncMock(return_value=None)
        
        mock_transaction = MagicMock()
        mock_transaction.__aenter__ = AsyncMock(return_value=None)
        mock_transaction.__aexit__ = AsyncMock(return_value=None)
        mock_conn.transaction.return_value = mock_transaction

        # Set return value for the already existing AsyncMock
        mock_db_connection.get_postgres_connection.return_value = mock_conn

        # Run the function
        await manager.save_pdf_to_postgres(data_dict, db_name)

        # Verifications
        mock_db_connection.get_postgres_connection.assert_called_with(db_name)
        
        # Expect execute called once (only for page 1)
        expected_query = "INSERT INTO ai.text_chunks (doc_id, doc_name, page_number, chunk_number, section_id, topic_keywords, text, parent_id, parent_text, embedding) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)"
        
        # Check if execute was called with correct args
        mock_conn.execute.assert_any_call(
            expected_query,
            "doc_123",
            "test_doc.pdf",
            1,
            0,
            None,
            "[]",
            "Sample text content",
            None,
            None,
            json.dumps([0.1, 0.2, 0.3])
        )
        
        # Verify close called
        mock_conn.close.assert_awaited_once()

    print("PASS: save_pdf_to_postgres verification successful.")
