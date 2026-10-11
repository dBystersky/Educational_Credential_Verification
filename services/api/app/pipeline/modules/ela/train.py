"""Train the ELA + CNN tamper classifier on CASIA 2.0.

Run inside the API container with the ML extras installed (API_INSTALL_ML=true
in .env, then `.\\dev.ps1 rebuild`):

    docker compose exec api python -m app.pipeline.modules.ela.train \\
        --data-dir /data/casia2 --epochs 12

Expects the standard CASIA 2.0 release layout: <data-dir>/Au/*, <data-dir>/Tp/*.
The dataset itself is not part of this repo - download it separately and mount
or copy it into the container at --data-dir.

Writes:
  - the checkpoint to --out (default: weights/ela_cnn.pt next to this file)
  - a model card (JSON) to --model-card with accuracy/precision/recall/F1 on a
    held-out split, per this module's "done when" criterion.
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader, random_split

from app.pipeline.modules.ela.cnn import ElaCNN
from app.pipeline.modules.ela.dataset import CasiaElaDataset, DocTamperPatchDataset

DEFAULT_WEIGHTS_PATH = Path(__file__).resolve().parent / "weights" / "ela_cnn.pt"
DEFAULT_MODEL_CARD_PATH = Path(__file__).resolve().parent / "weights" / "model_card.json"
MODEL_VERSION = "ela-cnn-0.1.0"


@dataclass
class Metrics:
    accuracy: float
    precision: float
    recall: float
    f1: float
    n: int


def _split(dataset: CasiaElaDataset, val_fraction: float, seed: int):
    n_val = max(1, int(len(dataset) * val_fraction))
    n_train = len(dataset) - n_val
    generator = torch.Generator().manual_seed(seed)
    return random_split(dataset, [n_train, n_val], generator=generator)


@torch.no_grad()
def evaluate(model: ElaCNN, loader: DataLoader, device: torch.device) -> Metrics:
    model.eval()
    tp = fp = tn = fn = 0
    for images, labels in loader:
        images, labels = images.to(device), labels.to(device)
        preds = (torch.sigmoid(model(images)) >= 0.5).float()
        tp += int(((preds == 1) & (labels == 1)).sum().item())
        fp += int(((preds == 1) & (labels == 0)).sum().item())
        tn += int(((preds == 0) & (labels == 0)).sum().item())
        fn += int(((preds == 0) & (labels == 1)).sum().item())

    n = tp + fp + tn + fn
    accuracy = (tp + tn) / n if n else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return Metrics(accuracy=accuracy, precision=precision, recall=recall, f1=f1, n=n)


def train(args: argparse.Namespace) -> None:
    device = torch.device(args.device)
    if args.dataset == "doctamper":
        root = Path(args.data_dir)
        train_set = DocTamperPatchDataset(
            root / "DocTamper Training", args.jpeg_quality, args.input_size, limit=args.train_limit, seed=args.seed
        )
        val_set = DocTamperPatchDataset(
            root / "DocTamper Testing", args.jpeg_quality, args.input_size,
            limit=args.val_limit, deterministic=True, seed=args.seed,
        )
        dataset_info = {"name": "DocTamper (patch level)", "root": str(root)}
        mode = "patch"
    else:
        dataset = CasiaElaDataset(args.data_dir, quality=args.jpeg_quality, input_size=args.input_size)
        train_set, val_set = _split(dataset, args.val_fraction, args.seed)
        dataset_info = {"name": "CASIA 2.0 (whole image)", "root": str(args.data_dir), "n_total": len(dataset)}
        mode = "image"

    train_loader = DataLoader(
        train_set, batch_size=args.batch_size, shuffle=True, num_workers=args.workers
    )
    val_loader = DataLoader(val_set, batch_size=args.batch_size, num_workers=args.workers)

    model = ElaCNN(pretrained_backbone=not args.no_pretrained).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)
    criterion = nn.BCEWithLogitsLoss()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    best_metrics: Metrics | None = None
    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = 0.0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad()
            loss = criterion(model(images), labels)
            loss.backward()
            optimizer.step()
            running_loss += loss.item() * images.size(0)

        metrics = evaluate(model, val_loader, device)
        print(
            f"epoch {epoch}/{args.epochs}  "
            f"train_loss={running_loss / len(train_set):.4f}  "
            f"val_accuracy={metrics.accuracy:.4f}  val_f1={metrics.f1:.4f}"
        )

        if best_metrics is None or metrics.accuracy > best_metrics.accuracy:
            best_metrics = metrics
            torch.save(
                {
                    "model_state": model.state_dict(),
                    "model_version": MODEL_VERSION,
                    "input_size": args.input_size,
                    "jpeg_quality": args.jpeg_quality,
                    "mode": mode,
                },
                out_path,
            )

    assert best_metrics is not None
    card = {
        "model_version": MODEL_VERSION,
        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "dataset": {**dataset_info, "n_train": len(train_set), "n_held_out": len(val_set)},
        "mode": mode,
        "hyperparameters": {
            "epochs": args.epochs,
            "batch_size": args.batch_size,
            "lr": args.lr,
            "jpeg_quality": args.jpeg_quality,
            "input_size": args.input_size,
            "seed": args.seed,
            "pretrained_backbone": not args.no_pretrained,
        },
        "held_out_metrics": asdict(best_metrics),
    }
    Path(args.model_card).parent.mkdir(parents=True, exist_ok=True)
    Path(args.model_card).write_text(json.dumps(card, indent=2))

    print(f"Best held-out accuracy: {best_metrics.accuracy:.4f}")
    print(f"Checkpoint  -> {out_path}")
    print(f"Model card  -> {args.model_card}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True, help="CASIA 2.0 root (Au/ + Tp/), or the DocTamper archive root")
    parser.add_argument("--dataset", choices=["casia", "doctamper"], default="casia")
    parser.add_argument("--train-limit", type=int, default=None, help="doctamper: use only this many training images")
    parser.add_argument("--val-limit", type=int, default=4000, help="doctamper: validation images from the Testing split")
    parser.add_argument("--out", default=str(DEFAULT_WEIGHTS_PATH))
    parser.add_argument("--model-card", default=str(DEFAULT_MODEL_CARD_PATH))
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--jpeg-quality", type=int, default=90)
    parser.add_argument("--input-size", type=int, default=224)
    parser.add_argument("--val-fraction", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument(
        "--no-pretrained",
        action="store_true",
        help="Train the EfficientNet backbone from scratch instead of fine-tuning ImageNet weights.",
    )
    return parser.parse_args(argv)


def main() -> None:
    train(parse_args())


if __name__ == "__main__":
    main()
