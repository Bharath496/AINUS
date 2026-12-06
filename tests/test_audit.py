import sqlite3

import pytest

from ainus.audit import AuditStore


def test_audit_events_are_tenant_scoped_and_append_only(tmp_path):
    store = AuditStore(tmp_path / "audit.sqlite3")
    store.record(
        action="POST", resource="/api/intelligence/assess",
        outcome="success", status_code=200, organization_id="org-a",
        actor_subject="user-a", actor_roles=("operator",),
    )
    assert len(store.list_events("org-a")) == 1
    assert store.list_events("org-b") == []

    with sqlite3.connect(tmp_path / "audit.sqlite3") as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE audit_events SET outcome='tampered'")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM audit_events")
