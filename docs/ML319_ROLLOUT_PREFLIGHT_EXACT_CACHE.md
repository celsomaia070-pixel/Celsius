# Celsius — ML.3.19: preflight de autoridade e cache exato experimental

Data: 14/10/2026. Branch: agent/consolida-web-seguranca.
Resultado: testes sintéticos aprovados; HOMOLOGAÇÃO EMPRESARIAL PENDENTE.

## 1. Preflight somente leitura

Novo script scripts/preflight_ml319_external_authority.py:
- Executa somente com --run, usando SQLite TEMPORÁRIO em .tmp/ml319.
- Função preflight(data_dir, authority_root) analisa ledger EXISTENTE
  por URI sqlite mode=ro, revogações legadas, origens ativas e
  correspondência com os tombstones da autoridade externa.
- Relatório agrega contagens: local_revocations_missing_external,
  revoked_local e active_managed_records; não exporta IDs, donos,
  textos ou nomes de documentos.
- Não cria autoridade, não sincroniza, não altera donos, não migra,
  não deleta registros e não modifica fonte real.
- Compara hashes SHA-256 antes/depois para sinalizar alterações
  simultâneas; isso não substitui snapshot transacional multi-DB.
- Mesmo sem divergência, permanece status blocked_for_operator_review:
  não pode verificar por conta própria se o backup inclui o volume
  externo, se as ACLs do Windows estão corretas e se a autoridade
  tem armazenamento imutável. Esses gates exigem operador.

Uma revogação que já existia no ledger antigo mas NÃO estava na
autoridade externa é um BLOQUEIO. A ML.3.19 NÃO transfere esses
tombstones sem aprovação e procedimento de migração de cliente.
Ativar proteção num registro antigo sem conciliação pode permitir
que uma restauração anterior ao tombstone local reabra fontes
históricas ainda não copiadas para a autoridade externa.

Arquivos de relatório:
.tmp/ml319/pilot-20261014.json

## 2. Cache exato experimental integrado ao RAG

Em core/settings.py (RagSettings) foram adicionados campos:
- experimental_exact_cache = false (PADRÃO);
- experimental_cache_budget_mb = 256 (8..512);
- experimental_cache_max_accounts = 2 (1..8).

Variáveis de ambiente opt-in são as do prefixo Pydantic
CELSIUS_RAG_, por exemplo:
CELSIUS_RAG_EXPERIMENTAL_EXACT_CACHE=true
CELSIUS_RAG_EXPERIMENTAL_CACHE_BUDGET_MB=256
CELSIUS_RAG_EXPERIMENTAL_CACHE_MAX_ACCOUNTS=2

Em ai/rag.py, somente o passo de busca DENSE usa opcionalmente
core/rag_experimental_cache.py. O serviço não tenta o cache quando
a flag está desligada, o principal é local legado, ou
CELSIUS_RAG_REVOCATION_AUTHORITY_DIR não foi configurado.
A classe de cache veio do protótipo ML.3.16/17, agora em core,
sem dependências dos scripts de benchmark.

Quando ligado com principal autenticado e autoridade existente:
- O cache de cada usuário é segregado por caminho privado e
  memória LRU por conta.
- Vetores elegíveis são comparados com NumPy; documentos gerenciados
  passam por SourceLedger.valid_passage, incluindo tombstone externo,
  SHA-256 do arquivo original e comprovante da passagem.
- RAGService reconsulta os IDs atuais no SQLite e aplica
  _trusted_rag_chunk antes de entregar resultados para BM25/reranker.
- A barreira final já existente em search_context revalida origem,
  permissões e principal imediatamente antes da resposta.
- Falhas TÉCNICAS do cache (quota, snapshot obsoleto, erro de recurso)
  fazem fallback à busca exata original, que também revalida
  documentos gerenciados. Falhas de permissão/proveniência
  (PermissionError) NÃO disparam esse fallback.
- close() limpa matrizes/handles. A desativação da flag e o
  reinício devolvem o comportamento antigo; não é preciso migrar
  banco ou reindexar vetores.

**Não há implantação automática**: a feature flag permanece false
em qualquer instalação que não a tenha habilitado explicitamente.
Nenhum serviço do cliente recebeu variável nova ou banco externo.
A implantação empresarial NÃO está homologada.

## 3. Ensaios de integração

Scripts: scripts/benchmark_ml319_integration.py e
scripts/preflight_ml319_external_authority.py.
Testes: tests/test_ml319_rollout_cache.py.
Relatório: .tmp/ml319/integration-pilot-20261014.json

Foram usados documentos FICTÍCIOS, embeddings de 64 dimensões
gerados por stub e SQLite real temporário:
- Flag desligada não inicializa cache.
- Com flag e autoridade externa, os top-5 foram idênticos à
  implementação antiga nas 7 consultas do benchmark.
- Revogação externa persistiu após restaurar um ledger antigo.
- Uma falha simulada de memória voltou à busca tradicional,
  sem liberar o documento revogado.
- PermissionError não é transformado em fallback.
- Trocar de conta não permite aproveitar a matriz de outra conta.
- Preflight encontrou revogação histórica ainda não sincronizada;
  não fez reparo automático nem aprovou implantação.
- Ao fechar serviço, todos os caches por conta são liberados.

Esses testes NÃO medem o ganho de latência a 100 mil vetores com
a integração ativada. O índice ML.3.16 mediu throughput sintético
de forma independente, sem o novo RAG final. O protótipo ainda
precisa de teste de carga multiusuário em pré-produção com PDFs
reais autorizados, monitoramento RAM/RSS, falhas de restauração
dos volumes e política de backup verificada.

## 4. Ativação futura com controles administrativos

1. Validar que o armazenamento externo é realmente independente
   do conjunto de backup restaurável do Celsius.
2. Auditar tombstones legados, migrar APENAS com autorização
   e comprovação de dono; repetir o preflight de leitura.
3. Homologar ACLs de leitura/escrita, recuperação de desastre,
   backup da própria autoridade e plano de falha/rollback.
4. Testar a aplicação com feature flag ON apenas em ambiente
   temporário, confirmar métricas e contingência, voltar OFF.
5. Só depois discutir liberação gradual. A flag OFF é a forma
   de rollback imediato da busca, mas NÃO resolve retrocesso
   do próprio banco externo.

**Fora do escopo:** migração de documentos reais, alteração da
branch main, push, download de modelos, ativação em clientes e
homologação empresarial multiusuário.
