# import os
# from dotenv import load_dotenv

# load_dotenv()


# # Database Connection Details
# DB_USERNAME = os.getenv("DB_USERNAME")
# DB_PASSWORD = os.getenv("DB_PASSWORD")
# DB_HOST = os.getenv("DB_HOST")
# DB_PORT = os.getenv("DB_PORT")
# DB_NAME = os.getenv("DB_NAME")

# # AWS Configurations
# AWS_REGION = os.getenv("AWS_REGION")
# AWS_ACCESS_KEY=os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_ACCESS_KEY")
# AWS_SECRET_KEY=os.getenv("AWS_SECRET_ACCESS_KEY") or os.getenv("AWS_SECRET_KEY")
# AWS_S3_REGION = os.getenv("AWS_S3_REGION")

# #Model Configurations
# OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
# OPENAI_MODEL_NAME = "gpt-4o" # other models [gpt-4o-mini, gpt-5o, gpt-5o-mini]
# MAX_TOKENS = "2048"  #int [openai]
# TEMPERATURE = "0.7"  #float [openai]

# #Embedding Model
# AWS_EMBEDDING_MODEL = "amazon.titan-embed-text-v2:0"
# OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"

# # LLM MODELS
# LLAMA_MAX_MODEL = "us.meta.llama3-2-90b-instruct-v1:0"
# LLAMA_MINI_MODEL = "us.meta.llama3-2-11b-instruct-v1:0"

# COLLECTOR_PROJECT_NAME = "async-mw-doc-indexer"
# COLLECTOR_ENDPOINT="http://localhost:6006/v1/traces"

# TABLE_NAME = "knowledge_base_document"
# SCHEMA = "ai"

# # Error Codes
# ERROR_CODES = {
#     "ERR_AUTH_FAIL": {"message": "Authentication Failed", "code": 401},
#     "ERR_NOT_FOUND": {"message": "Resource Not Found", "code": 404},
#     "ERR_DB_CONN": {"message": "Database Connection Failed", "code": 503},
#     "ERR_S3_ACCESS": {"message": "S3 Access Failed", "code": 502},
#     "ERR_OPENAI_API": {"message": "OpenAI API Error", "code": 502},
#     "ERR_QUERY_PROCESS": {"message": "Query Processing Error", "code": 422},
#     "ERR_INTERNAL": {"message": "Internal Server Error", "code": 500}
# }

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
AWS_REGION = os.getenv("AWS_REGION")
AWS_ACCESS_KEY=os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_ACCESS_KEY")
AWS_SECRET_KEY=os.getenv("AWS_SECRET_ACCESS_KEY") or os.getenv("AWS_SECRET_KEY")
AWS_S3_REGION = os.getenv("AWS_S3_REGION")

#Model Configurations
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL_NAME = "gpt-4o" # other models [gpt-4o-mini, gpt-5o, gpt-5o-mini]
MAX_TOKENS = "2048"  #int [openai]
TEMPERATURE = "0.7"  #float [openai]

#Embedding Model
AWS_EMBEDDING_MODEL = "amazon.titan-embed-text-v2:0"
OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"

# LLM MODELS
LLAMA_MAX_MODEL = "us.meta.llama3-2-90b-instruct-v1:0"
LLAMA_MINI_MODEL = "us.meta.llama3-2-11b-instruct-v1:0"

COLLECTOR_PROJECT_NAME = "async-mw-doc-indexer"
COLLECTOR_ENDPOINT="http://localhost:6006/v1/traces"

TABLE_NAME = "knowledge_base_document"
SCHEMA = "ai"

# ----------------------------------------
# Chunking Configuration
# ----------------------------------------
# Max tokens per child chunk (matches embedding model window)
CHUNK_MAX_TOKENS = int(os.getenv("CHUNK_MAX_TOKENS", "512"))
# Overlap tokens carried into the next chunk (sentence-boundary overlap)
CHUNK_OVERLAP_TOKENS = int(os.getenv("CHUNK_OVERLAP_TOKENS", "50"))
# Drop any chunk shorter than this many characters (noise filter)
CHUNK_MIN_CHARS = int(os.getenv("CHUNK_MIN_CHARS", "40"))
# Fallback character-based chunk size for plain-text (.txt) files
CHUNK_FALLBACK_SIZE = int(os.getenv("CHUNK_FALLBACK_SIZE", "1500"))
# Fallback character-based overlap for plain-text files
CHUNK_FALLBACK_OVERLAP = int(os.getenv("CHUNK_FALLBACK_OVERLAP", "200"))

# ----------------------------------------
# Markdown Cache Configuration
# ----------------------------------------
# Enable/disable the S3 Markdown cache (set to "false" to always run Docling)
MARKDOWN_CACHE_ENABLED = os.getenv("MARKDOWN_CACHE_ENABLED", "true").lower() == "true"
# S3 bucket where markdown caches are stored (defaults to the main data bucket)
MARKDOWN_CACHE_S3_BUCKET = os.getenv("MARKDOWN_CACHE_S3_BUCKET", "maintwizai")
# S3 key prefix for markdown cache objects — supports per-tenant path via DB_NAME
MARKDOWN_CACHE_PREFIX = os.getenv("MARKDOWN_CACHE_PREFIX", f"{DB_NAME or 'default'}/markdown_cache")

# Error Codes
ERROR_CODES = {
    "ERR_AUTH_FAIL": {"message": "Authentication Failed", "code": 401},
    "ERR_NOT_FOUND": {"message": "Resource Not Found", "code": 404},
    "ERR_DB_CONN": {"message": "Database Connection Failed", "code": 503},
    "ERR_S3_ACCESS": {"message": "S3 Access Failed", "code": 502},
    "ERR_OPENAI_API": {"message": "OpenAI API Error", "code": 502},
    "ERR_QUERY_PROCESS": {"message": "Query Processing Error", "code": 422},
    "ERR_INTERNAL": {"message": "Internal Server Error", "code": 500}
}

