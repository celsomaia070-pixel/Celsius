"""Listing committed document metadata must not initialize the ML engine."""

import builtins

from core.documents import DocumentLibraryService
from core.rag_isolation import rag_db_path, trusted_chunk_metadata
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.vector_store import LocalVectorCollection


def test_library_lists_each_private_catalog_without_importing_model_stack(tmp_path, monkeypatch):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.agent.explicit_module_access = False
    library = DocumentLibraryService(settings=cfg)
    for owner in ("A", "B"):
        text = f"FATO_EXCLUSIVO_{owner}"
        collection = LocalVectorCollection(rag_db_path(cfg.data_dir, owner))
        collection.add(
            ids=[owner],
            documents=[text],
            embeddings=[[1.0, 0.0]],
            metadatas=[
                trusted_chunk_metadata(
                    owner=owner,
                    doc_name=f"{owner}.txt",
                    text=text,
                    chunk=text,
                    chunk_index=0,
                    untrusted_metadata=None,
                )
            ],
        )
    original_import = builtins.__import__

    def no_model_import(name, *args, **kwargs):
        if name == "ai.rag" or name.split(".")[0] in {
            "torch",
            "sentence_transformers",
            "transformers",
        }:
            raise AssertionError(f"Catalog imported the model stack: {name}")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_model_import)
    try:
        for owner in ("A", "B"):
            with bind_principal(Principal(owner, "user", (("knowledge", ("read",)),))):
                rows = library.list_documents()
                assert [row["filename"] for row in rows] == [f"{owner}.txt"]
                assert rows[0]["chunk_count"] == 1
                assert library._rag_service is None
    finally:
        library.shutdown()
