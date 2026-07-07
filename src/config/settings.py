import os
from dotenv import load_dotenv

load_dotenv()

# Database Connection Details
DB_USERNAME = os.getenv("DB_USERNAME")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")

# AWS Configurations
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
AWS_ACCESS_KEY = os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_ACCESS_KEY")
AWS_SECRET_KEY = os.getenv("AWS_SECRET_ACCESS_KEY") or os.getenv("AWS_SECRET_KEY")
AWS_S3_REGION = os.getenv("AWS_S3_REGION", "us-east-1")

# Model Configurations
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL_NAME = os.getenv("OPENAI_MODEL_NAME", "gpt-4o")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "2048"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.7"))

# Embedding Model
AWS_EMBEDDING_MODEL = os.getenv("AWS_EMBEDDING_MODEL", "amazon.titan-embed-text-v2:0")
OPENAI_EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")

# LLM MODELS
LLAMA_MAX_MODEL = os.getenv("LLAMA_MAX_MODEL", "nvidia.nemotron-nano-12b-v2")
LLAMA_MINI_MODEL = os.getenv("LLAMA_MINI_MODEL", "us.meta.llama3-2-11b-instruct-v1:0")
BEDROCK_MODEL = os.getenv("BEDROCK_MODEL", "google.gemma-3-12b-it")
BEDROCK_VISION_MODEL = os.getenv("BEDROCK_VISION_MODEL", "nvidia.nemotron-nano-12b-v2")

# Collector Configurations
COLLECTOR_PROJECT_NAME = os.getenv("COLLECTOR_PROJECT_NAME", "async-mw-doc-indexer")
COLLECTOR_ENDPOINT = os.getenv("COLLECTOR_ENDPOINT", "http://localhost:6006/v1/traces")

# Table Configurations
TABLE_NAME = os.getenv("TABLE_NAME", "knowledge_base_document")
SCHEMA = os.getenv("SCHEMA", "ai")

# Chunking Configuration
CHUNK_MAX_TOKENS = int(os.getenv("CHUNK_MAX_TOKENS", "512"))
CHUNK_OVERLAP_TOKENS = int(os.getenv("CHUNK_OVERLAP_TOKENS", "50"))
CHUNK_MIN_CHARS = int(os.getenv("CHUNK_MIN_CHARS", "40"))
CHUNK_FALLBACK_SIZE = int(os.getenv("CHUNK_FALLBACK_SIZE", "1500"))
CHUNK_FALLBACK_OVERLAP = int(os.getenv("CHUNK_FALLBACK_OVERLAP", "200"))

# Picture Captioning
MIN_PICTURE_SIZE_PT = float(os.getenv("MIN_PICTURE_SIZE_PT", "100.0"))
PICTURE_CAPTION_PROMPT = os.getenv("PICTURE_CAPTION_PROMPT", "Please describe the contents of this image in detail.")

# Error Codes
ERROR_CODES = {
    "ERR_AUTH_FAIL": {"message": "Authentication Failed", "code": 401},
    "ERR_NOT_FOUND": {"message": "Resource Not Found", "code": 404},
    "ERR_DB_CONN": {"message": "Database Connection Failed", "code": 503},
    "ERR_S3_ACCESS": {"message": "S3 Access Failed", "code": 502},
    "ERR_OPENAI_API": {"message": "OpenAI API Error", "code": 502},
    "ERR_BOTO3_API":  {"message": "Bedrock API Error", "code": 502},
    "ERR_QUERY_PROCESS": {"message": "Query Processing Error", "code": 422},
    "ERR_INTERNAL": {"message": "Internal Server Error", "code": 500}
}
