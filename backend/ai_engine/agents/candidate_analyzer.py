from io import BytesIO
from zipfile import BadZipFile, ZipFile
from zlib import error as DecompressionError

from ai_engine.schemas.candidate_profile import CandidateProfile

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MAX_BYTES = 5 * 1024 * 1024
MAX_TEXT = 100_000


def document_type(data: bytes) -> str:
    """Check file signatures and bound decompressed DOCX size before parsing."""
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Invalid document size")
    if data.startswith(b"%PDF-") and b"%%EOF" in data[-2048:]:
        return PDF
    if data.startswith(b"PK"):
        try:
            with ZipFile(BytesIO(data)) as archive:
                entries = archive.infolist()
                if len(entries) > 2000 or sum(e.file_size for e in entries) > 40 * 1024 * 1024:
                    raise ValueError("DOCX archive exceeds expansion limits")
                if any(e.flag_bits & 1 for e in entries):
                    raise ValueError("Encrypted documents are unsupported")
                required = {"[Content_Types].xml", "word/document.xml", "_rels/.rels"}
                if required.issubset(
                    archive.namelist()
                ) and b"wordprocessingml.document.main+xml" in archive.read("[Content_Types].xml"):
                    return DOCX
        except (BadZipFile, RuntimeError, OSError, DecompressionError, EOFError) as exc:
            raise ValueError("Invalid DOCX archive") from exc
    raise ValueError("Expected a PDF or DOCX document")


def extract_text(data: bytes) -> str:
    kind = document_type(data)
    if kind == PDF:
        import pymupdf as fitz

        with fitz.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass or pdf.page_count > 100:
                raise ValueError("Encrypted or oversized PDF")
            parts = []
            length = 0
            for page in pdf:
                text = page.get_text("text", sort=True)
                length += len(text)
                if length > MAX_TEXT:
                    raise ValueError("Too much text")
                parts.append(text)
    else:
        from docx import Document
        from docx.table import Table

        doc = Document(BytesIO(data))
        parts = []
        for block in doc.iter_inner_content():
            if isinstance(block, Table):
                parts.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
            else:
                parts.append(block.text)
        for section in doc.sections:
            for area in (section.header, section.footer):
                parts.extend(p.text for p in area.paragraphs)
    result = "\n".join(parts).replace("\x00", "").strip()
    if not result or len(result) > MAX_TEXT:
        raise ValueError("Document needs readable text within the size limit")
    return result


def analyze_resume(text: str, *, model=None) -> CandidateProfile:
    if model is None:
        from ai_engine.services.llm_service import LLMService

        model = LLMService()
    return model.ask(
        "resume_analysis",
        CandidateProfile,
        {},
        untrusted_text=text,
    )
