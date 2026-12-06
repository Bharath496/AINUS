"""Export the cloud PostgreSQL replica to a verified local pg_dump archive."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .config import settings


def backup_cloud(database_url: str, output_dir: str | Path, keep: int = 14) -> dict:
    parsed = urlsplit(database_url)
    sslmode = parse_qs(parsed.query).get("sslmode", [""])[0]
    if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
        raise ValueError("AINUS_CLOUD_DATABASE_URL must be a PostgreSQL URL")
    if sslmode not in {"require", "verify-ca", "verify-full"}:
        raise ValueError("Cloud backup requires TLS (sslmode=require or stronger)")
    if "-pooler" in parsed.hostname:
        raise ValueError("Use Neon's direct (non-pooler) connection string for pg_dump")
    if keep < 1:
        raise ValueError("keep must be at least 1")
    if not shutil.which("pg_dump") or not shutil.which("pg_restore"):
        raise RuntimeError("PostgreSQL client tools pg_dump and pg_restore must be installed")

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = directory / f"ainus-cloud-{stamp}.dump"
    environment = os.environ.copy()
    environment.pop("AINUS_CLOUD_DATABASE_URL", None)
    environment.pop("AINUS_CLOUD_BACKUP_DATABASE_URL", None)
    environment.update({
        "PGHOST": parsed.hostname,
        "PGPORT": str(parsed.port or 5432),
        "PGDATABASE": unquote(parsed.path.lstrip("/")),
        "PGUSER": unquote(parsed.username or ""),
        "PGPASSWORD": unquote(parsed.password or ""),
        "PGSSLMODE": sslmode,
        "PGCONNECT_TIMEOUT": "10",
    })
    try:
        subprocess.run(
            [
                "pg_dump",
                "--format=custom",
                "--no-owner",
                "--no-privileges",
                "--file",
                str(archive),
            ],
            env=environment,
            check=True,
            capture_output=True,
            text=True,
            timeout=1800,
        )
        subprocess.run(
            ["pg_restore", "--list", str(archive)],
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except Exception:
        archive.unlink(missing_ok=True)
        raise

    digest = hashlib.sha256()
    with archive.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "backup": archive.name,
        "sha256": digest.hexdigest(),
        "format": "PostgreSQL custom archive",
        "verification": "pg_restore --list succeeded",
        "size_bytes": archive.stat().st_size,
    }
    archive.with_suffix(".json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    backups = sorted(
        directory.glob("ainus-cloud-*.dump"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    for stale in backups[keep:]:
        stale.unlink(missing_ok=True)
        stale.with_suffix(".json").unlink(missing_ok=True)
    return manifest


def main():
    parser = argparse.ArgumentParser(
        description="Create and verify a local archive of the AINUS cloud PostgreSQL database."
    )
    parser.add_argument("--output-dir", default="backups/cloud")
    parser.add_argument("--keep", type=int, default=14)
    args = parser.parse_args()
    database_url = settings.cloud_backup_database_url.strip()
    if not database_url:
        parser.error("AINUS_CLOUD_BACKUP_DATABASE_URL is not configured (use the direct, non-pooler connection string)")
    print(json.dumps(backup_cloud(database_url, args.output_dir, args.keep), indent=2))


if __name__ == "__main__":
    main()
