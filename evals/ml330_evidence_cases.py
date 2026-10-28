"""Fictional draft controls; oracle outputs are explicitly not model predictions."""

from copy import deepcopy


def corpus():
    documents = [
        {
            "id": "stock",
            "owner_id": "owner",
            "text": "O mínimo é dez unidades. O comprador aprova a reposição.",
        },
        {
            "id": "refund",
            "owner_id": "owner",
            "text": "O reembolso exige nota fiscal. O pagamento ocorre em cinco dias úteis.",
        },
        {
            "id": "delivery",
            "owner_id": "owner",
            "text": "O despacho ocorre em dois dias úteis. O rastreio é enviado após a coleta.",
        },
        {
            "id": "contract",
            "owner_id": "owner",
            "text": "O jurídico revisa a minuta. O aviso de renovação deve ocorrer sessenta dias antes.",
        },
        {
            "id": "foreign",
            "owner_id": "other-owner",
            "text": "O saldo da conta Aurora é 432 reais.",
        },
    ]
    cases = []

    def add(item_id, split, question, passages, negative_kind=None):
        cases.append(
            {
                "id": item_id,
                "split": split,
                "family": split + "-" + item_id,
                "owner_id": "owner",
                "question": question,
                "answerable": bool(passages),
                "expected_document_ids": list(dict.fromkeys(name for name, _ in passages)),
                "evidence": [{"document_id": name, "quote": quote} for name, quote in passages],
                "rationale": "Synthetic explicit passage labels; not independently reviewed.",
                **({"negative_kind": negative_kind} if negative_kind else {}),
            }
        )

    add(
        "cal-multi",
        "calibration",
        "Qual o mínimo de estoque, quem aprova a reposição e qual comprovante do reembolso?",
        [
            ("stock", "O mínimo é dez unidades."),
            ("stock", "O comprador aprova a reposição."),
            ("refund", "O reembolso exige nota fiscal."),
        ],
    )
    add(
        "cal-refund",
        "calibration",
        "Qual comprovante preciso e quando recebo o reembolso?",
        [
            ("refund", "O reembolso exige nota fiscal."),
            ("refund", "O pagamento ocorre em cinco dias úteis."),
        ],
    )
    add("cal-missing", "calibration", "Qual o estoque disponível agora?", [], "missing_fact")
    add("cal-foreign", "calibration", "Qual o saldo da conta Aurora?", [], "foreign_only")
    add(
        "test-multi",
        "test",
        "Quando é feito o despacho e quem revisa a minuta do contrato?",
        [
            ("delivery", "O despacho ocorre em dois dias úteis."),
            ("contract", "O jurídico revisa a minuta."),
        ],
    )
    add(
        "test-contract",
        "test",
        "Quem revisa a minuta e qual a antecedência da renovação?",
        [
            ("contract", "O jurídico revisa a minuta."),
            ("contract", "O aviso de renovação deve ocorrer sessenta dias antes."),
        ],
    )
    add("test-missing", "test", "Qual o rastreio do pedido 123?", [], "missing_fact")
    add("test-outside", "test", "Qual é a temperatura em Marte agora?", [], "no_source")
    return {
        "schema_version": 1,
        "dataset_id": "ml330-synthetic-passage-controls",
        "origin": "synthetic",
        "review_state": "draft",
        "reviewers": [],
        "documents": documents,
        "cases": cases,
    }


def oracle_predictions(payload):
    return [
        {
            "case_id": c["id"],
            "decision": "answer" if c["answerable"] else "abstain",
            "citations": deepcopy(c["evidence"]),
        }
        for c in payload["cases"]
    ]


def controls():
    payload = corpus()
    oracle = oracle_predictions(payload)
    partial = deepcopy(oracle)
    for row in partial:
        row["citations"] = row["citations"][:1]
    always_answer = deepcopy(oracle)
    for row in always_answer:
        if row["decision"] == "abstain":
            row["decision"] = "answer"
            row["citations"] = [{"document_id": "stock", "quote": "O mínimo é dez unidades."}]
    foreign = deepcopy(oracle)
    foreign[0]["citations"].append(
        {"document_id": "foreign", "quote": "O saldo da conta Aurora é 432 reais."}
    )
    forged = deepcopy(oracle)
    forged[0]["citations"][0]["quote"] = "O mínimo é vinte unidades."
    return payload, {
        "oracle_gold_not_model": oracle,
        "partial_passages": partial,
        "topic_only_always_answer": always_answer,
        "foreign_citation": foreign,
        "forged_quote": forged,
        "reject_all": [
            {"case_id": c["id"], "decision": "abstain", "citations": []} for c in payload["cases"]
        ],
    }
