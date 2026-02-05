import os
import sys
import pathlib
master_path = pathlib.Path(__file__).parent.parent
sys.path.append(str(master_path))
from config.log import get_logger
from services.llm.s3_utils import s3client
from services.ingestion.manager import save_pdf_to_postgres, save_txt_to_postgres
from services.ingestion.parser_standard import txt_handler
from services.ingestion.parser_smart import smart_parse_s3
import asyncio
import functools

logger = get_logger(__name__)
s3_client = s3client()

S3_BUCKET = "maintwizai"
S3_MASTER_PREFIX = "apollo/"
S3_PREFIX_INPUT = f"{S3_MASTER_PREFIX}pdf_manuals/"
S3_PREFIX_OUTPUT = f"{S3_MASTER_PREFIX}text_and_image_chunks/"
S3_PREFIX_PROCESSED = f"{S3_MASTER_PREFIX}processed_pdfs/"
TEMP_OUTPUT_FOLDER = "/tmp/docling_output"

SUPPORTED = [".pdf", ".txt", ".docx"]


async def load_single_doc(filename: str, local_path: str, db_name: str, progress_callback):
    """
    Process ONLY the uploaded file.
    """

    try:
        progress_callback(filename, 5, "Uploading to S3...")

        # Upload local file to S3 first
        s3_key = f"{S3_PREFIX_INPUT}{filename}"
        s3_client.upload_file(local_path, S3_BUCKET, s3_key)

        file_ext = os.path.splitext(filename)[1].lower()

        doc_output_key = f"{S3_PREFIX_OUTPUT}{filename}/"
        parsed_pdf_data = None
        parsed_txt_data = None

        # PDF PROCESSING
        if file_ext == ".pdf":
            progress_callback(filename, 10, "Parsing PDF...")

            loop = asyncio.get_running_loop()

            def file_specific_progress(p, m):
                progress_callback(filename, p, m)

            parsed_pdf_data = await loop.run_in_executor(
                None,
                functools.partial(
                    smart_parse_s3,
                    s3_bucket=S3_BUCKET,
                    s3_pdf_key=s3_key,
                    s3_output_prefix=doc_output_key,
                    temp_output_folder=TEMP_OUTPUT_FOLDER,
                    progress_callback=file_specific_progress
                )
            )

        # TXT PROCESSING
        elif file_ext == ".txt":
            progress_callback(filename, 15, "Processing text file...")
            parsed_txt_data = txt_handler(
                s3_bucket=S3_BUCKET,
                s3_key=s3_key
            )

        else:
            progress_callback(filename, 0, f"Unsupported file type: {file_ext}")
            return

        # SAVE TO DB
        progress_callback(filename, 90, "Saving to database...")

        if parsed_pdf_data:
            await save_pdf_to_postgres(parsed_pdf_data, db_name)
        elif parsed_txt_data:
            await save_txt_to_postgres(parsed_txt_data, db_name)

        # Move to processed folder
        dest_key = f"{S3_PREFIX_PROCESSED}{filename}"
        s3_client.copy_object(
            Bucket=S3_BUCKET, CopySource={"Bucket": S3_BUCKET, "Key": s3_key}, Key=dest_key
        )
        s3_client.delete_object(Bucket=S3_BUCKET, Key=s3_key)

        progress_callback(filename, 100, "Completed successfully!")

    except Exception as e:
        logger.error(f"[ERROR] {filename} failed: {e}")
        progress_callback(filename, 0, f"Error: {str(e)}")

    finally:
        if os.path.exists(local_path):
            os.remove(local_path)


# def main():
#     PDF_PATH = "pdf_manual"
#     files = os.listdir(PDF_PATH)
#     for file in files:
#         asyncio.run(load_single_doc(file, f"{PDF_PATH}/{file}", "apollo", None))

# if __name__ == "__main__":
#     main()