"""Record-level authorization helpers for tenant-scoped intelligence resources."""
from __future__ import annotations

from fastapi import HTTPException

from .auth import require_api_access
from .knowledge_graph import KnowledgeGraphStore


def require_entity_access(
    organization_id: str,
    entity_type: str,
    entity_id: str,
    *,
    database_path: str,
    allow_roles: tuple[str, ...] = (),
) -> None:
    """Require tenant admin, self access, an explicit guardian edge or asset assignment."""
    identity = require_api_access()
    if identity is None:
        return
    if identity.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="Resource belongs to another organization.")
    roles = set(identity.roles)
    if roles.intersection({"platform_admin", "org_admin"}):
        return

    if entity_type == "learner":
        if "learner_self" in roles and identity.subject == entity_id:
            return
        if "guardian" in roles:
            graph = KnowledgeGraphStore(database_path)
            edges = graph.neighborhood(organization_id, "individual", identity.subject, limit=300)
            if any(
                edge["relation"] == "guardian_of"
                and edge["target_type"] == "learner"
                and edge["target_id"] == entity_id
                for edge in edges
            ):
                return
        if "educator" in roles and "educator" in allow_roles:
            return
    elif entity_type == "individual":
        if "individual_self" in roles and identity.subject == entity_id:
            return
        if "educator" in roles and "educator" in allow_roles:
            return
    elif entity_type == "asset":
        if roles.intersection({"operator", "technician"}):
            graph = KnowledgeGraphStore(database_path)
            edges = graph.neighborhood(organization_id, "individual", identity.subject, limit=300)
            if any(
                edge["relation"] in {"owns", "operates", "maintains"}
                and edge["target_type"] == "asset"
                and edge["target_id"] == entity_id
                for edge in edges
            ):
                return
    elif allow_roles and roles.intersection(allow_roles):
        return

    raise HTTPException(status_code=403, detail="You are not authorized to access this entity.")
