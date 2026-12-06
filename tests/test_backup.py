import json
import sqlite3

from ainus.backup import backup_sqlite


def test_sqlite_backup_is_consistent_and_has_checksum_manifest(tmp_path):
    source = tmp_path / "source.sqlite3"
    connection = sqlite3.connect(source)
    connection.execute("CREATE TABLE sample (value TEXT NOT NULL)")
    connection.execute("INSERT INTO sample(value) VALUES ('durable')")
    connection.commit()
    connection.close()

    result = backup_sqlite(source, tmp_path / "backups", keep=2)
    backup_path = tmp_path / "backups" / result["backup"]
    manifest = json.loads(backup_path.with_suffix(".json").read_text())

    assert result["integrity_check"] == "ok"
    assert manifest["sha256"] == result["sha256"]
    copied = sqlite3.connect(backup_path)
    assert copied.execute("SELECT value FROM sample").fetchone()[0] == "durable"
    copied.close()
