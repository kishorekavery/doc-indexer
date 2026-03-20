import sys
import os
import asyncio

# Ensure that src is in the python path so the imports work
sys.path.append(os.path.join(os.path.dirname(__file__), "src"))

from db.connection import get_postgres_connection

async def drop_tables():
    conn = await get_postgres_connection("apollo")
    if not conn:
        print("Failed to connect")
        return
    try:
        await conn.execute("DROP TABLE IF EXISTS ai.knowledge_base_document CASCADE;")
        await conn.execute("DROP TABLE IF EXISTS ai.pdf_sections CASCADE;")
        print("Successfully dropped ai.knowledge_base_document and ai.pdf_sections tables!")
    except Exception as e:
        print(f"Error dropping tables: {e}")
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(drop_tables())
