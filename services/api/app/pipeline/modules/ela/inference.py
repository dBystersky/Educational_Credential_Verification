"""Runs the trained ELA + CNN over a document's rasterised pages.

Requires the ML extras (torch, torchvision, scikit-image).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from skimage import measure
from skimage.transform import resize as sk_resize
from torchvision import transforms

from app.pipeline.modules.ela.cnn import ElaCNN
from app.pipeline.modules.ela.ela_map import compute_ela_map

_IMAGENET_MEAN = [0.485, 0.456, 0.406]
_IMAGENET_STD = [0.229, 0.224, 0.225]

# Drop single-pixel CAM speckle rather than reporting it as a "suspect region".
MIN_REGION_AREA_PX = 64

# Patch-mode checkpoints (trained on 224px crops, see DocTamperPatchDataset)
# score a page by sliding windows over its full-resolution ELA map. The page
# score is the mean of its PATCH_TOP_K most suspicious windows: the single
# worst window of ~300 is mostly noise on a clean page, while a real edit
# lights up several overlapping windows. Fixed here, before any evaluation.
PATCH_TOP_K = 3
PATCH_OVERLAP = 0.5
_PATCH_BATCH = 128


@dataclass
class PageVerdict:
    page: int
    tamper_probability: float
    # (x0, y0, x1, y1, mean_cam_score), in the page image's own pixel space.
    regions: list[tuple[float, float, float, float, float]]


class ElaEngine:
    """Loads a trained checkpoint once and serves inference for every request."""

    def __init__(self, weights_path: Path, device: str = "cpu", input_size: int = 224) -> None:
        self.device = torch.device(device)
        self.model = ElaCNN(pretrained_backbone=False)

        # weights_only=True: a checkpoint is untrusted input from disk, and this
        # restricts unpickling to tensors/plain containers, not arbitrary objects.
        checkpoint = torch.load(weights_path, map_location=self.device, weights_only=True)
        self.model.load_state_dict(checkpoint.get("model_state", checkpoint))
        self.model.to(self.device)
        self.model.eval()
        self.mode = checkpoint.get("mode", "image")
        self.window = int(checkpoint.get("input_size", input_size))

        # Grad-CAM mutates shared state on `self.model` (hook-captured
        # activations/gradients) across a forward+backward pair - serialise
        # concurrent requests rather than let them corrupt each other's CAM.
        self._lock = threading.Lock()
        self._to_tensor = transforms.Compose(
            [transforms.ToTensor(), transforms.Normalize(_IMAGENET_MEAN, _IMAGENET_STD)]
        )
        self._transform = transforms.Compose([transforms.Resize((input_size, input_size)), self._to_tensor])

    def analyse_page(
        self, page: int, image: Image.Image, quality: int, cam_threshold: float
    ) -> PageVerdict:
        ela = compute_ela_map(image, quality=quality)
        if self.mode == "patch":
            return self._analyse_patches(page, ela, cam_threshold)
        tensor = self._transform(ela).unsqueeze(0).to(self.device)

        with self._lock:
            probabilities, cams = self.model.grad_cam(tensor)

        tamper_probability = float(probabilities[0].item())
        cam = cams[0].cpu().numpy()
        regions = _extract_regions(cam, cam_threshold, image.size)
        return PageVerdict(page=page, tamper_probability=tamper_probability, regions=regions)


    def _analyse_patches(self, page: int, ela: Image.Image, cam_threshold: float) -> PageVerdict:
        window = self.window
        if ela.width < window or ela.height < window:  # tiny embedded image: pad with "no error" (black)
            padded = Image.new("RGB", (max(ela.width, window), max(ela.height, window)))
            padded.paste(ela, (0, 0))
            ela = padded
        stride = max(1, int(window * (1 - PATCH_OVERLAP)))
        origins = [
            (x, y)
            for y in _tile_origins(ela.height, window, stride)
            for x in _tile_origins(ela.width, window, stride)
        ]

        probabilities: list[float] = []
        with self._lock:
            with torch.no_grad():
                for start in range(0, len(origins), _PATCH_BATCH):
                    chunk = origins[start : start + _PATCH_BATCH]
                    batch = torch.stack(
                        [self._to_tensor(ela.crop((x, y, x + window, y + window))) for x, y in chunk]
                    ).to(self.device)
                    probabilities += torch.sigmoid(self.model(batch)).squeeze(-1).tolist()

            order = sorted(range(len(origins)), key=lambda i: probabilities[i], reverse=True)
            top = order[:PATCH_TOP_K]
            best_x, best_y = origins[top[0]]
            crop = ela.crop((best_x, best_y, best_x + window, best_y + window))
            _p, cams = self.model.grad_cam(self._to_tensor(crop).unsqueeze(0).to(self.device))

        cam = cams[0].cpu().numpy()
        regions = [
            (best_x + x0, best_y + y0, best_x + x1, best_y + y1, score)
            for x0, y0, x1, y1, score in _extract_regions(cam, cam_threshold, (window, window))
        ]
        tamper_probability = sum(probabilities[i] for i in top) / len(top)
        return PageVerdict(page=page, tamper_probability=tamper_probability, regions=regions)


def _tile_origins(total: int, window: int, stride: int) -> list[int]:
    """Window start positions covering [0, total), the last one clamped to fit exactly."""
    if total <= window:
        return [0]
    origins = list(range(0, total - window + 1, stride))
    if origins[-1] != total - window:
        origins.append(total - window)
    return origins


def _extract_regions(
    cam: np.ndarray, threshold: float, size: tuple[int, int]
) -> list[tuple[float, float, float, float, float]]:
    width, height = size
    upscaled = sk_resize(cam, (height, width), order=1, preserve_range=True, anti_aliasing=True)

    mask = upscaled >= threshold
    if not mask.any():
        return []

    labeled = measure.label(mask)
    regions: list[tuple[float, float, float, float, float]] = []
    for region in measure.regionprops(labeled, intensity_image=upscaled):
        if region.area < MIN_REGION_AREA_PX:
            continue
        y0, x0, y1, x1 = region.bbox
        regions.append((float(x0), float(y0), float(x1), float(y1), float(region.intensity_mean)))
    return regions
