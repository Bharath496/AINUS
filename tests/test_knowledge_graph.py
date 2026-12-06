from ainus.knowledge_graph import GraphEdgeInput, KnowledgeGraphStore


def test_graph_edges_are_tenant_scoped_and_idempotent(tmp_path):
    store = KnowledgeGraphStore(tmp_path / "graph.sqlite3")
    edge = GraphEdgeInput(
        organization_id="org-a", source_type="technician" if False else "individual",
        source_id="person-1", relation="maintains", target_type="asset", target_id="motor-1",
        provenance="approved maintenance assignment",
    )
    assert store.add_edge(edge)["created"] is True
    assert store.add_edge(edge)["duplicate"] is True
    assert len(store.neighborhood("org-a", "asset", "motor-1")) == 1
    assert store.neighborhood("org-b", "asset", "motor-1") == []


def test_graph_rejects_self_relationship(tmp_path):
    store = KnowledgeGraphStore(tmp_path / "graph.sqlite3")
    edge = GraphEdgeInput(
        organization_id="org", source_type="asset", source_id="motor-1",
        relation="depends_on", target_type="asset", target_id="motor-1",
    )
    try:
        store.add_edge(edge)
    except ValueError as error:
        assert "Self-referential" in str(error)
    else:
        raise AssertionError("Expected self-referential edge to be rejected")
