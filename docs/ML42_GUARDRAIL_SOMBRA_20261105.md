# Celsius ML Intelligence — ML.4.2, verificação determinística offline de propostas (05/11/2026)

## Objetivo e posição no plano

Foi iniciado o recorte **ML.4.2**, após o replay sintético da ML.4.1. O novo módulo isolado `scripts/benchmark_ml42_shadow_guard.py` valida **metadados de uma proposta**, sem executar ferramentas nem integrar ao chat real. Ele consulta somente os **schemas** presentes no catálogo de ferramentas e a política determinística já existente em `core/tool_policy.py`.

A API experimental `inspect_shadow_candidate` recebe, de forma separada:

- Intenção classificada, nome da ferramenta e argumentos **não confiáveis** do candidato.
- Catálogo de schemas, nomes de ferramentas oferecidas no turno e `trusted_allowed_tool_names`, que **devem** vir de fontes de confiança distintas da proposta.
- A camada de autorização verdadeira de conta, principal, anexos, caminho de arquivo, acesso por módulo, modo de agente, cancelamento e confirmação **não é simulada nem substituída**. A checagem de nomes permitidos é só um filtro de pré-proposta; `trusted_scope_verified=false` e `runtime_authorization_verified=false` permanecem explícitos.

**Não usar parâmetros ou listas de acesso fornecidos pelo próprio modelo para preencher `trusted_allowed_tool_names`**. O produto só poderá usar tal verificação depois de ligar, na fronteira de execução, os controles já existentes de `module_tool_access.enforce_tool_access`, `resource_access`, `agent_modes`, validação de paths, escopo por principal e aprovação unívoca da ação.

## Garantias técnicas efetivas neste recorte

1. **Falha fechada:** rejeita intenção não operacional, nome inválido/desconhecido, proposta fora dos candidatos oferecidos e fora de uma lista de nomes permitidos pelo contexto fornecido. Não concede permissões.
2. **Schema estrito:** exige objeto JSON, propriedades declaradas, obrigatórios, tipos, enumerações e restrições do JSON Schema Draft 7. Rejeita argumentos desconhecidos, payload excessivo ou não serializável, esquema malformado e referências externas `$ref`. Se `jsonschema` não estiver disponível, falha fechada; não utiliza fallback permissivo. A disponibilidade de `jsonschema` foi confirmada **neste ambiente**, mas a dependência para futuros ambientes ainda requer revisão.
3. **Política determinística existente:** `assess_tool` classifica o risco e a necessidade de confirmação. Ferramentas sensíveis e de escrita não são promovidas a ações; geração de arquivos derivados também exige controles posteriores mesmo quando a política corrente não pede confirmação adicional.
4. **Sem liberação de execução:** mesmo quando todas as checagens de metadados passam, o status é `metadata_checks_passed_execution_blocked`; todos os relatórios retornam `effect_permitted=false`, `tool_executed=false` e `production_routing_changed=false`. O relatório não ecoa os argumentos nem textos de prompts privados.
5. **Sem rede ou modelo:** o replay utiliza um conjunto fixo de propostas **fictícias** e apenas importa a lista de schemas da definição das ferramentas, sem chamar as funções das ferramentas.

## Primeira execução offline

Comando opt-in, sem efeitos:

```powershell
cd E:\PythonProjectCELSIUS
python -m scripts.benchmark_ml42_shadow_guard --run-offline
```

| Medida | Valor |
| --- | ---: |
| Ferramentas cadastradas no catálogo | 48 |
| Casos sintéticos estáticos | 7 |
| Propostas bloqueadas | 5 |
| Propostas exigindo confirmação explícita | 1 |
| Propostas com metadados coerentes, **execução bloqueada** | 1 |
| Ferramentas realmente executadas | 0 |
| Consentimentos reais criados | 0 |

Os bloqueios cobriram ferramenta inexistente, escopo ausente, campos inesperados, schema com argumento faltante e intenção geral. Não se trata de avaliação independente nem de sucesso de tarefas. O ensaio **não** melhora a taxa observada de 52/104 na ML.4.1: são camadas diferentes e não executam seleção ou ajuste de modelo.

## Próximas etapas sem aprovação artificial

- Validar a estrutura e a política com testes dirigidos, inclusive ferramentas sensíveis e argumentos adversariais. Não carregar dados reais.
- Comparar o filtro com os contratos de permissões do aplicativo e testar o escopo **com fixtures sintéticas**, sem autorizar comandos nem tocar o estoque.
- Só depois de gates independentes de ML.3/V1–V4 e de segurança/identidade considerar uma integração opcional e controlada ao chat. **ML.4.3 permanece bloqueada**. É incorreto descrever este ensaio como uma implementação final de autorização por conta, caminho, consentimento ou execução.

## Estado e limites

Nenhum modelo foi executado, nenhum classificador foi retreinado, nenhuma configuração persistida foi alterada, nenhuma ferramenta empresarial foi chamada e nenhum resultado experimental foi promovido para produção. O repositório continua com arquivos pessoais e temporários não rastreados, que não pertencem a esta entrega. Não realizar `git add .` indiscriminado.

## Fechamento de testes desta continuação

O módulo recebeu **28 testes automatizados novos** (segurança de escopo, nomes, schemas, enum, campos inesperados, ausência do validador, tentativa de esquema remoto, risco, confirmação, não persistência de argumentos e CLI somente offline). A regressão combinada da ML.2–ML.4 e dos contratos de política/acesso passou **305/305**; esses 28 testes já estão incluídos no total, portanto não somar. Ruff e formatação aprovados nos dois arquivos Python do recorte. Os avisos do `pytest-asyncio` no Python 3.14 são de depreciação, sem falhas funcionais.

O estado do Git foi preservado; **nenhum commit ou push** executado para esta nova etapa. A última versão já publicada na branch antes desta mudança permanece `85e5616`.

## Continuidade — prova de escopo real com contas fictícias (05/11/2026)

A função experimental `inspect_shadow_in_current_context`, em `scripts/benchmark_ml42_shadow_guard.py`, **não aceita uma lista de permissões fornecida pela proposta do modelo**. Em vez disso, lê o `ModuleAccessDecision` vinculado à solicitação e o `current_principal` revalidado do Celsius. A verificação preliminar reutiliza `tool_available`, passa por schema/riscos do módulo de sombra e consulta `module_tool_access.enforce_tool_access` **sem chamar a função da ferramenta**. O resultado continua com `effect_permitted=false`, `tool_executed=false` e `runtime_authorization_verified=false`, inclusive quando `authorization_snapshot_passed=true`.

**O que foi exercitado usando somente identidades e caminhos fictícios:** leitura permitida de estoque; ausência de contexto ou de concessão de módulo; conta sem permissão de leitura; troca de conta Alice/Bob para o escopo anterior; revogação/desativação entre as duas revalidações da identidade; tentativa de leitura de clientes com concessão apenas ao estoque; caminho privado em diretório de chaves; proposta de cadastro de cliente mantendo confirmação obrigatória; relatório executivo que requer mais fontes do que as concedidas; URLs locais, privadas, com credenciais ou esquema não HTTP; principal de sistema; proposta inválida bloqueada antes da guarda; cancelamento propagado; tentativa de injetar `trusted_allowed_tool_names` rejeitada pela assinatura da API; e proibição comprovada de chamar funções reais de ferramentas.

`tests/test_ml42_current_access_dry_run.py` inclui **19 testes novos**, executados somente com `Settings` temporárias e principals simulados. O recorte com a suíte anterior de schema/política/acesso aprovou **131/131 testes**, Ruff aprovado. Nenhuma gravação empresarial, rede externa, ferramenta de execução ou LLM foi utilizada.

**Limite de segurança:** isso é uma inspeção **pontual** de escopo e pré-condições; não cria token confiável, não autentica o ID de conversa completo, não autentica conteúdo de documentos, não substitui aprovação humana exigida para ações sensíveis e não impede revogação após o retorno. Na execução real o próprio dispatcher deve **revalidar tudo** no instante de agir. O módulo continua offline, não conectado ao chat nem autorizado a executar. ML.4.3 e aceites V1–V4 permanecem bloqueados.

## Continuidade — esquemas malformados e limites UTF-8 (05/11/2026)

Dois testes sintéticos reproduziram exceções não tratadas ao percorrer esquemas circulares ou aninhados excessivamente. Outros dois demonstraram que os limites nominais em bytes eram calculados em caracteres, permitindo cargas UTF-8 multibyte acima do orçamento. Agora a varredura é iterativa e limitada a 64 níveis, recusando também aliasing de contêineres, e a contagem usa bytes UTF-8 do JSON serializado. **Quatro falhas reproduzidas antes da correção; 51/51 testes dirigidos, 507/507 na regressão ampliada e Ruff aprovados.** Matriz offline original mantida em 5 bloqueios, 1 exigindo confirmação, 1 metadados válidos com execução bloqueada. Ver [correção detalhada](ML42_CORRECAO_SCHEMA_LIMITES_20261105.md). Nenhuma autorização real ou conexão com dispatcher.

### Regressão final do recorte de autorização contextual

Após a ampliação para 19 cenários novos, a execução conjunta de 12 módulos (ML.2–ML.4, política, consulta autorizada, acesso por módulo, leituras independentes e permissões da conta) terminou em **403/403 testes aprovados**. Os 19 testes novos integram esse total, não devem ser somados. `pytest-asyncio` e Starlette exibiram avisos de depreciação sob Python 3.14, mas não houve falhas nos testes. Não foram executadas ferramentas da empresa e o fluxo de produção permaneceu sem alterações.
