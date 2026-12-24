"""Build a local, offline contact sheet and manual-review JSON template."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
from pathlib import Path
from urllib.parse import quote

from PIL import Image


SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def build(image_dir: Path, overlay_dir: Path, output_dir: Path, expected_count: int = 43) -> dict:
    files = sorted(path for path in image_dir.rglob("*") if path.is_file() and path.suffix.lower() in SUFFIXES)
    if len(files) != expected_count:
        raise ValueError(f"expected {expected_count} images; found {len(files)}")
    output_dir.mkdir(parents=True, exist_ok=True)
    records = []
    cards = []
    for index, path in enumerate(files, start=1):
        relative = path.relative_to(image_dir).as_posix()
        with Image.open(path) as image:
            size = [image.width, image.height]
        overlay_name = f"{path.stem}_detected.jpg"
        overlay = overlay_dir / overlay_name
        item = {"image_id": f"imai-{index:02d}", "path": relative, "sha256": digest(path),
                "dimensions": size, "status": "pending", "corners_xy": None,
                "corner_order": "patch_1_tl, patch_6_tr, patch_24_br, patch_19_bl after selected orientation",
                "orientation": None, "verified_patch_ids": [], "annotation_uncertainty_px": None,
                "reviewer": None, "review_note": None}
        records.append(item)
        src = quote(Path(os.path.relpath(image_dir / relative, output_dir)).as_posix())
        auto = quote(Path(os.path.relpath(overlay, output_dir)).as_posix()) if overlay.exists() else None
        auto_html = (f'<details><summary>Reveal automatic overlay after manual review</summary><img src="{auto}" alt="Detector overlay for {html.escape(relative)}"></details>'
                     if auto else '<div class="missing">No detector overlay: no candidate returned</div>')
        cards.append(f'<article id="{item["image_id"]}"><h2>{item["image_id"]}: {html.escape(relative)}</h2>'
                     f'<p>{size[0]} × {size[1]} · SHA-256 <code>{item["sha256"]}</code></p>'
                     f'<div class="pair"><figure><figcaption>Original — annotation source</figcaption><img src="{src}" alt="Original {html.escape(relative)}"></figure>'
                     f'<figure><figcaption>Automatic output — comparison only</figcaption>{auto_html}</figure></div></article>')
    template = {"schema_version": "1.0", "dataset": "Imai CID:ICC", "dataset_doi": "https://doi.org/10.18710/K7ZFM5",
                "annotation_protocol": "Pending human annotation. Detector output is never copied into manual corner labels.",
                "images": records}
    (output_dir / "manual-annotations-template.json").write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    page = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Imai CID:ICC contact sheet</title>
<style>body{font:15px system-ui;margin:20px;background:#181818;color:#eee}article{padding:18px 0;border-bottom:1px solid #555}h1{position:sticky;top:0;background:#181818;padding:12px}h2{font-size:18px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}figure{margin:0}figcaption{padding:8px;background:#333}img{display:block;width:100%;height:360px;object-fit:contain;background:#222}.missing{height:360px;background:#252525;display:grid;place-items:center}.pair img{cursor:zoom-in}code{font-size:11px;overflow-wrap:anywhere}</style>
<h1>Imai CID:ICC — 43 real photographs. Original and detector output are displayed separately.</h1>
<p>Use originals for manual annotation. Green/cyan marks and numbered labels are automatic output, never ground truth.</p>
""" + "\n".join(cards) + "</html>\n"
    (output_dir / "contact-sheet.html").write_text(page, encoding="utf-8")
    return {"image_count": len(records), "pending_count": len(records), "contact_sheet": str(output_dir / "contact-sheet.html"),
            "annotation_template": str(output_dir / "manual-annotations-template.json"),
            "detector_overlay_count": sum((overlay_dir / f"{p.stem}_detected.jpg").exists() for p in files)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image_dir", type=Path)
    parser.add_argument("overlay_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--expected-count", type=int, default=43)
    args = parser.parse_args()
    print(json.dumps(build(args.image_dir, args.overlay_dir, args.output_dir, args.expected_count), indent=2))


if __name__ == "__main__":
    main()
