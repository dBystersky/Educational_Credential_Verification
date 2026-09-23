"""Synthetic authentic/tampered credential document generation (Module 3 training data).

ML-gated only because render.py needs Pillow's truetype font loading, which
is present in the base image too - but this lives alongside the other ELA
tests and the project's real usage is always inside the ML-extras image.
"""

import random

from PIL import Image

from app.pipeline.modules.ela.synthetic.data import grade_for, random_document
from app.pipeline.modules.ela.synthetic.render import (
    render_certificate,
    render_info_panel,
    render_transcript,
)
from app.pipeline.modules.ela.synthetic.tamper import first_generation, tamper


def test_grade_for_bands_marks_correctly():
    assert grade_for(95) == "HD"
    assert grade_for(80) == "HD"
    assert grade_for(79) == "D"
    assert grade_for(63) == "CR"
    assert grade_for(50) == "P"
    assert grade_for(20) == "N"


def test_random_document_is_internally_consistent():
    record = random_document(random.Random(7))
    assert record.full_name == f"{record.given_names} {record.family_name}"
    assert len(record.units) >= 6
    for unit in record.units:
        assert unit.grade == grade_for(unit.mark)


def test_each_template_renders_a_page_sized_image_with_editable_fields():
    record = random_document(random.Random(1))
    for renderer in (
        lambda r: render_certificate(r, vet=False),
        lambda r: render_certificate(r, vet=True),
        render_info_panel,
        render_transcript,
    ):
        image, fields = renderer(record)
        assert isinstance(image, Image.Image)
        assert image.size == (1240, 1754)
        assert len(fields) > 0
        for field in fields:
            x0, y0, x1, y1 = field.bbox
            assert 0 <= x0 < x1 <= image.width
            assert 0 <= y0 < y1 <= image.height


def test_transcript_tamper_edits_exactly_one_mark_or_grade_cell():
    record = random_document(random.Random(3))
    image, fields = render_transcript(record)
    base_image, au_bytes = first_generation(image, quality=90)

    tp_bytes, target = tamper(base_image, fields, random.Random(9), quality=70)

    assert target.kind in ("mark", "grade")
    # Genuinely different bytes (an edit happened), and both are valid JPEGs.
    assert tp_bytes != au_bytes
    from io import BytesIO

    Image.open(BytesIO(au_bytes)).verify()
    Image.open(BytesIO(tp_bytes)).verify()


def test_tamper_falls_back_to_any_field_when_no_mark_or_grade_exists():
    record = random_document(random.Random(4))
    image, fields = render_certificate(record, vet=False)
    assert not any(f.kind in ("mark", "grade") for f in fields)

    base_image, _au_bytes = first_generation(image, quality=90)
    _tp_bytes, target = tamper(base_image, fields, random.Random(2), quality=70)

    assert target.kind in ("name", "degree", "date")
