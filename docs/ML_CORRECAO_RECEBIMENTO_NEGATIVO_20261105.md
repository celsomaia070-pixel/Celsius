# ML V1–V4 — correção de sinalização de fontes em pareceres negativos (05/11/2026)

## Problema confirmado

Durante a revisão do módulo `scripts/document_review_receipt.py`, foi identificada uma assimetria: o recebimento conferia a conta de origem e a disponibilidade das fontes citadas apenas quando `decision="answerable"`. Um parecer marcado como `unanswerable` podia trazer uma citação literal de outra conta ou de documento revogado/alterado/excluído e gerar recibo com `requires_manual_reconciliation=false`, desde que os demais rótulos coincidissem.

Foi acrescentado um teste de regressão **antes da correção**. A falha foi reproduzida: esperava-se `unauthorized_source_claims=["cal-negative"]`, mas o recibo retornava `[]`. Isso comprova ausência de sinalização no fluxo automático de pareceres, **não** comprova vazamento real de dados no produto.

## Mudança mínima

As verificações de conta autorizada (`owner_id`) e documento indisponível pelo ciclo de vida agora ocorrem para **toda decisão com `source_ids` e trechos literais válidos**, depois da validação estrutural do caso, e não somente para decisões positivas. Como `inconclusive` não aceita citações, seu comportamento permanece igual.

Citar documento de outra conta ou fonte indisponível em um parecer **negativo** nem sempre é um erro semântico: o revisor pode estar justificando uma recusa. Por isso a ferramenta mantém o parecer e sinaliza `unauthorized_source_claims` ou `unavailable_source_claims`, exigindo `requires_manual_reconciliation=true` para conferência humana. Uma citação vigente da mesma conta em resposta negativa continua permitida, sem reprovação automática. A nomenclatura legada dos campos de recibo foi preservada para não quebrar consumidores existentes.

O recebimento continua **inerte e local**: não executa encoder/LLM, não corrige respostas, não autoriza acesso a fontes no chat, não autentica revisor, não marca `independent_review_verified`, `semantic_sufficiency_verified`, `quality_gate_approved` nem `executed` como verdadeiros.

## Verificação

- `tests/test_document_review_receipt.py` recebeu **8 casos adicionais**: conta estrangeira em decisão negativa; seis categorias de indisponibilidade por revogação, mutação e exclusão antes/depois da recuperação; e um controle negativo com fonte vigente da conta correta.
- Teste da conta estrangeira falhou **antes da correção**, confirmando o defeito. Após a mudança mínima, as suítes de recebimento, bundle, preflight e validador de corpus passaram **99/99**.
- Ruff e formatação passaram em `scripts/document_review_receipt.py` e `tests/test_document_review_receipt.py`.
- Sem modificação de rótulos/holdout, sem inferência, sem integração nova em produção, sem commit ou push. A aprovação independente e o julgamento semântico permanecem pendentes.

## Fechamento da regressão

A regressão documental conjunta com oito arquivos de teste terminou com **246/246 aprovados** (inclui os 99 testes dirigidos; **não somar** os totais). Os avisos reportados são de depreciação do plugin `pytest-asyncio` sob Python 3.14, sem falhas funcionais nesta execução.

A árvore Git continua com modificações preexistentes e novos arquivos ainda não versionados. Para preservar a separação das atividades, **nenhum `git add`, commit ou push foi executado** neste incremento. O gate independente ML.3/V1–V4 permanece aberto.
