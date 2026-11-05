# ML V1–V4 — consistência de snapshot no pré-teste de revisão (05/11/2026)

## Falha reproduzida

O comando somente leitura `scripts/preflight_document_review_bundle.py` valida primeiro o pacote cego contra o corpus original, mas antes da correção **abria o corpus uma segunda vez** para analisar sobreposição literal frente aos conjuntos históricos selecionados. Se outro processo substituísse o arquivo nesse intervalo, o relatório podia declarar `packet_matches_original_corpus=true` enquanto o SHA-256 e as análises correspondiam a uma **versão diferente** do candidato.

Foi construído um teste determinístico com corpus sintético que altera o documento e sua citação após a primeira verificação e antes da segunda leitura. A versão alterada também é estruturalmente válida. **O teste falhou antes da correção**: o pré-teste não recusou a troca.

## Correção localizada

Depois de `preflight_independent_test(candidate, prior_corpora)`, o script compara `overlap["corpus_sha256"]` com `packet["corpus_sha256"]`. Em caso de divergência, lança `ValueError("Corpus changed between packet verification and preflight checks.")` e **não produz relatório de passagem**.

A medida impede que uma mudança detectável entre as duas leituras seja tratada como análise do pacote verificado. Não cria uma transação imutável do sistema de arquivos nem pretende impedir alterações posteriores ao encerramento. O procedimento de homologação continua exigindo preservação de versões, hashes, identidade do autor e do revisor e análise semântica independente.

## Testes

- Novo `test_preflight_detects_corpus_changed_between_packet_check_and_overlap`: reproduziu a falha antes do conserto, depois passou.
- Suítes de pré-teste, pacote e corpus: **65/65 aprovados**.
- `ruff format` e `ruff check` aprovaram os dois arquivos Python alterados.
- A nova verificação não executa nenhum LLM/encoder, não transfere documentos para terceiros, não cria ou aprova parecer, não congela conjunto de teste e não muda configurações de produção.
- Avisos de depreciação do `pytest-asyncio` em Python 3.14 são observados, sem reprovação funcional no conjunto dirigido.

As alterações ficam locais e separadas das modificações preexistentes; sem commit ou push nesta etapa.

## Regressão ampliada

Execução conjunta dos nove módulos de testes do fluxo documental: **254/254 aprovados** (os 65 testes dirigidos são subconjunto da regressão, não somar os dois totais). Foram reportados avisos de depreciação do `pytest-asyncio` no Python 3.14; não houve falhas de teste.
