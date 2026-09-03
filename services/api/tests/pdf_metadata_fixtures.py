"""Build small PDF fixtures used by the metadata analyser tests."""

# ruff: noqa: UP017, SIM105

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from pikepdf import Name, Pdf, String
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def _pdf_date(dt: datetime) -> str:
    """Format a datetime as a PDF date string for Info dictionary writes."""
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("D:%Y%m%d%H%M%SZ")


def write_basic(
    path: Path,
    *,
    text: str = "Bachelor of Science\nAwarded 12 July 2020",
    producer: str = "Microsoft Word",
    creator: str = "Microsoft Word",
    created: datetime | None = None,
    modified: datetime | None = None,
) -> Path:
    """Create a one-page PDF with controllable Info producer/creator/dates."""
    created = created or datetime(2020, 7, 12, 9, 0, tzinfo=timezone.utc)
    modified = modified or created
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("Test Credential")
    c.setAuthor("Test Registrar")
    c.drawString(72, 720, text.split("\n")[0])
    if "\n" in text:
        c.drawString(72, 700, text.split("\n")[1])
    c.save()

    with Pdf.open(path, allow_overwriting_input=True) as pdf:
        pdf.docinfo[Name("/Producer")] = String(producer)
        pdf.docinfo[Name("/Creator")] = String(creator)
        pdf.docinfo[Name("/CreationDate")] = String(_pdf_date(created))
        pdf.docinfo[Name("/ModDate")] = String(_pdf_date(modified))
        pdf.save(path)
    return path


def write_incremental(path: Path) -> Path:
    """Append two fake incremental %%EOF generations after a basic PDF."""
    write_basic(path, producer="Microsoft Word", creator="Word")
    original = path.read_bytes()
    last_startxref = original.rfind(b"startxref")
    prev = 0
    if last_startxref != -1:
        tail = original[last_startxref + len(b"startxref") :].strip().split()[0]
        try:
            prev = int(tail)
        except ValueError:
            prev = original.rfind(b"xref")
    extra = (
        b"\n% incremental-1\nxref\n0 0\ntrailer\n<< /Prev "
        + str(prev).encode()
        + b" /Size 1 >>\nstartxref\n"
        + str(len(original)).encode()
        + b"\n%%EOF\n% incremental-2\nxref\n0 0\ntrailer\n<< /Prev "
        + str(len(original)).encode()
        + b" /Size 1 >>\nstartxref\n"
        + str(len(original) + 80).encode()
        + b"\n%%EOF\n"
    )
    path.write_bytes(original + extra)
    return path


def write_stripped(path: Path) -> Path:
    """Create a PDF and remove its Info dictionary / XMP metadata stream."""
    write_basic(path)
    with Pdf.open(path, allow_overwriting_input=True) as pdf:
        if Name("/Metadata") in pdf.Root:
            del pdf.Root[Name("/Metadata")]
        try:
            del pdf.trailer[Name("/Info")]
        except KeyError:
            pass
        pdf.save(path)
    return path


def write_photoshop(path: Path) -> Path:
    """Create a PDF whose Creator names Adobe Photoshop (image_editor tool_class)."""
    return write_basic(
        path,
        producer="Adobe PDF library 15.00",
        creator="Adobe Photoshop 24.0",
        created=datetime(2024, 3, 2, 9, 14, tzinfo=timezone.utc),
        modified=datetime(2026, 1, 8, 22, 41, tzinfo=timezone.utc),
        text="Certificate of Completion\nAwarded 02 March 2024",
    )
