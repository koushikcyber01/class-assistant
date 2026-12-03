"""Turn uploaded notes (.txt, .md, .pdf, .docx) into plain text."""
import io
import zipfile
from xml.etree import ElementTree

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extract_text(filename: str, data: bytes) -> str:
    name = (filename or "").lower()

    if name.endswith((".txt", ".md")):
        return data.decode("utf-8", errors="replace")

    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader  # pip install pypdf
        except ImportError:
            raise ValueError("PDF support needs: pip install pypdf")
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)

    if name.endswith(".docx"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                xml = z.read("word/document.xml")
        except (zipfile.BadZipFile, KeyError):
            raise ValueError("This .docx file could not be read")
        root = ElementTree.fromstring(xml)
        paragraphs = ["".join(t.text or "" for t in p.iter(W_NS + "t")) for p in root.iter(W_NS + "p")]
        return "\n".join(paragraphs)

    raise ValueError("Unsupported file type. Use .txt, .md, .pdf or .docx")
