"""Renders synthetic credential documents as PIL images.

Three structural layouts cover the real-world templates this was built
against (testamurs, graduation/completion statements, transcripts) without
reproducing any real institution's actual logo or crest artwork - a generic
placeholder seal stands in for that.

Every rendered value that would plausibly be a forgery target (a name, a
mark, a grade, a date) is tracked as an EditableField with its own bounding
box, so synthetic/tamper.py can pick one and alter just that region.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.pipeline.modules.ela.synthetic.data import DocumentRecord

PAGE_SIZE = (1240, 1754)  # ~A4 at 150dpi
_FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
_INK = (25, 25, 25)
_MUTED = (90, 90, 90)


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(_FONT_DIR / name), size)
    except OSError:
        return ImageFont.load_default()


@dataclass
class EditableField:
    bbox: tuple[int, int, int, int]
    kind: str  # "name" | "degree" | "date" | "mark" | "grade" | "text"
    text: str
    font: ImageFont.FreeTypeFont
    fill: tuple[int, int, int]


class Canvas:
    """Thin wrapper over ImageDraw that records which text is forgeable."""

    def __init__(self, image: Image.Image) -> None:
        self.image = image
        self.draw = ImageDraw.Draw(image)
        self.fields: list[EditableField] = []

    def text(
        self,
        xy: tuple[int, int],
        text: str,
        font: ImageFont.FreeTypeFont,
        fill: tuple[int, int, int] = _INK,
        anchor: str | None = None,
        kind: str | None = None,
    ) -> tuple[int, int, int, int]:
        self.draw.text(xy, text, font=font, fill=fill, anchor=anchor)
        bbox = self.draw.textbbox(xy, text, font=font, anchor=anchor)
        if kind is not None:
            self.fields.append(EditableField(bbox=bbox, kind=kind, text=text, font=font, fill=fill))
        return bbox

    def line(self, xy: tuple[int, int, int, int], fill: tuple[int, int, int] = (180, 180, 180)) -> None:
        self.draw.line(xy, fill=fill, width=2)


def _placeholder_seal(canvas: Canvas, center: tuple[int, int], radius: int, color: tuple) -> None:
    """A generic circular seal - not any real institution's crest."""
    x, y = center
    canvas.draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=color, width=6)
    canvas.draw.ellipse(
        (x - radius * 0.6, y - radius * 0.6, x + radius * 0.6, y + radius * 0.6), outline=color, width=3
    )
    star_font = _font("DejaVuSerif-Bold.ttf", int(radius * 0.7))
    canvas.text((x, y), "*", star_font, fill=color, anchor="mm")


def _signature_block(canvas: Canvas, origin: tuple[int, int], signatories: list[tuple[str, str]]) -> None:
    x, y = origin
    small = _font("DejaVuSans.ttf", 15)
    for name, title in signatories:
        rng = random.Random(hash((name, title)) & 0xFFFF)
        points = [(x + i * 12, y - rng.randint(0, 18)) for i in range(10)]
        canvas.draw.line(points, fill=_INK, width=2, joint="curve")
        canvas.text((x, y + 14), name, small, fill=_INK)
        canvas.text((x, y + 32), title, small, fill=_MUTED)
        x += 260


def render_certificate(record: DocumentRecord, vet: bool = False) -> tuple[Image.Image, list[EditableField]]:
    image = Image.new("RGB", PAGE_SIZE, "white")
    canvas = Canvas(image)
    width = PAGE_SIZE[0]

    _placeholder_seal(canvas, (width // 2, 200), 110, (40, 90, 40))

    heading_font = _font("DejaVuSans-Bold.ttf", 44)
    canvas.text((width // 2, 400), record.institution.upper(), heading_font, anchor="mm")

    body_font = _font("DejaVuSans.ttf", 22)
    name_font = _font("DejaVuSerif.ttf", 34)

    y = 520
    canvas.text((width // 2, y), "This is to certify that", body_font, anchor="mm")
    y += 70
    canvas.text((width // 2, y), record.full_name, name_font, anchor="mm", kind="name")
    y += 70

    verb = "has fulfilled the requirements for" if vet else "was admitted to the degree of"
    canvas.text((width // 2, y), verb, body_font, anchor="mm")
    y += 60
    canvas.text((width // 2, y), record.degree, name_font, anchor="mm", kind="degree")
    y += 90

    date_text = f"on the {record.day} day of {record.month} in the year {record.year}"
    canvas.text((width // 2, y), date_text, body_font, anchor="mm", kind="date")
    y += 34
    canvas.text(
        (width // 2, y),
        "having met all requirements for completion of this award",
        body_font,
        anchor="mm",
    )

    _signature_block(
        canvas,
        (140, 1500),
        [("Ms A. Chancellor", "Chancellor"), ("Prof B. President", "Vice-Chancellor and President")],
    )

    if not vet:
        _placeholder_seal(canvas, (width - 220, 1420), 100, (190, 70, 50))

    return image, canvas.fields


def render_info_panel(record: DocumentRecord) -> tuple[Image.Image, list[EditableField]]:
    image = Image.new("RGB", PAGE_SIZE, "white")
    canvas = Canvas(image)

    canvas.draw.rectangle((0, 0, 12, PAGE_SIZE[1]), fill=(160, 30, 60))

    heading_font = _font("DejaVuSans-Bold.ttf", 26)
    label_font = _font("DejaVuSans-Bold.ttf", 18)
    value_font = _font("DejaVuSans.ttf", 18)

    x0 = 60
    y = 60
    canvas.text((x0, y), record.institution, heading_font)
    y += 60
    canvas.text((x0, y), "Graduation Statement", _font("DejaVuSans.ttf", 20), fill=_MUTED)
    y += 70

    rows = [
        ("Family Name", record.family_name, "name"),
        ("Given Name/s", record.given_names, "name"),
        ("Student Number", record.student_number, "text"),
        ("Name of award", record.degree, "degree"),
        ("Completion date", f"{record.day} {record.month} {record.year}", "date"),
        (
            "Conferral date",
            f"{min(record.day + 14, 28)} {record.month} {record.year}",
            "date",
        ),
        ("Campus", "City Campus, Australia", "text"),
    ]
    for label, value, kind in rows:
        canvas.text((x0, y), label, label_font, fill=_MUTED)
        canvas.text((x0 + 260, y), value, value_font, kind=kind)
        y += 42

    y += 40
    canvas.line((x0, y, PAGE_SIZE[0] - 60, y))
    y += 30
    canvas.text(
        (x0, y),
        "This qualification is recognised within the Australian Qualifications Framework.",
        _font("DejaVuSans.ttf", 15),
        fill=_MUTED,
    )

    _signature_block(canvas, (x0, 1600), [("Ms C. Registrar", "University Secretary and Academic Registrar")])
    return image, canvas.fields


def render_transcript(record: DocumentRecord) -> tuple[Image.Image, list[EditableField]]:
    image = Image.new("RGB", PAGE_SIZE, "white")
    canvas = Canvas(image)

    heading_font = _font("DejaVuSans-Bold.ttf", 24)
    label_font = _font("DejaVuSans-Bold.ttf", 16)
    body_font = _font("DejaVuSans.ttf", 16)

    x0 = 60
    y = 50
    canvas.text((x0, y), f"{record.institution} Unofficial Academic Record", heading_font)
    y += 50
    canvas.text((x0, y), record.full_name, body_font, kind="name")
    y += 26
    canvas.text((x0, y), f"Student ID: {record.student_number}", body_font)
    y += 26
    canvas.text((x0, y), record.degree, body_font)
    y += 40

    columns = [
        ("Year", x0, 60),
        ("Unit code", x0 + 60, 110),
        ("Unit title", x0 + 170, 480),
        ("Credit", x0 + 650, 60),
        ("Mark", x0 + 710, 60),
        ("Grade", x0 + 770, 60),
    ]
    for title, cx, _w in columns:
        canvas.text((cx, y), title, label_font)
    y += 24
    canvas.line((x0, y, PAGE_SIZE[0] - 60, y))
    y += 14

    for unit in record.units:
        canvas.text((columns[0][1], y), str(unit.year), body_font)
        canvas.text((columns[1][1], y), unit.code, body_font)
        canvas.text((columns[2][1], y), unit.title, body_font)
        canvas.text((columns[3][1], y), str(unit.credit_points), body_font)
        canvas.text((columns[4][1], y), str(unit.mark), body_font, kind="mark")
        canvas.text((columns[5][1], y), unit.grade, body_font, kind="grade")
        y += 30

    y += 20
    wam = sum(u.mark * u.credit_points for u in record.units) / max(
        sum(u.credit_points for u in record.units), 1
    )
    canvas.text((x0, y), f"Weighted average mark (WAM): {wam:.2f}", body_font)

    _signature_block(canvas, (x0, 1650), [("Ms C. Registrar", "University Secretary and Academic Registrar")])
    return image, canvas.fields
