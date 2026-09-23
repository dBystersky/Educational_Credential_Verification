"""Generates synthetic authentic/tampered credential document pairs for training.

Run inside the API container with the ML extras installed:

    docker compose exec api python -m app.pipeline.modules.ela.synthetic.generate \\
        --out-dir /data/casia2 --count 3000

Writes into <out-dir>/Au and <out-dir>/Tp using a "synth_" filename prefix,
so it's safe to point this at the same folder as a real CASIA 2.0 download -
the two sets just sit side by side and train.py reads whatever's in Au/ and
Tp/ regardless of where it came from.
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from app.pipeline.modules.ela.synthetic.data import random_document
from app.pipeline.modules.ela.synthetic.render import (
    render_certificate,
    render_info_panel,
    render_transcript,
)
from app.pipeline.modules.ela.synthetic.tamper import first_generation, tamper

_TEMPLATES = [
    lambda record: render_certificate(record, vet=False),
    lambda record: render_certificate(record, vet=True),
    lambda record: render_info_panel(record),
    lambda record: render_transcript(record),
]

# Varying the JPEG quality per sample, rather than fixing it, keeps the model
# from overfitting to one specific compression setting.
_FIRST_QUALITY_RANGE = (85, 95)
_SECOND_QUALITY_RANGE = (55, 80)


def generate(out_dir: Path, count: int, seed: int, prefix: str) -> None:
    au_dir = out_dir / "Au"
    tp_dir = out_dir / "Tp"
    au_dir.mkdir(parents=True, exist_ok=True)
    tp_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)

    for i in range(count):
        record = random_document(rng)
        template = rng.choice(_TEMPLATES)
        image, fields = template(record)

        base_image, au_bytes = first_generation(image, quality=rng.randint(*_FIRST_QUALITY_RANGE))
        (au_dir / f"{prefix}_{i:05d}.jpg").write_bytes(au_bytes)

        tp_bytes, _target = tamper(base_image, fields, rng, quality=rng.randint(*_SECOND_QUALITY_RANGE))
        (tp_dir / f"{prefix}_{i:05d}.jpg").write_bytes(tp_bytes)

        if (i + 1) % 100 == 0:
            print(f"generated {i + 1}/{count} pairs")

    print(f"done - wrote {count} pairs to {au_dir} and {tp_dir}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, help="root containing Au/ and Tp/ (created if missing)")
    parser.add_argument("--count", type=int, default=3000, help="number of Au/Tp pairs to generate")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--prefix", default="synth", help="filename prefix, to avoid clashing with real data")
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    generate(Path(args.out_dir), args.count, args.seed, args.prefix)


if __name__ == "__main__":
    main()
