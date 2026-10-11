"""Builds the scripted half of the evaluation set: one tampered twin per genuine file.

Run inside the API container (it has Tesseract, PyMuPDF and the DejaVu fonts):

    docker exec ecv-api-1 python -m eval.make_tampers

Reads   eval/dataset/genuine/{pdf,image}/
Writes  eval/dataset/tampered/script/   the forged twins
        eval/dataset/previews/          before/after crops of every edit (for QA + figures)
        eval/dataset/labels.csv         ground truth for every file, genuine and tampered

Hand-made forgeries go in eval/dataset/tampered/hand/ named
`hand__<genuine file stem>__<what you did>.<ext>` - they are picked up and
labelled automatically; nothing else needs editing.

Each genuine file gets exactly one edit so the pair differs only by the
tampering. Methods rotate per format so every method gets a fair share of
documents, and the seed (2026) differs from the CNN's training seed (42).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import random
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
import pytesseract
from PIL import Image, ImageDraw, ImageFont

SEED = 2026
ROOT = Path(__file__).resolve().parent / "dataset"
GENUINE_PDF = ROOT / "genuine" / "pdf"
GENUINE_IMG = ROOT / "genuine" / "image"
OUT = ROOT / "tampered" / "script"
HAND = ROOT / "tampered" / "hand"
PREVIEWS = ROOT / "previews"
LABELS = ROOT / "labels.csv"

# Same rule the pipeline's probe uses to call a PDF native vs scanned.
NATIVE_TEXT_CHAR_THRESHOLD = 40

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
DIPLOMA_MILLS = [
    "Belford University",
    "Rochville University",
    "Almeda University",
    "Must University",
    "Corllins University",
]
INSTITUTION_PATTERNS = [
    r"The University of [A-Z][a-z]+(?: [A-Z][a-z]+)?",
    r"University of [A-Z][a-z]+(?: [A-Z][a-z]+)?",
    r"Australian National University",
    r"RMIT University",
    r"Monash University",
    r"Swinburne University of Technology",
]
GRADE_UPGRADE = {"P": "HD", "C": "HD", "CR": "HD", "D": "HD", "DI": "HD", "N": "P", "NN": "P"}
FUTURE_YEAR = "2031"

FORMAT_METHODS = {
    "pdf_native": [
        ("pdf_edit_online", "crude"),
        ("pdf_edit_incremental", "careful"),
        ("pdf_institution_swap", "medium"),
        ("pdf_future_date", "medium"),
    ],
    "pdf_scanned": [
        ("scan_paint_over_reprinted", "crude"),
        ("scan_paint_over_keep_metadata", "careful"),
    ],
    "image": [
        ("img_paint_over", "crude"),
        ("img_copy_move", "medium"),
        ("img_institution_swap", "medium"),
        ("img_future_date", "medium"),
    ],
}


@dataclass
class Token:
    text: str
    box: tuple[float, float, float, float]  # x0, y0, x1, y1
    line: tuple = ()  # identifies the OCR/PDF line, for grouping


@dataclass
class Edit:
    kind: str  # mark | grade | year | institution | word
    old: str
    new: str
    box: tuple[float, float, float, float]
    page: int = 0


@dataclass
class Row:
    file: str
    label: str
    format: str
    source: str
    institution: str
    method: str = "none"
    level: str = "none"
    made_by: str = "issuer"
    provenance: str = ""
    change: str = ""
    page: str = ""
    notes: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- targets


def _mark_or_grade(token: Token) -> Edit | None:
    t = token.text.strip(".,;:")
    if re.fullmatch(r"\d{2}", t) and 40 <= int(t) <= 89:
        return Edit("mark", t, str(min(99, int(t) + 12)), token.box)
    if t in GRADE_UPGRADE:
        return Edit("grade", t, GRADE_UPGRADE[t], token.box)
    return None


def _year(token: Token, future: bool) -> Edit | None:
    """A future year is an obvious tell; otherwise shift back a year, which still reads as plausible."""
    m = re.search(r"(?<!\d)(19|20)\d{2}(?!\d)", token.text)
    if not m or not 1990 <= int(m.group()) <= 2026:
        return None
    new_year = FUTURE_YEAR if future else str(int(m.group()) - 1)
    return Edit("year", token.text, token.text.replace(m.group(), new_year), token.box)


def _id_number(token: Token) -> Edit | None:
    """Student / certificate numbers: change the last two digits."""
    t = token.text.strip(".,;:")
    if re.fullmatch(r"[A-Z]{0,3}\d{5,}", t):
        tail = f"{(int(t[-2:]) + 37) % 100:02d}"
        return Edit("id_number", t, t[:-2] + tail, token.box)
    return None


def _institution(tokens: list[Token], rng: random.Random) -> Edit | None:
    """Longest run of tokens on one line that matches a known institution name."""
    lines: dict[tuple, list[Token]] = {}
    for tok in tokens:
        lines.setdefault(tok.line, []).append(tok)
    for line_tokens in lines.values():
        text = " ".join(t.text for t in line_tokens)
        for pattern in INSTITUTION_PATTERNS:
            m = re.search(pattern, text)
            if not m:
                continue
            # Map the character span back onto the tokens it covers.
            pos, covered = 0, []
            for t in line_tokens:
                start, end = pos, pos + len(t.text)
                if start < m.end() and end > m.start():
                    covered.append(t)
                pos = end + 1
            if not covered:
                continue
            box = (
                min(t.box[0] for t in covered),
                min(t.box[1] for t in covered),
                max(t.box[2] for t in covered),
                max(t.box[3] for t in covered),
            )
            return Edit("institution", m.group(), rng.choice(DIPLOMA_MILLS), box)
    return None


def pick_edit(tokens: list[Token], method: str, rng: random.Random) -> Edit | None:
    """Choose what to change. Falls back through the target kinds so every file gets an edit."""
    finders = {
        "institution": lambda: _institution(tokens, rng),
        "year": lambda: _first([_year(t, future="future_date" in method) for t in tokens], rng),
        "mark": lambda: _first([_mark_or_grade(t) for t in tokens], rng),
        "id_number": lambda: _first([_id_number(t) for t in tokens], rng),
    }
    if "institution" in method:
        order = ["institution", "year", "mark", "id_number"]
    elif "future_date" in method:
        order = ["year", "mark", "id_number"]
    else:
        order = ["mark", "year", "id_number"]
    for kind in order:
        edit = finders[kind]()
        if edit:
            return edit
    return None


def _first(candidates: list[Edit | None], rng: random.Random) -> Edit | None:
    found = [c for c in candidates if c]
    return rng.choice(found) if found else None


# --------------------------------------------------------------------------- raster edits


def ocr_tokens(image: Image.Image) -> list[Token]:
    data = pytesseract.image_to_data(image.convert("RGB"), output_type=pytesseract.Output.DICT)
    tokens = []
    for i, text in enumerate(data["text"]):
        if not text.strip() or float(data["conf"][i]) < 60:
            continue
        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        line = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        tokens.append(Token(text.strip(), (x, y, x + w, y + h), line))
    return tokens


def _font_for(height: float, serif: bool) -> ImageFont.FreeTypeFont:
    name = "DejaVuSerif.ttf" if serif else "DejaVuSans.ttf"
    return ImageFont.truetype(str(FONT_DIR / name), max(8, int(height * 1.15)))


def _ink_and_paper(image: Image.Image, box) -> tuple[tuple, tuple]:
    """Darkest pixel inside the word (ink) and the commonest light pixel around it (paper)."""
    x0, y0, x1, y1 = (int(v) for v in box)
    rgb = image.convert("RGB")
    crop = rgb.crop((x0, y0, x1, y1))
    colours = crop.getcolors(crop.width * crop.height) or [(1, (0, 0, 0))]
    ink = min((c for _, c in colours), key=sum)
    pad = rgb.crop((max(0, x0 - 6), max(0, y0 - 6), x1 + 6, y1 + 6))
    light = [(n, c) for n, c in (pad.getcolors(pad.width * pad.height) or []) if sum(c) > 600]
    paper = max(light)[1] if light else (255, 255, 255)
    return ink, paper


def paint_over(image: Image.Image, edit: Edit, rng: random.Random) -> Image.Image:
    """Cover the old text with paper colour and type the new value in a stock font."""
    out = image.copy()
    draw = ImageDraw.Draw(out)
    x0, y0, x1, y1 = edit.box
    ink, paper = _ink_and_paper(image, edit.box)
    font = _font_for(y1 - y0, serif=rng.random() < 0.5)
    new_w = draw.textlength(edit.new, font=font)
    draw.rectangle((x0 - 2, y0 - 2, max(x1, x0 + new_w) + 2, y1 + 2), fill=paper)
    draw.text((x0, y1), edit.new, font=font, fill=ink, anchor="ls")
    return out


def copy_move(image: Image.Image, edit: Edit, donor: Token) -> Image.Image:
    """Paste the pixels of another token from the same page over the target (classic copy-move)."""
    out = image.copy()
    patch = image.crop(tuple(int(v) for v in donor.box))
    x0, y0, x1, y1 = (int(v) for v in edit.box)
    _, paper = _ink_and_paper(image, edit.box)
    ImageDraw.Draw(out).rectangle((x0 - 2, y0 - 2, x1 + 2, y1 + 2), fill=paper)
    # Keep the donor's own size - rescaling would blur it and give the game away.
    out.paste(patch, (x0, y1 - patch.height))
    return out


def pick_copy_move(tokens: list[Token], rng: random.Random) -> tuple[Edit, Token] | None:
    """Target and donor of the same kind (a better mark/grade, or another year) from one page."""
    def kind(tok: Token) -> str | None:
        t = tok.text.strip(".,;:")
        if re.fullmatch(r"\d{2}", t) and 40 <= int(t) <= 99:
            return "mark"
        if t in ("HD", "D", "DI", "CR", "C", "P"):
            return "grade"
        if re.fullmatch(r"(19|20)\d{2}", t):
            return "year"
        return None

    rank = {"P": 0, "C": 1, "CR": 1, "D": 2, "DI": 2, "HD": 3}
    pairs = []
    for target in tokens:
        k = kind(target)
        if not k:
            continue
        for donor in tokens:
            t, d = target.text.strip(".,;:"), donor.text.strip(".,;:")
            if donor is target or kind(donor) != k or d == t:
                continue
            better = (
                (k == "mark" and int(d) > int(t))
                or (k == "grade" and rank[d] > rank[t])
                or k == "year"
            )
            th, dh = target.box[3] - target.box[1], donor.box[3] - donor.box[1]
            if better and abs(th - dh) <= max(3, 0.25 * th):
                pairs.append((Edit(k, t, d, target.box), donor))
    for preferred in ("grade", "mark", "year"):
        options = [p for p in pairs if p[0].kind == preferred]
        if options:
            return rng.choice(options)
    return None


def save_raster(image: Image.Image, path: Path, original_suffix: str, rng: random.Random) -> None:
    if original_suffix.lower() in (".jpg", ".jpeg"):
        image.convert("RGB").save(path, "JPEG", quality=rng.randint(75, 92))
    else:
        image.save(path, "PNG")


def preview(before: Image.Image, after: Image.Image, box, path: Path) -> None:
    x0, y0, x1, y1 = (int(v) for v in box)
    pad_x, pad_y = max(60, (x1 - x0)), max(40, (y1 - y0) * 2)
    region = (max(0, x0 - pad_x), max(0, y0 - pad_y), x1 + pad_x, y1 + pad_y)
    a, b = before.convert("RGB").crop(region), after.convert("RGB").crop(region)
    sheet = Image.new("RGB", (a.width, a.height * 2 + 6), (255, 0, 0))
    sheet.paste(a, (0, 0))
    sheet.paste(b, (0, a.height + 6))
    sheet.save(path)


# --------------------------------------------------------------------------- per-format


def tamper_image(src: Path, method: str, rng: random.Random, row: Row) -> Path | None:
    image = Image.open(src)
    image.load()
    tokens = ocr_tokens(image)
    pair = pick_copy_move(tokens, rng) if method == "img_copy_move" else None
    if pair:
        edit, donor = pair
        after = copy_move(image, edit, donor)
    else:
        if method == "img_copy_move":
            row.notes.append("no matching donor on page - fell back to paint-over")
        edit = pick_edit(tokens, method, rng)
        if not edit:
            return None
        after = paint_over(image, edit, rng)

    out = OUT / f"script__{src.stem}__{method}{src.suffix.lower()}"
    save_raster(after, out, src.suffix, rng)
    preview(image, after, edit.box, PREVIEWS / f"{out.stem}.png")
    row.change = f"{edit.kind}: {edit.old} -> {edit.new}"
    return out


def tamper_scanned_pdf(src: Path, method: str, rng: random.Random, row: Row) -> Path | None:
    """Rasterise, paint over one page, rebuild an image-only PDF - what someone with a scan does."""
    doc = pymupdf.open(src)
    pages = [Image.open(io.BytesIO(p.get_pixmap(dpi=150).tobytes("png"))).convert("RGB") for p in doc]
    edit, page_no = None, 0
    for page_no, page_image in enumerate(pages):  # noqa: B007 - page_no is used after the break
        edit = pick_edit(ocr_tokens(page_image), method, rng)
        if edit:
            break
    if not edit:
        return None

    before = pages[page_no]
    pages[page_no] = paint_over(before, edit, rng)

    out_doc = pymupdf.open()
    for img in pages:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85)
        page = out_doc.new_page(width=img.width * 72 / 150, height=img.height * 72 / 150)
        page.insert_image(page.rect, stream=buf.getvalue())

    now = pymupdf.get_pdf_now()
    if method == "scan_paint_over_reprinted":
        out_doc.set_metadata({"producer": "Microsoft: Print To PDF", "creationDate": now, "modDate": now})
    else:
        out_doc.set_metadata(dict(doc.metadata))  # careful forger copies the original's metadata

    out = OUT / f"script__{src.stem}__{method}.pdf"
    out_doc.save(out, garbage=3, deflate=True)
    preview(before, pages[page_no], edit.box, PREVIEWS / f"{out.stem}.png")
    row.change = f"{edit.kind}: {edit.old} -> {edit.new}"
    row.page = str(page_no + 1)
    return out


def pdf_tokens(page: pymupdf.Page) -> list[Token]:
    return [
        Token(w[4], (w[0], w[1], w[2], w[3]), (w[5], w[6]))
        for w in page.get_text("words")
    ]


def tamper_native_pdf(src: Path, method: str, rng: random.Random, row: Row) -> Path | None:
    """Redact one value in the text layer and write a new one, as a PDF editor does."""
    out = OUT / f"script__{src.stem}__{method}.pdf"
    incremental = method == "pdf_edit_incremental"
    if incremental:
        # Careful forger: keep the issuer's bytes intact and append the change
        # as an incremental update, leaving the Info dictionary untouched.
        shutil.copyfile(src, out)
        doc = pymupdf.open(out)
    else:
        doc = pymupdf.open(src)
    edit, page = None, None
    for page in doc:
        edit = pick_edit(pdf_tokens(page), method, rng)
        if edit:
            break
    if not edit or page is None:
        doc.close()
        out.unlink(missing_ok=True)
        return None

    before = Image.open(io.BytesIO(page.get_pixmap(dpi=150).tobytes("png")))
    rect = pymupdf.Rect(edit.box)
    size = max(6.0, rect.height * 0.8)
    page.add_redact_annot(rect, fill=(1, 1, 1))
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
    page.insert_text((rect.x0, rect.y1 - rect.height * 0.2), edit.new, fontsize=size, fontname="helv")
    after = Image.open(io.BytesIO(page.get_pixmap(dpi=150).tobytes("png")))

    now = pymupdf.get_pdf_now()
    if incremental:
        doc.saveIncr()
    elif method == "pdf_edit_online":
        doc.set_metadata({**doc.metadata, "producer": "iLovePDF", "creator": "iLovePDF", "modDate": now})
        doc.save(out, garbage=3, deflate=True)
    else:
        doc.set_metadata({**doc.metadata, "modDate": now})
        doc.save(out, garbage=3, deflate=True)

    scale = 150 / 72
    preview(before, after, tuple(v * scale for v in edit.box), PREVIEWS / f"{out.stem}.png")
    row.change = f"{edit.kind}: {edit.old} -> {edit.new}"
    row.page = str(page.number + 1)
    return out


# --------------------------------------------------------------------------- driver


def pdf_format(path: Path) -> str:
    with pymupdf.open(path) as doc:
        chars = sum(len(p.get_text().strip()) for p in doc)
        return "pdf_native" if chars >= NATIVE_TEXT_CHAR_THRESHOLD * max(doc.page_count, 1) else "pdf_scanned"


# The user's own transcripts kept their original download names.
INSTITUTION_OVERRIDES = {"own_academic_transcript": "monash", "own_transcript_untampered": "monash"}


def institution_of(stem: str) -> str:
    return INSTITUTION_OVERRIDES.get(stem, stem.split("_")[0].split("-")[0])


def provenance_of(stem: str) -> str:
    """Issued to a real student vs a specimen the institution published on its website."""
    return "issued_to_student" if "own" in stem.split("_") else "published_specimen"


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def main() -> None:
    global SEED, OUT, PREVIEWS, LABELS
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--suffix", default="", help="e.g. _v2 -> tampered/script_v2, labels_v2.csv")
    args = parser.parse_args()
    SEED = args.seed
    OUT = ROOT / "tampered" / f"script{args.suffix}"
    PREVIEWS = ROOT / f"previews{args.suffix}"
    LABELS = ROOT / f"labels{args.suffix}.csv"

    for folder in (OUT, PREVIEWS):
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.iterdir():
            old.unlink()

    genuine: list[tuple[Path, str]] = [(p, pdf_format(p)) for p in sorted(GENUINE_PDF.glob("*.pdf"))]
    genuine += [(p, "image") for p in sorted(GENUINE_IMG.iterdir()) if p.is_file()]

    rows: list[Row] = []
    turn = {fmt: 0 for fmt in FORMAT_METHODS}
    for src, fmt in genuine:
        rows.append(Row(rel(src), "genuine", fmt, src.stem, institution_of(src.stem), provenance=provenance_of(src.stem)))
        # Per-file generator: adding or removing a file never changes another file's edit.
        rng = random.Random(f"{SEED}:{src.name}")

        method, level = FORMAT_METHODS[fmt][turn[fmt] % len(FORMAT_METHODS[fmt])]
        turn[fmt] += 1
        row = Row("", "tampered", fmt, src.stem, institution_of(src.stem), method, level, "script",
                  provenance=provenance_of(src.stem))
        handler = {"pdf_native": tamper_native_pdf, "pdf_scanned": tamper_scanned_pdf, "image": tamper_image}[fmt]
        try:
            out = handler(src, method, rng, row)
        except Exception as exc:  # one awkward file must not stop the batch
            print(f"FAILED {src.name}: {exc!r}")
            continue
        if out is None:
            print(f"SKIPPED {src.name}: no editable text found")
            continue
        row.file = rel(out)
        if "institution" in method and not row.change.startswith("institution"):
            row.notes.append("no institution name found - edited another field instead")
        if "future_date" in method and not row.change.startswith("year"):
            row.notes.append("no year found - edited another field instead")
        rows.append(row)
        print(f"{fmt:12} {method:30} {src.name:55} {row.change}")

    for hand in sorted(HAND.glob("hand__*")):
        parts = hand.stem.split("__")
        source = parts[1] if len(parts) > 1 else ""
        what = parts[2] if len(parts) > 2 else "unspecified"
        fmt = pdf_format(hand) if hand.suffix.lower() == ".pdf" else "image"
        level = next((lvl for lvl in ("crude", "medium", "careful") if lvl in what), "unrated")
        rows.append(Row(rel(hand), "tampered", fmt, source, institution_of(source), what, level, "hand",
                        provenance=provenance_of(source)))

    with LABELS.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["file", "label", "format", "source", "institution", "method", "level", "made_by", "provenance", "change", "page", "notes"])
        for r in rows:
            writer.writerow([r.file, r.label, r.format, r.source, r.institution, r.method, r.level, r.made_by, r.provenance, r.change, r.page, "; ".join(r.notes)])

    counts: dict[str, int] = {}
    for r in rows:
        counts[r.label] = counts.get(r.label, 0) + 1
    print(f"\n{len(rows)} files labelled at {dt.datetime.now():%H:%M}: {counts}")


if __name__ == "__main__":
    main()
