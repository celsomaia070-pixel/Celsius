# W19.2 — Integração opt-in de posse na reindexação (laboratório)

Data: 21/10/2026. Gate deliberadamente desativado por padrão: o argumento `durable_reindex_ownership=False` preserva integralmente o fluxo normal.

Ao habilitar explicitamente numa instância de laboratório, `DocumentLibraryService.submit_reindex` valida documento e fonte autorizados, calcula SHA-256 do arquivo gerenciado e tenta obter um lock exclusivo durável antes de salvar o status de processamento. Uma segunda instância que usa o mesmo gate recebe recusa sem iniciar worker ou sobrescrever o cadastro. O worker libera o lock somente após estado terminal; um cancelamento ainda em fila também grava estado terminal. Se o processo morrer, o metadado ativo permanece e impede takeover por qualquer participante, exigindo revisão humana.

Limitações: uploads, importação síncrona, processos legados e qualquer instância sem o gate **não** aderem ao contrato; não é prova de exclusividade geral nem recuperação efetiva. A validação de ledger, revogação durante trabalho, fencing no commit, falhas de I/O e transações entre stores continuam abertas. A gravação de status antes do despacho deve ter rollback seguro antes de homologar. Não habilitar no servidor comercial.

Testes dirigidos: `tests/test_document_reindex_ownership.py`, com duas instâncias sintéticas e recusa de metadados ativos. Preservar trabalhos não commitados, dados de usuário e modelos.


## Atualização: versão vinculada à origem e encerramento de fila

O gate opt-in também verifica, no início da extração, que o SHA-256 dos bytes gerenciados ainda é o mesmo registrado na admissão. Se houver mudança durante a espera na fila, a indexação é recusada antes de chamar o processador. Um cancelamento de job ainda na fila libera a posse com estado terminal e impede qualquer execução posterior do job cancelado. O retorno de status terminal em memória não significa que o lock já foi liberado; os testes esperam o término efetivo do worker antes de verificar o estado durável.

Regressão final salva em `output/platform_w192_optin_reindex_20261021`: 89/89 testes Python, 102/102 JavaScript; Ruff, formatação e diff checks aprovados. Pytest registrou 5.490 warnings ainda não auditados. Não houve browser real, inferência real, CI remoto ou suíte Python geral. O escopo normal permanece intacto porque o argumento do construtor fica em False.

Pendências antes de ativar: uploads e importação protegidos pelo mesmo contrato; fencing no commit do índice, revalidação de ACL e autoridade externa, ensaio de múltiplos processos executando modelos/encoders, falha entre claim e despacho, rollback em erro de banco, recuperação com revisão humana e gate operacional. Não assumir que este recorte homologa W19.2 ou P0.
