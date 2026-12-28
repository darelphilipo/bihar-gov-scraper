"""Package newly downloaded PDFs/documents into a dated ZIP for GitHub Releases."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def package_downloads(downloads_dir: Path, out_zip: Path, manifest_path: Path) -> int:
    files = sorted(
        p for p in downloads_dir.rglob("*") if p.is_file() and p.name != ".gitkeep"
    )
    if not files:
        print("No downloaded documents to package.")
        return 0

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    manifest_entries = []
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            arcname = f.relative_to(downloads_dir).as_posix()
            zf.write(f, arcname=arcname)
            manifest_entries.append(
                {
                    "path": arcname,
                    "size_bytes": f.stat().st_size,
                    "sha256": sha256_file(f),
                }
            )

    manifest = {
        "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "archive": out_zip.name,
        "file_count": len(manifest_entries),
        "total_bytes": sum(e["size_bytes"] for e in manifest_entries),
        "files": manifest_entries,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Packaged {len(manifest_entries)} files -> {out_zip} ({manifest['total_bytes']} bytes)")
    return len(manifest_entries)


def main() -> None:
    parser = argparse.ArgumentParser(description="Package downloaded Bihar gov PDFs for GitHub Releases")
    parser.add_argument("--downloads-dir", type=Path, default=Path("downloads"))
    parser.add_argument("--out-zip", type=Path, default=Path("tmp/bihar-gov-docs.zip"))
    parser.add_argument("--manifest", type=Path, default=Path("tmp/bihar-gov-docs-manifest.json"))
    args = parser.parse_args()
    package_downloads(args.downloads_dir, args.out_zip, args.manifest)


if __name__ == "__main__":
    main()
