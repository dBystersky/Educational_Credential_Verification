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

from pathlib import Path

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


def _images(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in _IMAGE_SUFFIXES)
