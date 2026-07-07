import os
import sys
import json
import asyncio
import argparse
import boto3
import asyncpg
from dotenv import load_dotenv

# Ensure we can import from src
sys.path.append(os.path.abspath("src"))

from db.connection import get_postgres_connection
from services.llm.llm_service import LLMService
from services.ingestion.manager import delete_doc_from_postgres
from config.settings import DB_NAME, SCHEMA

class DBAdmin:
    DB = DB_NAME or "default"

    # ==========================
    # S3 Operations
    # ==========================

    @staticmethod
    def list_s3_files(master_prefix: str, folder: str):
        s3 = boto3.resource('s3')
        bucket_name = 'maintwizai'
        prefix_final = f'{master_prefix}/{folder}/'
        bucket = s3.Bucket(bucket_name)

        files = list(bucket.objects.filter(Prefix=prefix_final))
        if not files:
            print("No files found.")
            return []
        else:
            print(f"{prefix_final} path contains {len(files)} files:")
            for obj in files:
                print(f"- {obj.key}")
            return files

    @staticmethod
    def delete_s3_files(files: list[str]):
        s3 = boto3.resource('s3')
        bucket_name = 'maintwizai'
        bucket = s3.Bucket(bucket_name)
        
        for prefix in files:
            print("Deleting prefix:", prefix)
            objs = list(bucket.objects.filter(Prefix=prefix))
            if not objs:
                print(f"No files found for {prefix}")
            else:
                for obj in objs:
                    obj.delete()
                    print(f"Deleted: {obj.key}")
        print("\nAll listed files deleted.")


    # ==========================
    # Database Cleanup
    # ==========================

    @staticmethod
    async def truncate_tables():
        print(f"Connecting to database: {DBAdmin.DB}")
        conn = await get_postgres_connection(DBAdmin.DB)
        if not conn:
            print("Failed to connect to the database.")
            return
        
        tables = [
            "knowledge_base",
            "pdf_sections",
        ]
        
        try:
            for table in tables:
                print(f"Truncating {SCHEMA}.{table}...")
                try:
                    await conn.execute(f"TRUNCATE TABLE {SCHEMA}.{table} RESTART IDENTITY CASCADE;")
                    print(f"Successfully truncated {SCHEMA}.{table}.")
                except Exception as e:
                    if "does not exist" in str(e):
                        print(f"Table {SCHEMA}.{table} does not exist, skipping.")
                    else:
                        print(f"Error truncating {SCHEMA}.{table}: {e}")
        finally:
            await conn.close()

    @staticmethod
    async def drop_tables():
        conn = await get_postgres_connection(DBAdmin.DB)
        if not conn:
            print("Failed to connect")
            return
        try:
            await conn.execute(f"DROP TABLE IF EXISTS {SCHEMA}.knowledge_base_document CASCADE;")
            await conn.execute(f"DROP TABLE IF EXISTS {SCHEMA}.pdf_sections CASCADE;")
            print(f"Successfully dropped {SCHEMA}.knowledge_base_document and {SCHEMA}.pdf_sections tables!")
        except Exception as e:
            print(f"Error dropping tables: {e}")
        finally:
            await conn.close()

    @staticmethod
    async def setup_database():
        load_dotenv()
        DB_USERNAME = os.getenv("DB_USERNAME")
        DB_PASSWORD = os.getenv("DB_PASSWORD")
        DB_HOST = os.getenv("DB_HOST")
        DB_PORT = os.getenv("DB_PORT")
        DB_NAME_ENV = os.getenv("DB_NAME")
        SCHEMA_ENV = os.getenv("SCHEMA", "ai")
        EMBEDDING_DIMENSIONS = int(os.getenv("EMBEDDING_DIMENSIONS", "1024"))

        print(f"Connecting to {DB_HOST}:{DB_PORT}/{DB_NAME_ENV} as {DB_USERNAME}...")
        try:
            conn = await asyncpg.connect(
                user=DB_USERNAME,
                password=DB_PASSWORD,
                host=DB_HOST,
                port=DB_PORT,
                database=DB_NAME_ENV
            )
            print("Connected successfully.")

            print(f"Creating schema '{SCHEMA_ENV}'...")
            try:
                await conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA_ENV};")
                print(f"Schema '{SCHEMA_ENV}' created or already exists.")
            except Exception as e:
                print(f"Error creating schema: {e}")

            print("Enabling pgvector extension...")
            try:
                await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                print("Extension 'vector' enabled.")
            except Exception as e:
                print(f"Error enabling vector extension: {e}")

            # 1. Plain-text chunks
            print(f"Creating table {SCHEMA_ENV}.text_chunks...")
            await conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {SCHEMA_ENV}.text_chunks (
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
                    embedding     VECTOR({EMBEDDING_DIMENSIONS})
                );
            """)
            await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_text_doc_id    ON {SCHEMA_ENV}.text_chunks(doc_id);")
            await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_text_section   ON {SCHEMA_ENV}.text_chunks(section_id);")

            # 2. Table chunks
            print(f"Creating table {SCHEMA_ENV}.table_chunks...")
            await conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {SCHEMA_ENV}.table_chunks (
                    id            SERIAL PRIMARY KEY,
                    doc_id        TEXT    NOT NULL,
                    doc_name      TEXT,
                    page_number   INTEGER,
                    chunk_number  INTEGER,
                    section_id    TEXT,
                    topic_keywords JSONB,
                    markdown_text TEXT    NOT NULL,
                    json_data     JSONB,
                    embedding     VECTOR({EMBEDDING_DIMENSIONS})
                );
            """)
            await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_table_doc_id   ON {SCHEMA_ENV}.table_chunks(doc_id);")
            await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_table_section  ON {SCHEMA_ENV}.table_chunks(section_id);")

            # 3. Image chunks
            print(f"Creating table {SCHEMA_ENV}.image_chunks...")
            await conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {SCHEMA_ENV}.image_chunks (
                    id            SERIAL PRIMARY KEY,
                    doc_id        TEXT    NOT NULL,
                    doc_name      TEXT,
                    page_number   INTEGER,
                    chunk_number  INTEGER,
                    section_id    TEXT,
                    topic_keywords JSONB,
                    caption       TEXT,
                    image_s3_path TEXT,
                    embedding     VECTOR({EMBEDDING_DIMENSIONS})
                );
            """)
            await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_image_doc_id   ON {SCHEMA_ENV}.image_chunks(doc_id);")
            await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_image_section  ON {SCHEMA_ENV}.image_chunks(section_id);")

            # 4. Section chunks
            print(f"Creating table {SCHEMA_ENV}.pdf_sections...")
            await conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {SCHEMA_ENV}.pdf_sections (
                    id          SERIAL PRIMARY KEY,
                    section_id  TEXT NOT NULL,
                    doc_id      TEXT NOT NULL,
                    embedding   VECTOR({EMBEDDING_DIMENSIONS}),
                    metadata    JSONB
                );
            """)
            await conn.execute(f"CREATE INDEX IF NOT EXISTS idx_sections_doc_id ON {SCHEMA_ENV}.pdf_sections(doc_id);")

            print("Database setup complete.")
            await conn.close()
        except Exception as e:
            print(f"An error occurred: {e}")


    # ==========================
    # Query Utilities
    # ==========================

    @staticmethod
    async def execute_query(sql_query: str):
        conn = await get_postgres_connection(DBAdmin.DB)
        if not conn:
            print("ERROR: Could not connect to PostgreSQL.")
            return

        try:
            print(f"\nExecuting Query:\n{sql_query}\n")
            rows = await conn.fetch(sql_query)
            
            print(f"--- Results ({len(rows)} rows) ---")
            for i, row in enumerate(rows, 1):
                print(f"\nRow {i}:")
                print("-" * 40)
                for key, value in dict(row).items():
                    if key == "embedding" and value:
                        print(f"  {key}: [ Vector of size {len(value)} ]")
                    elif key == "text" and value:
                        print(f"  {key}:\n{'-'*20}\n{value}\n{'-'*20}")
                    elif key == "json_data" and value:
                        try:
                            parsed = json.loads(value)
                            pretty_json = json.dumps(parsed, indent=2)
                            print(f"  {key}:\n{pretty_json}")
                        except:
                            print(f"  {key}: {value}")
                    else:
                        print(f"  {key}: {value}")
                print("-" * 40)
        except Exception as e:
            print(f"Query Error: {e}")
        finally:
            await conn.close()

    @staticmethod
    async def vector_search(query: str, top_k: int = 5, threshold: float = 0.2, content_type=None):
        llm = LLMService()
        print(f"Embedding query: {query!r}")
        query_emb = llm.bedrock_embedding(query)

        conn = await get_postgres_connection(DBAdmin.DB)
        if not conn:
            print("ERROR: Could not connect to PostgreSQL.")
            return []

        try:
            emb_str = json.dumps(query_emb)
            type_filter = f"AND content_type = '{content_type}'" if content_type else ""
            sql = f"""
                SELECT
                    doc_id,
                    doc_name,
                    page_number,
                    chunk_number,
                    section_id,
                    topic_keywords,
                    content_type,
                    text,
                    1 - (embedding <=> '{emb_str}'::vector)  AS similarity
                FROM {SCHEMA}.knowledge_base
                WHERE 1 - (embedding <=> '{emb_str}'::vector) >= {threshold}
                {type_filter}
                ORDER BY similarity DESC
                LIMIT {top_k};
            """
            rows = await conn.fetch(sql)
            results = []
            for r in rows:
                results.append({
                    "doc_id":       r["doc_id"],
                    "doc_name":     r["doc_name"],
                    "page_number":  r["page_number"],
                    "chunk_number": r["chunk_number"],
                    "section_id":   r["section_id"],
                    "keywords":     json.loads(r["topic_keywords"] or "[]"),
                    "content_type": r["content_type"],
                    "text":         r["text"],
                    "similarity":   round(float(r["similarity"]), 4),
                })
            return results
        finally:
            await conn.close()

    @staticmethod
    def print_vector_results(results):
        if not results:
            print("\nNo results found above the similarity threshold.")
            return

        print(f"\n{'='*70}")
        print(f"  Top {len(results)} Results")
        print(f"{'='*70}")

        for i, r in enumerate(results, 1):
            print(f"\n[{i}] Similarity: {r['similarity']:.4f} | Type: {r['content_type']}")
            print(f"    Doc      : {r['doc_name']}  (page {r['page_number']}, chunk #{r['chunk_number']})")
            if r["keywords"]:
                print(f"    Keywords : {', '.join(r['keywords'])}")
            print(f"    Content  :\n{'-'*50}")
            print(r["text"].strip())
            print()


    # ==========================
    # Document Utilities
    # ==========================

    @staticmethod
    async def view_document_structure():
        conn = await get_postgres_connection(DBAdmin.DB)
        if not conn:
            print("ERROR: Could not connect to PostgreSQL.")
            return

        try:
            docs = await conn.fetch(f"""
                SELECT doc_name, COUNT(*) as cnt 
                FROM {SCHEMA}.knowledge_base 
                WHERE doc_name IS NOT NULL 
                GROUP BY doc_name
                ORDER BY doc_name
            """)
            
            if not docs:
                print(f"No documents found in {SCHEMA}.knowledge_base.")
                return

            print("\nAvailable Documents:")
            for idx, doc in enumerate(docs, 1):
                print(f"[{idx}] {doc['doc_name']} ({doc['cnt']} chunks)")

            selected_idx = 0
            try:
                choice = input(f"Select document index (1-{len(docs)}) [default: 1]: ").strip()
                if choice:
                    selected_idx = int(choice) - 1
                if selected_idx < 0 or selected_idx >= len(docs):
                    selected_idx = 0
            except (ValueError, KeyboardInterrupt):
                selected_idx = 0

            doc_name = docs[selected_idx]['doc_name']
            print(f"\n{'='*80}")
            print(f"DOCUMENT: {doc_name}")
            print(f"{'='*80}")

            sql = f"""
                SELECT
                    page_number,
                    chunk_number,
                    content_type,
                    topic_keywords,
                    text,
                    json_data
                FROM {SCHEMA}.knowledge_base
                WHERE doc_name = $1
                ORDER BY chunk_number ASC
                LIMIT 20;
            """
            rows = await conn.fetch(sql, doc_name)

            for i, r in enumerate(rows, 1):
                page = r['page_number']
                chunk_num = r['chunk_number']
                ctype = r['content_type']
                keywords = json.loads(r['topic_keywords'] or "[]")
                text = r['text'].strip() if r['text'] else ""
                json_meta = r['json_data']
                
                if isinstance(json_meta, str):
                    try:
                        metadata = json.loads(json_meta)
                    except Exception:
                        metadata = {}
                else:
                    metadata = json_meta or {}

                print(f"\n--- Chunk {i} (Type: {ctype} | Page: {page} | Chunk #: {chunk_num}) ---")
                if isinstance(metadata, dict) and "chapter" in metadata:
                    print(f"Metadata:")
                    print(f"  • Chapter: {metadata.get('chapter')}")
                    print(f"  • Section: {metadata.get('section')}")
                elif keywords:
                    print(f"Keywords: {', '.join(keywords)}")
                print("Content:")
                print(text)

        except Exception as e:
            print(f"Error retrieving structure: {e}")
        finally:
            await conn.close()

    @staticmethod
    async def list_documents():
        conn = await get_postgres_connection(DBAdmin.DB)
        if not conn:
            print("ERROR: Could not connect to PostgreSQL.")
            return []
        
        try:
            rows = await conn.fetch(f"""
                SELECT
                    doc_id,
                    doc_name,
                    COUNT(*)          AS total_chunks,
                    COUNT(*) FILTER (WHERE content_type = 'text')  AS text_chunks,
                    COUNT(*) FILTER (WHERE content_type = 'table') AS table_chunks,
                    COUNT(*) FILTER (WHERE content_type = 'dense') AS image_chunks,
                    MIN(page_number)  AS first_page,
                    MAX(page_number)  AS last_page
                FROM {SCHEMA}.knowledge_base
                GROUP BY doc_id, doc_name
                ORDER BY doc_name;
            """)
            
            docs = [dict(r) for r in rows]
            print(f"\n{'='*80}")
            print(f"  Indexed Documents ({len(docs)} total)")
            print(f"{'='*80}")
            for i, d in enumerate(docs, 1):
                print(f"\n[{i}] {d['doc_name']}")
                print(f"     Doc ID  : {d['doc_id']}")
                print(f"     Chunks  : {d['total_chunks']} total  "
                      f"(text={d['text_chunks']}, table={d['table_chunks']}, image={d['image_chunks']})")
                print(f"     Pages   : {d['first_page']} – {d['last_page']}")
            print()
            return docs
        finally:
            await conn.close()

    @staticmethod
    async def delete_document_by_id(doc_id: str):
        print(f"\nDeleting doc_id: {doc_id!r} from DB: {DBAdmin.DB}")
        deleted = await delete_doc_from_postgres(doc_id, DBAdmin.DB)
        if deleted:
            print(f"✓ Successfully deleted {deleted} rows for doc_id={doc_id!r}")
        else:
            print(f"✗ No rows found for doc_id={doc_id!r}. Nothing deleted.")

    @staticmethod
    async def delete_document_by_name(doc_name: str):
        conn = await get_postgres_connection(DBAdmin.DB)
        if not conn:
            print("ERROR: Could not connect to PostgreSQL.")
            return
        try:
            row = await conn.fetchrow(
                f"SELECT DISTINCT doc_id FROM {SCHEMA}.knowledge_base WHERE doc_name = $1 LIMIT 1",
                doc_name
            )
            if not row:
                print(f"✗ No document found with doc_name={doc_name!r}")
                return
            doc_id = row["doc_id"]
        finally:
            await conn.close()

        await DBAdmin.delete_document_by_id(doc_id)

    @staticmethod
    async def interactive_delete():
        docs = await DBAdmin.list_documents()
        if not docs:
            print(f"\nNo documents indexed in {SCHEMA}.knowledge_base.")
            return

        try:
            choice = input("Enter the number of the document to delete (or 'q' to quit): ").strip()
            if choice.lower() == "q":
                print("Aborted.")
                return

            idx = int(choice) - 1
            if idx < 0 or idx >= len(docs):
                print("Invalid selection.")
                return

            selected = docs[idx]
            print(f"\nYou selected: {selected['doc_name']!r}  (doc_id={selected['doc_id']})")
            confirm = input("Are you sure you want to delete this document? [y/N]: ").strip().lower()
            if confirm != "y":
                print("Aborted.")
                return

            await DBAdmin.delete_document_by_id(selected["doc_id"])

        except (ValueError, KeyboardInterrupt):
            print("\nAborted.")

    # ==========================
    # Testing
    # ==========================

    @staticmethod
    async def run_vector_tests():
        test_queries = [
            "cause and remedy of Excessive wear"
        ]
        
        for query in test_queries:
            print(f"\n\n{'*'*80}")
            print(f"Executing Test Query: '{query}'")
            print(f"{'*'*80}")
            
            results = await DBAdmin.vector_search(query, top_k=3, threshold=0.0)
            DBAdmin.print_vector_results(results)

async def cli_main():
    parser = argparse.ArgumentParser(description="DBAdmin Helper CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # list-s3
    p_list_s3 = subparsers.add_parser("list-s3", help="List files in S3")
    p_list_s3.add_argument("--master-prefix", default="apollo", help="Master prefix (e.g. apollo)")
    p_list_s3.add_argument("--folder", required=True, help="Folder (e.g. processed_pdfs)")

    # delete-s3
    p_del_s3 = subparsers.add_parser("delete-s3", help="Delete files in S3")
    p_del_s3.add_argument("--files", nargs="+", required=True, help="List of exact S3 prefixes/files to delete")

    # truncate-tables
    subparsers.add_parser("truncate-tables", help="Truncate knowledge_base and pdf_sections tables")

    # drop-tables
    subparsers.add_parser("drop-tables", help="Drop knowledge_base and pdf_sections tables")

    # setup-db
    subparsers.add_parser("setup-db", help="Initialize database schema and tables")

    # query
    p_query = subparsers.add_parser("query", help="Run a custom SQL query")
    p_query.add_argument("--sql", required=True, help="SQL query string")

    # search
    p_search = subparsers.add_parser("search", help="Perform a vector search")
    p_search.add_argument("query", help="The search query text")
    p_search.add_argument("--top-k", type=int, default=5, help="Number of results")
    p_search.add_argument("--threshold", type=float, default=0.5, help="Similarity threshold")
    p_search.add_argument("--type", help="Content type filter (e.g. text, table, dense)")

    # view-structure
    subparsers.add_parser("view-structure", help="Interactively view document chunks")

    # list-docs
    subparsers.add_parser("list-docs", help="List all indexed documents")

    # delete-doc
    p_del_doc = subparsers.add_parser("delete-doc", help="Delete a document")
    p_del_doc.add_argument("--id", help="Delete by exact doc_id")
    p_del_doc.add_argument("--name", help="Delete by exact doc_name")
    p_del_doc.add_argument("--interactive", action="store_true", help="Interactive deletion")

    # run-tests
    subparsers.add_parser("run-tests", help="Run predefined vector tests")

    args = parser.parse_args()

    if args.command == "list-s3":
        DBAdmin.list_s3_files(args.master_prefix, args.folder)
    elif args.command == "delete-s3":
        DBAdmin.delete_s3_files(args.files)
    elif args.command == "truncate-tables":
        await DBAdmin.truncate_tables()
    elif args.command == "drop-tables":
        await DBAdmin.drop_tables()
    elif args.command == "setup-db":
        await DBAdmin.setup_database()
    elif args.command == "query":
        await DBAdmin.execute_query(args.sql)
    elif args.command == "search":
        results = await DBAdmin.vector_search(args.query, args.top_k, args.threshold, args.type)
        DBAdmin.print_vector_results(results)
    elif args.command == "view-structure":
        await DBAdmin.view_document_structure()
    elif args.command == "list-docs":
        await DBAdmin.list_documents()
    elif args.command == "delete-doc":
        if args.id:
            await DBAdmin.delete_document_by_id(args.id)
        elif args.name:
            await DBAdmin.delete_document_by_name(args.name)
        elif args.interactive:
            await DBAdmin.interactive_delete()
        else:
            print("Must provide --id, --name, or --interactive flag.")
    elif args.command == "run-tests":
        await DBAdmin.run_vector_tests()

if __name__ == "__main__":
    asyncio.run(cli_main())