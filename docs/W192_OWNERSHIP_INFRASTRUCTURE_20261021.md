# P0.W19.2 - Prototipo de posse duravel fail-closed

Status: infraestrutura isolada; **NAO integrada ao worker documental e NAO habilitada para recuperacao automatica**.

A primitive `core/document_job_ownership.py` combina lock exclusivo mantido pelo sistema operacional durante o job com metadados atomicos por identificador de documento em `data/documents/ownership/`. Participantes concorrentes sao bloqueados; a conclusao grava estado terminal antes de liberar o lock. Morte de subprocesso de teste libera lock do SO, mas deixa metadado `active`, impedindo retomada implicita e exigindo verificacao externa. Os metadados guardam somente documento, responsavel, SHA-256 de origem, claim ID, estado e tempos, sem conteudo do documento.

Limitacoes de seguranca: apenas processos que usam a mesma primitive ficam coordenados. Rede compartilhada/multihost, schema de jobs existente, integracao com fila, reconciliacao apos crash, autorizacao e verificacao de versao/ledger ainda **NAO** foram cobertos. Nao usar o lock sozinho como prova de que um processo legado deixou de gravar. Nao permitir takeover de registro `active` por vencimento de tempo ou PID. Integrar no caminho de upload, reindexacao e indice somente quando existirem testes reais de corrida e rollback em multiplas instancias.

Os testes isolados `tests/test_document_job_ownership.py` cobrem lock em duas instancias, estado terminal, arquivo persistido apos morte controlada de filho sintético e recusa a retomar automaticamente. Nao encerrar processos reais.


## Integração posterior isolada

A estrutura já tem um ensaio separado da função `submit_reindex` com flag de construtor falsa por padrão. Consultar `W192_REINDEX_OPTIN_20261021.md` para testes e limitações. Não inferir que toda a biblioteca, uploads ou tarefas antigas participam do lock.
