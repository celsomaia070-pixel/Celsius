# Celsius — ML.3.13: reconciliação, revisão concorrente e escala

Data: 14/10/2026. Branch: agent/consolida-web-seguranca.
Status: experimentos sintéticos locais; **não homologado para produção multiusuário**.

## Escopo executado

A ML.3.13 fecha três gates de diagnóstico iniciados após a ML.3.12,
sem migração de dados reais, sem downloads e sem novos modelos:
- Inventário somente leitura de vetores e registros de proveniência:
  classifica registros sem comprovante, origem ausente, dono divergente,
  fonte revogada, revisão antiga, arquivo modificado, hash de passagem
  divergente e comprovantes de passagem sem vetor.
- Revisões concorrentes de um mesmo arquivo: durante a janela entre
  validar uma fonte e registrar seus trechos, outra thread pode efetuar
  uma nova revisão. O registro de trechos agora revalida a revisão
  e o estado de revogação **dentro da transação SQLite BEGIN IMMEDIATE**,
  impedindo um escritor atrasado de sobrescrever comprovantes atuais.
- Backups e restauração de dados sintéticos: uma cópia consistente do
  ledger, SQLite vetorial e arquivo original recupera acesso legítimo;
  restaurar vetores após tombstone ou ledger/arquivo fora de sincronia
  não deve liberar fontes. O inventário identifica esses estados.
- Comparativo com 10 mil e 100 mil vetores artificiais float32
  de **1.024 dimensões**, inseridos em lotes de 512, com sete
  consultas por volume. Todas as operações usam SQLite real e
  nenhum arquivo ou dado de usuário.

## Correção de segurança

Arquivo alterado: core/rag_source_provenance.py,
método SourceLedger.register_passages.

Antes: a revisão era conferida antes de adquirir o lock de escrita.
Uma revisão concorrente poderia ser gravada após essa verificação e
antes de remover/regravar comprovantes. Agora o ledger lê novamente
(stored_filename, file_sha256, revision, revoked) dentro de
BEGIN IMMEDIATE. Se os valores forem diferentes da revisão exigida,
retorna PermissionError sem modificar a lista de comprovantes.

O teste usa uma barreira determinística entre duas threads:
a revisão 1 é validada e aguarda, a outra thread registra revisão 2,
e a tentativa antiga só prossegue depois. Resultado esperado:
revisão 1 rejeitada, revisão 2 válida.

**Limite importante:** o RAG ainda mantém bancos vetoriais e de
proveniência distintos, sem transação distribuída. Pode existir
vetor órfão após queda, mas a verificação obrigatória do ledger
o mantém inelegível para recuperação. Os experimentos não garantem
disponibilidade em todas as corridas possíveis.

## Reconciliação read-only: significado dos contadores

A função audit_read_only do novo script acessa os dois SQLite existentes
via URI mode=ro e apenas SELECTs. Não inicializa esquema, não altera
permissões, não executa DELETE/UPDATE/VACUUM e não altera metadados.
Também confere os bytes de fontes gerenciadas sintéticas pelo SHA-256,
fazendo cache por arquivo/revisão durante a auditoria.

- total_vectors: todas as linhas do índice sob auditoria.
- valid_managed: documentos com ledger, arquivo atual e fragmento íntegros.
- unverified_legacy: linhas sem cadeia de origem managed verificável.
- foreign_owner: metadados de dono diferentes do principal solicitado.
- invalid_metadata: JSON de metadados ausente ou inválido.
- missing_source: vetor managed sem registro de origem.
- revoked: registro de fonte explicitamente revogado.
- wrong_revision: digest, revisão ou nome de arquivo não coincidem.
- file_changed: bytes atuais não correspondem ao hash da origem.
- missing_passage_receipt: vetor managed sem comprovante do fragmento.
- different_chunk_bytes: SHA-256/página/texto atual divergem do comprovante.
- orphan_passage_receipts: comprovante de fragmento não encontrado entre
  os vetores managed daquele dono.

Este inventário é **diagnóstico, não correção automática**. No cenário
de vetor gravado mas sem comprovante, ele conta um
missing_passage_receipt e o RAG real recusa exibir o conteúdo órfão.

Auditoria sobre bancos de clientes exigiria autorização, escopo,
backup e política própria. O runner deste experimento só cria e
inspeciona seus próprios SQLite em .tmp/ml313.

## Restauração de backup e fail-closed

O experimento monta um backup consistente e offline de dois bancos e do
arquivo de origem, depois restaura essas cópias dentro de um novo
diretório temporário. Também testa combinações desencontradas:
vetores antigos com tombstone mais recente, e fonte modificada ao lado
do ledger restaurado antigo. O resultado fica indisponível para o
RAG e as divergências são identificadas por consulta somente leitura.

**Não constitui teste de restauração em produção**, nem atomicidade
de snapshots dos três recursos enquanto há escrita concorrente.
Não realiza limpeza das linhas órfãs; esse fluxo exige revisão
adicional, dry-run e aprovação expressa antes de qualquer deleção.

## Medição final — dimensão de embedding realista

Sete queries repetidas por tamanho, usando vetores sintéticos float32
de 1.024 dimensões. Query local com cosseno no SQLite real.
p50/p95 calculados por nearest rank em sete amostras: são números
exploratórios, **não um SLA nem p95 estatisticamente estável**.

| Trechos | Inserção em lote | Busca p50 | Busca p95 (7 queries) | SQLite |
| ---: | ---: | ---: | ---: | ---: |
| 10.000 | 1.160,90 ms | 170,81 ms | 236,17 ms | 46.346.240 bytes |
| 100.000 | 8.930,42 ms | 1.745,29 ms | 1.804,95 ms | 463.540.224 bytes |

Em um primeiro ensaio completo na mesma máquina, antes de adicionar
um cenário extra de reconciliação, foram medidos 143,53/148,46 ms
(p50/p95, 10k) e 1.558,29/1.693,04 ms (p50/p95, 100k).
A diferença entre execuções mostra sensibilidade a cache/carga/ambiente.

Inserção total em lotes de 512. O acesso aos cinco IDs candidatos
(sem revalidar PDFs reais) teve mediana 0,75 ms em 10k e 0,92 ms
em 100k. Pico RSS *amostrado* do processo principal:
1.055.080.448 bytes (~1.006 MiB); não representa limite máximo
de RAM em cargas reais. Tempo total do benchmark: ~35,8 s.

O banco contém vetores artificiais, não embeddings gerados pelo Qwen.
Não mede extração de PDFs, OCR, embeddings, rehash de origem gerenciada,
BM25, reranking, geração LLM, usuários simultâneos em 100k ou rede.
A busca da implementação corrente é linear por documento; a latência
de ~1,7 s na mediana com 100k ilustra a necessidade de investigar
estratégias de índice vetorial, limites de memória e filtragem.
Não afirmar que o produto consegue o mesmo desempenho em 100k PDFs.

## Resultado auditado do relatório final

Relatório ignorado pelo Git:
.tmp/ml313/full-final-100k-20261014.json.

Nos cenários de restauração:
- Antes do backup: 2 vetores sintéticos, 1 managed íntegro e
  1 sem comprovante de passagem, identificado pelo inventário;
  o RAG não expôs o conteúdo desse vetor sem comprovante.
- Após revogação: os 2 vetores continuavam no SQLite restaurado,
  mas ambos foram classificados como revogados e não liberados.
- Após restaurar arquivos e ledger inconsistentes: os 2 vetores
  tiveram digest de arquivo divergente e ficaram indisponíveis.
- Restauração coerente de vetor + registro + arquivo funcionou;
  uma revisão antiga, validada antes de uma atualização concorrente,
  não conseguiu registrar passagens depois da revisão nova.

Os relatórios contêm somente contagens, estados, tempos e uso de
memória. Os textos de teste e caminhos de arquivos de usuário
não aparecem no JSON.

## Reprodução

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml313_recovery_scale.py -q --disable-warnings
    .\.venv\Scripts\python.exe scripts/benchmark_ml313_recovery_scale.py --run --max-chunks 100000 --output .tmp/ml313/outra-medicao.json

O runner sem --run é inerte. Saída precisa ser JSON novo na pasta
.tmp/ml313. Parâmetros de volume são limitados a 1k, 10k e 100k.
A auditoria recebe caminhos de SQLite apenas dentro dos diretórios
temporários criados pelo próprio runner.

## Limites e impedimentos de homologação

1. Auditoria somente leitura NÃO substitui uma ferramenta de reparo
   com dry-run, plano de backup, validação de permissão e aprovação
   administrativa. Dados reais do usuário não foram inventariados.
2. Revisões concorrentes foram exercitadas por barreira determinística
   no ledger, não por múltiplos clientes de produção. A operação
   completa de indexação ainda envolve transações em dois SQLite.
   Após falhas, trechos podem permanecer órfãos, embora inelegíveis.
3. Backups foram feitos com o serviço parado e SQLite backup().
   Não se demonstrou snapshot globalmente atômico com concorrência
   ativa, queda elétrica, corrupção física ou restauração de clientes.
4. A medição não inclui dados extraídos de PDFs gerenciados e seus
   hashes repetidos. O consumo de disco e CPU deve ser avaliado na
   implantação real com o equipamento-alvo.
5. O p95 com sete chamadas é ilustrativo; medir múltiplas rodadas,
   perfis de uso e limites de tempo antes de fixar SLO.
6. OCR, migração das fontes antigas, RBAC de outros módulos,
   permissões filesystem, política de retenção e modelo NLI real
   permanecem fora desta etapa.
7. O script experimental não realiza migração, exclusão,
   auto-rollout, download de pesos nem push.

## Próxima prioridade sugerida

ML.3.14 — planejar o mecanismo de reconciliação assistida por
operador (primeiro dry-run e confirmação explícita), avaliar índice
vetorial mais eficiente para 100k+ embeddings e medir recuperação
com hashes de arquivos gerenciados sob cargas concorrentes.
Manter revisão de segurança e homologação multiusuário bloqueadas
até testar restauração consistente e o ciclo de vida completo
de documentos reais autorizados em ambiente de pré-produção.
