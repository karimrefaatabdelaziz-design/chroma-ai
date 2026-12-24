"""Create a deterministic, label-independent development/holdout split by SHA-256."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def split_images(image_lock: dict, *, holdout_count: int = 13, seed: str = "chroma-imai-cid-icc-v1") -> dict:
    files = image_lock.get("files", [])
    images = [item for item in files if item.get("kind") == "image-or-raw"]
    if len(images) != 43:
        raise ValueError(f"expected 43 locked images; got {len(images)}")
    if not 1 <= holdout_count < len(images):
        raise ValueError("holdout_count must leave both development and holdout images")
    ranked = sorted(images, key=lambda item: hashlib.sha256(f"{seed}:{item['sha256']}".encode()).hexdigest())
    holdout = ranked[:holdout_count]
    development = ranked[holdout_count:]
    def selected(items: list[dict]) -> list[dict]:
        return [{"path": item["path"], "sha256": item["sha256"]} for item in sorted(items, key=lambda x: x["path"])]
    return {"schema_version": "1.0", "dataset": "Imai CID:ICC", "dataset_doi": "https://doi.org/10.18710/K7ZFM5",
            "method": "label-independent SHA-256 ranking of seed plus file hash; fixed before detector tuning",
            "seed": seed, "development_count": len(development), "holdout_count": len(holdout),
            "development": selected(development), "holdout": selected(holdout),
            "policy": "Do not alter this split after examining manual labels or detector results. Tune only on development; report held-out once after protocol freeze."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image_lock", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--holdout-count", type=int, default=13)
    parser.add_argument("--seed", default="chroma-imai-cid-icc-v1")
    args = parser.parse_args()
    result = split_images(json.loads(args.image_lock.read_text(encoding="utf-8")), holdout_count=args.holdout_count, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("development_count", "holdout_count", "seed")}, indent=2))


if __name__ == "__main__":
    main()
