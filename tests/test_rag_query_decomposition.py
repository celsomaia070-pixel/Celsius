from types import SimpleNamespace

import pytest

from ai.rag import RAGService, split_compound_query


def test_split_compound_query_keeps_single_noun_phrase_together():
    query = "Qual comprovante e aprovação são necessários para pedir reembolso?"
    assert split_compound_query(query) == [query]


def test_split_compound_query_separates_explicit_interrogative_clauses():
    assert split_compound_query(
        "Quando ocorre o pagamento e quais bebidas não são reembolsáveis?"
    ) == [
        "Quando ocorre o pagamento",
        "quais bebidas não são reembolsáveis?",
    ]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        (
            "Qual é a regra de viagem e em quantos dias ocorre o pagamento?",
            ["Qual é a regra de viagem", "em quantos dias ocorre o pagamento?"],
        ),
        (
            "Qual é o comprovante e para qual setor devo enviá-lo?",
            ["Qual é o comprovante", "para qual setor devo enviá-lo?"],
        ),
        (
            "Quem aprova a despesa e em que situações há exceção?",
            ["Quem aprova a despesa", "em que situações há exceção?"],
        ),
    ],
)
def test_split_compound_query_preserves_preposition(question, expected):
    assert split_compound_query(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        "Qual comprovante e aprovação são necessários para o reembolso?",
        "Qual é a regra para viagens e em todas as unidades da empresa?",
        "Quais despesas de transporte e de hospedagem são reembolsadas?",
    ],
)
def test_split_compound_query_does_not_split_coordinated_phrases(question):
    assert split_compound_query(question) == [question]


def test_split_compound_query_keeps_cost_dev_questions_separate():
    cases = {
        "Qual é o valor por quilômetro e quanto tempo o adiantamento leva para ser quitado?": [
            "Qual é o valor por quilômetro",
            "quanto tempo o adiantamento leva para ser quitado?",
        ],
        "Quando vence a prestação de contas e quais despesas de cancelamento são reembolsadas?": [
            "Quando vence a prestação de contas",
            "quais despesas de cancelamento são reembolsadas?",
        ],
        "Quando o seguro de viagem deve ser contratado e qual é o limite de diárias?": [
            "Quando o seguro de viagem deve ser contratado",
            "qual é o limite de diárias?",
        ],
    }
    for question, expected in cases.items():
        assert split_compound_query(question) == expected


def test_dense_search_merges_subqueries_and_deduplicates(monkeypatch):
    service = object.__new__(RAGService)
    calls = []

    def fake(query, n_results):
        calls.append(query)
        if "pagamento" in query:
            return (
                ["pagamento", "prazo"],
                ["pagamento", "prazo"],
                [0.2, 0.3],
                [{"nome_doc": "pagamento"}, {"nome_doc": "prazo"}],
            )
        return (
            ["restricoes", "pagamento"],
            ["restricoes", "pagamento"],
            [0.1, 0.25],
            [{"nome_doc": "restricoes"}, {"nome_doc": "pagamento"}],
        )

    monkeypatch.setattr(service, "_dense_search_single", fake)
    service._collection = SimpleNamespace(
        get_by_ids=lambda ids: {name: (name, {"nome_doc": name}) for name in ids}
    )
    monkeypatch.setattr(service, "_init_collection", lambda: None)
    monkeypatch.setattr(service, "_trusted_rag_chunk", lambda *args: True)
    ids, documents, distances, metadata = service._dense_search(
        "Quando ocorre o pagamento e quais bebidas não são reembolsáveis?", 3
    )

    assert calls == [
        "Quando ocorre o pagamento",
        "quais bebidas não são reembolsáveis?",
    ]
    assert ids == ["restricoes", "pagamento", "prazo"]
    assert documents == ["restricoes", "pagamento", "prazo"]
    assert distances == [0.1, 0.2, 0.3]
    assert [item["nome_doc"] for item in metadata] == ["restricoes", "pagamento", "prazo"]


def test_compound_search_rejects_identity_change_between_subqueries(monkeypatch):
    import ai.rag as rag

    service = object.__new__(RAGService)
    owner = ["account-a"]
    calls = []
    monkeypatch.setattr(rag, "rag_owner_id", lambda: owner[0])

    def fake(query, n_results):
        calls.append(query)
        owner[0] = "account-b"
        return (["id"], ["document"], [0.1], [{}])

    monkeypatch.setattr(service, "_dense_search_single", fake)
    with pytest.raises(PermissionError, match="identidade"):
        service._dense_search("Quando ocorre o pagamento e quais regras se aplicam?", 3)
    assert len(calls) == 1


def test_compound_search_rejects_identity_change_during_final_revalidation(monkeypatch):
    import ai.rag as rag

    service = object.__new__(RAGService)
    owner = ["account-a"]
    monkeypatch.setattr(rag, "rag_owner_id", lambda: owner[0])
    monkeypatch.setattr(
        service, "_dense_search_single", lambda *args: (["id"], ["document"], [0.1], [{}])
    )
    service._collection = SimpleNamespace(get_by_ids=lambda ids: {"id": ("document", {})})
    monkeypatch.setattr(service, "_init_collection", lambda: None)

    def change_identity(*args):
        owner[0] = "account-b"
        return True

    monkeypatch.setattr(service, "_trusted_rag_chunk", change_identity)
    with pytest.raises(PermissionError, match="identidade"):
        service._dense_search("Quando ocorre o pagamento e quais regras se aplicam?", 3)
