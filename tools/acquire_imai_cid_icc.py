"""Acquire the CC0 Imai CID:ICC archive into ignored local storage.

No dataset image payload is written into the Git repository's tracked files.
The live Dataverse record, license, archive size, and MD5 are checked first.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import urllib.request
import zipfile


PERSISTENT_ID = "doi:10.18710/K7ZFM5"
METADATA_URL = "https://dataverse.no/api/datasets/:persistentId/?persistentId=doi:10.18710/K7ZFM5"
DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "datasets" / "acquired" / "imai-cid-icc"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inspect_metadata(document: dict) -> tuple[dict, dict]:
    data = document.get("data", {})
    version = data.get("latestVersion", {})
    license_info = version.get("license", {})
    if license_info.get("rightsIdentifier") != "CC0-1.0":
        raise ValueError(f"Dataverse license is not CC0-1.0: {license_info.get('rightsIdentifier')!r}")
    files = version.get("files", [])
    file_entry = next((item for item in files
                       if item.get("dataFile", {}).get("filename") == "ImaiCCDataset.zip"), None)
    archive = file_entry.get("dataFile", {}) if file_entry else None
    if archive is None or file_entry.get("restricted"):
        raise ValueError("official Imai archive is absent or restricted")
    if not archive.get("filesize") or not archive.get("md5") or not archive.get("id"):
        raise ValueError("Dataverse archive metadata is incomplete")
    return license_info, archive


def safe_extract(archive_path: Path, target: Path) -> None:
    root = target.resolve()
    with zipfile.ZipFile(archive_path) as bundle:
        for member in bundle.infolist():
            name = PurePosixPath(member.filename)
            if name.is_absolute() or ".." in name.parts:
                raise ValueError(f"unsafe archive member path: {member.filename}")
            destination = (root / Path(*name.parts)).resolve()
            if destination != root and root not in destination.parents:
                raise ValueError(f"archive member escapes target: {member.filename}")
        bundle.extractall(root)


def acquire(root: Path) -> dict:
    request = urllib.request.Request(METADATA_URL, headers={"User-Agent": "CHROMA-AI dataset acquisition"})
    with urllib.request.urlopen(request, timeout=60) as response:
        document = json.load(response)
    license_info, record = inspect_metadata(document)
    root.mkdir(parents=True, exist_ok=True)
    archive_path = root / record["filename"]
    if archive_path.exists() and (archive_path.stat().st_size != record["filesize"] or md5(archive_path) != record["md5"]):
        raise ValueError("existing archive does not match the current Dataverse file; move it aside before retrying")
    if not archive_path.exists():
        url = f"https://dataverse.no/api/access/datafile/{record['id']}"
        request = urllib.request.Request(url, headers={"User-Agent": "CHROMA-AI dataset acquisition"})
        temporary = archive_path.with_suffix(archive_path.suffix + ".part")
        try:
            with urllib.request.urlopen(request, timeout=120) as response, temporary.open("wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
            if temporary.stat().st_size != record["filesize"] or md5(temporary) != record["md5"]:
                raise ValueError("downloaded archive size or MD5 does not match the Dataverse record")
            temporary.replace(archive_path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
    image_dir = root / "SampleScenesWithColorChecker"
    if not image_dir.exists():
        safe_extract(archive_path, root)
    images = sorted(p for p in image_dir.rglob("*") if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg"})
    if len(images) != 43:
        raise ValueError(f"expected 43 JPEG images after extraction; found {len(images)}")
    lock = {"dataset_doi": "https://doi.org/10.18710/K7ZFM5", "license": license_info,
            "archive_filename": record["filename"], "archive_bytes": archive_path.stat().st_size,
            "archive_md5": md5(archive_path), "archive_sha256": sha256(archive_path),
            "image_directory": image_dir.name, "image_count": len(images),
            "reuse_note": "CC0-1.0 identified in live Dataverse record; this local lock does not change dataset provenance."}
    (root / "archive-lock.json").write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return lock


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="ignored local acquisition directory")
    args = parser.parse_args()
    print(json.dumps(acquire(args.root), indent=2))


if __name__ == "__main__":
    main()
