# ML.4.2 — falha fechada em esquemas e limites UTF-8 (05/11/2026)

## Motivo da correção

O filtro determinístico offline de propostas de ferramenta já verificava esquema JSON, política e escopo, mas foram reproduzidas quatro falhas de robustez com entradas **inteiramente sintéticas**:

- Um objeto de esquema que apontava para si mesmo gerava `RecursionError` em `_contains_unsafe_schema_keyword`, sem produzir uma decisão controlada.
- Um esquema com mais de mil níveis aninhados gerava a mesma exceção.
- Argumentos com caracteres UTF-8 multibyte excediam o teto nominal de 16.384 bytes, apesar de serem aceitos ao contar apenas caracteres.
- Uma descrição de esquema multibyte excedia o teto nominal de 65.536 bytes, apesar de passar pelo limite anterior.

Os quatro testes **falharam antes da correção** e passam após a alteração.

## Implementação

- `scripts/benchmark_ml42_shadow_guard.py` agora examina estruturas de esquema sem recursão, recusa ciclos/contêineres Python compartilhados e aninhamento superior a 64 níveis. Rejeitar aliasing é uma escolha conservadora para schemas definidos como árvores JSON, não um juízo sobre a validade de um schema JSON já serializado.
- `_bounded_json` calcula o tamanho efetivo do JSON serializado em **bytes UTF-8**, com `allow_nan=False`; dados não serializáveis ou Unicode inválido são recusados.
- O resultado é **`blocked`**, com razão `unsupported_schema` ou `arguments_too_large_or_unserializable`, mantendo `effect_permitted=false`, `tool_executed=false` e `production_routing_changed=false`.
- Dois testes cobrem ciclos/profundidade; dois testam budgets multibyte.
- Nenhuma integração com o dispatcher ou chamada de ferramenta foi feita.

## Limitações

Essa checagem é apenas um **filtro de pré-proposta**. Não certifica a origem da lista de ferramentas, não autentica usuário, não confere consentimento de escrita, não substitui a guarda em tempo de execução e **não autoriza** ML.4.3 nem a aceitação documental ML.3/V1–V4. Os conjuntos sintéticos e observados não são holdouts independentes. O controle de schema não substitui limites de memória/tempo do runtime ou defesa de negação de serviço em camadas posteriores.

## Resultado de execução

- No recorte ML.4.2, **51/51 testes dirigidos** passaram, incluindo os quatro novos casos, e a matriz sintética estática permaneceu 5 propostas bloqueadas, 1 exigindo confirmação e 1 aprovada apenas em metadados com execução bloqueada.
- `ruff check` e `ruff format --check` aprovados após formatação.
- Regressão ampliada de políticas, acesso e ML.2–ML.4: resultado registrado na atualização do plano.
