# Maintwiz Document Indexer - Project Documentation & Specifications

## 1. Executive Summary

The **Maintwiz Document Indexer** is an advanced, scalable microservice designed to ingest, process, and index technical PDF documents (such as manuals, datasheets, and engineering diagrams) for Retrieval-Augmented Generation (RAG) applications. 

Unlike traditional parsers that treat all pages effectively the same, this system employs a **Smart Routing Architecture** that distinguishes between "standard" text-heavy pages and "dense" pages containing complex diagrams or tables. It leverages **Generative AI (Llama 3.2 Vision via AWS Bedrock)** selectively to extract high-fidelity information from complex pages while using efficient standard OCR for the rest, ensuring a balance between **accuracy** and **cost/performance**.

---

## 2. System Architecture

The system is built as a containerized **FastAPI** application that offloads heavy processing to background workers, ensuring the API remains responsive.

### High-Level Data Flow

```mermaid
graph TD
    User([User / Client]) -->|Upload PDF| API[FastAPI Entrypoint]
    API -->|Async Task| Worker[Background Worker]
    API -->|202 Accepted| User
    
    subgraph "Processing Logic"
        Worker -->|Download & Split| PDF[PDF Pages]
        PDF --> Router{Smart Router}
        
        Router -- "Standard Page" --> Standard_OCR[Standard Parser\n(Docling/OCR)]
        Router -- "Dense Page" --> Vision_LLM[Llama 3.2 Vision\n(AWS Bedrock)]
        
        Standard_OCR --> Text_Merger
        Vision_LLM --> Text_Merger
        
        Text_Merger --> Chunker[Semantic Chunker]
        Chunker --> Embedder[Titan Embeddings v2]
    end
    
    subgraph "Storage Layer"
        PDF_Store[(AWS S3)]
        Vector_DB[(PostgreSQL + pgvector)]
    end
    
    Vision_LLM -->|Save Images| PDF_Store
    Embedder -->|Store Vectors| Vector_DB
```

---

## 3. Technical Specifications

### Core Technology Stack
*   **Runtime**: Python 3.12 (Slim Docker Image)
*   **API Framework**: FastAPI (Async/Await pattern)
*   **Package Management**: `uv` (Ultra-fast Python package installer)
*   **Generative AI**:
    *   **Vision/Reasoning**: Meta Llama 3.2 90b (via AWS Bedrock)
    *   **Embeddings**: Amazon Titan Embeddings v2
*   **Storage**:
    *   **Object Storage**: AWS S3 (Raw documents, Page images)
    *   **Vector Database**: PostgreSQL with `pgvector` extension
*   **Containerization**: Docker

### key Configuration Parameters
*   **Dense Page Heuristics**:
    *   `Drawings Count` > 30 OR `Text Blocks` < 5 triggers LLM verification.
    *   `LLM Confidence Threshold`: >= 0.4 ensures only truly complex pages use expensive vision calls.
*   **Chunking Strategy**: Markdown Header-based splitting with overlap (e.g., 70 words).
*   **API Port**: 8003 (Default)

---

## 4. Scalability & Performance

The system is designed to scale horizontally and handle large workloads efficiently.

### 4.1. Asynchronous Architecture
The application uses Python's `asyncio` for non-blocking I/O.
*   **Uploads**: The upload endpoint (`/upload-document/`) immediately hands off the file to a background task and returns a success response. This allows the server to handle concurrent users without waiting for the OCR process to finish.
*   **Progress Tracking**: A dedicated polling endpoint (`/progress/{filename}`) allows clients to query the status of long-running jobs efficiently.

### 4.2. Smart "Cost-Optimized" Parsing
Scalability isn't just about speed; it's about cost.
*   **Selective AI Usage**: By routing simple pages to standard OCR and only using Vision LLMs for complex pages, the system scales economically. Processing a 1000-page manual where only 50 pages are diagrams is significantly faster and cheaper than running Vision AI on all 1000 pages.

### 4.3. Database Scalability
*   **pgvector**: Unlike in-memory vector stores, PostgreSQL scales to millions of vectors on disk.
*   **Fused Metadata**: Chunks are stored with rich metadata (`doc_id`, `page_number`, `page_type`, `image_path`), allowing for hybrid search (filtering by document or page type before vector search).

### 4.4. Containerization & Deployment
*   **Dockerized**: The service is packaged in a lightweight `python:3.12-slim` container.
*   **Stateless Processing**: The processing logic is stateless (relying on S3 and DB for state), making it trivial to spin up multiple instances of the container behind a load balancer (e.g., AWS ALB or Nginx) to handle increased load.

---

## 5. Detailed Component Logic

### 5.1. The Smart Router (`services/ingestion/parser_smart.py`)
The router decides the processing path for each page:
1.  **Render Page**: Convert PDF page to an image.
2.  **Heuristic Check**: Quick scan for vector drawings or low text density.
3.  **LLM Verification**: If the heuristic flags the page, a lightweight prompt asks the LLM: *"Does this page contain dense diagrams?"*
4.  **Branching**:
    *   **Yes**: Invoke `Llama 3.2` with an extraction prompt. The generic image is uploaded to S3 for reference in the UI.
    *   **No**: Fallback to standard PDF parsing (layout preserving).

### 5.2. Ingestion Pipeline (`scripts/load_docs.py`)
1.  **File Detection**: Watches S3 bucket or accepts direct uploads.
2.  **Manifest Creation**: Generates a unique `doc_id`.
3.  **Parsers**: Invokes the configured parser (Smart vs Standard).
4.  **Normalization**: Standardizes output from both paths into a common schema.
5.  **Database Commit**: Batches writes to Postgres.

---

## 6. Operational Guide

### Environment Variables
Ensure the following `.env` variables are set for production:

```bash
# AWS Configuration
AWS_ACCESS_KEY=...
AWS_SECRET_KEY=...
AWS_REGION=us-east-1
AWS_S3_REGION=us-east-1

# Database Configuration (if using connection string)
DATABASE_URL=postgresql://user:pass@host:5432/dbname
```

### Running with Docker

Build and run the container:

```bash
# Build
docker build -t doc-indexer .

# Run
docker run -p 8003:8003 --env-file .env doc-indexer
```

### Monitoring
*   **Logs**: Application logs are output to stdout/stderr (captured by Docker) and `logs/` directory.
*   **Health**: The root endpoint `/` serves as a UI but can also verify the service is up.
