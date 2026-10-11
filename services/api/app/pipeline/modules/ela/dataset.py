"""CASIA 2.0 dataset of authentic/tampered images, yielding ELA maps.

Expects the standard release layout:

    <root>/Au/*      authentic
    <root>/Tp/*      tampered (splicing + copy-move)

Label convention here is the natural one for training - 1 = tampered - and is
inverted to the pipeline's authenticity convention only at the ModuleResult
boundary in app/pipeline/modules/image_forensics.py.

Requires the ML extras (torch, torchvision) - see requirements-ml.txt.
"""

from __future__ import annotations

import random
from pathlib import Path

import numpy as np
import torch
from PIL import Image, UnidentifiedImageError
from torch.utils.data import Dataset
from torchvision import transforms

from app.pipeline.modules.ela.ela_map import compute_ela_map

_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}
_IMAGENET_MEAN = [0.485, 0.456, 0.406]
_IMAGENET_STD = [0.229, 0.224, 0.225]


class CasiaElaDataset(Dataset):
    def __init__(self, root: str | Path, quality: int = 90, input_size: int = 224) -> None:
        root = Path(root)
        self.samples: list[tuple[Path, int]] = [
            *((p, 0) for p in _images(root / "Au")),
            *((p, 1) for p in _images(root / "Tp")),
        ]
        if not self.samples:
            raise FileNotFoundError(
                f"No CASIA-layout images found under {root} (expected Au/ and Tp/ subfolders)."
            )

        self.quality = quality
        self.transform = transforms.Compose(
            [
                transforms.Resize((input_size, input_size)),
                transforms.ToTensor(),
                transforms.Normalize(_IMAGENET_MEAN, _IMAGENET_STD),
            ]
        )

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, torch.Tensor]:
        path, label = self.samples[index]
        try:
            image = Image.open(path)
            image.load()
        except (UnidentifiedImageError, OSError) as exc:
            raise RuntimeError(f"could not read {path}") from exc

        ela = compute_ela_map(image, quality=self.quality)
        tensor = self.transform(ela)
        return tensor, torch.tensor([float(label)])


class DocTamperPatchDataset(Dataset):
    """Patch-level samples from DocTamper (<split>/images + <split>/masks).

    Every DocTamper image is tampered - there are no authentic images - so an
    image-level label cannot be learned from it. Instead each sample is one
    patch cut from an image's ELA map: positive if it covers tampered pixels,
    negative if it lies wholly in the untouched part of the same image (so
    both classes share one compression history and the model has to find a
    *local* inconsistency, not a whole-image tell). ELA is computed on the
    full image first so the crop keeps the JPEG 8x8 grid alignment.

    A sample's label is drawn at random (50/50) per access; with
    deterministic=True it alternates by index and the crop is seeded, so a
    validation set is identical on every pass.
    """

    MIN_TAMPERED_PX = 50  # a positive patch must really contain the edit
    NEGATIVE_MARGIN = 8  # clean patches stay this far from the mask edge

    def __init__(
        self,
        split_dir: str | Path,
        quality: int = 90,
        patch_size: int = 224,
        limit: int | None = None,
        deterministic: bool = False,
        seed: int = 0,
    ) -> None:
        split_dir = Path(split_dir)
        self.images_dir = split_dir / "images"
        self.masks_dir = split_dir / "masks"
        names = sorted(p.name for p in self.images_dir.iterdir() if p.suffix.lower() in _IMAGE_SUFFIXES)
        if not names:
            raise FileNotFoundError(f"No images under {self.images_dir}")
        if limit is not None and limit < len(names):
            names = sorted(random.Random(seed).sample(names, limit))
        self.names = names
        self.quality = quality
        self.patch = patch_size
        self.deterministic = deterministic
        self.seed = seed
        self.transform = transforms.Compose(
            [transforms.ToTensor(), transforms.Normalize(_IMAGENET_MEAN, _IMAGENET_STD)]
        )

    def __len__(self) -> int:
        return len(self.names)

    def _mask(self, name: str) -> np.ndarray:
        stem = Path(name).stem
        return np.array(Image.open(self.masks_dir / f"{stem}.png").convert("L")) > 0

    def _positive_window(self, mask: np.ndarray, rng: random.Random) -> tuple[int, int] | None:
        ys, xs = np.nonzero(mask)
        if len(ys) == 0:
            return None
        height, width = mask.shape
        need = min(self.MIN_TAMPERED_PX, len(ys))
        best = None
        for _ in range(10):
            i = rng.randrange(len(ys))
            x0 = min(max(int(xs[i]) - rng.randint(0, self.patch - 1), 0), width - self.patch)
            y0 = min(max(int(ys[i]) - rng.randint(0, self.patch - 1), 0), height - self.patch)
            best = (x0, y0)
            if mask[y0 : y0 + self.patch, x0 : x0 + self.patch].sum() >= need:
                break
        return best

    def _negative_window(self, mask: np.ndarray, rng: random.Random) -> tuple[int, int] | None:
        height, width = mask.shape
        m = self.NEGATIVE_MARGIN
        # Integral image: the tampered-pixel count in any rectangle in O(1).
        integral = np.zeros((height + 1, width + 1), dtype=np.int64)
        integral[1:, 1:] = mask.astype(np.int64).cumsum(0).cumsum(1)
        for _ in range(30):
            x0 = rng.randint(0, width - self.patch)
            y0 = rng.randint(0, height - self.patch)
            xa, xb = max(x0 - m, 0), min(x0 + self.patch + m, width)
            ya, yb = max(y0 - m, 0), min(y0 + self.patch + m, height)
            if integral[yb, xb] - integral[ya, xb] - integral[yb, xa] + integral[ya, xa] == 0:
                return x0, y0
        return None

    def __getitem__(self, index: int) -> tuple[torch.Tensor, torch.Tensor]:
        name = self.names[index]
        rng = random.Random(self.seed * 1_000_003 + index) if self.deterministic else random.Random()
        want_positive = (index % 2 == 0) if self.deterministic else rng.random() < 0.5

        image = Image.open(self.images_dir / name).convert("RGB")
        mask = self._mask(name)

        window = self._positive_window(mask, rng) if want_positive else self._negative_window(mask, rng)
        label = 1.0 if want_positive else 0.0
        if window is None:  # no clean room in a heavily tampered image: use a positive instead
            window, label = self._positive_window(mask, rng), 1.0
        x0, y0 = window

        ela = compute_ela_map(image, quality=self.quality)
        patch = ela.crop((x0, y0, x0 + self.patch, y0 + self.patch))
        return self.transform(patch), torch.tensor([label])


def _images(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in _IMAGE_SUFFIXES)
