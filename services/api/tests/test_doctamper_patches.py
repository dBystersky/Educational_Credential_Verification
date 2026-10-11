"""DocTamper patch-level training data and patch-mode (sliding-window) inference.

ML-gated like the other Module 3 tests: skipped unless torch & co. are installed.
"""

import random

import numpy as np
import pytest
from PIL import Image

pytest.importorskip("torch")
pytest.importorskip("torchvision")
pytest.importorskip("skimage")

import torch  # noqa: E402

from app.pipeline.modules.ela.cnn import ElaCNN  # noqa: E402
from app.pipeline.modules.ela.dataset import DocTamperPatchDataset  # noqa: E402
from app.pipeline.modules.ela.inference import ElaEngine, _tile_origins  # noqa: E402


def _fake_split(root, count=6):
    """DocTamper layout: <split>/images/*.jpg + <split>/masks/*.png (255 = tampered)."""
    (root / "images").mkdir(parents=True)
    (root / "masks").mkdir()
    rng = np.random.default_rng(0)
    for i in range(count):
        pixels = rng.integers(0, 256, (512, 512, 3), dtype=np.uint8)
        Image.fromarray(pixels).save(root / "images" / f"img{i}.jpg", quality=80)
        mask = np.zeros((512, 512), dtype=np.uint8)
        mask[100:140, 300:360] = 255  # one small edit
        Image.fromarray(mask).save(root / "masks" / f"img{i}.png")
    return root


def test_positive_patches_cover_the_edit_and_negative_patches_never_touch_it(tmp_path):
    split = _fake_split(tmp_path / "split")
    ds = DocTamperPatchDataset(split, deterministic=True)

    for index in range(len(ds)):
        rng = random.Random(ds.seed * 1_000_003 + index)
        mask = ds._mask(ds.names[index])
        if index % 2 == 0:
            x0, y0 = ds._positive_window(mask, rng)
            assert mask[y0 : y0 + 224, x0 : x0 + 224].sum() >= ds.MIN_TAMPERED_PX
        else:
            x0, y0 = ds._negative_window(mask, rng)
            m = ds.NEGATIVE_MARGIN
            grown = mask[max(y0 - m, 0) : y0 + 224 + m, max(x0 - m, 0) : x0 + 224 + m]
            assert not grown.any()


def test_validation_mode_is_balanced_and_repeatable(tmp_path):
    ds = DocTamperPatchDataset(_fake_split(tmp_path / "split"), deterministic=True)

    first = [ds[i] for i in range(len(ds))]
    again = [ds[i] for i in range(len(ds))]

    assert [y.item() for _, y in first] == [1.0, 0.0, 1.0, 0.0, 1.0, 0.0]
    for (a, _), (b, _) in zip(first, again, strict=True):
        assert torch.equal(a, b)
    assert first[0][0].shape == (3, 224, 224)


def test_tile_origins_cover_the_span_and_clamp_the_last_window():
    assert _tile_origins(100, 224, 112) == [0]
    origins = _tile_origins(1000, 224, 112)
    assert origins[0] == 0 and origins[-1] == 1000 - 224
    assert origins == sorted(set(origins))


def test_patch_mode_engine_scores_a_large_page_with_in_bounds_regions(tmp_path):
    checkpoint = tmp_path / "patch.pt"
    torch.save(
        {"model_state": ElaCNN(pretrained_backbone=False).state_dict(), "mode": "patch", "input_size": 224},
        checkpoint,
    )
    engine = ElaEngine(checkpoint, device="cpu")
    assert engine.mode == "patch"

    page = Image.new("RGB", (900, 650), (120, 130, 140))
    verdict = engine.analyse_page(page=1, image=page, quality=90, cam_threshold=0.0)

    assert 0.0 <= verdict.tamper_probability <= 1.0
    for x0, y0, x1, y1, _score in verdict.regions:
        assert 0 <= x0 <= x1 <= page.width and 0 <= y0 <= y1 <= page.height

    small = engine.analyse_page(page=1, image=Image.new("RGB", (100, 80), (200, 200, 200)), quality=90, cam_threshold=0.0)
    assert 0.0 <= small.tamper_probability <= 1.0
