"""EfficientNet-B0 binary tamper classifier over an ELA map, with Grad-CAM.

Trained on CASIA 2.0 (see dataset.py / train.py). The backbone outputs a
single logit; sigmoid(logit) is P(tampered). The pipeline layer inverts this
to the authenticity convention at the ModuleResult boundary - see
app/pipeline/modules/image_forensics.py.

Requires the ML extras (torch, torchvision) - see requirements-ml.txt.
"""

from __future__ import annotations

import torch
from torch import nn
from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0


class ElaCNN(nn.Module):
    def __init__(self, pretrained_backbone: bool = True) -> None:
        super().__init__()
        weights = EfficientNet_B0_Weights.IMAGENET1K_V1 if pretrained_backbone else None
        self.backbone = efficientnet_b0(weights=weights)

        in_features = self.backbone.classifier[1].in_features
        self.backbone.classifier = nn.Sequential(
            nn.Dropout(0.3),
            nn.Linear(in_features, 1),
        )

        # Populated by hooks on the last conv block, for Grad-CAM.
        self._activations: torch.Tensor | None = None
        self._gradients: torch.Tensor | None = None
        target_layer = self.backbone.features[-1]
        target_layer.register_forward_hook(self._save_activations)
        target_layer.register_full_backward_hook(self._save_gradients)

    def _save_activations(self, module, inputs, output) -> None:
        self._activations = output

    def _save_gradients(self, module, grad_input, grad_output) -> None:
        self._gradients = grad_output[0]

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.backbone(x)

    def grad_cam(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """One forward+backward pass -> (P(tampered) per item, CAM per item in [0, 1]).

        Not usable under `torch.no_grad()` - the backward pass is how the CAM
        weights are obtained, not just training.
        """
        self.zero_grad(set_to_none=True)
        logits = self(x)
        probabilities = torch.sigmoid(logits).squeeze(-1)

        logits.sum().backward()
        assert self._activations is not None and self._gradients is not None

        weights = self._gradients.mean(dim=(2, 3), keepdim=True)
        cam = torch.relu((weights * self._activations).sum(dim=1))
        cam = cam - cam.amin(dim=(1, 2), keepdim=True)
        cam = cam / cam.amax(dim=(1, 2), keepdim=True).clamp_min(1e-6)

        return probabilities.detach(), cam.detach()
