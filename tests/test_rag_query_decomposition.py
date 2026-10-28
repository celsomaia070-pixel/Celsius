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
