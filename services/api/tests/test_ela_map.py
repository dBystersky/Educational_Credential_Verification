"""Pure-Pillow tests for the ELA map generator - no ML extras required."""

import io

from PIL import Image

from app.pipeline.modules.ela.ela_map import compute_ela_map


def _resave_jpeg(image: Image.Image, quality: int) -> Image.Image:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=quality)
    buffer.seek(0)
    return Image.open(buffer).convert("RGB")


def _textured_image(size: tuple[int, int]) -> Image.Image:
    """A deterministic, non-uniform image - JPEG quantisation needs texture to bite."""
    width, height = size
    pixels = [
        ((x * 3) % 256, (y * 5) % 256, (x + y) % 256) for y in range(height) for x in range(width)
    ]
    image = Image.new("RGB", size)
    image.putdata(pixels)
    return image


def test_ela_map_has_the_same_size_and_mode_as_the_input():
    image = _textured_image((64, 48))
    ela = compute_ela_map(image, quality=90)

    assert ela.size == image.size
    assert ela.mode == "RGB"
    for pixel in ela.get_flattened_data():
        assert all(0 <= channel <= 255 for channel in pixel)


def test_a_spliced_patch_with_a_different_compression_history_stands_out():
    base = _textured_image((128, 128))

    # Whole page saved once at quality 90 (the background); the patch is
    # spliced in from a source that had already gone through an extra lossy
    # resave at quality 70 - a canonical double-compression splice.
    background = _resave_jpeg(base, quality=90)
    double_compressed = _resave_jpeg(_resave_jpeg(base, quality=90), quality=70)

    box = (40, 40, 88, 88)
    composite = background.copy()
    composite.paste(double_compressed.crop(box), box)

    ela = compute_ela_map(composite, quality=90)
    ela_pixels = ela.load()

    def mean_intensity(x0: int, y0: int, x1: int, y1: int) -> float:
        total = count = 0
        for x in range(x0, x1):
            for y in range(y0, y1):
                total += sum(ela_pixels[x, y])
                count += 1
        return total / count

    patch_mean = mean_intensity(*box)
    background_mean = mean_intensity(0, 0, 40, 128)

    assert patch_mean > background_mean
