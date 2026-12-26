from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".csv",
    ".tsv",
    ".json",
    ".jsonl",
    ".yaml",
    ".yml",
    ".xml",
    ".html",
    ".htm",
    ".log",
    ".ini",
    ".cfg",
    ".toml",
    ".env",
    ".sql",
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".java",
    ".go",
    ".rs",
    ".c",
    ".cpp",
    ".h",
    ".sh",
    ".css",
}


@dataclass
class ParsedPage:
    text: str
    page_number: int | None = None


@dataclass
class ParsedDocument:
    pages: list[ParsedPage]
    page_count: int | None = None


def parse_file(file_path: Path, file_type: str) -> ParsedDocument:
    ext = file_type.lower() if file_type.startswith(".") else f".{file_type.lower()}"

    if ext == ".pdf":
        return _parse_pdf(file_path)
    if ext == ".docx":
        return _parse_docx(file_path)
    if ext in TEXT_EXTENSIONS:
        return _parse_text(file_path)

    return _parse_text_fallback(file_path, ext)


def _parse_pdf(file_path: Path) -> ParsedDocument:
    reader = PdfReader(str(file_path))
    pages: list[ParsedPage] = []

    for index, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(ParsedPage(text=text, page_number=index))

    if not pages:
        raise ValueError("No readable text found in PDF (it may be scanned or empty)")

    return ParsedDocument(pages=pages, page_count=len(reader.pages))


def _parse_docx(file_path: Path) -> ParsedDocument:
    doc = DocxDocument(str(file_path))
    blocks: list[str] = []

    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            blocks.append(text)

    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                blocks.append(" | ".join(cells))

    full_text = "\n\n".join(blocks).strip()
    if not full_text:
        raise ValueError("No readable text found in DOCX file")

    return ParsedDocument(pages=[ParsedPage(text=full_text, page_number=1)], page_count=1)


def _parse_text(file_path: Path) -> ParsedDocument:
    raw = file_path.read_bytes()
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        raise ValueError("File is empty")

    return ParsedDocument(pages=[ParsedPage(text=text, page_number=1)], page_count=1)


def _parse_text_fallback(file_path: Path, ext: str) -> ParsedDocument:
    raw = file_path.read_bytes()
    if b"\x00" in raw[:4096]:
        raise ValueError(f"Unsupported binary file format: {ext or 'unknown'}")

    try:
        text = raw.decode("utf-8").strip()
    except UnicodeDecodeError as exc:
        raise ValueError(f"Unsupported or unreadable file format: {ext or 'unknown'}") from exc

    if not text:
        raise ValueError("File is empty")

    return ParsedDocument(pages=[ParsedPage(text=text, page_number=1)], page_count=1)
