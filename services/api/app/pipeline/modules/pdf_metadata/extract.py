"""Extract PDF structure and document-info fields via pikepdf, PyMuPDF, and exiftool.

``extract_all`` runs all three tools and merges with ``_prefer`` (first non-empty
wins). Order is pikepdf → PyMuPDF → ExifTool so a structured PDF library read
beats a tag dump. Structure-only fields stay with the tool that can see them:
incremental updates and xref anomalies from pikepdf; fonts/annotations/text
from PyMuPDF.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import fitz
import pikepdf
from pikepdf import Object, PdfError, Stream

from .dates import base_font_name, parse_datetime, stringify, to_iso_z
from .exiftool_extract import run_exiftool
from .tool_class import classify_tool


def _pdf_str(value: Any) -> str | None:
    """Convert a pikepdf object into a plain string for metadata fields."""
    if value is None:
        return None
    try:
        if isinstance(value, pikepdf.String):
            return stringify(str(value))
        if isinstance(value, pikepdf.Name):
            return stringify(str(value).lstrip("/"))
        return stringify(value)
    except Exception:
        return stringify(value)


def count_incremental_updates(pdf_path: Path) -> int:
    """Count incremental save generations as max(%%EOF count - 1, 0).

    A freshly written PDF has one %%EOF. Each incremental save appends another
    xref + %%EOF without rewriting the earlier body.
    """
    return max(pdf_path.read_bytes().count(b"%%EOF") - 1, 0)


def _xmp_fields(pdf: pikepdf.Pdf) -> dict[str, Any]:
    """Read XMP creator/producer/dates when a Metadata stream exists."""
    has_xmp = "/Metadata" in pdf.Root
    out: dict[str, Any] = {"has_xmp": bool(has_xmp)}
    if not has_xmp:
        return out
    try:
        with pdf.open_metadata() as meta:
            # pikepdf accepts both Clark notation and prefixed keys.
            out["creator"] = stringify(
                meta.get("xmp:CreatorTool")
                or meta.get("{http://ns.adobe.com/xap/1.0/}CreatorTool")
            )
            out["producer"] = stringify(
                meta.get("pdf:Producer")
                or meta.get("{http://ns.adobe.com/pdf/1.3/}Producer")
            )
            created = parse_datetime(
                meta.get("xmp:CreateDate")
                or meta.get("{http://ns.adobe.com/xap/1.0/}CreateDate")
            )
            modified = parse_datetime(
                meta.get("xmp:ModifyDate")
                or meta.get("{http://ns.adobe.com/xap/1.0/}ModifyDate")
            )
            out["created_at"] = to_iso_z(created)
            out["modified_at"] = to_iso_z(modified)
    except Exception as exc:
        out["xmp_error"] = str(exc)
    return out


def _docinfo_fields(pdf: pikepdf.Pdf) -> dict[str, Any]:
    """Read the classic PDF Info dictionary fields used by the rules engine."""
    info = pdf.docinfo
    created = parse_datetime(_pdf_str(info.get("/CreationDate")))
    modified = parse_datetime(_pdf_str(info.get("/ModDate")))
    return {
        "producer": _pdf_str(info.get("/Producer")),
        "creator": _pdf_str(info.get("/Creator")),
        "created_at": to_iso_z(created),
        "modified_at": to_iso_z(modified),
    }


def _object_stream_anomalies(pdf: pikepdf.Pdf, pdf_path: Path) -> list[str]:
    """Flag unusual xref/object-stream structure that can indicate rewrites.

    Labels (consumed by META.OBJECT_STREAM_ANOMALY):
      hybrid_xref              classic xref table *and* an xref stream
      orphan_xref              null / unreadable objects in the object walk
      objstm_without_xref_stream  PDF 1.5+ object streams without an xref stream
      inconsistent_startxref   startxref markers do not match %%EOF count
      object_walk_failed       pikepdf could not iterate objects at all
    """
    anomalies: list[str] = []
    data = pdf_path.read_bytes()
    has_xref_table = b"\nxref\n" in data or data.startswith(b"xref")
    has_xref_stream = False
    orphan = 0
    objstm = 0

    try:
        for obj in pdf.objects:
            try:
                if isinstance(obj, Stream):
                    type_name = obj.get("/Type")
                    if type_name == pikepdf.Name("/XRef"):
                        has_xref_stream = True
                    if type_name == pikepdf.Name("/ObjStm"):
                        objstm += 1
                elif obj is None or (isinstance(obj, Object) and obj.is_null):
                    orphan += 1
            except PdfError:
                orphan += 1
            except Exception:
                continue
    except Exception:
        anomalies.append("object_walk_failed")

    if has_xref_table and has_xref_stream:
        anomalies.append("hybrid_xref")
    if orphan:
        anomalies.append("orphan_xref")
    if objstm and not has_xref_stream and pdf.pdf_version >= "1.5":
        anomalies.append("objstm_without_xref_stream")
    if data.count(b"startxref") != data.count(b"%%EOF"):
        anomalies.append("inconsistent_startxref")
    return anomalies


def extract_pikepdf(pdf_path: Path) -> dict[str, Any]:
    """Extract Info/XMP metadata, incremental updates, and structure anomalies via pikepdf."""
    with pikepdf.open(pdf_path, allow_overwriting_input=False) as pdf:
        info = _docinfo_fields(pdf)
        xmp = _xmp_fields(pdf)
        incremental = count_incremental_updates(pdf_path)
        # A /Prev pointer means at least one incremental update even if EOF count is odd.
        if incremental == 0 and pdf.trailer.get("/Prev") is not None:
            incremental = 1
        return {
            "producer": info.get("producer") or xmp.get("producer"),
            "creator": info.get("creator") or xmp.get("creator"),
            "created_at": info.get("created_at") or xmp.get("created_at"),
            "modified_at": info.get("modified_at") or xmp.get("modified_at"),
            "pdf_version": f"{pdf.pdf_version}",
            "page_count": len(pdf.pages),
            "encrypted": bool(pdf.is_encrypted),
            "has_xmp": bool(xmp.get("has_xmp")),
            "incremental_updates": incremental,
            "object_stream_anomalies": _object_stream_anomalies(pdf, pdf_path),
            "info": info,
            "xmp": xmp,
        }


def _pymupdf_fonts_and_annots(doc: fitz.Document) -> dict[str, Any]:
    """Inspect embedded fonts, subset mismatches, annotations, images, and page text."""
    embedded: dict[str, set[str]] = defaultdict(set)
    annotation_count = 0
    image_xobjects = 0
    text_chars = 0
    subset_mismatch = False
    mismatch_evidence: list[dict[str, Any]] = []

    for page_index, page in enumerate(doc, start=1):
        annotation_count += sum(1 for _ in (page.annots() or []))
        image_xobjects += len(page.get_images())
        text_chars += len(page.get_text("text") or "")

        # Record which fonts are embedded on this page.
        # get_fonts(full=True) tuple: [3]=basefont, [4]=name, [6]=stream xref
        # (0 means the font is named but not embedded as a stream).
        for font in page.get_fonts(full=True):
            basefont = base_font_name(font[3] if len(font) > 3 else None)
            name = base_font_name(font[4] if len(font) > 4 else None)
            stream_xref = font[6] if len(font) > 6 else 0
            key = basefont or name
            if key:
                embedded[key].add(f"xref:{stream_xref}")
                embedded[key].add("embedded" if stream_xref else "not_embedded")

        # Compare fonts used in text spans against the embedded set and each other.
        # Subset fonts look like "ABCDEF+ArialMT"; two different prefixes on the
        # same line usually means text was edited with a different subset.
        page_dict = page.get_text("dict")
        for block in page_dict.get("blocks", []):
            for line_i, line in enumerate(block.get("lines", [])):
                line_bases: dict[str, set[str]] = defaultdict(set)
                for span in line.get("spans", []):
                    raw = span.get("font") or ""
                    base = base_font_name(raw) or raw
                    if "+" in raw:
                        line_bases[base].add(raw.split("+", 1)[0])
                    else:
                        line_bases[base].add("")
                    if base and base not in embedded and raw not in embedded:
                        subset_mismatch = True
                        mismatch_evidence.append(
                            {
                                "page": page_index,
                                "font": raw,
                                "reason": "used_font_not_in_embedded_set",
                            }
                        )
                for base, prefixes in line_bases.items():
                    real_prefixes = {p for p in prefixes if p}
                    if len(real_prefixes) > 1:
                        subset_mismatch = True
                        mismatch_evidence.append(
                            {
                                "page": page_index,
                                "line": line_i,
                                "font": base,
                                "subsets": sorted(real_prefixes),
                                "reason": "subset_disagreement_on_line",
                            }
                        )

    for name, flags in embedded.items():
        if "embedded" in flags and "not_embedded" in flags:
            subset_mismatch = True
            mismatch_evidence.append({"font": name, "reason": "embedded_and_unembedded_mix"})

    return {
        "embedded_fonts": sorted(embedded.keys()),
        "font_subset_mismatch": subset_mismatch,
        "font_mismatch_evidence": mismatch_evidence[:20],  # cap so Gemini prompt stays small
        "annotation_count": annotation_count,
        "image_xobject_count": image_xobjects,
        "text_char_count": text_chars,
        "extracted_text": "\n".join(page.get_text("text") or "" for page in doc),
    }


def extract_pymupdf(pdf_path: Path) -> dict[str, Any]:
    """Extract metadata, fonts, and page text via PyMuPDF."""
    doc = fitz.open(pdf_path)
    try:
        meta = doc.metadata or {}
        created = parse_datetime(meta.get("creationDate") or meta.get("created"))
        modified = parse_datetime(meta.get("modDate") or meta.get("modified"))
        fonts = _pymupdf_fonts_and_annots(doc)
        version = stringify(str(meta.get("format") or "").replace("PDF ", "")) or None
        return {
            "producer": stringify(meta.get("producer")),
            "creator": stringify(meta.get("creator")),
            "created_at": to_iso_z(created),
            "modified_at": to_iso_z(modified),
            "pdf_version": version,
            "page_count": doc.page_count,
            "encrypted": bool(doc.is_encrypted or doc.needs_pass),
            **fonts,
        }
    finally:
        doc.close()


def _prefer(*values: Any) -> Any:
    """Pick the first non-empty extraction result across tools."""
    for value in values:
        if value not in (None, "", [], {}):
            return value
    return None


def extract_all(pdf_path: Path, exiftool_path: str | None = None) -> dict[str, Any]:
    """Merge pikepdf, PyMuPDF, and exiftool into ModuleResult data plus rule extras."""
    pike = extract_pikepdf(pdf_path)
    fitz_data = extract_pymupdf(pdf_path)
    exif = run_exiftool(pdf_path, exiftool_path)

    # First non-empty value wins. pikepdf is preferred because it reads Info/XMP
    # as PDF objects rather than as a flattened tag dump.
    producer = _prefer(pike.get("producer"), fitz_data.get("producer"), exif.get("producer"))
    creator = _prefer(pike.get("creator"), fitz_data.get("creator"), exif.get("creator"))
    created_at = _prefer(pike.get("created_at"), fitz_data.get("created_at"), exif.get("created_at"))
    modified_at = _prefer(
        pike.get("modified_at"), fitz_data.get("modified_at"), exif.get("modified_at")
    )

    data = {
        "producer": producer,
        "creator": creator,
        "created_at": created_at,
        "modified_at": modified_at,
        "pdf_version": _prefer(
            pike.get("pdf_version"), fitz_data.get("pdf_version"), exif.get("pdf_version")
        ),
        "page_count": int(
            _prefer(pike.get("page_count"), fitz_data.get("page_count"), exif.get("page_count")) or 0
        ),
        "encrypted": bool(
            pike.get("encrypted") or fitz_data.get("encrypted") or exif.get("encrypted")
        ),  # any tool reporting encryption is enough
        "has_xmp": bool(pike.get("has_xmp") or exif.get("has_xmp")),
        "incremental_updates": int(pike.get("incremental_updates") or 0),
        "embedded_fonts": fitz_data.get("embedded_fonts") or [],
        "font_subset_mismatch": bool(fitz_data.get("font_subset_mismatch")),
        "annotation_count": int(fitz_data.get("annotation_count") or 0),
        "object_stream_anomalies": pike.get("object_stream_anomalies") or [],
        "tool_class": classify_tool(producer, creator),
    }
    extras = {
        # Not part of the public `data` payload; rules use these for
        # META.NO_METADATA, META.FONT_MISMATCH, META.XMP_INFO_MISMATCH, ExifTool.
        "exiftool": {
            "available": exif.get("available"),
            "error": exif.get("error"),
            "binary": exif.get("binary"),
        },
        "text_char_count": fitz_data.get("text_char_count", 0),
        "image_xobject_count": fitz_data.get("image_xobject_count", 0),
        "extracted_text": fitz_data.get("extracted_text") or "",
        "font_mismatch_evidence": fitz_data.get("font_mismatch_evidence") or [],
        "info": pike.get("info") or {},
        "xmp": pike.get("xmp") or {},
    }
    return {"data": data, "extras": extras}
