# import json
# from db.connection import get_postgres_connection
# from utils.yaml_loader import load_yaml
# from config.settings import TABLE_NAME, SCHEMA
# from config.log import get_logger

# # Load queries from YAML
# QUERIES = load_yaml("src/config/db_queries.yml")
# logger = get_logger(__name__)

# def get_insert_query(file_type: str) -> str:
#     template = QUERIES["db"]["insert"][file_type]["query"]
#     return template.format(
#         schema=SCHEMA,
#         table_name=TABLE_NAME
#     )

# async def init_db(conn):
#     """
#     Initializes the database schema and tables if they do not exist.
#     """
#     try:
#         await conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA};")
#         await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        
#         # 1. Main chunks table
#         await conn.execute(f"""
#             CREATE TABLE IF NOT EXISTS {SCHEMA}.{TABLE_NAME} (
#                 id SERIAL PRIMARY KEY,
#                 doc_id TEXT NOT NULL,
#                 doc_name TEXT,
#                 text TEXT,
#                 json_table TEXT,
#                 image_path JSONB,
#                 page_number INTEGER,
#                 embedding VECTOR(1024),
#                 chunk_number INTEGER,
#                 section_id TEXT,
#                 content_type TEXT,
#                 topic_keywords JSONB
#             );
#         """)
        
#         await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_kb_section_id ON {SCHEMA}.{TABLE_NAME}(section_id);")
#         await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_kb_content_type ON {SCHEMA}.{TABLE_NAME}(content_type);")
        
#         # 2. Section chunks table
#         await conn.execute(f"""
#             CREATE TABLE IF NOT EXISTS {SCHEMA}.pdf_sections (
#                 id SERIAL PRIMARY KEY,
#                 section_id TEXT NOT NULL,
#                 doc_id TEXT NOT NULL,
#                 embedding VECTOR(1024),
#                 metadata JSONB
#             );
#         """)
        
#         await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_sections_doc_id ON {SCHEMA}.pdf_sections(doc_id);")
        
#     except Exception as e:
#         logger.error(f"Error initializing database schema: {e}", exc_info=True)

# async def save_pdf_to_postgres(data_dict, db_name):
#     conn = await get_postgres_connection(db_name)

#     if not conn:
#         logger.error("No connection to PostgreSQL. Exiting.")
#         return

#     await init_db(conn)

#     try:
#         async with conn.transaction():
#             if data_dict:
#                 first_key = list(data_dict.keys())[0]
#                 doc_id = data_dict[first_key]['doc_id']
#                 exists = await conn.fetchval(f"SELECT 1 FROM {SCHEMA}.{TABLE_NAME} WHERE doc_id = $1 LIMIT 1", doc_id)
#                 if exists:
#                     logger.info(f"Document {doc_id} already exists in DB. Skipping duplicate ingestion.")
#                     return

#             for key, content in data_dict.items():
#                 if content.get('type') == 'section':
#                     await conn.execute(get_insert_query("pdf_section"),
#                         content['section_id'],
#                         content['doc_id'],
#                         json.dumps(content['embedding']),
#                         json.dumps(content.get('metadata', {}))
#                     )
#                 else:
#                     embedding = content.get('embedding')
#                     if embedding is None:
#                         logger.warning(f"Skipping chunk {key} due to missing embedding.")
#                         continue

#                     await conn.execute(get_insert_query("pdf"),
#                         content['doc_id'],
#                         content['doc_name'],
#                         content['text'],
#                         json.dumps(content['json_table']) if isinstance(content['json_table'], (list, dict)) else content['json_table'],
#                         json.dumps(content['image_path']) if isinstance(content['image_path'], (list, dict)) else content['image_path'],
#                         content['page_number'],
#                         json.dumps(embedding),
#                         content['chunk_number'],
#                         content.get('section_id'),
#                         content.get('content_type', 'text'),
#                         json.dumps(content.get('topic_keywords', []))
#                     )

#         logger.info("All data successfully committed to PostgreSQL.")

#     except Exception as e:
#         logger.error(f"Error saving data to PostgreSQL: {str(e)}", exc_info=True)
#         raise e

#     finally:
#         await conn.close()

# async def save_txt_to_postgres(chunks, db_name):
#     conn = await get_postgres_connection(db_name)

#     if not conn:
#         logger.error("No connection to PostgreSQL. Exiting.")
#         return

#     await init_db(conn)

#     try:
#         async with conn.transaction():
#             for chunk in chunks:
#                 embedding = chunk.get('embedding')
#                 if embedding is None:
#                     logger.warning(f"Skipping chunk {chunk.get('chunk_number')} due to missing embedding.")
#                     continue

#                 await conn.execute(get_insert_query("txt"),
#                     chunk['file_id'],
#                     chunk['file_name'],
#                     chunk['text'],
#                     json.dumps(embedding),
#                     chunk['chunk_number']
#                 )

#         logger.info("All data successfully committed to PostgreSQL.")

#     except Exception as e:
#         logger.error(f"Error saving data to PostgreSQL: {str(e)}", exc_info=True)
#         raise e

#     finally:
#         await conn.close()

# import json
# from db.connection import get_postgres_connection
# from utils.yaml_loader import load_yaml
# from config.settings import TABLE_NAME, SCHEMA
# from config.log import get_logger

# # Load queries from YAML
# QUERIES = load_yaml("src/config/db_queries.yml")
# logger = get_logger(__name__)

# def get_insert_query(file_type: str) -> str:
#     template = QUERIES["db"]["insert"][file_type]["query"]
#     return template.format(
#         schema=SCHEMA,
#         table_name=TABLE_NAME
#     )

# async def init_db(conn):
#     """
#     Initializes the database schema and tables if they do not exist.
#     """
#     try:
#         await conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA};")
#         await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        
#         # 1. Main chunks table
#         await conn.execute(f"""
#             CREATE TABLE IF NOT EXISTS {SCHEMA}.{TABLE_NAME} (
#                 id SERIAL PRIMARY KEY,
#                 doc_id TEXT NOT NULL,
#                 doc_name TEXT,
#                 text TEXT,
#                 json_table TEXT,
#                 image_path JSONB,
#                 page_number INTEGER,
#                 embedding VECTOR(1024),
#                 chunk_number INTEGER,
#                 section_id TEXT,
#                 content_type TEXT,
#                 topic_keywords JSONB,
#                 parent_id TEXT,
#                 parent_text TEXT
#             );
#         """)
        
#         await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_kb_section_id ON {SCHEMA}.{TABLE_NAME}(section_id);")
#         await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_kb_content_type ON {SCHEMA}.{TABLE_NAME}(content_type);")
        
#         # 2. Section chunks table
#         await conn.execute(f"""
#             CREATE TABLE IF NOT EXISTS {SCHEMA}.pdf_sections (
#                 id SERIAL PRIMARY KEY,
#                 section_id TEXT NOT NULL,
#                 doc_id TEXT NOT NULL,
#                 embedding VECTOR(1024),
#                 metadata JSONB
#             );
#         """)
        
#         await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_sections_doc_id ON {SCHEMA}.pdf_sections(doc_id);")
        
#     except Exception as e:
#         logger.error(f"Error initializing database schema: {e}", exc_info=True)

# async def save_pdf_to_postgres(data_dict, db_name):
#     conn = await get_postgres_connection(db_name)

#     if not conn:
#         logger.error("No connection to PostgreSQL. Exiting.")
#         return

#     await init_db(conn)

#     try:
#         async with conn.transaction():
#             if data_dict:
#                 first_key = list(data_dict.keys())[0]
#                 doc_id = data_dict[first_key]['doc_id']
#                 exists = await conn.fetchval(f"SELECT 1 FROM {SCHEMA}.{TABLE_NAME} WHERE doc_id = $1 LIMIT 1", doc_id)
#                 if exists:
#                     logger.info(f"Document {doc_id} already exists in DB. Skipping duplicate ingestion.")
#                     return

#             for key, content in data_dict.items():
#                 if content.get('type') == 'section':
#                     await conn.execute(get_insert_query("pdf_section"),
#                         content['section_id'],
#                         content['doc_id'],
#                         json.dumps(content['embedding']),
#                         json.dumps(content.get('metadata', {}))
#                     )
#                 else:
#                     embedding = content.get('embedding')
#                     if embedding is None:
#                         logger.warning(f"Skipping chunk {key} due to missing embedding.")
#                         continue

#                     await conn.execute(get_insert_query("pdf"),
#                         content['doc_id'],
#                         content['doc_name'],
#                         content['text'],
#                         json.dumps(content['json_table']) if isinstance(content['json_table'], (list, dict)) else content['json_table'],
#                         json.dumps(content['image_path']) if isinstance(content['image_path'], (list, dict)) else content['image_path'],
#                         content['page_number'],
#                         json.dumps(embedding),
#                         content['chunk_number'],
#                         content.get('section_id'),
#                         content.get('content_type', 'text'),
#                         json.dumps(content.get('topic_keywords', [])),
#                         content.get('parent_id'),
#                         content.get('parent_text'),
#                     )

#         logger.info("All data successfully committed to PostgreSQL.")

#     except Exception as e:
#         logger.error(f"Error saving data to PostgreSQL: {str(e)}", exc_info=True)
#         raise e

#     finally:
#         await conn.close()

# async def save_txt_to_postgres(chunks, db_name):
#     conn = await get_postgres_connection(db_name)

#     if not conn:
#         logger.error("No connection to PostgreSQL. Exiting.")
#         return

#     await init_db(conn)

#     try:
#         async with conn.transaction():
#             for chunk in chunks:
#                 embedding = chunk.get('embedding')
#                 if embedding is None:
#                     logger.warning(f"Skipping chunk {chunk.get('chunk_number')} due to missing embedding.")
#                     continue

#                 await conn.execute(get_insert_query("txt"),
#                     chunk['file_id'],
#                     chunk['file_name'],
#                     chunk['text'],
#                     json.dumps(embedding),
#                     chunk['chunk_number']
#                 )

#         logger.info("All data successfully committed to PostgreSQL.")

#     except Exception as e:
#         logger.error(f"Error saving data to PostgreSQL: {str(e)}", exc_info=True)
#         raise e

#     finally:
#         await conn.close()


import json
from db.connection import get_postgres_connection
from utils.yaml_loader import load_yaml
from config.settings import TABLE_NAME, SCHEMA
from config.log import get_logger

QUERIES = load_yaml("src/config/db_queries.yml")
logger = get_logger(__name__)


def get_insert_query(chunk_type: str) -> str:
    template = QUERIES["db"]["insert"][chunk_type]["query"]
    return template.format(schema=SCHEMA, table_name=TABLE_NAME)


# ------------------------------------------------------------------ #
#  Schema bootstrap                                                    #
# ------------------------------------------------------------------ #
async def init_db(conn):
    """
    Creates three dedicated chunk tables (text / table / image) plus the
    existing sections table.  Each table carries only the columns that
    make sense for that content type — no more nullable filler fields.
    """
    try:
        await conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA};")
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")

        # 1. Plain-text chunks
        await conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.text_chunks (
                id            SERIAL PRIMARY KEY,
                doc_id        TEXT    NOT NULL,
                doc_name      TEXT,
                page_number   INTEGER,
                chunk_number  INTEGER,
                section_id    TEXT,
                topic_keywords JSONB,
                text          TEXT    NOT NULL,
                parent_id     TEXT,
                parent_text   TEXT,
                embedding     VECTOR(1024)
            );
        """)
        await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_text_doc_id    ON {SCHEMA}.text_chunks(doc_id);")
        await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_text_section   ON {SCHEMA}.text_chunks(section_id);")

        # 2. Table chunks (markdown + raw JSON for structured queries)
        await conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.table_chunks (
                id            SERIAL PRIMARY KEY,
                doc_id        TEXT    NOT NULL,
                doc_name      TEXT,
                page_number   INTEGER,
                chunk_number  INTEGER,
                section_id    TEXT,
                topic_keywords JSONB,
                markdown_text TEXT    NOT NULL,
                json_data     JSONB,
                embedding     VECTOR(1024)
            );
        """)
        await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_table_doc_id   ON {SCHEMA}.table_chunks(doc_id);")
        await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_table_section  ON {SCHEMA}.table_chunks(section_id);")

        # 3. Image / picture chunks (caption + S3 path)
        await conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.image_chunks (
                id            SERIAL PRIMARY KEY,
                doc_id        TEXT    NOT NULL,
                doc_name      TEXT,
                page_number   INTEGER,
                chunk_number  INTEGER,
                section_id    TEXT,
                topic_keywords JSONB,
                caption       TEXT,
                image_s3_path TEXT,
                embedding     VECTOR(1024)
            );
        """)
        await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_image_doc_id   ON {SCHEMA}.image_chunks(doc_id);")
        await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_image_section  ON {SCHEMA}.image_chunks(section_id);")

        # 4. Section-level summary embeddings (unchanged)
        await conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {SCHEMA}.pdf_sections (
                id          SERIAL PRIMARY KEY,
                section_id  TEXT NOT NULL,
                doc_id      TEXT NOT NULL,
                embedding   VECTOR(1024),
                metadata    JSONB
            );
        """)
        await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_sections_doc_id ON {SCHEMA}.pdf_sections(doc_id);")

    except Exception as e:
        logger.error(f"Error initializing database schema: {e}", exc_info=True)


# ------------------------------------------------------------------ #
#  Duplicate guard helper                                              #
# ------------------------------------------------------------------ #
async def _doc_already_exists(conn, doc_id: str) -> bool:
    """Return True if doc_id is already present in any chunk table."""
    for tbl in ("text_chunks", "table_chunks", "image_chunks"):
        exists = await conn.fetchval(
            f"SELECT 1 FROM {SCHEMA}.{tbl} WHERE doc_id = $1 LIMIT 1", doc_id
        )
        if exists:
            return True
    return False


# ------------------------------------------------------------------ #
#  Main PDF save                                                       #
# ------------------------------------------------------------------ #
async def save_pdf_to_postgres(data_dict, db_name):
    conn = await get_postgres_connection(db_name)
    if not conn:
        logger.error("No connection to PostgreSQL. Exiting.")
        return

    await init_db(conn)

    try:
        async with conn.transaction():
            # Duplicate check
            if data_dict:
                first = data_dict[list(data_dict.keys())[0]]
                doc_id = first.get("doc_id")
                if doc_id and await _doc_already_exists(conn, doc_id):
                    logger.info(f"Document {doc_id} already exists. Skipping.")
                    return

            for key, content in data_dict.items():
                ctype = content.get("type") or content.get("content_type", "text")
                embedding = content.get("embedding")

                # ── Section summaries ──────────────────────────────
                if ctype == "section":
                    await conn.execute(
                        get_insert_query("pdf_section"),
                        content["section_id"],
                        content["doc_id"],
                        json.dumps(content["embedding"]),
                        json.dumps(content.get("metadata", {})),
                    )

                # ── Table chunks ───────────────────────────────────
                elif ctype == "table":
                    if embedding is None:
                        logger.warning(f"Skipping table chunk {key}: missing embedding.")
                        continue
                    raw_json = content.get("json_table", "")
                    json_data = (
                        raw_json if isinstance(raw_json, (list, dict))
                        else (json.loads(raw_json) if raw_json else None)
                    )
                    await conn.execute(
                        get_insert_query("table_chunk"),
                        content["doc_id"],
                        content["doc_name"],
                        content["page_number"],
                        content["chunk_number"],
                        content.get("section_id"),
                        json.dumps(content.get("topic_keywords", [])),
                        content["text"],           # markdown_text
                        json.dumps(json_data) if json_data is not None else None,
                        json.dumps(embedding),
                    )

                # ── Image chunks ───────────────────────────────────
                elif ctype in ("dense", "image"):
                    if embedding is None:
                        logger.warning(f"Skipping image chunk {key}: missing embedding.")
                        continue
                    image_paths = content.get("image_path", [])
                    s3_path = image_paths[0] if image_paths else None
                    await conn.execute(
                        get_insert_query("image_chunk"),
                        content["doc_id"],
                        content["doc_name"],
                        content["page_number"],
                        content["chunk_number"],
                        content.get("section_id"),
                        json.dumps(content.get("topic_keywords", [])),
                        content["text"],           # caption
                        s3_path,
                        json.dumps(embedding),
                    )

                # ── Text chunks (default) ──────────────────────────
                else:
                    if embedding is None:
                        logger.warning(f"Skipping text chunk {key}: missing embedding.")
                        continue
                    await conn.execute(
                        get_insert_query("text_chunk"),
                        content["doc_id"],
                        content["doc_name"],
                        content["page_number"],
                        content["chunk_number"],
                        content.get("section_id"),
                        json.dumps(content.get("topic_keywords", [])),
                        content["text"],
                        content.get("parent_id"),
                        content.get("parent_text"),
                        json.dumps(embedding),
                    )

        logger.info("All data successfully committed to PostgreSQL.")

    except Exception as e:
        logger.error(f"Error saving data to PostgreSQL: {str(e)}", exc_info=True)
        raise e

    finally:
        await conn.close()


# ------------------------------------------------------------------ #
#  TXT save (unchanged structure, routes to text_chunks)              #
# ------------------------------------------------------------------ #
async def save_txt_to_postgres(chunks, db_name):
    conn = await get_postgres_connection(db_name)
    if not conn:
        logger.error("No connection to PostgreSQL. Exiting.")
        return

    await init_db(conn)

    try:
        async with conn.transaction():
            for chunk in chunks:
                embedding = chunk.get("embedding")
                if embedding is None:
                    logger.warning(f"Skipping chunk {chunk.get('chunk_number')}: missing embedding.")
                    continue

                await conn.execute(
                    get_insert_query("txt_chunk"),
                    chunk["file_id"],
                    chunk["file_name"],
                    chunk["chunk_number"],
                    chunk["text"],
                    json.dumps(embedding),
                )

        logger.info("All TXT data successfully committed to PostgreSQL.")

    except Exception as e:
        logger.error(f"Error saving TXT data to PostgreSQL: {str(e)}", exc_info=True)
        raise e

    finally:
        await conn.close()


# ------------------------------------------------------------------ #
#  Vector DB delete (leaves S3 Markdown cache intact)                 #
# ------------------------------------------------------------------ #
async def delete_doc_from_postgres(doc_id: str, db_name: str) -> int:
    """
    Delete all vector embeddings for a document from every chunk table.

    The S3 Markdown cache (.md + .json) is intentionally NOT touched so
    the document can be re-indexed cheaply (embed-only, no Docling re-run).

    Returns the total number of rows deleted across all tables.
    """
    conn = await get_postgres_connection(db_name)
    if not conn:
        logger.error("No connection to PostgreSQL. Cannot delete doc_id=%s.", doc_id)
        return 0

    tables = ("text_chunks", "table_chunks", "image_chunks", "pdf_sections")
    total_deleted = 0

    try:
        async with conn.transaction():
            for tbl in tables:
                result = await conn.execute(
                    f"DELETE FROM {SCHEMA}.{tbl} WHERE doc_id = $1",
                    doc_id,
                )
                # asyncpg returns a string like "DELETE 5"
                try:
                    rows = int(result.split()[-1])
                except (IndexError, ValueError):
                    rows = 0
                total_deleted += rows
                logger.debug("Deleted %d rows from %s.%s for doc_id=%s", rows, SCHEMA, tbl, doc_id)

        logger.info(
            "Vector DB delete complete: doc_id=%s, total rows deleted=%d",
            doc_id, total_deleted,
        )
        return total_deleted

    except Exception as e:
        logger.error("Error deleting doc_id=%s from PostgreSQL: %s", doc_id, e, exc_info=True)
        raise e

    finally:
        await conn.close()
