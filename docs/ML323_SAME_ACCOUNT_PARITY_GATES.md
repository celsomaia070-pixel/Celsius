# ML.3.23 — concorrência escritor/leitor na mesma conta e desvio de preenchimento

Data: 20/10/2026. Branch: agent/consolida-web-seguranca.
**Resultado: segurança sintética aprovada; equivalência exata de top-5 NÃO aprovada.**
Etapa ML.3 e implantação empresarial continuam em avaliação, cache experimental desligado por padrão.

## Novo teste isolado

Arquivos:
- scripts/benchmark_ml323_same_account.py — executa somente com --run.
- tests/test_ml323_same_account.py — cobertura da concorrência e detecção explícita do desvio.
- .tmp/ml323/same-account-smoke-20261020.json — primeiro run, falhou no gate de ranking.
- .tmp/ml323/same-account-diagnosis-20261020.json — classificou o desvio com contagens, sem guardar textos.
- .tmp/ml323/same-account-5000-20261020.json — run ampliado final.

Fixture temporária: principal único autenticado, SQLite real, fonte gerenciada
fictícia com ledger e tombstone externo, índices e embeddings de 64 dimensões.
O leitor mantém cache quente e bloqueia a entrega durante operação concorrente
executada por outro processo, com confirmação determinística:

1. Inserir vetor sintético: snapshot anterior invalidado e fallback original.
2. Revogar fonte gerenciada: fonte revogada negada, snapshot anterior invalidado.
3. Excluir vetor enquanto há consulta: cancelamento cooperativo impede a entrega,
   sem converter OperationCancelled em sucesso; próxima consulta revalida dados.

Execução não usa modelos reais, arquivos de clientes nem instalações existentes.
Orçamento e opção do cache alterados apenas nas configurações da fixture descartável.
Nenhuma permissão de negócio ou produção foi modificada.

## Resultados (ampliado)

| Métrica | Evidência |
| --- | --- |
| Vetores sintéticos antes das mutações | 5.000 |
| Processos distintos (escritor + leitor) | 2 |
| Escritas coordenadas | 3 (inserção, revogação, exclusão) |
| Paridade no momento de inserção | Aprovada |
| Paridade imediatamente após revogação e fallback | Aprovada |
| Entrega de fonte revogada | Bloqueada |
| Cancelamento durante exclusão | Propagado, sem resultado |
| Vetor excluído reapareceu | Não |
| Referências de outra conta | Não encontradas |
| Revogações locais ausentes na autoridade externa | 0 |
| Resultado top-5 final idêntico | **NÃO** |
| Prefixo comum entre rankings finais | Sim |
| Busca original após filtro | 4 itens |
| Cache após filtro e preenchimento | 5 itens |
| Eventos de fallback técnico registrados | 2 |
| p50/p95 entre 3 mutações (ms) | 120,47 / 208,38 |
| Amostras RSS conjuntas | 131 (alvo 50 ms) |
| Pico RSS combinado amostrado | 945.324.032 bytes |
| Códigos de saída dos 2 processos | 0 / 0 |

Os avisos de snapshot obsoleto (vetores/ledger alterados) são esperados
após as mutações, não prova de autorização indevida. Nenhum dado privado entrou
nos relatórios, e o preflight externo continua pendente de aprovação operacional.

## Divergência identificada — gate de comportamento ABERTO

O percurso original solicita n_results=5 ao SQLite, **depois** filtra
passagens revogadas, entregando quatro trechos. O cache pode filtrar fontes
inválidas antes de selecionar os cinco trechos e **preencher a vaga** com
o próximo trecho elegível. A saída final teve o prefixo íntegro de quatro
trechos e um quinto autorizado; esse quinto é uma diferença observável no
comportamento, mesmo sem vazamento de fonte.

Por isso, o resultado do ensaio foi explicitamente
"synthetic_safety_pass_parity_gap", com dois indicadores distintos:
- security_gates_pass=true
- legacy_exact_top5_parity_gate_pass=false

**Decisão pendente de produto/engenharia:** fixar contrato de top-k
(com ou sem preenchimento pós-filtragem) antes da equivalência de implantação.
Não silenciar essa discrepância por mascaramento do benchmark ou alegar
paridade integral. Se for aprovada mudança no caminho original, fazê-la
em implementação e regressões separadas e revisar impacto em E5 e ML.3.

## Regressões e pendências

Após ajustes do benchmark:
python -m pytest -q tests/test_ml323_same_account.py tests/test_ml322_concurrent_rag.py tests/test_ml321_integration_load.py tests/test_ml320_cache_cancellation.py tests/test_ml319_rollout_cache.py --disable-warnings --maxfail=1

**30 testes passaram**, 1.572 warnings não auditados; nada foi ativado.
Testes não substituem CI remoto, hardware de menor memória, carga de
múltiplos clientes por longos períodos, disponibilidade de backups nem
validação humana de ACL/autoridade externa. P95 das três operações coordenadas
é amostra muito pequena e não deve ser utilizado como SLA.

Próximo recorte: definir contrato de backfill mantendo fail-closed,
adicionar avaliação multilabel/relevância semântica em documentos autorizados
com encoder real, e só então começar ML.4 em modo sombra. ML.2 ainda
bloqueada por erros críticos; nenhuma autorização pode derivar do modelo.
