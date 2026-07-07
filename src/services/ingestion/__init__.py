from .manager import save_pdf_to_postgres
from .manager import delete_doc_from_postgres
from .manager import save_txt_to_postgres
from .manager import save_docx_to_postgres
from .parser_standard import process_local_pdf


__all__ = [
    "save_pdf_to_postgres",
    "delete_doc_from_postgres",
    "save_txt_to_postgres",
    "save_docx_to_postgres",
    "process_local_pdf",
]

