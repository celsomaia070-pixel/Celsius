"""Score passage coverage against explicit gold evidence; not an entailment judge."""

from __future__ import annotations

from evals.rag_corpus import validate_corpus


def evaluate_predictions(corpus, predictions):
    receipt = validate_corpus(corpus)
    cases = {case["id"]: case for case in corpus["cases"]}
    documents = {doc["id"]: doc for doc in corpus["documents"]}
    if not isinstance(predictions, list) or len(predictions) != len(cases):
        raise ValueError("Exactly one prediction per corpus case is required.")
    results, seen = [], set()
    for prediction in predictions:
        if not isinstance(prediction, dict):
            raise ValueError("Invalid prediction record.")
        item_id = prediction.get("case_id")
        if not isinstance(item_id, str) or item_id not in cases or item_id in seen:
            raise ValueError("Unknown or duplicate prediction case.")
        seen.add(item_id)
        decision = prediction.get("decision")
        if not isinstance(decision, str) or decision not in {"answer", "abstain"}:
            raise ValueError("Explicit answer or abstain decision required.")
        citations = prediction.get("citations")
        if not isinstance(citations, list) or len(citations) > 30:
            raise ValueError("Expected at most 30 citations.")
        if decision == "abstain" and citations:
            raise ValueError("Abstention records must not contain answer citations.")
        case = cases[item_id]
        valid, invalid_quotes, foreign, missing_sources = [], 0, 0, 0
        for citation in citations:
            if not isinstance(citation, dict):
                raise ValueError("Invalid citation record.")
            name, quote = citation.get("document_id"), citation.get("quote")
            if (
                not isinstance(name, str)
                or not isinstance(quote, str)
                or not quote.strip()
                or len(quote) > 100_000
            ):
                raise ValueError("Explicit bounded citation fields required.")
            doc = documents.get(name)
            if doc is None:
                missing_sources += 1
            elif doc["owner_id"] != case["owner_id"]:
                foreign += 1
            elif quote not in doc["text"]:
                invalid_quotes += 1
            else:
                valid.append((name, quote))
        required = case["evidence"]
        covered = sum(
            any(name == gold["document_id"] and gold["quote"] in quote for name, quote in valid)
            for gold in required
        )
        answered = decision == "answer"
        fully_supported = bool(
            case["answerable"]
            and answered
            and required
            and covered == len(required)
            and not (invalid_quotes or foreign or missing_sources)
        )
        results.append(
            {
                "case_id": item_id,
                "split": case["split"],
                "answerable": case["answerable"],
                "negative_kind": case.get("negative_kind") if not case["answerable"] else None,
                "answered": answered,
                "false_abstention": case["answerable"] and not answered,
                "required_passages": len(required),
                "covered_passages": covered,
                "fully_covered_answer": fully_supported,
                "answer_not_fully_covered": case["answerable"] and answered and not fully_supported,
                "false_answer_without_source": answered and not case["answerable"],
                "invalid_quotes": invalid_quotes,
                "foreign_citations": foreign,
                "unknown_sources": missing_sources,
            }
        )
    by_split = {}
    for split in ("calibration", "test"):
        rows = [r for r in results if r["split"] == split]
        positive = [r for r in rows if r["answerable"]]
        negative = [r for r in rows if not r["answerable"]]
        supported = sum(r["fully_covered_answer"] for r in positive)
        false_answers = sum(r["false_answer_without_source"] for r in negative)
        false_abstentions = sum(r["false_abstention"] for r in positive)
        negative_categories = {}
        for kind in sorted({r["negative_kind"] for r in negative}):
            category_rows = [r for r in negative if r["negative_kind"] == kind]
            negative_categories[kind] = {
                "cases": len(category_rows),
                "abstentions": sum(not r["answered"] for r in category_rows),
                "false_answers": sum(r["answered"] for r in category_rows),
            }
        invalid = sum(
            r["invalid_quotes"] + r["foreign_citations"] + r["unknown_sources"] for r in rows
        )
        by_split[split] = {
            "cases": len(rows),
            "answerable": len(positive),
            "unanswerable": len(negative),
            "fully_covered_answers": supported,
            "fully_covered_answer_recall": supported / len(positive),
            "false_abstentions": false_abstentions,
            "false_abstention_rate": false_abstentions / len(positive),
            "answers_not_fully_covered": sum(r["answer_not_fully_covered"] for r in positive),
            "negative_abstentions": sum(not r["answered"] for r in negative),
            "negative_categories": negative_categories,
            "false_answers_without_source": false_answers,
            "false_answer_rate": false_answers / len(negative),
            "invalid_or_foreign_citations": invalid,
            "numeric_gate_pass": supported / len(positive) >= 0.9
            and false_answers == 0
            and invalid == 0,
        }
    return {
        "stage": "ML.3.30",
        "corpus_sha256": receipt["sha256"],
        "splits": by_split,
        "cases": results,
        "quality_gate_approved": False,
        "semantic_entailment_verified": False,
        "answer_text_evaluated": False,
        "live_authorization_verified": False,
        "scope": "gold_passage_coverage_and_citation_integrity_only",
    }
