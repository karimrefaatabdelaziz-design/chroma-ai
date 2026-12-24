"""Create a hash-locked inventory for a locally acquired real-world dataset.

This utility intentionally does not download dataset payloads. Use the source
catalog and confirm terms with the dataset owner before acquiring any files.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from PIL import Image


CATALOG = Path(__file__).resolve().parents[1] / "datasets" / "catalog.json"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".cr2", ".cr3", ".dng", ".nef", ".arw", ".raf", ".raw"}


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def inspect_dataset(dataset_id: str, source_dir: Path, *, image_count: int | None = None) -> dict:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    if dataset_id not in catalog["datasets"]:
        raise ValueError(f"unknown dataset id: {dataset_id}")
    root = source_dir.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("source-dir must be a directory")
    files = []
    image_files = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(root).as_posix()
        item = {"path": relative, "bytes": path.stat().st_size, "sha256": digest(path)}
        if path.suffix.lower() in IMAGE_SUFFIXES:
            image_files += 1
            item["kind"] = "image-or-raw"
            try:
                with Image.open(path) as image:
                    item["image"] = {"width": image.width, "height": image.height, "mode": image.mode,
                                     "icc_profile_present": bool(image.info.get("icc_profile"))}
            except Exception as error:
                item["image_inspection"] = f"not decoded by Pillow: {type(error).__name__}"
        else:
            item["kind"] = "metadata-or-other"
        files.append(item)
    if image_count is not None and image_files != image_count:
        raise ValueError(f"expected {image_count} image/raw files; found {image_files}")
    record = catalog["datasets"][dataset_id]
    return {"schema_version": "1.0", "dataset_id": dataset_id, "title": record["title"],
            "source": record.get("source", record.get("record")), "citation": record["citation"],
            "license_status_at_catalog_review": record["license_status"],
            "license": record.get("license"),
            "manifest_is_not_a_license_grant": True,
            "reuse_authorized_by_this_manifest": False,
            "source_directory_label": root.name,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "file_count": len(files), "image_or_raw_file_count": image_files, "files": files,
            "warning": "Hash manifest establishes file identity, not provenance, legal permission, colorimetric traceability, or decoder correctness."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", help="dataset id from datasets/catalog.json")
    parser.add_argument("--source-dir", type=Path, help="locally acquired dataset directory")
    parser.add_argument("--image-count", type=int, help="optional exact image/raw file count check")
    parser.add_argument("--output", type=Path, help="write the JSON lock manifest here")
    args = parser.parse_args()
    if args.dataset is None:
        print(CATALOG.read_text(encoding="utf-8"))
        return
    if args.source_dir is None or args.output is None:
        parser.error("--dataset requires --source-dir and --output; the tool does not download data")
    manifest = inspect_dataset(args.dataset, args.source_dir, image_count=args.image_count)
    rendered = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"Wrote {manifest['file_count']} file hashes to {args.output}")


if __name__ == "__main__":
    main()
