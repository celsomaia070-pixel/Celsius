"""Build an inert, label-blinded review packet from a synthetic draft corpus.

The packet includes no original corpus, proposed labels, expected answers or
model output. Hashes only detect accidental or malicious changes relative to
the *same manifest*; they do not authenticate the author or reviewer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from core.file_security import (
    restrict_private_directory,
    restrict_private_file,
    validate_managed_path,
)
from core.json_persistence import locked_path
from scripts.document_review_receipt import _load_limited, template_for
from scripts.prepare_document_review import render_review

_PACKET_FILES = frozenset({"review-blind.html", "review-template.json", "manifest.json"})
_MAX_PACKET_FILE_BYTES = 8_000_000


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def build_packet(corpus: dict) -> dict[str, bytes]:
    """Build content without writing anything or certifying independence."""
    if (
        not isinstance(corpus, dict)
        or corpus.get("review_state") != "draft"
        or corpus.get("reviewers") != []
    ):
        raise ValueError("Review packet requires a draft corpus without declared reviewers.")
    html, summary = render_review(corpus, blind_labels=True)
    template = template_for(corpus)
    if template["corpus_sha256"] != summary["sha256"]:
        raise ValueError("Corpus hash changed while building the review packet.")
    artifacts = {
        "review-blind.html": html.encode("utf-8"),
        "review-template.json": (json.dumps(template, indent=2, ensure_ascii=False) + "\n").encode(
            "utf-8"
        ),
    }
    if any(len(data) > _MAX_PACKET_FILE_BYTES for data in artifacts.values()):
        raise ValueError("Review packet artifact exceeds size limit.")
    manifest = {
        "packet_schema_version": 1,
        "dataset_id": summary["dataset_id"],
        "corpus_sha256": summary["sha256"],
        "case_count": summary["cases"],
        "document_count": summary["documents"],
        "artifacts_sha256": {name: _sha256(data) for name, data in artifacts.items()},
        "labels_included": False,
        "corpus_included": False,
        "identity_authenticated": False,
        "independent_review_verified": False,
        "semantic_sufficiency_verified": False,
        "ready_for_freeze": False,
        "quality_gate_approved": False,
        "executed": False,
    }
    artifacts["manifest.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode(
        "utf-8"
    )
    return artifacts


def _packet_dir(path: Path, root: Path) -> Path:
    base = (root / ".tmp/ml-review").resolve()
    target = validate_managed_path(path, data_root=base)
    if target.parent != base or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,75}", target.name):
        raise PermissionError("Packet must be a single named directory under .tmp/ml-review.")
    return target


def _read_packet_file(path: Path, root: Path) -> bytes:
    validate_managed_path(path, data_root=root)
    if not path.is_file():
        raise ValueError("Packet contains a non-file artifact.")
    with path.open("rb") as stream:
        data = stream.read(_MAX_PACKET_FILE_BYTES + 1)
    if len(data) > _MAX_PACKET_FILE_BYTES:
        raise ValueError("Review packet artifact exceeds size limit.")
    return data


def verify_packet(directory: Path, root: Path) -> dict:
    """Verify packet consistency, not its origin, independence or semantics."""
    directory = _packet_dir(directory, root)
    if not directory.is_dir() or {x.name for x in directory.iterdir()} != _PACKET_FILES:
        raise ValueError("Packet must contain exactly the three designated artifacts.")
    raw = {name: _read_packet_file(directory / name, directory) for name in _PACKET_FILES}
    manifest = json.loads(raw["manifest.json"].decode("utf-8"))
    template = json.loads(raw["review-template.json"].decode("utf-8"))
    if (
        not isinstance(manifest, dict)
        or type(manifest.get("packet_schema_version")) is not int
        or manifest["packet_schema_version"] != 1
        or type(manifest.get("case_count")) is not int
        or not 4 <= manifest["case_count"] <= 5000
        or type(manifest.get("document_count")) is not int
        or not 1 <= manifest["document_count"] <= 1000
        or not isinstance(manifest.get("dataset_id"), str)
        or not manifest["dataset_id"].strip()
    ):
        raise ValueError("Invalid packet manifest fields.")
    digests = manifest.get("artifacts_sha256")
    if not isinstance(digests, dict) or set(digests) != _PACKET_FILES - {"manifest.json"}:
        raise ValueError("Missing or unexpected packet artifact hash.")
    if any(_sha256(raw[name]) != digests[name] for name in digests):
        raise ValueError("Review packet artifact hash mismatch.")
    if not isinstance(template, dict) or set(template) != {
        "schema_version",
        "dataset_id",
        "corpus_sha256",
        "reviewer",
        "reviewed_on",
        "participated_in_method",
        "authored_or_adjusted_cases",
        "saw_proposed_labels",
        "cases",
    }:
        raise ValueError("Review template schema differs from the blank format.")
    if (
        type(template["schema_version"]) is not int
        or template["schema_version"] != 1
        or template["dataset_id"] != manifest.get("dataset_id")
        or template["corpus_sha256"] != manifest.get("corpus_sha256")
        or template["reviewer"] != ""
        or template["reviewed_on"] != ""
        or any(
            template[key] is not None
            for key in (
                "participated_in_method",
                "authored_or_adjusted_cases",
                "saw_proposed_labels",
            )
        )
        or not isinstance(template["cases"], list)
        or len(template["cases"]) != manifest.get("case_count")
    ):
        raise ValueError("Review packet is not bound to an empty matching form.")
    for case in template["cases"]:
        if (
            not isinstance(case, dict)
            or set(case)
            != {"case_id", "decision", "source_ids", "evidence", "negative_kind", "rationale"}
            or not isinstance(case["case_id"], str)
            or not case["case_id"]
            or case["decision"] is not None
            or case["source_ids"] != []
            or case["evidence"] != []
            or case["negative_kind"] is not None
            or case["rationale"] != ""
        ):
            raise ValueError("Review template is not blank or contains unexpected fields.")
    if len({case["case_id"] for case in template["cases"]}) != len(template["cases"]):
        raise ValueError("Duplicate case in review packet.")
    if any(
        manifest.get(key) is not False
        for key in (
            "labels_included",
            "corpus_included",
            "identity_authenticated",
            "independent_review_verified",
            "semantic_sufficiency_verified",
            "ready_for_freeze",
            "quality_gate_approved",
            "executed",
        )
    ):
        raise ValueError("Packet cannot assert approval or original corpus inclusion.")
    if not isinstance(manifest.get("corpus_sha256"), str) or not re.fullmatch(
        r"[0-9a-f]{64}", manifest["corpus_sha256"]
    ):
        raise ValueError("Invalid corpus SHA-256 in packet.")
    return {
        "status": "packet_hashes_consistent_review_pending",
        "dataset_id": manifest["dataset_id"],
        "corpus_sha256": manifest["corpus_sha256"],
        "case_count": manifest["case_count"],
        "packet_hashes_consistent": True,
        "independent_review_verified": False,
        "ready_for_freeze": False,
        "quality_gate_approved": False,
        "executed": False,
    }


def verify_packet_against_corpus(directory: Path, corpus_path: Path, root: Path) -> dict:
    """Rebuild expected packet bytes from the original synthetic draft, without writes.

    This detects a packet and manifest rehashed together, unlike manifest-only
    checks. It still does not authenticate the corpus or prove independent review.
    """
    corpus_path = validate_managed_path(corpus_path, data_root=root / ".tmp/ml329")
    directory = _packet_dir(directory, root)
    expected = build_packet(_load_limited(corpus_path))
    result = verify_packet(directory, root)
    for name, content in expected.items():
        if _read_packet_file(directory / name, directory) != content:
            raise ValueError("Review packet does not match its original corpus.")
    return result | {"packet_matches_original_corpus": True}


def create_packet(corpus_path: Path, target_dir: Path, root: Path) -> dict:
    """Write an immutable-by-convention packet in a brand-new directory."""
    corpus_path = validate_managed_path(corpus_path, data_root=root / ".tmp/ml329")
    target_dir = _packet_dir(target_dir, root)
    artifacts = build_packet(_load_limited(corpus_path))
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    with locked_path(target_dir):
        if target_dir.exists():
            raise ValueError("Review packet already exists; choose another version.")
        stage = Path(tempfile.mkdtemp(prefix=".review-packet-stage-", dir=target_dir.parent))
        try:
            restrict_private_directory(stage)
            for name, content in artifacts.items():
                with (stage / name).open("xb") as handle:
                    restrict_private_file(stage / name)
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
            # Do not publish the packet without first checking its internal consistency.
            verify_packet_stage = {x.name for x in stage.iterdir()}
            if verify_packet_stage != _PACKET_FILES:
                raise ValueError("Incomplete review packet.")
            if target_dir.exists():
                raise ValueError("Review packet already exists; choose another version.")
            stage.rename(target_dir)
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    return verify_packet(target_dir, root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--verify-dir", type=Path)
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    if args.verify_dir is not None and args.output_dir is None:
        if args.corpus is None:
            result = verify_packet(root / args.verify_dir, root)
        else:
            result = verify_packet_against_corpus(root / args.verify_dir, root / args.corpus, root)
    elif args.corpus is not None and args.output_dir is not None and args.verify_dir is None:
        result = create_packet(root / args.corpus, root / args.output_dir, root)
    else:
        parser.error("Use --corpus with --output-dir, or --verify-dir optionally with --corpus.")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
