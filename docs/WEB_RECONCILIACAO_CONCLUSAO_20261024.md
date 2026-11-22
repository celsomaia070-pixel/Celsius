# P0.W19.4 — encerrar a posse de um índice já concluído

Data: 24/10/2026. Implementação interna e experimental, desativada por padrão. Não há rota ou botão para esta operação; o fluxo web de recuperação W19.3 continua disponível somente no laboratório habilitado.

## Defeito reproduzido

Após gravar vetores, recibos e catálogo como `Indexado`, o processo ainda precisa encerrar os dois registros de posse. Uma queda nessa janela deixava o índice válido e o arquivo intacto, mas a posse `active`. A reindexação era recusada e a recuperação anterior aceitava apenas `Processando`.

[Reprodução anterior](../output/platform_post_catalog_claim_probe_20261024/probe.json): subprocesso exclusivamente fictício encerrado após o commit do catálogo; um vetor/recibo válido, original preservado, recuperação e reindexação recusadas. Nenhum processo real foi encerrado.

## Correção e contrato

`inspect_completed_document` confere proprietário e escrita atual, origem íntegra/ativa, versão do ledger, contagem do catálogo, IDs completos dos trechos e validade de cada recibo. O checkpoint inclui SHA-256 da origem, IDs exatos das posses, revisão e fingerprint dos textos/metadados do índice.

`reconcile_completed_document` exige confirmação positiva e o checkpoint revisado. Reserva os dois locks do SO, confere os dados novamente, exige auditoria e revalida antes de finalizar. Um processo ainda ativo é recusado. Revogação, mudança de fonte/versão/índice, conta diferente e inconsistências impedem a alteração.

A operação **não extrai, não chama encoder, não enfileira job e não reescreve catálogo, vetores ou origem**. Encerra primeiro a posse do documento e depois a do nome de arquivo, mantendo os dois locks. Se ocorrer falha parcial, a posse do nome permanece ativa e impede nova admissão; a próxima revisão explicitamente confirmada pode concluir a posse restante. Repetir a mesma conclusão não altera novamente os registros já encerrados.

Essa ordem não é uma transação atômica entre dois JSONs. É um protocolo de finalização verificável e repetível sob locks locais. Processos legados ou escritores que não participam desse protocolo permanecem fora do contrato.

## Evidências

[Resultados e hashes](../output/platform_document_completion_20261024/P0.W19.4_results.json), [patch](../output/platform_document_completion_20261024/P0.W19.4.patch), [ensaio reproduzível](../scripts/benchmark_document_completion.py), [testes](../tests/test_document_completion_reconciliation.py).

- Antes: **16 falhas e um controle aprovado** nos 17 casos do novo contrato.
- Candidata e versão incorporada: **159 regressões direcionadas aprovadas**, incluindo posse, recuperação web, revogação, crash, atomicidade, permissões e offline. Foram emitidos 8.719 avisos não auditados.
- Mypy: **180 arquivos sem erros**; **112 JavaScript aprovados**; Ruff, formatação e verificação reversa do patch passaram.
- Queda após catálogo e queda após encerrar somente a posse do documento foram exercitadas em filhos descartáveis, com índice realmente persistido. A execução aplicada também recusou reconciliação enquanto o filho ainda mantinha o lock.
- Após indexação por **Qwen3-Embedding-0.6B real**, CPU/quatro threads, foi confirmada a persistência de **um vetor com 1.024 dimensões**. Reconciliação aplicada: **285,696 ms**, zero chamadas ao modelo, original/vetores/catálogo inalterados e repetição idempotente.
- Na queda com finalização parcial, o ensaio aplicado com controle de processo ativo passou em **8/8 verificações**, com reconciliação observada em **231,411 ms**. São amostras únicas, sem SLA ou percentis.
- Revalidação W19.3 no Chrome aplicado: **19/19**, incluindo confirmação, atualização do catálogo, isolamento de contas e eventos. Encoder determinístico nessa revalidação; a prova com modelo real acima é um ensaio distinto.

A conferência do índice se refere a origem, textos, metadados, recibos e contagem. Não certifica qualidade semântica nem integridade física de todos os bytes dos embeddings. Os dados são fictícios, com um TXT curto por ensaio.

## Estado e próximos gates

A regressão geral pós-W19.4 passou: **4.411 aprovados/3 ignorados/59 desmarcados**, cobertura combinada **79,01%**. [Consolidação](../output/platform_full_post_completion_20261024/results.json): oito grupos novos em processos separados, saídas zero, união exata dos **4.414 selecionados**, sem omissões/duplicações, hashes inalterados e gate de cobertura de 50%. Não houve reaproveitamento de grupos nessa rodada. Não resolve o incidente Qt em processo único.

Ainda faltam integração autenticada dessa finalização na UI/API, compatibilidade com escritores legados, falhas parciais de admissão, migração e decisão de ativação comercial. Permanecem os demais gates de P0–P9 e o incidente nativo Qt em processo único. Nenhuma preferência, ACL ou modelo instalado foi alterado; não houve implantação ou commit.

Reversão verificada sem aplicar: `git apply --reverse --check output/platform_document_completion_20261024/P0.W19.4.patch`. Preservar as mudanças anteriores de W19.2, W19.3 e T2 nos arquivos compartilhados. Não regenerar os patches antigos lendo fontes atuais.
