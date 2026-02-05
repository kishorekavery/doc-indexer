# Docling parser

#Libraries
import logging
import sqlite3
import os
from pathlib import Path
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
from docling.document_converter import DocumentConverter, PdfFormatOption
from tabulate import tabulate

logger = logging.getLogger(__name__)

#Functions
def process_docling_sqlite(file_path: str, db_path: str = "app/tables.db"):
    """
    Process a PDF file using Docling, extract tables, and insert them into a SQLite database.
    This is an experimental feature.
    """
    logger.info(f"Starting Docling processing for {file_path}")
    
    try:
        # Check file existence
        input_path = Path(file_path)
        if not input_path.exists():
            logger.error(f"File not found: {file_path}")
            return False

        # Configure Pipeline Options
        pipeline_options = PdfPipelineOptions(do_table_structure=True)
        pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
        pipeline_options.table_structure_options.do_cell_matching = False

        # Initialize DocumentConverter
        doc_converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
        )

        # Run Conversion
        logger.info("Converting document...")
        result = doc_converter.convert(input_path)
        
        tables = result.document.tables
        logger.info(f"Found {len(tables)} tables.")

        if not tables:
            logger.info("No tables found to insert.")
            return True

        # Database Setup
        db_path_obj = Path(db_path)
        # Ensure directory exists
        db_path_obj.parent.mkdir(parents=True, exist_ok=True)
        
        # Connect to SQLite
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Create table if not exists (handling potential schema changes manually if needed, but for exp it's fine)
        # We append to existing table or create new
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS extracted_tables (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_file TEXT,
                table_index INTEGER,
                table_content TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Insert Data
        logger.info(f"Inserting {len(tables)} tables into {db_path}...")
        
        for i, table in enumerate(tables, 1):
            # Convert to DataFrame then to Markdown
            df = table.export_to_dataframe()
            markdown_content = tabulate(df, headers='keys', tablefmt='github')
            
            cursor.execute(
                "INSERT INTO extracted_tables (source_file, table_index, table_content) VALUES (?, ?, ?)", 
                (input_path.name, i, markdown_content)
            )
        
        conn.commit()
        conn.close()
        
        logger.info(f"Successfully inserted {len(tables)} tables into {db_path}")
        return True

    except Exception as e:
        logger.error(f"Error in process_docling_sqlite: {e}", exc_info=True)
        return False
