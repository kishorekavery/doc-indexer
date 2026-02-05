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

async def save_pdf_to_postgres(data_dict, db_name):
    conn = await get_postgres_connection(db_name)

    if not conn:
        logger.error("No connection to PostgreSQL. Exiting.")
        return

    try:
        async with conn.transaction():
            for page_number, content in data_dict.items():
                embedding = content.get('embedding')
                if embedding is None:
                    logger.warning(f"Skipping page {page_number} due to missing embedding.")
                    continue

                await conn.execute(get_insert_query("pdf"),
                    content['doc_id'],
                    content['doc_name'],
                    content['text'],
                    json.dumps(content['image_path']) if isinstance(content['image_path'], (list, dict)) else content['image_path'],
                    content['page_number'],
                    json.dumps(embedding),
                    content['chunk_number']
                )

        logger.info("All data successfully committed to PostgreSQL.")

    except Exception as e:
        logger.error(f"Error saving data to PostgreSQL: {str(e)}", exc_info=True)

    finally:
        await conn.close()

async def save_txt_to_postgres(chunks, db_name):
    conn = await get_postgres_connection(db_name)

    if not conn:
        logger.error("No connection to PostgreSQL. Exiting.")
        return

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

    finally:
        await conn.close()