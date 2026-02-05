# Document Indexer Service

A robust, modular service for indexing PDF documents using advanced LLM capabilities. This service features a **Smart PDF Parser** that intelligently routes document pages—handling text-heavy pages with standard OCR/Docling and "dense" pages (complex diagrams/tables) via Llama 3.2 Vision extraction.

## 🚀 Features

*   **Smart Parsing Strategy**: Automatically detects "dense" pages (diagrams, complex layouts) using `Llama 3.2 90b` and routes them for specialized LLM extraction.
*   **Modular Architecture**: "Expert-level" folder structure separating concerns into App, Services, Config, and Scripts.
*   **Vector Search Ready**: Extracts content, chunks it (semantic chunking), generates embeddings (Titan Embeddings v2), and stores them in PostgreSQL `pgvector`.
*   **FastAPI Backend**: Exposes endpoints for file uploads and management.
*   **S3 Integration**: full upload/download/archive workflow for document processing.

For detailed architecture, specifications, and scalability design, see [PROJECT_DOCUMENTATION.md](./PROJECT_DOCUMENTATION.md).

## 📂 Project Structure

```text
Document_indexer/
├── app/                        # Main Application Code
│   ├── main.py                 # FastAPI Entry point
│   └── db/                     # Database connection logic
├── services/                   # Business Logic & Integrations
│   ├── llm/                    # AWS Bedrock & Prompt management
│   └── ingestion/              # PDF Parsing & Indexing Managers
│       ├── parser_smart.py     # Smart routing logic
│       ├── parser_standard.py  # Docling/OCR logic
│       └── manager.py          # Database insertion logic
├── config/                     # Shared Configuration
├── scripts/                    # Operational Scripts
│   └── load_docs.py            # Main ingestion script
├── tests/                      # Verification Tests
└── data/                       # Local data storage
```

## 🛠️ Setup

### Prerequisites
*   Python 3.10+
*   PostgreSQL with `pgvector` extension enabled.
*   AWS Credentials with access to **Amazon Bedrock** (Llama 3.2, Titan Embeddings).

### Installation

1.  **Clone the repository**:
    ```bash
    git clone <repo_url>
    cd Document_indexer
    ```

2.  **Create virtual environment**:
    ```bash
    python3 -m venv .venv
    source .venv/bin/activate
    ```

3.  **Install dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

4.  **Environment Variables**:
    Create a `.env` file in the root directory:
    ```env
    AWS_ACCESS_KEY=your_access_key
    AWS_SECRET_KEY=your_secret_key
    AWS_REGION=us-east-1
    AWS_S3_REGION=us-east-1
    # Add Database credentials as required by app/db/connection.py
    ```

## 🏃 Usage

### Running the API
Start the FastAPI server:
```bash
uvicorn app.main:app --reload
```

### Ingesting Documents
To process documents from the configured S3 bucket (or local folder uploaded to S3):

```bash
# Run from root directory
PYTHONPATH=. python scripts/load_docs.py
```

This script will:
1.  Check S3 for new PDF files.
2.  Download and process each file using `smart_parse_s3`.
3.  **Smart Check**: Llama 3.2 analyzes each page.
    *   **Standard**: Processed via Docling/RapidOCR.
    *   **Dense**: Extracted via Llama 3.2 Vision.
4.  Generate Embeddings and save chunks to PostgreSQL.

### Verifying Logic
To verify the smart parser logic using a mock test:
```bash
PYTHONPATH=. python tests/verify_parser.py
```

## 🧠 Smart Parsing Logic

The core logic resides in `services/ingestion/parser_smart.py`. It iterates through every page of a PDF:
1.  Converts page to image.
2.  Asks LLM: *"Does this page contain dense diagrams or complex images?"*
3.  **If YES**: Passes image to LLM to *"Extract all text, tables, and diagram information"*.
4.  **If NO**: Uses standard layout analysis to extract text.
5.  Results are unified, chunked, and indexed seamlessly.

