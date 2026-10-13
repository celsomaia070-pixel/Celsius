# Celsius — ML.3.4: avaliação offline de reranker opcional

Data do ensaio: 13/10/2026.
**Estado: preflight concluído; medição de reranker REAL bloqueada por falta de modelo completo em cache. Não liberado para produção.**

## Objetivo e situação

ML.3.3 mediu 10 manuais fictícios (40 páginas, 120 trechos) e 24 consultas
sintéticas; o híbrido BM25 + embedding apresentou Hit@1 18/21 (85,71%),
Hit@3 20/21 (95,24%) e MRR@3 0,8968. Três consultas não tinham
fundamentação no corpus e mesmo assim receberam três candidatos.

O cross-encoder configurado no Celsius é
cross-encoder/ms-marco-MiniLM-L-6-v2. Configuração do produto consultada
informou enable_reranking=True, **não** a existência de modelo carregado.
Em ai/rag.py o modelo é buscado com local_files_only=True, de forma
preguiçosa; quando o carregamento falha, o código desliga o reranking
no objeto e utiliza a ordenação híbrida. O teste dessa condição foi incluído
no pacote. **Nenhuma configuração ou política de produção foi alterada.**

## Pré-verificação de cache local

Busca de configuração, pesos e tokenizer em cache, por
huggingface_hub.try_to_load_from_cache, sem download e sem rede:

| Modelo | Config | Pesos | Tokenizer | Disponível |
| --- | --- | --- | --- | --- |
| cross-encoder/ms-marco-MiniLM-L-6-v2 (padrão) | Não | Não | Não | Não |
| cross-encoder/ms-marco-MiniLM-L-12-v2 | Não | Não | Não | Não |
| BAAI/bge-reranker-base | Não | Não | Não | Não |
| Qwen/Qwen3-Reranker-0.6B | Não | Não | Não | Não |

**Atenção:** Qwen3-Reranker tem contrato de inferência diferente
e *não* foi incluído entre os modelos autorizados para o runner genérico
CrossEncoder. A mera presença de config.json não comprovaria pesos e
tokenizer íntegros; o preflight verifica todos os componentes e,
para pesos em shards, cada arquivo listado no índice.

Relatórios não versionados:
- .tmp/ml34/preflight-20261013.json — status preflight_only
- .tmp/ml34/blocked-20261013.json — status blocked_model_not_cached,
  código de saída 2 da tentativa --measure-cached

O segundo relatório **não contém tempo, memória ou pontuação de reranker
real**. Nunca atribuir melhoria experimental a um modelo não executado.

## Limite matemático de um reranker perfeito nos três candidatos atuais

Como a ML.3.3 exportou apenas os IDs das três primeiras páginas (e não
passagens nem resultados de um pool com top-10), existe um limite
superior para uma reordenação estrita desses candidatos:

| Estratégia | Hit@1 atual | Máximo Hit@1 oracular | Ganho máximo possível |
| --- | --- | --- | --- |
| Denso | 17/21 (80,95%) | 20/21 (95,24%) | +3 casos / +14,29 p.p. |
| Híbrido | 18/21 (85,71%) | 20/21 (95,24%) | +2 casos / +9,52 p.p. |

O **caso P04** (“quanto dura a formação inicial?”) não tem a página
de resposta entre os três candidatos em nenhum dos dois modos.
Nenhum reranker restrito a esse top-3 pode corrigi-lo; primeiro seria
necessário aumentar ou melhorar a recuperação inicial. Esses são
**limites matemáticos, não resultados medidos** de cross-encoder.
Reranking também não decide, por si, a abstenção das três perguntas
sem evidência (N01–N03).

## Implementação experimental

- scripts/benchmark_ml34_reranker.py:
  - execução padrão sem --run apenas imprime ajuda;
  - --run valida o hash do corpus, os 24 IDs de casos, as estratégias
    e o pertencimento de todos os candidatos às fontes sintéticas;
  - verifica cache local completo e calcula headroom sem carregar modelo;
  - --run --measure-cached só carrega CrossEncoder **após** preflight
    completo, usando local_files_only=True, ambiente HF offline e sockets
    bloqueados, sem acessar arquivos privados ou índices da aplicação;
  - se futuramente houver modelo em cache, mede uma **proxy em sombra**
    com um parágrafo sintético portador do fato para cada ID de página
    registrado no top-3 da ML.3.3. Isso NÃO reproduz o chunk exato que
    foi recuperado nem o pool mais amplo; portanto, o próprio relatório
    registra full_passage_reranking=False e production_rollout_authorized=False;
  - mede latência por consulta, custo de carregamento e RSS apenas em
    execução real; rejeita pontuações NaN, infinito ou tamanho errado;
  - só reordena IDs conhecidos, preservando o conjunto oferecido;
  - escreve JSON novo somente em .tmp/ml34, sem prompts, textos ou
    documentos dos usuários; proíbe sobrescrever relatório existente.
- tests/test_ml34_reranker.py: contratos para cache ausente/incompleto,
  integridade de origem, hash, ordenação, scores e fallback do RAG,
  além de CLI segura e abstenção de inferir ganhos inexistentes.

## Critérios para desbloquear ML.3.4 e depois ML.3.5

1. Disponibilização **explicitamente autorizada** de um cross-encoder
   compatível no armazenamento offline. Nenhum download automático.
2. Validar pesos, tokenizer, revisão da arquitetura, memória e tempo de
   carga em hardware-alvo; medir p50/p95 e pico RSS comparando com
   baseline híbrido (~434/544 ms, somente recuperação).
3. Avaliação independente com passagens reais *autorizadas e anonimizadas*
   ou corpus ampliado sintético, pool de busca real top-10 e passagens
   exatas, não apenas o proxy de página do script.
4. Exigir ganho não ambíguo de Hit@1/MRR sem redução do Hit@3,
   especialmente em paráfrases e revisões conflitantes. Definir
   orçamento de latência/memória antes de qualquer ativação.
5. Regras de abstenção e referências de página original, documentos
   alterados, revogação e segregação por usuário requerem gates
   separados; a ML.3.3 ainda não demonstrou essas condições.
6. Nenhum acesso à base privada, mudança de segurança, permissão,
   modelos ML.2 ou seleção de produção é permitido neste pacote.

### Reprodução local (sem baixar nada)

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml34_reranker.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml34_reranker.py --run --output .tmp/ml34/outro-preflight.json

Opcional, **somente quando existir modelo completo no cache**:

    .\.venv\Scripts\python.exe scripts/benchmark_ml34_reranker.py --run --measure-cached --output .tmp/ml34/outra-medicao.json

A execução com cache ausente grava um resultado de bloqueio e encerra
com código 2. O código de retorno sinaliza a ausência do modelo, e
não falha do RAG do Celsius. Manter ML.2 sem ativação automática.
