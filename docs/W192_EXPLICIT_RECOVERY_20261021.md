# P0.W19.2 — Recuperação explícita de documentos após queda

**Data:** 21/10/2026
**Status:** implementada e validada apenas no modo experimental, sem rota HTTP e sem habilitação comercial. A W19.2 geral **ainda não foi homologada**.

## Contrato de recuperação

A implementação preserva o comportamento padrão com `durable_reindex_ownership=False`. Quando o laboratório habilita o controle, o serviço dispõe de dois métodos internos:

- `inspect_recovery(document_id)` devolve somente para o usuário autorizado os identificadores exatos dos dois claims antigos, SHA-256, revisão da origem no ledger e identificador do documento. É consultivo: não altera arquivo, índice, catálogo ou posse.
- `recover_document_explicit(document_id, expected_sha256, expected_source_claim_id, expected_filename_claim_id, confirmed=True)` exige confirmação positiva, posse sobre o registro, permissão atual de escrita em `knowledge` e validação de fontes.

O método de recuperação também exige que o cadastro esteja no estado `Processando` e que nenhuma tarefa ativa exista na instância atual. Ele lê o recibo exato do `SourceLedger`, rejeita tombstones, arquivos ausentes ou modificados e versões divergentes. Em seguida reserva, sem modificar os metadados, os dois bloqueios do sistema operacional: conta/nome de arquivo e ID do documento. Se o antigo processo ainda tiver qualquer um dos locks ou se o ID anterior, o responsável ou o digest não coincidirem, a operação é recusada.

Com os dois locks adquiridos, os dados e permissões são conferidos novamente. Antes de substituir qualquer claim, uma entrada de auditoria de recuperação autorizada precisa ser gravada; se isso falhar, os locks são liberados sem alterar os registros antigos. A reativação gera **novos IDs de claim**, mantendo referência ao claim anterior, e encaminha um único job ao executor existente. O worker verifica a posse, a origem, os direitos e o ledger novamente **antes do commit vetorial**.

Se a reserva falhar, nenhum job é criado. Se a criação/despacho falhar, as claims já reativadas são finalizadas com falha, e um resultado incompleto exige nova revisão: o sistema não tenta sanar ou tomar posse automaticamente.

## Testes executados

- `tests/test_document_explicit_recovery.py`: filho sintético ativo é recusado; falta de confirmação é recusada; filho encerrado é recuperado mediante checkpoints exatos; origem alterada, identidade diferente, permissão de visualização e falha de auditoria são recusadas.
- `tests/test_document_recovery_revocation.py`: tombstone do ledger antes do commit impede a escrita vetorial.
- `tests/test_web_appearance.py::test_unconfirmed_document_browser_warning`: Chrome real, API sintética, marcador de incerteza e reindexação bloqueada — **1 aprovado**.
- Regresso Python dirigido (sem slow/integration): **127 aprovados**, 8.603 avisos não auditados. Bateria JavaScript: **102 aprovados**.
- Prova com encoder **Qwen/Qwen3-Embedding-0.6B real**, do cache local e offline, após queda de subprocesso sintético: **concluída**, um vetor persistido, original preservado, claim final `completed`, evidência `output/platform_w192_real_encoder_20261021/probe.json`.
Regressão geral Python em 8/8 partições APROVADAS: 4.280 testes aprovados, 3 ignorados, zero falhas/erros, todos os arquivos test_*.py sob tests, exceto slow e integration. Resultados detalhados em output/platform_w192_full_regression_20261021/. Os testes excluídos não estão homologados por esta execução.

## O que permanece em aberto

Não foi criado endpoint web ou botão público para recuperação. Os contratos são exclusivos do serviço de laboratório. O código não cobre processos legados fora do controle de posse, gravações não participantes nem sistemas de arquivos distribuídos.

**Não há transação única comprovada entre catálogo de documentos, ledger e vetores**, e uma falha entre a persistência vetorial e o checkpoint terminal pode exigir reparação supervisionada. Ainda faltam testes de rollback e crash nessa janela, avaliação de migração de dados anteriores, CI remoto, validação fim a fim no navegador autenticado e aceites operacionais/ACL para a ação de recuperação. O teste do navegador usou dados sintéticos, não um endpoint de recuperação.

Nenhum modelo foi baixado, nenhum dado comercial foi utilizado, nenhuma flag foi ativada e nenhuma alteração foi enviada ao Git remoto. Preservar todo o trabalho sem commit já existente.
