import json
from db.connection import get_postgres_connection
from utils.yaml_loader import load_yaml
from config.settings import TABLE_NAME, SCHEMA
from config.log import get_logger

# Load queries from YAML
QUERIES = load_yaml("src/config/db_queries.yml")
logger = get_logger(__name__)

def get_insert_query(file_type: str) -> str:
    template = QUERIES["db"]["insert"][file_type]["query"]
    return template.format(
        schema=SCHEMA,
        table_name=TABLE_NAME
    )

async def init_db(conn):
    """
    Initializes the database schema and tables if they do not exist.
    """
    try:
        await conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA};")
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        
        # 1. Main chunks table
        await conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.{TABLE_NAME} (
                id SERIAL PRIMARY KEY,
                doc_id TEXT NOT NULL,
                doc_name TEXT,
                text TEXT,
                json_table TEXT,
                image_path JSONB,
                page_number INTEGER,
                embedding VECTOR(1024),
                chunk_number INTEGER,
                section_id TEXT,
                content_type TEXT,
                topic_keywords JSONB
            );
        """)
        
        await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_kb_section_id ON {SCHEMA}.{TABLE_NAME}(section_id);")
        await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_kb_content_type ON {SCHEMA}.{TABLE_NAME}(content_type);")
        
        # 2. Section chunks table
        await conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.pdf_sections (
                id SERIAL PRIMARY KEY,
                section_id TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                embedding VECTOR(1024),
                metadata JSONB
            );
        """)
        
        await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_sections_doc_id ON {SCHEMA}.pdf_sections(doc_id);")
        
    except Exception as e:
        logger.error(f"Error initializing database schema: {e}", exc_info=True)

async def save_pdf_to_postgres(data_dict, db_name):
    conn = await get_postgres_connection(db_name)

    if not conn:
        logger.error("No connection to PostgreSQL. Exiting.")
        return

    await init_db(conn)

    try:
        async with conn.transaction():
            if data_dict:
                first_key = list(data_dict.keys())[0]
                doc_id = data_dict[first_key]['doc_id']
                exists = await conn.fetchval(f"SELECT 1 FROM {SCHEMA}.{TABLE_NAME} WHERE doc_id = $1 LIMIT 1", doc_id)
                if exists:
                    logger.info(f"Document {doc_id} already exists in DB. Skipping duplicate ingestion.")
                    return

            for key, content in data_dict.items():
                if content.get('type') == 'section':
                    await conn.execute(get_insert_query("pdf_section"),
                        content['section_id'],
                        content['doc_id'],
                        json.dumps(content['embedding']),
                        json.dumps(content.get('metadata', {}))
                    )
                else:
                    embedding = content.get('embedding')
                    if embedding is None:
                        logger.warning(f"Skipping chunk {key} due to missing embedding.")
                        continue

                    await conn.execute(get_insert_query("pdf"),
                        content['doc_id'],
                        content['doc_name'],
                        content['text'],
                        json.dumps(content['json_table']) if isinstance(content['json_table'], (list, dict)) else content['json_table'],
                        json.dumps(content['image_path']) if isinstance(content['image_path'], (list, dict)) else content['image_path'],
                        content['page_number'],
                        json.dumps(embedding),
                        content['chunk_number'],
                        content.get('section_id'),
                        content.get('content_type', 'text'),
                        json.dumps(content.get('topic_keywords', []))
                    )

        logger.info("All data successfully committed to PostgreSQL.")

    except Exception as e:
        logger.error(f"Error saving data to PostgreSQL: {str(e)}", exc_info=True)
        raise e

    finally:
        await conn.close()

async def save_txt_to_postgres(chunks, db_name):
    conn = await get_postgres_connection(db_name)

    if not conn:
        logger.error("No connection to PostgreSQL. Exiting.")
        return

    await init_db(conn)

    try:
        async with conn.transaction():
            for chunk in chunks:
                embedding = chunk.get('embedding')
                if embedding is None:
                    logger.warning(f"Skipping chunk {chunk.get('chunk_number')} due to missing embedding.")
                    continue

                await conn.execute(get_insert_query("txt"),
                    chunk['file_id'],
                    chunk['file_name'],
                    chunk['text'],
                    json.dumps(embedding),
                    chunk['chunk_number']
                )

        logger.info("All data successfully committed to PostgreSQL.")

    except Exception as e:
        logger.error(f"Error saving data to PostgreSQL: {str(e)}", exc_info=True)
        raise e

    finally:
        await conn.close()