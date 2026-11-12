"""Verify that arbitrary vector identifiers are bound as SQLite values."""

from core.vector_store import LocalVectorCollection


def test_get_by_ids_is_parameterized_for_untrusted_values(tmp_path):
    store = LocalVectorCollection(tmp_path / "synthetic-security.sqlite3")
    injected = "' OR 1=1 --"
    exact = "id' ); DROP TABLE vectors; --"
    store.add(
        ids=["ordinary", exact],
        embeddings=[[0.1], [0.2]],
        documents=["ordinary document", "exact document"],
        metadatas=[{"kind": "ordinary"}, {"kind": "exact"}],
    )

    assert store.get_by_ids([injected]) == {}
    assert store.get_by_ids([exact]) == {exact: ("exact document", {"kind": "exact"})}
    assert store.count() == 2
    assert store.get_by_ids(["ordinary", injected]) == {
        "ordinary": ("ordinary document", {"kind": "ordinary"})
    }
