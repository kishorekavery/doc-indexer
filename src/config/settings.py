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

