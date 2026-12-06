from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from ainus import auth
from ainus.knowledge_graph import GraphEdgeInput, KnowledgeGraphStore
from ainus.resource_access import require_entity_access


def test_learner_can_access_only_own_record(monkeypatch, tmp_path):
    monkeypatch.setattr(auth, "settings", SimpleNamespace(environment="production"))
    token = auth.current_identity.set(auth.VerifiedIdentity(
        subject="learner-1", organization_id="org-a", roles=("learner_self",)
    ))
    try:
        require_entity_access("org-a", "learner", "learner-1",
                              database_path=str(tmp_path / "db.sqlite3"))
        with pytest.raises(HTTPException) as error:
            require_entity_access("org-a", "learner", "learner-2",
                                  database_path=str(tmp_path / "db.sqlite3"))
        assert error.value.status_code == 403
    finally:
        auth.current_identity.reset(token)


def test_guardian_requires_explicit_tenant_scoped_relationship(monkeypatch, tmp_path):
    monkeypatch.setattr(auth, "settings", SimpleNamespace(environment="production"))
    database = tmp_path / "db.sqlite3"
    graph = KnowledgeGraphStore(database)
    graph.add_edge(GraphEdgeInput(
        organization_id="org-a", source_type="individual", source_id="guardian-1",
        relation="guardian_of", target_type="learner", target_id="learner-1",
    ))
    token = auth.current_identity.set(auth.VerifiedIdentity(
        subject="guardian-1", organization_id="org-a", roles=("guardian",)
    ))
    try:
        require_entity_access("org-a", "learner", "learner-1",
                              database_path=str(database))
        with pytest.raises(HTTPException) as error:
            require_entity_access("org-a", "learner", "learner-2",
                                  database_path=str(database))
        assert error.value.status_code == 403
        with pytest.raises(HTTPException) as tenant_error:
            require_entity_access("org-b", "learner", "learner-1",
                                  database_path=str(database))
        assert tenant_error.value.status_code == 403
    finally:
        auth.current_identity.reset(token)


def test_org_admin_can_access_records_in_own_tenant_only(monkeypatch, tmp_path):
    monkeypatch.setattr(auth, "settings", SimpleNamespace(environment="production"))
    token = auth.current_identity.set(auth.VerifiedIdentity(
        subject="admin-1", organization_id="org-a", roles=("org_admin",)
    ))
    try:
        require_entity_access("org-a", "asset", "asset-1",
                              database_path=str(tmp_path / "db.sqlite3"))
        with pytest.raises(HTTPException):
            require_entity_access("org-b", "asset", "asset-1",
                                  database_path=str(tmp_path / "db.sqlite3"))
    finally:
        auth.current_identity.reset(token)
