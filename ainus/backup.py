"""Consistent local SQLite snapshots with integrity checks and retention."""
import argparse
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def backup_sqlite(source_path: str | Path, output_dir: str | Path, keep: int = 14) -> dict:
    source = Path(source_path)
    if not source.exists():
        raise FileNotFoundError(f"Local AINUS database does not exist: {source}")
    if keep < 1:
        raise ValueError("keep must be at least 1")
    destination_dir = Path(output_dir)
    destination_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = destination_dir / f"ainus-{stamp}.sqlite3"

    source_connection = sqlite3.connect(source, timeout=30)
    target_connection = sqlite3.connect(destination)
    try:
        source_connection.backup(target_connection)
        check = target_connection.execute("PRAGMA integrity_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError(f"SQLite backup integrity check failed: {check}")
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        target_connection.close()
        source_connection.close()

    digest_builder = hashlib.sha256()
    with destination.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest_builder.update(chunk)
    digest = digest_builder.hexdigest()
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": source.name,
        "backup": destination.name,
        "sha256": digest,
        "integrity_check": "ok",
        "size_bytes": destination.stat().st_size,
    }
    manifest_path = destination.with_suffix(".json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    backups = sorted(
        destination_dir.glob("ainus-*.sqlite3"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    for stale in backups[keep:]:
        stale.unlink(missing_ok=True)
        stale.with_suffix(".json").unlink(missing_ok=True)
    return manifest


def main():
    parser = argparse.ArgumentParser(description="Create a verified local AINUS SQLite backup.")
    parser.add_argument("--source", default=os.getenv("AINUS_DATABASE_PATH", "data/ainus.sqlite3"))
    parser.add_argument("--output-dir", default="backups/local")
    parser.add_argument("--keep", type=int, default=14)
    args = parser.parse_args()
    print(json.dumps(backup_sqlite(args.source, args.output_dir, args.keep), indent=2))


if __name__ == "__main__":
    main()
