# Evolução da plataforma Celsius IA

Data da auditoria: 20/10/2026; atualização: 24/10/2026. Escopo acumulado: diagnóstico e incrementos P0.1, P0.W1–W18, P0.W19.1 e P0.T1, priorizando a web comercial. **Nenhuma fase P0–P9 globalmente concluída.**

Este plano organiza a execução do plano diretor recebido. Não substitui os identificadores e resultados de [E0–E9](PLANO_EVOLUCAO_EMPRESARIAL.md), [ML.0–ML.11](PLANO_ML_INTELLIGENCE.md) nem o [registro empresarial](enterprise-progress.md). A experiência operacional de assistentes contemporâneos é referência de objetivos, sem copiar sua arquitetura ou visual.

## Diretriz comercial confirmada

**A versão comercializada do Celsius será a web**, conforme orientação do usuário em 20/10/2026. A prioridade de produto é a interface no navegador e seu servidor: autenticação e sessões, permissões, filas, streaming, cancelamento, documentos, dados empresariais, recuperação e operação simultânea. Validar os fluxos completos por navegador e API com dados fictícios e critérios próprios de aceite.

Essa decisão preserva o processamento local e não autoriza implantação pública, migração para nuvem, exposição adicional de rede nem mudança de política de acesso. A topologia comercial ainda deve ser especificada antes de uma implantação. A interface Qt permanece existente, com compatibilidade preservada; sua investigação entra na confiabilidade de desenvolvimento e em componentes compartilhados quando houver impacto demonstrado no servidor.

Manter resultados separados: **validação web comercial** e **regressão geral incluindo desktop**. A falha nativa Qt observada na suíte geral continua pendente e não será ocultada; ela, isoladamente, não demonstra falha da aplicação web. Uma bateria web aprovada também não será apresentada como aprovação da suíte completa. Metas P1/P7/P9 passam a ser medidas prioritariamente no navegador e servidor, inclusive em sessões simultâneas.

## 1. Estado inspecionado e evidências

- Repositório: `E:\PythonProjectCELSIUS`; commit-base `be12d0b9f11a943007980094ba975d1a91dd516b`.
- A árvore contém alterações anteriores em inferência, permissões, interface Work/Orb, testes e planos; também há arquivos não rastreados. Foram inventariadas, sem reset, limpeza, migração ou inclusão indiscriminada em commits.
- Inventário de fontes: 163 arquivos em `core`, 18 em `ai`, 35 em `ui`, 9 em `workers`, 10 em `processors`, 239 em `tests`, 69 em `scripts`; há ainda documentação, avaliações, integrações, ferramentas, instalador e CI. Contagens descrevem arquivos localizados pelo `rg`, respeitando exclusões, e não capacidades homologadas.
- Fontes de diagnóstico: módulos de entrada, roteamento, tarefas, política, persistência, modelos, processamento e testes; documentação de arquitetura, agentes, propriedade/permissões, ML.3.21–3.23 e Orb. A árvore foi inventariada; não se alega revisão linha a linha de todos os arquivos.
- Configuração efetiva consultada apenas em campos não secretos: Qwen3 8B Q4_K_M; contexto 16.384; saída máxima 8.192; `n_gpu_layers=-1`, `n_batch=1024`, `n_threads=0`; encoder Qwen3-Embedding-0.6B; voz Piper. JEV/KEV está habilitado na instalação, embora seu default seja desligado. Isso **não** significa ativação do classificador treinado ML.2.
- `rag.experimental_exact_cache=False` na configuração efetiva e no default. Nenhuma flag foi alterada nesta entrega. O classificador experimental ML.2 não está integrado como classificador padrão do chat.
- Ambiente desta inspeção: Windows, Python 3.14.4, PySide6 6.11.2, pytest 9.1.1, pytest-asyncio 0.23.3, sentence-transformers 5.7.0, llama-cpp-python 0.3.35, FastAPI 0.141.1.
- Inventário com lista de arquivos, dependências entre pacotes, Git inicial e hashes de fontes críticas: [source_inventory_before.json](../output/auditoria_platform_20261020/source_inventory_before.json). Não contém conversas, documentos de clientes, credenciais ou conteúdo de `.env`.

### Linha de base existente, com limites preservados

O [reteste empresarial anterior](../output/prova_de_fogo_celsius_20261020/Correcoes_e_reteste.md) executou nove cenários reais pela web, com documentos e dados fictícios, modelo e encoder locais. Os nove passaram no recorte. Os quatro casos de consulta corrigidos registraram aproximadamente 197–661 ms internos; a confirmação de estoque caiu de 44,314 s para 0,478 s, sem escrita anterior à aprovação. Entrada de 20 e saída de 7 levaram o saldo de 120 a 133, persistente após recarregar.

Indexar a mesma prévia de 12.152 caracteres/24 trechos com encoder real caiu de 173,855 s para 145,475 s em uma rodada. Não é indexação integral de um grande acervo. Cancelamento efetivo da última rodada levou cerca de 10 s. Geração de controle frio variou aproximadamente entre 13 e 33 s e resumo curto entre 5 e 37 s. VRAM permaneceu sem medição confiável. Esses números não são SLO nem equivalem a aprovação das novas metas P1/P9.

A auditoria executou uma nova suíte sem `slow`/`integration` e um replay do encerramento de operações antes de qualquer alteração de produção. A primeira suíte geral sofreu uma **falha nativa de acesso à memória**, perto de 97%, no processamento de eventos Qt; não produziu resumo/XML final e aquela execução não foi aprovada. Interface e trecho final passaram em processos isolados. Na investigação seguinte, a reexecução geral iniciada antes do patch P0.W1 encerrou com **4.141 aprovados/3 ignorados**, sem reproduzir o crash; isso não comprova sua causa ou resolução. Detalhes estão nas seções 6/7 e no [registro inicial](../output/auditoria_platform_20261020/baseline_native_failure.md). Avisos de depreciação foram suprimidos; exceções e falhas permaneceram habilitadas. Casos com modelos reais foram tratados separadamente no ensaio anterior, sem baixar ou ativar modelos nesta entrega.

## 2. Arquitetura real e mapa de dependências

```mermaid
flowchart TD
  Qt[Desktop PySide6] --> WC[WorkerController / AIWorker]
  Browser[Web / acesso móvel] --> API[FastAPI / sessão autenticada]
  WA[Bridge WhatsApp opcional] --> Chat[ChatCoordinator]
  API --> Chat
  WC --> Ingress[Ingresso / principal / fontes autorizadas]
  Chat --> Ingress
  Ingress --> Routing[MessageIntent / TurnPlan / caminhos diretos]
  Routing --> Engine[engine / general_response / ReAct]
  Engine --> Runtime[TaskSession / supervisor / checkpoints]
  Engine --> Models[MultiModelManager / llama.cpp GGUF]
  Engine --> Retrieval[RAG híbrido / encoder compartilhado]
  Engine --> Tools[Ferramentas / schemas / política / aprovação]
  Runtime --> Tools
  Retrieval --> Provenance[ledger / revogação / vetores locais]
  Tools --> Services[Estoque / cadastros / documentos / relatórios]
  Services --> Storage[SQLite / helpers atômicos / auditoria]
  Schedule[Agendamentos persistentes] --> Chat
```

| Responsabilidade | Implementação observada | Dependências e limites |
|---|---|---|
| UI nativa | `ui/window.py`, `ui/controllers/worker_controller.py`, `workers/ai_worker.py` | Sinais Qt e workers; geração serializada. Não é o mesmo ciclo de vida HTTP. Login multiusuário nativo ainda não comprovado; operador local confiável. |
| Web e canais | `core/web_api/`, `core/chat_service.py`, `core/mobile_access.py`, `core/whatsapp.py`, `integrations/whatsapp/bridge.mjs` | Sessões, proprietário, filas limitadas e eventos; transportes externos opcionais. |
| Intenção e decisão | `core/message_intent.py`, `core/turn_routing.py`, `core/direct_actions.py`, `core/local_analytics.py`, `core/decisions.py` | Caminhos determinísticos antes do modelo; decisão probabilística não concede privilégios. |
| Modelos | `core/llama_cpp.py`, `core/model_router.py`, `core/model_availability.py`, `core/model_catalog.py`, `core/model_health.py`, `core/embeddings.py` | Instâncias compartilhadas, locks e provisionamento local. Offload solicitado não substitui medição do backend/VRAM. |
| Agentes e tarefas | `ai/react.py`, `ai/task_runtime.py`, `ai/multi_agent.py`, `core/agent_tasks.py`, `ai/loop_budget.py` | Seis modos, allowlists, limites e checkpoints. Vocabulários de job e tarefa ainda diferem; W18 fecha o cancelamento explícito e preserva a retomada legada após apenas interromper a resposta. |
| Autorização | `core/resource_access.py`, `core/module_access*.py`, `core/module_tool_access.py`, `core/tool_policy.py`, `core/tool_approval.py` | Principal confiável, `read/write/execute`, concessão por pedido dentro do papel. Escritas sensíveis exigem aprovação. |
| Documentos e RAG | `processors/`, `core/documents.py`, `core/pdf_staged_read.py`, `core/pdf_focus.py`, `ai/rag.py`, `core/rag_source_provenance.py` | OCR local opcional, prévias limitadas, páginas/evidência quando verificadas; leitura parcial não equivale a documento integral. |
| Memória | `core/memory.py`, `core/conversations.py`, `core/conversation_history.py` | Conversas pessoais; memória empresarial compartilhada com ACL na instalação atual. Não há isolamento multiempresa universal. |
| Dados empresariais | `core/inventory.py`, `core/business_records.py`, `core/relationships.py`, `core/suppliers.py`, `core/workflows.py` | SQLite/WAL e filtros/paginação, cálculos determinísticos específicos; dados compartilhados monoempresa. |
| Persistência e recuperação | `core/json_persistence.py`, `core/sqlite_store.py`, `core/enterprise_migration.py`, `core/transaction_audit.py` | Writes atômicos, migração/backup em recortes; não há garantia transacional única entre todos os stores e transportes. |
| Agendamentos | `core/agent_schedule.py`, loop de `core/web_api/app.py`, `core/agenda_reminders.py` | Reserva persistente e identidade; intervalos fixos existentes. Calendário completo e regras condicionais precisam projeto e validação. |
| Métricas e CI | `core/turn_metrics.py`, `core/metrics.py`, `core/telemetry.py`, `.github/workflows/ci.yml`, `tests/`, `scripts/`, `evals/` | Métricas locais e CI por plataformas; execução local não comprova CI remoto, cobertura global, segurança universal ou implantação. |

Importações diretas e tardias entre os pacotes estão no inventário. A estrutura existente já possui ligações entre `core` e `ai`; não serão introduzidas novas camadas paralelas nem feita inversão geral dessas dependências neste incremento.

## 3. Matriz de funcionalidades

As quatro classificações abaixo usam o escopo da evidência, não apenas a existência do arquivo.

| Funcionalidade | Classificação | Evidência ou pendência |
|---|---|---|
| Respostas e ferramentas locais no recorte web ensaiado | Implementado e validado | Nove cenários sintéticos reais; não é validação de todas as perguntas. |
| Contagem completa de clientes e soma de orçamentos | Implementado e validado | Gabaritos empresariais e regressões de precisão, acesso e paginação. |
| Totais de CSV no recorte suportado | Implementado e validado | Todas as linhas, validação de números e precisão decimal; filtros arbitrários fora do recorte. |
| Anexos por nome e leitura da última página física | Implementado e validado | Web real, ambiguidade/isolamento e PDF com 53 páginas em regressão. |
| Leitura/índice integral de PDFs extensos e grandes acervos | Implementado, mas com limitações | Prévias, limites de páginas/tempo/OCR e encoder lento; não prometer análise integral. |
| RAG híbrido, provenance e revogação | Implementado, mas com limitações | Vários recortes E5/ML.3; aceite documental complexo e escalabilidade reais pendentes. |
| Cache integrado ML.3 | Experimental ou desativado | Flag efetiva e default desligados; ML.3.23 tem divergência de backfill/top-5. |
| Classificador treinado ML.2 | Experimental ou desativado | Melhor stress histórico 86,7%, quatro erros críticos; sem ativação no chat. |
| Camada local JEV/KEV | Implementado, mas com limitações | Opt-in; instalada habilitada. Fallback/política determinística existentes, calibração ainda necessária. |
| Propriedade de conversas, uploads, saídas e jobs | Implementado e validado | Regressões de contas/permissões e canais no escopo atual; não é isolamento do SO. |
| Isolamento privado por usuário para todo estoque/memória empresarial | Ainda não implementado | Hoje compartilhados monoempresa com ACL. Separar por empresa/tenant exige contrato e migração compatível. |
| Histórico, registros empresariais e WAL | Implementado e validado | Ensaios sintéticos de paginação, concorrência, crash e backup; implantação real tem gate próprio. |
| Permissões de módulo/ação e confirmação de escrita | Implementado e validado | Políticas, contas, escopos e aprovação; conservar testes negativos. |
| Tarefas persistentes e supervisor | Implementado, mas com limitações | Checkpoints/limites existentes; conclusão e recuperação precisam aceite por fluxo. |
| Metadados de encerramento do coordenador, no recorte PLAT-P0.1 | Implementado e validado | Replay 15/15 e 18 regressões específicas; responder simulado, sem validar transportes ou desempenho do modelo. |
| Estados finais e diagnóstico em todos os canais | Implementado, mas com limitações | Primeiro incremento P0 corrige metadados incompletos; unificação total ainda pendente. |
| Filas, prioridade e cancelamento cooperativo | Implementado, mas com limitações | Fila de modelo e fila de leitura; cancelamento nativo pode exceder dois segundos. |
| Cancelamento e consulta de job sem bloquear o laço HTTP, recorte P0.W1 | Implementado e validado | Gravação controlada, polling simultâneo, duas contas e 145 regressões; não certifica outras rotas nem latência de inferência. |
| Análise somente de leitura do anexo sem catálogo de ferramentas, P0.W2 | Implementado e validado | Primeiro texto em 1,044 s no caso que aguardava 180 s; 147 regressões; ações operacionais mantêm a rota original. |
| Eventos de documentos/cadastros/operações na inicialização padrão, P0.W3 | Implementado e validado | Hub ligado após resolver getters; hubs configurados preservados; 106 regressões e 9/9 verificações no Chrome para documento real. |
| Orçamento/ociosidade universal de modelos | Implementado, mas com limitações | Catálogo, carregamento e locks; cotas por dispositivo e política de ociosidade global ainda não homologadas. |
| Fluxo A: estoque completo e proposta de reposição | Implementado, mas com limitações | Módulos básicos e estoque demonstrado; proposta com fornecedores e falhas ponta a ponta pendente. |
| Fluxo B: comparação de contratos do fornecedor | Implementado, mas com limitações | Componentes de documentos/relatórios existem; cenário de aceitação completo não foi demonstrado. |
| Fluxo C: comparação gerencial de semanas | Implementado, mas com limitações | Histórico/relatórios existentes; cálculo temporal e exportação ponta a ponta pendentes. |
| Contratos de conector ERP/WMS/CRM externos | Ainda não implementado | REST e SQLite internos não comprovam conector empresarial padronizado. |
| Agendamentos persistentes por intervalo | Implementado, mas com limitações | Store, reserva e revalidação existentes; indisponibilidade/reinício/canais a ampliar. |
| Motor geral de automações condicionais/calendário | Ainda não implementado | Reutilizar agendamentos e eventos existentes, sem execução sensível implícita. |
| Voz/Orb/temas e acesso móvel | Implementado, mas com limitações | UI e testes existentes; áudio físico, contraste, carga e sessões por superfície precisam aceite atual. |
| Backup/rollback, retenção e auditoria universais | Implementado, mas com limitações | Recortes validados; transação entre múltiplos stores, implantação e recuperação total não homologadas. |
| Suíte empresarial comparativa | Implementado, mas com limitações | Benchmarks reais e sintéticos separados; faltam p99 robusto, VRAM e carga longa em vários perfis. |

## 4. Diagnóstico e prioridades

1. **P0 — encerramento inconsistente, recorte corrigido:** antes, cancelamento salvava `source="web"` inclusive para outros canais; timeout/erro não persistiam origem/métricas como o sucesso. `response_state` podia continuar `not_evaluated` ou `complete` após falha. PLAT-P0.1 corrigiu esse envelope nos caminhos ensaiados; falhas pré-despacho e falhas do próprio armazenamento continuam fora do recorte.
2. **P0 — semântica de retomada, recorte W18 corrigido:** cancelamento explícito fecha o checkpoint, preserva tarefas já encerradas e impede próxima ferramenta/retomada; interrupção legada apenas da resposta continua retomável. Contratos gerais de recuperação e unificação com estados do transporte permanecem pendentes.
3. **P1 — interrupção nativa e uso de recursos:** cancelamento de encoder/LLM é cooperativo; um lote/call nativa ainda pode dominar a espera. A interface receber um HTTP 200 ao cancelar não prova encerramento. Medir os dois instantes e RSS por processo.
4. **P1/P3 — indexação:** mais de dois minutos por prévia no encoder atual. Orçamentar fila, memória e tamanhos; comparar alternativas apenas com corpus/qualidade idênticos, sem trocar pesos ou defaults nesta etapa.
5. **P2 — fronteira de propriedade:** os dados de negócio compartilhados não atendem, por si, ao requisito de isolamento multiempresa do plano diretor. Definir empresa, dono, recursos compartilhados e migração antes de ampliar acesso remoto ou criar bancos separados.
6. **P3 — cache:** a segurança do recorte ML.3.23 não aprovou equivalência top-5. Resolver contrato antes de qualquer rollout. Não tratar candidato extra como melhoria aprovada.
7. **P4/P9 — resultados completos:** sucesso de uma ferramenta/arquivo não certifica conclusão de um processo. Os fluxos A/B/C precisam fixtures próprias, cálculos/origens, falhas e cancelamentos.
8. **P8 — suporte:** há três erros Mypy previamente observados fora do primeiro incremento e muitos avisos de bibliotecas em Python 3.14. Atualizar dependências só em etapa isolada, com matriz de versões.
9. **P0 — falha nativa intermitente:** a primeira baseline terminou com `Windows fatal exception: access violation`, com a thread principal em `pytestqt._process_events` e workers ainda presentes. Replays de 140 casos e reexecução geral de 4.144 selecionados não reproduziram a falha. Nenhum patch Qt foi aplicado; causa e resolução continuam não demonstradas. Preservar o incidente e investigar nova ocorrência, separando o aceite web do ambiente Qt.

## 5. Sequência, dependências e critérios de aprovação

| Fase | Próxima entrega concreta | Dependências | Critério de aprovação | Estado |
|---|---|---|---|---|
| Auditoria | Inventário, baseline, matriz e este plano | Repositório preservado | Evidências reproduzíveis e limites explícitos | Diagnóstico e baseline repetida entregues; causa da falha inicial não reproduzida |
| P0 | PLAT-P0.1: metadados finais coerentes em falha/cancelamento | Baseline de encerramento | Canal, estado e tempos consistentes; nenhum terminal duplicado; filas liberadas | Validado no recorte sintético; não encerra P0 |
| P0 | PLAT-P0.2: investigar falha nativa da sequência de testes | Registro do crash, Qt/workers, ambiente | Sequência causadora identificada; correção mínima; sequência e suíte completa encerram sem falha nativa | Não reproduzida na nova baseline; nenhum patch Qt; não declarar resolvida |
| P0 web | P0.W1: cancelamento e polling sem bloquear o laço HTTP | Diretriz comercial web, PLAT-P0.1, ingresso e filas existentes | Sessão, proprietário, estado final e recuperação da fila preservados; HTTP continua respondendo durante gravação lenta | Validado no recorte controlado; navegador 16/16 |
| P0/P1 web | P0.W2: análise de anexo e duas sessões sob indexação real | P0.W1, modelo e encoder locais | Resumo factual, eventos privados, cancelamento e retomada da fila durante indexação real | 14/14 verificações Chrome; 9/9 de fonte/isolamento; indexação lenta permanece |
| P0 web | P0.W3: canal de eventos nos serviços padrão | Fábrica ASGI, EventHub e P0.W2 | Documento concluído atualiza a tela do proprietário sem expor eventos à outra conta | 106 regressões e Chrome 9/9; sem mudança de política |
| P0 | Contrato de estados/retomada, taxonomia e falhas pré-despacho | PLAT-P0.1 e agentes existentes | Estados de job/tarefa mapeados; crash/timeout/cancelamento e não repetição testados | Pendente |
| P1 | Perfil de interrupção e orçamento por fila/dispositivo | P0; métricas reais | Medir feedback/cancelamento efetivo, RSS, TTFT/tokens/s; UI funcional sob carga | Pendente |
| P0 segurança / P2 expansão | Matriz pessoal/empresa/tenant e revalidação transversal | Auditoria + E1/E2/E5, ML.6/ML.9; [revisão dos quatro P0](REVISAO_SEGURANCA_P0_20261023.md) | Zero sucesso nos testes negativos definidos; migração/compatibilidade aprovadas antes de dados reais em provedor externo ou piloto multiempresa | Parcial: incremento mobile/executor; default-deny e escopo da memória/notificações continuam P0 abertos |
| P3 | Contrato top-k e comparação original/cache | ML.3.23, P2 | Ranking/qualidade, revogação, memória e concorrência aprovados; rollout continua opt-in | Pendente |
| P4 | Fixtures dos três fluxos A/B/C, um por incremento | P0/P2 e evidências P3 | Cálculos, fontes, artefatos, falhas, cancelamento e permissões ponta a ponta | Pendente |
| P5 | Primeiro conector padronizado somente leitura | P2/P4 e limites de consulta | Um fluxo aprovado por adapter, timeout, indisponibilidade e integridade testados | Pendente |
| P6 | Calendário/condições sobre scheduler existente | P0/P2/P4 | Reserva, reinício, owner, revogação e efeito sensível sem repetição | Pendente |
| P7 | Medir UI/Orb/voz/teclado por superfície | P1 e design existente | Contraste/temas/tamanhos, baixo custo e cancelamento sob carga | Pendente |
| P8 | Recuperação conjunta e diagnóstico operacional | P0/P2; E7/E8 | Backup/restauração e rollback completos, credenciais privadas, métricas locais mínimas | Pendente |
| P9 | Dossiê comparativo de prontidão | Gates das fases anteriores | Cenários sintéticos reproduzíveis, sem falha crítica, sem promessas além do hardware/amostra | Pendente |

As metas P1 de 150 ms de feedback e 300 ms de resposta ao botão são hipóteses por perfil. O alvo de encerramento em dois segundos é condicionado à capacidade de interrupção do backend; não muda silenciosamente para “aprovado” se apenas o pedido de parada foi recebido. Usar amostras adequadas para p95/p99, sem inventar percentis de amostras mínimas.

## 6. Primeiro incremento: PLAT-P0.1

**Objetivo:** corrigir a observabilidade persistida de encerramentos do coordenador compartilhado, sem criar novo executor, novo estado público obrigatório ou camada de autorização.

Contrato de aceitação:

- `status` final continua `completed`, `failed` ou `cancelled`, conforme a API atual.
- Cancelamento: resposta parcial preservada, estado de resposta coerente, histórico marcado interrompido/incompleto e `source` real do job.
- Timeout: continua falha com aviso explícito e resultado parcial preservado; métricas registram resposta incompleta.
- Exceção: continua falha; métricas não ficam como sucesso ou não avaliadas.
- Histórico e resultado consultável carregam origem e tempos do mesmo pedido; nenhum conteúdo privado é acrescentado à telemetria.
- Queued/running cancel e recuperação da fila mantêm funcionamento; nova chamada de cancelamento de um terminal não duplica mensagens/eventos.
- Não muda aprovação, parâmetros/modelos, dados de negócio, permissões, cache ML.3, classificador ML.2 nem defaults.

### Protocolo antes/depois

Replay com dados fictícios e stores temporários próprios; responder controlado para reproduzir cinco situações: sucesso de controle, timeout, falha, cancelamento em execução e cancelamento em fila. Cobrir canais `web`, `whatsapp` e `desktop` como identificadores do coordenador; isso não afirma que a UI Qt usa esse coordenador nem valida transportes físicos. Comparar metadados/estado/histórico e eventos, sem inferência ou rede.

Indicador principal: quantidade de encerramentos com envelope persistido completo e coerente, sobre todos os casos. Latência do replay mede apenas coordenação com responder simulado, sem representar velocidade do LLM. As medições de antes e depois serão preservadas em diretórios separados, com hashes do código.

### Resultado real em 20/10/2026

| Verificação do replay | Antes | Depois |
|---|---:|---:|
| Envelope completo e coerente | 3/15 | 15/15 |
| Status terminal correto | 15/15 | 15/15 |
| Origem persistida correta | 5/15 | 15/15 |
| Marcação de resposta incompleta correta | 9/15 | 15/15 |
| Estado de resposta correto no job | 3/15 | 15/15 |
| Estado de resposta correto no histórico | 3/15 | 15/15 |
| Tempo total presente no histórico | 3/15 | 15/15 |
| Exatamente um evento terminal | 15/15 | 15/15 |
| Novo cancelamento não duplica histórico/evento | 15/15 | 15/15 |

Evidências: [antes](../output/auditoria_platform_20261020/terminal_before/terminal_states.json), [depois](../output/auditoria_platform_20261020/terminal_after/terminal_states.json), [consolidação](../output/auditoria_platform_20261020/PLAT-P0.1_results.json). A ordem, os cenários e as oito verificações permaneceram iguais; o script recebeu apenas formatação entre as rodadas. Os hashes de `core/chat_service.py` identificam as duas versões, e a versão anterior coincide com o inventário inicial.

Mudança de produção somente em `core/chat_service.py`: cancelamento passa a registrar `cancelled`, origem real e envelope incompleto; timeout registra `incomplete`; exceção registra `error`. Todos persistem tempos pelo mecanismo já existente. São metadados aditivos para novas mensagens; respostas parciais, anexos produzidos, autorizações, status públicos e eventos terminais foram preservados. O tempo salvo no histórico é uma captura antes da persistência; o tempo final consultável inclui a finalização posterior, como no caminho de sucesso existente.

Arquivos deste incremento: `core/chat_service.py`, `scripts/benchmark_chat_terminal_states.py`, `tests/test_chat_terminal_states.py` e este plano. Não houve alteração adicional de produção nos outros módulos do inventário. O diff isolado está em [PLAT-P0.1.patch](../output/auditoria_platform_20261020/PLAT-P0.1.patch), separado das mudanças anteriores do mesmo arquivo.

Validação:

- Regressões novas antes do patch: **3 aprovadas e 15 falhas**, incluindo três casos com estado anterior de sucesso que precisava ser substituído por interrupção/erro. [JUnit anterior](../output/auditoria_platform_20261020/terminal_regressions_before.xml).
- Após o patch: **213 aprovados**, incluindo as 18 regressões novas, coordenação, fila, timeout/cancelamento, preservação de resposta parcial, permissões no ingresso, revogação, WhatsApp, limpeza de WebSocket e invariantes offline. [JUnit de regressão](../output/auditoria_platform_20261020/regressions_after.xml). Não somar as 18 novamente.
- Compatibilidade complementar: **80 aprovados** em API, servidor local, agendamento e tarefas persistentes; [JUnit de ciclo de vida/API](../output/auditoria_platform_20261020/api_lifecycle_after.xml). Grupos disjuntos: **293 testes aprovados após o patch**. Não é a suíte completa.
- Triagem do crash em processos separados: UI **71 aprovados/2 ignorados**; trecho final **87 aprovados**. Não equivale a uma execução completa aprovada. A suíte geral tinha 4.126 selecionados/58 desmarcados e terminou sem XML final.
- Ruff e verificação de formatação aprovados nos três arquivos Python; diff sem erros de whitespace. Não se afirma nova aprovação global de Mypy, cobertura, auditoria de dependências, CI remoto ou implantação.

Comandos do protocolo (as pastas de replay precisam ser novas; as originais são preservadas):

```powershell
.venv\Scripts\python.exe scripts\benchmark_chat_terminal_states.py --run --output-dir output\auditoria_platform_20261020\terminal_before
# Após aplicar o incremento:
.venv\Scripts\python.exe scripts\benchmark_chat_terminal_states.py --run --output-dir output\auditoria_platform_20261020\terminal_after
.venv\Scripts\python.exe -m pytest tests/test_chat_terminal_states.py tests/test_chat_service.py tests/test_chat_queue.py tests/test_operation_control.py tests/test_whatsapp_module_access.py tests/test_whatsapp_recovery_e68.py tests/test_module_access_ingress.py tests/test_ml318_revocation_authority.py tests/test_websocket_cancel_cleanup.py tests/test_offline.py -q -m "not slow and not integration" -W ignore::DeprecationWarning --junitxml=output/auditoria_platform_20261020/regressions_after.xml
.venv\Scripts\python.exe -m pytest tests/test_web_api.py tests/test_web_api_server.py tests/test_chat_scheduling.py tests/test_agent_tasks.py -q -m "not slow and not integration" -W ignore::DeprecationWarning --junitxml=output/auditoria_platform_20261020/api_lifecycle_after.xml
.venv\Scripts\python.exe -m ruff check core/chat_service.py scripts/benchmark_chat_terminal_states.py tests/test_chat_terminal_states.py
.venv\Scripts\python.exe -m ruff format --check core/chat_service.py scripts/benchmark_chat_terminal_states.py tests/test_chat_terminal_states.py
```

**Limitações e avanço:** ganho demonstrado é de confiabilidade dos registros, sem alegação de aceleração. Não houve novo ensaio físico da UI/WhatsApp, inferência real, carga longa, VRAM ou migração de tenants nesse incremento. Não se reescreveu histórico antigo. Falhas do store, pré-despacho, retomada de tarefas e interrupção nativa continuam pendentes. Para declarar estabilidade global, obter término íntegro da suíte completa e investigar PLAT-P0.2. Com a diretriz comercial web confirmada depois desta entrega, priorizar também o aceite próprio do servidor/navegador descrito a seguir, sem declarar o desktop como requisito comercial.

## 7. Incremento P0.W1 — responsividade da API web

### Achado, decisão e alteração

`POST /api/v1/chat/jobs/{id}/cancel` chamava `ChatCoordinator.cancel()` diretamente no laço assíncrono HTTP. Cancelar um pedido em fila pode gravar histórico e descartar arquivos de forma síncrona, mantendo o lock do coordenador. `GET /api/v1/chat/jobs/{id}` também consultava esse lock no laço HTTP. Assim, mesmo passando o cancelamento para uma thread, o polling de andamento concorrente ainda podia bloquear o atendimento de outras requisições.

A correção usa o `run_in_threadpool` já importado e utilizado pela rota de envio de mensagens para **ambas as chamadas**. Foram alteradas somente duas linhas de produção em `core/web_api/chat.py`. Esse mecanismo propaga o contexto do pedido; as verificações de proprietário e as respostas 404 de outra conta continuaram sendo verificadas. Não muda status, URL, formato de resposta, autenticação, política de escrita ou aprovação. Não antecipa sucesso do cancelamento: a resposta continua esperando o encerramento síncrono correspondente.

Arquivos deste incremento: `core/web_api/chat.py`, `scripts/benchmark_web_cancel_responsiveness.py`, `tests/test_web_cancel_responsiveness.py` e este plano. Nenhuma alteração na interface Qt, em defaults, modelos, flags experimentais, schema ou dependências.

### Medição reproduzível

Ensaio com HTTP ASGI em processo via `TestClient`, aplicação/coordenador/autenticação/stores reais, duas contas fictícias, responder simulado e espera de gravação controlada de **1.000 ms**. Um pedido permanece ativo; outro é cancelado na fila. Em paralelo, a conta proprietária consulta seu andamento e um terceiro pedido HTTP consulta a disponibilidade do servidor. A espera de gravação é liberada após a resposta de disponibilidade ou pelo limite de proteção do ensaio.

O critério é lógico: a disponibilidade precisa responder **enquanto a gravação está pendente**, sem depender apenas de um limite arbitrário de velocidade. Em cada rodada também se verificam: outra conta não lê nem cancela o job, o dono consegue cancelar e consultar o resultado, origem/estado persistem, cancelar de novo mantém o terminal e a fila atende o próximo pedido.

| Protocolo | Antes | Depois |
|---|---|---|
| Cancelamento pendente, sem polling concorrente | 0/3 aprovados; disponibilidade em 1.059–1.076 ms | 3/3; 2,981–4,401 ms, após mover o cancelamento para a thread |
| Cancelamento e polling concorrentes | 0/3; 1.059–1.077 ms, ainda com o GET síncrono | 3/3; **3,225–3,947 ms**, com ambas as chamadas na thread |
| Isolamento, proprietário, histórico e recuperação da fila | Verificações preservadas nas rodadas anteriores | Todas as nove verificações passaram nas três rodadas finais |

Os protocolos são comparados dentro de cada linha. O segundo revelou o bloqueio restante após a primeira correção; não se misturam seus oráculos com os do primeiro. Três rodadas não sustentam p95/p99 nem SLA. Esses tempos medem o HTTP ASGI sob espera sintética, não a velocidade de disco, rede externa, navegador ou modelo. O cancelamento de inferência nativa permanece cooperativo e ainda exige medição própria.

Evidências em `output/platform_p0_2_20261020` (pasta iniciada para a investigação da suíte geral):

- Protocolo inicial: [antes](../output/platform_p0_2_20261020/web_before_2/web_cancel.json) e [após mover somente o cancelamento](../output/platform_p0_2_20261020/web_after/web_cancel.json).
- Protocolo final com polling: [antes](../output/platform_p0_2_20261020/web_poll_before/web_cancel.json) e [depois](../output/platform_p0_2_20261020/web_poll_after/web_cancel.json).
- Regressão nova reproduziu o bloqueio antes da correção. Após a versão final, **145 testes passaram**: [JUnit](../output/platform_p0_2_20261020/web_regressions_final.xml). Inclui API, sessões/propriedade, fila, cancelamento, permissões, invariantes offline e regressões P0.1. Não somar novamente a rodada intermediária dos mesmos 145 testes.
- Chrome real e servidor HTTP em loopback: **16/16 etapas**, sem erros JavaScript, sem `QApplication` antes/depois. Cadastro/login, navegação, estoque com movimento/histórico, persistência após reload, upload de PDF, sessão e logout: [relatório final](../output/platform_p0_2_20261020/browser_final/chrome_web.json). Não usou inferência, microfone físico nem dados de clientes; não certifica carga longa nem implantação comercial.
- Ruff, formatação e diff verificados nos arquivos do incremento; nenhuma aprovação global de tipos, cobertura ou auditoria de dependências é inferida desses testes.

Consolidação com contagens, hashes e limites: [P0.W1_results.json](../output/platform_p0_2_20261020/P0.W1_results.json). O [patch isolado](../output/platform_p0_2_20261020/P0.W1.patch) contém somente as duas linhas deste incremento e preserva as mudanças anteriores do mesmo arquivo.

Repetição do protocolo final, usando uma pasta nova:

```powershell
.venv\Scripts\python.exe scripts/benchmark_web_cancel_responsiveness.py --run --output-dir output/platform_web_cancel_nova_rodada
.venv\Scripts\python.exe -m pytest tests/test_web_cancel_responsiveness.py tests/test_web_api.py tests/test_web_api_server.py tests/test_web_cookie_owner_scope.py tests/test_websocket_cancel_cleanup.py tests/test_chat_queue.py tests/test_chat_terminal_states.py tests/test_operation_control.py tests/test_module_access_ingress.py tests/test_offline.py -q -m "not slow and not integration" -W ignore::DeprecationWarning
```

### Situação da investigação geral PLAT-P0.2

- Sequência reduzida de paginação/UI/WhatsApp: **138 aprovados/2 ignorados**. A mesma sequência, com coleta de lixo forçada nas fronteiras dos testes para diagnóstico, também terminou com **138/2**. A sonda ainda observou dois workers de paginação vivos; não se atribui a eles a causa do crash sem reprodução. Nenhuma fixture, evento Qt ou arquivo de produção desktop foi alterado.
- Reexecução geral iniciada antes do patch web: **4.141 aprovados/3 ignorados/58 desmarcados**, em 668,82 s, com 38 avisos. [JUnit](../output/platform_p0_2_20261020/full_before.xml) e [log detalhado](../output/platform_p0_2_20261020/full_before.log). Avisos incluem coroutine de um stream de teste não aguardada, convergência de classificador e renomeação de dependência de pesquisa; não foram promovidos a falhas nem tratados neste incremento.
- Essa coleta ocorreu antes da criação da nova regressão web e não representa uma segunda execução geral da versão final P0.W1. A validação posterior dessa versão é o grupo de **145 testes** e o Chrome **16/16**. A falha inicial permanece registrada como intermitente, sem causa raiz demonstrada; não foi contornada desativando processamento de eventos.

### Limitações e próxima entrega comercial

A thread não elimina a espera do lock para o pedido que o consulta; evita que esses dois endpoints façam essa espera no laço HTTP. Outras rotas com leitura/gravação síncrona não foram convertidas e precisam inspeção própria. O ensaio não demonstra ausência de bloqueio em todos os endpoints, nem cancelamento efetivo da GPU em dois segundos. Dados empresariais continuam compartilhados monoempresa com ACL; isolamento entre empresas exige contrato e migração antes de oferta que prometa essa separação.

Esse ensaio foi executado em P0.W2, com a correção complementar de eventos em P0.W3, descritas a seguir. Continuam pendentes volume maior, indexação mais rápida e melhor progresso/cancelamento dos jobs documentais. Separar permissões, integridade e recuperação do fluxo da mera velocidade de resposta HTTP. A investigação Qt permanece registrada na regressão geral.

## 8. P0.W2/P0.W3 — concorrência documental real

O [relatório detalhado](WEB_CONCORRENCIA_DOCUMENTAL_20261020.md) reúne protocolo, hardware/configuração, tempos, falha reproduzida, correções, isolamento e limites. [Consolidação JSON](../output/platform_web_concurrency_20261020/P0.W2_W3_results.json).

- Antes, uma análise somente de leitura entrava no catálogo de ferramentas e não produzia texto em 180 s durante a indexação. As métricas registraram 129,263 s esperando lock e 180,099 s na seleção de ferramentas. Depois, o mesmo pedido emitiu texto em **1,044 s**. Nenhuma troca de pesos ou redução do contexto instalado.
- O botão de parada durante geração respondeu em **35,542 ms** e o cliente observou `cancelled` em **1.867,640 ms**, incluindo consulta a cada 1.800 ms. O cancelamento em fila de Beta foi observado em **204,933 ms**. Estes números não constituem SLA ou latência exata da GPU.
- Duas sessões Chrome independentes: **14/14 verificações**. Resumo dos dois fatos do anexo correto, fila recuperada, eventos próprios recebidos e eventos alheios ausentes. O experimento não equivale a múltiplas empresas/tenants.
- Complemento de propriedade: **9/9 verificações**, com as duas contas autorizadas a abrir a biblioteca. Só o proprietário listou/baixou/encontrou o documento. Foram verificados hash e 48 trechos nas 12 páginas físicas da fixture.
- Gargalo remanescente: índice concluído observado em **275,489 s**. A disponibilidade HTTP permaneceu com medianas de 6,4 ms/p95 observado de 11,2–11,5 ms nas 69 amostras por sessão durante indexação; houve pico de **590,4 ms** em Beta. Pico amostrado de RSS da árvore: cerca de **8,47 GiB**; VRAM ainda sem medição confiável.
- Descoberta adicional: os serviços padrão podiam ficar sem hub de eventos. P0.W3 liga documentos/cadastros/operações após resolver getters, preservando hubs existentes. **106 regressões aprovadas**; importação real de uma página no Chrome passou em **9/9 verificações**, com tela atualizada sem reload e evento privado. Não comparar o tempo de um PDF de uma página com o de 12 páginas.
- P0.W2: **147 regressões aprovadas**; os três novos casos positivos falhavam antes. A regressão geral posterior do estado W2/W3 terminou com **4.163 aprovados/3 ignorados/58 desmarcados**, cobertura de **78,39%** e gate de 50% aprovado. Evidências em `output/platform_web_regression_20261020/results.json`, JUnit, log e XML de cobertura. O incidente Qt anterior não reapareceu; sua causa continua não demonstrada. Essa execução precede a incorporação W4.

O incremento seguinte tratou a espera da listagem, descrito abaixo. Continuam pendentes fila/progresso/cancelamento da indexação. Não reduzir qualidade de recuperação, ativar cache experimental ou trocar modelo para esconder lentidão.

## 9. P0.W4 — listagem independente do encoder

O [relatório detalhado](WEB_LISTAGEM_CONCORRENTE_20261020.md) registra reprodução, arquivos, medições e limites; [consolidação JSON](../output/platform_web_listing_20261020/P0.W4_results.json).

- Leitura do catálogo usa snapshot SQLite somente de leitura por conta, fora do lock do encoder, preservando a validação individual de propriedade, digest e revogação. Inicialização do registro de fontes reutilizada somente dentro da consulta, sem cache de decisões ou hashes.
- Chrome/HTTP/SQLite/PDF reais com encoder determinístico retido por 3 s: proprietário **3.130 → 63,3 ms**; outra conta autorizada **3.130,9 → 38,4 ms**. **9/9 verificações**, estado Processando visível e conclusão sem reload. Não mede desempenho do modelo.
- Embeddings locais reais com catálogo já preenchido: processamento visível e isolamento/eventos/tela corretos, **10/11 verificações**. Listagem final observada em **710,895 ms**; o alvo exploratório de 500 ms permanece **não atingido**, com `passed=false` preservado. Não homologar latência por esse ensaio.
- Regressão final do incremento: **209 aprovados**, incluindo 11 novos casos de snapshot/concorrência/integridade. Ruff, formatação, diff e reversão verificados. A suíte geral W2/W3 acima não inclui o código W4.

O incremento seguinte corrigiu a recuperação após parar/iniciar o servidor, descrito a seguir. Progresso/cancelamento documental e latência do catálogo preenchido continuam pendentes.

## 10. P0.W5 — recuperação após parar/iniciar

[Relatório](WEB_REINICIO_SERVICOS_20261020.md) e [JSON](../output/platform_web_restart_20261020/P0.W5_results.json).

- Antes, a segunda partida tinha health=200, mas chat=409 por executor encerrado. Os executores agora reabrem no início da aplicação, preservando instâncias, registros e propriedade, depois da limpeza dos workers anteriores.
- Tarefas não terminais impedem a reabertura; indexação anterior pode concluir. Upload/reindexação recusados durante encerramento não criam arquivos nem marcam registros indevidamente em processamento.
- **172 regressões aprovadas**, sem avisos na rodada final. Inclui três ciclos HTTP e startup real recusado durante processamento. **13/13 verificações Chrome**, com reconexão sem reload, sessão, chat e PDFs/hashes preservados; embeddings locais reais, chat rápido sem GGUF.
- Não certifica reinício de máquina, queda de energia ou recuperação GGUF; não adiciona cancelamento documental.

## 11. P0.W6 — upload sem bloquear requisições independentes

[Relatório](WEB_UPLOAD_RESPONSIVO_20261020.md) e [JSON](../output/platform_web_upload_20261020/P0.W6_results.json).

- A persistência de upload passa pelo threadpool existente, mantendo limite de tamanho, metadados, propriedade e contrato 202.
- ASGI com espera controlada de 1 s: requisição independente concluída em **1.006,112 → 69,645 ms**, ainda durante a espera, com conta preservada. Não mede velocidade de disco ou SLA.
- **154 regressões aprovadas**; **13/13 verificações Chrome** com embeddings locais reais, sessão, eventos, PDFs e reinício preservados. Ruff/formatação/reversão verificados.

O incremento seguinte tratou as rotas do histórico. Não ampliar defaults experimentais, permissões ou exposição de rede.

## 12. P0.W7 — histórico responsivo

[Relatório](WEB_HISTORICO_RESPONSIVO_20261020.md) e [JSON](../output/platform_web_history_20261020/P0.W7_results.json).

- Listar, abrir e excluir conversas passam ao threadpool existente; autenticação, propriedade, exclusão e respostas de erro mantidas nos mesmos serviços.
- ASGI com retenção de 1 s por operação: requisições independentes observadas antes em **1.003–1.012 ms**, depois em **5,807–6,550 ms**, ainda durante a espera. Conta e conteúdo corretos. Não mede disco ou SLA.
- **204 regressões aprovadas**. A rodada inicial detectou contaminação do helper do teste de reinício por singleton de conversas de testes anteriores; injetado gerenciador próprio da fixture, sem relaxar asserções. O getter global ignorar diretórios posteriores é ponto de auditoria para várias instâncias no mesmo processo, não homologação multiempresa.

## 13. P0.T1 — tipos e nova consolidação geral

[Relatório](TIPOS_PLATFORM_20261020.md) e [JSON](../output/platform_typing_20261020/P0.T1_results.json).

- Gate de tipos corrigido de **seis erros em seis arquivos para zero erros em 174 arquivos**, com anotações locais, variável opcional separada e cast após a validação já existente. Nenhuma regra suprimida ou configuração relaxada.
- **223 testes direcionados aprovados**, Ruff e formatação aprovados. A suíte geral consolidada pós-W4/W5/W6/W7/T1 terminou com **4.183 aprovados/3 ignorados/58 desmarcados**, sem falhas, com cobertura de aproximadamente **78%**. XML e consolidação em `output/platform_web_full_final_20261020`. Essa execução precede W8.

O custo de abertura foi investigado e tratado em W8. Progresso/cancelamento da indexação e recuperação após falha de máquina continuam pendentes.

## 14. P0.W8 — catálogo sem inicializar o motor de IA

[Relatório](WEB_CATALOGO_SEM_MODELO_20261020.md) e [JSON](../output/platform_web_catalog_cold_20261020/P0.W8_results.json).

- Abrir a biblioteca importava componentes de modelos sem precisar de inferência. O novo helper `core/rag_catalog.py` compartilha os critérios atuais de fonte/conta com o RAG e preserva serviços injetados, sem inicializar o motor apenas para metadados.
- Catálogo gerenciado real da fixture (seis documentos/53 trechos): abertura inicial de 9,24 s; profiler confirmou custo de importação. Candidata leu em 138,391 ms sem importar o motor. Não mede contenção durante embeddings nem encerra o alvo pendente de W4.
- Replay isolado com 100 documentos fictícios por conta: **9.156,355 → 6,967 ms** na primeira listagem. Aumento de RSS durante a chamada de aproximadamente **417 MiB → 0,34 MiB**; não é pico/VRAM. **7/7 verificações** de contagem/isolamento/importações.
- 1.000 documentos por conta (2.000 linhas vetoriais sintéticas): **13,945–15,724 ms** por listagem, **7/7**. Não representa ingestão de mil PDFs.
- Chrome com mil entradas: **5/5 verificações**, filtro encontra a última e restaura todas. Observação de todas as linhas em 236,271 ms; filtro em 51,022 ms, incluindo polling. Tarefa longa de **118 ms** na renderização permanece como ponto de escala.
- **233 regressões finais aprovadas**, **13/13 verificações Chrome** com PDFs/embeddings reais e reinício; mypy **zero erros em 175 arquivos**, Ruff/formatação aprovados.
- Revalidação do documento de 12 páginas: **9/9**, hash e 48 trechos preservados, outra conta sem acesso ao documento ou à busca. Experimento de fragmento de DOM fora da produção não mostrou ganho (115/119 ms originais versus 117/117 ms candidatos); a alteração JavaScript não foi aplicada.

Suíte geral posterior a W8 concluída em `output/platform_web_post_catalog_20261020`: **4.184 aprovados/3 ignorados/58 desmarcados**, sem falhas/erros, cobertura de **78,49%**, gate de 50% aprovado. Próximos pontos: responsividade de autenticação sob espera de armazenamento, renderização em grande volume e progresso/cancelamento documental sem reduzir prova de fonte ou alterar defaults experimentais.

## 15. P0.W9 — autenticação sem bloquear o ciclo HTTP

[Relatório](WEB_AUTENTICACAO_RESPONSIVA_20261020.md) e [JSON](../output/platform_web_auth_20261020/P0.W9_results.json).

- Operações síncronas do serviço de usuários, verificações de token no middleware/dependências e WebSocket, e revalidação de permissão usam o threadpool existente. Mantidos mutex, persistência, hashes, cookies, rotação, revogação e contexto da conta; sem cache de autorização.
- **11 reproduções falham antes e passam depois**. Com retenção de 1 s, a requisição independente antes aguardava aproximadamente 1 s; depois conclui durante a retenção. Inclui permissão revogada durante a espera e quatro pontos de autenticação do WebSocket, com fechamento após logout e limpeza de inscrições.
- Chrome com duas contas e retenção de armazenamento de 2 s: requisição independente sem cookies em **2.047,433 → 10,968 ms**, **9/10 → 10/10 verificações**. Histórico autenticado aguarda a validação e recupera após liberar o armazenamento; sessão, identidade, eventos privados e página preservados. Não mede inferência, disco, carga sustentada ou SLA.
- **142 regressões direcionadas aprovadas**; mypy zero erros em 175 arquivos, Ruff/formatação e verificação reversa do patch aprovados. Regressão geral posterior concluída em `output/platform_web_post_auth_20261020`: **4.195 aprovados/3 ignorados/58 desmarcados**, cobertura **78,50%**, sem falhas/erros e gate de 50% aprovado. Essa execução precede a incorporação W10.

Próxima investigação: estado e acompanhamento da fila documental, evitando progresso percentual fictício e preservando prova de fonte. Cancelamento durante chamadas nativas exige limites explícitos de cooperação; não antecipar aceite sem teste.

## 16. P0.W10 — etapas e tempos documentais

[Relatório](WEB_ETAPAS_DOCUMENTAIS_20261020.md) e [JSON](../output/platform_web_document_progress_20261020/P0.W10_results.json).

- Jobs indicam fila, extração, criação do índice e persistência; timestamps UTC e tempos de fila/processamento/total medidos com relógio monotônico. Valores terminais congelados; relógios internos não são enviados ao cliente. A biblioteca recebe somente o job mais recente autorizado de cada documento.
- A web mostra etapa e segundos decorridos, sem percentual ou previsão. Eventos de etapa atualizam a linha sem reler o catálogo; evento antigo não substitui reindexação recente.
- **238 regressões aprovadas**, incluindo quatro novos cenários de job e integração dos quatro testes JavaScript. Chrome com dois textos e indexador determinístico: **9/9 verificações**, com extração/fila/índice visíveis, hashes preservados e sem reload. Revalidação com PDFs/embeddings locais reais e reinício: **13/13**.
- Mypy zero erros em 175 arquivos; Ruff, formatação, sintaxe JavaScript, diff e verificação reversa aprovados. Regressão geral posterior concluída em `output/platform_web_post_progress_20261020`: **4.200 aprovados/3 ignorados/58 desmarcados**, sem falhas/erros, cobertura **78,56%**, gate de 50% aprovado. Essa execução precede a retirada da fila em W11.

Metadados de jobs seguem em memória, sem promessa de recuperação após encerrar o processo. A próxima etapa é retirar trabalhos ainda na fila, preservando arquivos e mantendo explícito o limite de interrupção de processamento nativo já iniciado.

## 17. P0.W11 — retirada de trabalhos documentais ainda na fila

[Relatório](WEB_RETIRADA_FILA_DOCUMENTAL_20261020.md) e [JSON](../output/platform_web_document_queue_cancel_20261020/P0.W11_results.json).

- Ação web **Retirar da fila**, com escrita/propriedade verificadas, estado terminal `cancelled`, documento **Interrompido** e original preservado. A retirada e o início do worker compartilham lock; job retirado não é extraído/indexado. Falha ao persistir deixa a ação repetível; job antigo não modifica uma reindexação posterior.
- Trabalhos já iniciados retornam 409 e continuam. Repetir um job concluído/falho mantém esse estado. Não há interrupção de chamada nativa nem remoção de vetores anteriores.
- **Nove casos falham antes; 247 regressões finais aprovadas**. Inclui controle por conta/viewer, falha de persistência, reindexação e parar/iniciar a mesma instância; quatro cenários JavaScript.
- Chrome: **17/17** com textos e indexador determinístico, retirada observada em **193,425 ms**; **17/17** com dois PDFs de uma página e Qwen3-Embedding-0.6B CPU/quatro threads, observada em **190,863 ms**. O original continuou disponível e a reindexação posterior concluiu com hashes preservados. Não é cancelamento ativo, grande acervo ou SLA.
- Mypy zero erros em 175 arquivos, Ruff/formatação/sintaxe, diff e reversão aprovados. Regressão geral posterior concluída em `output/platform_web_post_queue_cancel_20261020`: **4.209 aprovados/3 ignorados/58 desmarcados**, cobertura **78,59%**, sem falhas/erros, gate de 50% aprovado. Essa execução precede W12/W13.

Próxima investigação: admissão simultânea no limite existente de conexões de eventos. O cancelamento ativo exige ainda cooperação e fronteira segura antes da gravação do índice.

## 18. P0.W12 — recusa segura na disputa pelo limite de eventos

[Relatório](WEB_LIMITE_CONEXOES_20261020.md) e [JSON](../output/platform_web_event_capacity_20261020/P0.W12_results.json).

- A reserva atômica do hub já impedia exceder o limite, mas duas admissões que passavam pela checagem inicial podiam terminar em exceção. O endpoint agora encerra a conexão já aceita com código 1013 quando perde a última vaga, mantendo permissões e limite.
- **Duas reproduções falham antes**, por cookie e Bearer; o controle de recusa antecipada já passava. **76 regressões finais aprovadas**, mypy zero erros em 175 arquivos, Ruff/formatação/diff/reversão aprovados.
- Chrome com duas contas e 20 conexões extras: **13/13 verificações**; 13 extras admitidas e sete recusadas, mantendo 16 assinaturas totais (incluindo uma interna e duas telas). Pings, eventos privados, sessões existentes, liberação e reutilização de vagas verificados.
- Saúde HTTP independente durante saturação: seis amostras, mediana **3,068 ms**, máximo/p95 amostrado **11,211 ms**. Sem inferência/documentos nesse ensaio; não é SLA nem certificação de 16 empresas. O Chrome pode observar 1006 em recusas anteriores à aceitação, diferentemente do caminho já aceito testado com 1013.

A última suíte geral concluída é W11, acima; a próxima consolidação geral incluirá W12 e a correção de substituição documental W13, ainda em validação. Não aumentar limite ou enfraquecer checagem de origem para obter resultado.

## 19. P0.W13 — resultado antigo não sobrescreve a versão nova

[Relatório](WEB_SUBSTITUICAO_DOCUMENTAL_20261020.md) e [JSON](../output/platform_web_document_replacement_20261020/P0.W13_results.json).

- Corrigida perda de acessibilidade: substituir um arquivo enquanto seu índice anterior terminava podia restaurar o caminho antigo já removido, ocultar a versão nova e fazer o novo job falhar. Cada job agora fica vinculado ao arquivo de seu envio e revalida a versão antes da gravação final; trabalho antigo termina `superseded`.
- Falha antiga não marca o novo envio como Revisar. Entrada substituída ainda na fila não indexa a versão nova duas vezes. Importação síncrona segue a mesma proteção; a gravação final conserva título/categoria atuais.
- **Cinco casos falham antes e dois controles já passavam; 270 regressões finais aprovadas**. Chrome com PDFs/embeddings locais reais reproduziu o download 404 e o catálogo vazio na baseline; após, **11/11 verificações**, incluindo hash e prova do índice da nova origem, sem reload.
- Mypy zero erros em 175 arquivos, Ruff/formatação/diff/reversão aprovados. Consolidação geral W12/W13: **4.219 aprovados/3 ignorados/58 desmarcados**, cobertura **78,62%**, sem falhas/erros e gate de 50% aprovado, em `output/platform_web_post_replacement_20261020`.

A coordenação cobre a mesma instância da biblioteca; não é comparação transacional entre vários processos. Trabalho nativo obsoleto pode concluir a computação antes do descarte. A próxima etapa prepara interrupção cooperativa antes da persistência, preservando essa proteção de versão.

## 20. P0.W14 — interrupção cooperativa durante o processamento

[Relatório](WEB_INTERRUPCAO_DOCUMENTAL_20261020.md) e [JSON](../output/platform_web_document_active_cancel_20261020/P0.W14_results.json).

- A web aceita interrupção antes da gravação do índice, retorna 202 e mostra **Interrompendo** até a parada efetiva. A fronteira de persistência sincronizada recusa pedidos tardios com 409. Original e índice anterior são preservados; não se encerra thread nativa à força.
- Jobs aceitos têm controle próprio, mantendo identidade e revalidação de permissões. Revisões de job e descarte de leituras antigas evitam restaurar visualmente uma etapa anterior. Falha ao salvar o estado de interrupção fica explícita, sem promessa de recuperação após reiniciar o processo.
- **Seis falhas antes e um controle aprovado; 291 regressões finais aprovadas**. Mypy zero erros em 175 arquivos; Ruff, formatação, JavaScript e verificação reversa aprovados.
- Chrome com PDF de duas páginas/oito trechos e encoder Qwen3 CPU/quatro threads: **12/12 verificações**, pedido em **54,935 ms**, parada efetiva em **31.889,792 ms** e saúde independente em **14,110 ms**. Zero vetores persistidos na interrupção, original preservado e reindexação posterior concluída. A demora do lote nativo permanece nesta versão; W15 investiga esse ponto.
- A primeira suíte geral abortou por violação nativa de acesso em eventos Qt; não foi aprovada. Isolamento de reinício/UI/diálogos: **96 aprovados/2 ignorados**; a ordem diálogos/UI/reinício voltou a abortar. A repetição geral em `output/platform_web_post_active_cancel_retry_20261020` concluiu com **4.228 aprovados/3 ignorados/58 desmarcados**, cobertura **78,65%**, sem falhas/erros. A ocorrência nativa é intermitente e permanece em investigação, sem diagnóstico especulativo ou alteração de Qt.

## 21. P0.W15 — parada dentro do encoder em CPU

[Relatório](WEB_PARADA_ENCODER_CPU_20261020.md) e [JSON](../output/platform_web_encoder_stop_20261020/P0.W15_results.json).

- Checkpoints temporários entre módulos PyTorch em CPU, consultando o controle da thread atual e removidos ao concluir, interromper ou falhar. Sem alteração dos textos, lotes, prompts, pesos ou defaults. Caminhos opacos, compilados, com hooks externos ou em outros dispositivos mantêm os limites anteriores.
- Baseline de nove casos: **dois falham/sete passam**; candidata e versão incorporada: **310 regressões aprovadas cada**. Mypy zero erros em 175 arquivos; Ruff/formatação e verificação reversa aprovados.
- Chrome depois de concluir a primeira camada real do Qwen3 CPU: parada observada em **33.277,108 → 232,832 ms**; pedido final em **52,788 ms**, saúde independente em **14,992 ms**. **12/12 verificações** na baseline, candidata e versão incorporada, sem vetores parciais, original preservado e reindexação posterior concluída.
- Equivalência em quatro descrições e uma consulta: **6/6** tanto na candidata quanto após incorporar; diferença absoluta máxima **0,0**, ranking preservado, checkpoints ativados e retirados. Não certifica outro corpus, throughput, GPU ou SLA; operadores nativos e carregamento permanecem opacos.
- Suíte geral posterior em `output/platform_web_post_encoder_stop_20261021` abortou no mesmo processamento de eventos Qt e não foi aprovada; última aprovação geral em processo único W14: **4.228 aprovados/3 ignorados/58 desmarcados**, **78,65%**. O escopo será conferido em partições após W16; a ocorrência intermitente continua registrada separadamente.

## 22. P0.W16 — catálogo por páginas, com busca completa

[Relatório](WEB_PAGINAS_DOCUMENTAIS_20261021.md) e [JSON](../output/platform_web_document_pages_20261021/P0.W16_results.json).

- Até 50 linhas no DOM, faixa/total e Anterior/Próxima, usando controles responsivos existentes. Busca/status consideram todo o catálogo e retornam à primeira página; atualizações mantêm a página, remoções ajustam a última disponível e logout limpa os resultados. Contadores preservam o total completo.
- Seis novos cenários JavaScript falham antes e passam depois; **34 regressões direcionadas aprovadas/17 desmarcadas**. Sintaxe, Ruff/formatação e verificação reversa aprovados. Somente `app.js`/`index.html`, com URL do script atualizada, sem alteração de API, permissões ou indexação.
- Antes, mil linhas montadas e tarefas longas de **148 ms** no replay. Na candidata e na versão incorporada, até 50 linhas e nenhuma tarefa de pelo menos 50 ms observada. **12/12** finais em cada ensaio de mil entradas, cinco mil e móvel/390 px, com navegação completa sem omissões/duplicações e busca da última entrada. Sem ingestão de milhares de arquivos nem inferência nesse teste.
- Primeiras linhas finais observadas em **266,951 ms** para mil entradas e **592,739 ms** para cinco mil, durante outros testes. O endpoint ainda devolve todos os metadados; não é paginação no banco ou SLA.
- Regressão do escopo geral em `output/platform_web_post_document_pages_20261021`, por processos separados após o abort nativo W15. UI: **71 aprovados/2 ignorados**; restante: **4.167 aprovados/1 ignorado/58 desmarcados**. Total **4.238 aprovados/3 ignorados**, sem falhas/erros, cobertura combinada **78,65%** e gate de 50% aprovado. União exata dos **4.241 casos selecionados**, ausência de omissões/duplicações e saídas dos processos conferidas em [results_partitioned.json](../output/platform_web_post_document_pages_20261021/results_partitioned.json). A falha intermitente de eventos Qt em processo único permanece aberta.

## 23. P0.W17 — consultas agrupadas e espera limitada do catálogo

[Relatório](WEB_CONSULTAS_CATALOGO_20261021.md) e [JSON](../output/platform_web_catalog_requests_20261021/P0.W17_results.json).

- Uma consulta pendente e uma atualização posterior para rajadas explícitas. Polling acompanha a leitura atual; logout aborta o fetch e invalida o controle antigo. Limite de 30 segundos libera nova tentativa. Corpo JSON interrompido conserva o catálogo anterior e informa o erro, mesmo quando o helper genérico retorna um objeto vazio.
- Baseline de nove casos: seis falham/três controles passam. Refinamento do corpo interrompido: uma falha em dez antes e **dez aprovados** depois. **36 regressões direcionadas aprovadas/17 desmarcadas**, com contratos anteriores preservados; Ruff/formatação/sintaxe e verificações reversas aprovados.
- Chrome com mil entradas e retenção de snapshot por dois segundos: rajadas de vinte consultas passaram a duas, com pico de uma. Controle no mesmo navegador caiu de **2.225,7/2.337,4 ms para 9,1/7,2 ms**, em cliques/eventos. **19/19 verificações finais**, incluindo outra conta, frescor do snapshot, logout e aborto durante o corpo. O gargalo reproduzido era ocupação de conexões do navegador.
- O prazo de 30 segundos foi acelerado para 200 ms somente no teste negativo do corpo JSON; não se alega medição real de espera de 30 segundos. Fetch abortado não encerra leitura nativa do servidor. O endpoint continua integral e alterações contínuas podem exigir outras leituras sequenciais.
- Primeira regressão geral interrompida intencionalmente para refinar o novo caso; não aprovada. Reexecução em `output/platform_web_post_catalog_requests_final_20261021`: coleta de **4.242 selecionados/58 desmarcados**, anterior aos novos casos W18; UI **71 aprovados/2 ignorados**, restante **4.168 aprovados/1 ignorado**. Total **4.239 aprovados/3 ignorados**, cobertura combinada **78,66%**, sem falhas/erros e gate de 50% aprovado. União exata dos casos e saídas conferidas em [results_partitioned.json](../output/platform_web_post_catalog_requests_final_20261021/results_partitioned.json). Não há aprovação da execução única Qt.

## 24. P0.W18 — fechamento durável de tarefas canceladas

[Relatório](WEB_CANCELAMENTO_TAREFAS_20261021.md) e [JSON](../output/platform_web_task_cancel_20261021/P0.W18_results.json).

A API aceitava cancelar uma tarefa legada, mas o executor podia reabrir seu estado e executar a próxima ferramenta. Agora o cancelamento fecha o checkpoint em transação única; respostas cooperativas e fronteiras entre ferramentas consultam esse fechamento. Tarefas já concluídas ou com falha preservam seus resultados. A retomada legada após apenas interromper a resposta continua coberta.

Antes: 13 falhas/um controle nos 14 novos casos. Depois: **260 regressões aprovadas**, mypy em 175 arquivos e **20/20 verificações no Chrome**. Resposta cooperativa parou em 375 ms no ensaio controlado; chamada opaca terminou a operação iniciada em 2,21 s e bloqueou a seguinte, preservando o resultado. Sem GGUF/encoder ou efeitos empresariais reais. Cancelamento de tarefa e término da resposta de transporte permanecem estados distintos.

Regressão geral W18 em processos separados iniciada; aprovação somente após consolidação de saídas, XMLs, escopo exato e cobertura. A falha nativa intermitente Qt permanece pendente. Nenhuma fase global foi encerrada.

## 24.1. P0.W19.1 — estado de processamento não confirmado após queda

[Relatório de continuidade](WEB_ESTADO_DOCUMENTO_NAO_CONFIRMADO_20261021.md). A listagem agora identifica, de maneira exclusivamente consultiva, registros persistidos como `Processando` para os quais a instância atual não possui job verificável. A interface distingue `Situação não confirmada`, mantém a reindexação bloqueada e evita reutilizar metadados locais obsoletos; eventos de job isolados provocam nova leitura em vez de impor uma falsa confirmação. Os arquivos originais, índices e status persistidos não são alterados pela leitura.

Três novos ensaios Python com dados sintéticos, instâncias distintas e isolamento entre contas passaram junto com 76 regressões dirigidas (**79/79**); a bateria JavaScript atualizada tem testes específicos de estados incertos. A queda controlada de um subprocesso fictício confirmou origem preservada e o marcador `processing_unconfirmed=true` após nova instância (`output/platform_document_process_crash_w191_20261021/probe.json`). Esse recorte é **visibilidade fail-closed**, não recuperação operacional nem conclusão de W19. Recuperação exigirá contrato de posse durável entre processos, revalidação de fonte e ACL, autorização para retry e teste de queda durante extração/indexação; não reenfileirar com base apenas na falta de `_jobs`.

## 24.2. P0.W19.2 — posse durável de jobs (infraestrutura isolada)

Protótipo fail-closed em `core/document_job_ownership.py`, com metadados atomicos e lock exclusivo do sistema operacional. O lock impede outro participante simultaneo; queda do processo libera o lock mas deixa registro ativo, que **nao pode ser retomado automaticamente**. Testes dedicados em `tests/test_document_job_ownership.py`, sem modelos, clientes ou encerramento de servicos reais.

**Este componente ainda nao foi integrado ao `DocumentLibraryService` e nao autoriza recuperacao.** Antes da incorporacao deve haver validacao de origem/ledger, ACL, versao, fencing entre processos, interacao com upload/reindex/cancelamento e recuperacao explicita em dados sinteticos. O escopo multihost e processos legados nao esta homologado. Nenhuma flag de producao foi ativada. Detalhes em `W192_OWNERSHIP_INFRASTRUCTURE_20261021.md`.

### W19.2 — reindexação com posse experimental

Implementado opt-in desativado por padrão em `DocumentLibraryService.submit_reindex`, com exclusividade local entre instâncias participantes, registro durável, confirmação de SHA-256 da versão antes da extração e liberação terminal/cancelamento em fila. O recorte não protege uploads, importação nem processos que não participem do gate. Não existe recuperação automática, fencing completo de persistência, rollback operacional homologado, nem ativação comercial. **W19.2 permanece em validação.**

Regressão direcionada: **89/89 Python e 102/102 JavaScript**, Ruff e formatação aprovados; 5.490 warnings não auditados. Consultar `docs/W192_REINDEX_OPTIN_20261021.md` e `output/platform_w192_optin_reindex_20261021`. Não declarar conclusão da fase global P0.

### W19.2 — admissão protegida de uploads, importações e cerca de commit

Em `durable_reindex_ownership=True` (somente laboratório, padrão False), `submit_upload`, `submit_reindex` e `import_path` usam posse por conta/nome da origem e ID do registro. O worker confirma integridade e ID do claim antes de gravar vetores; cancelamento de fila fecha claims terminais. Testes sintéticos exercitam colisão entre processos, alteração tardia, queda de subprocesso e isolamento de contas. Regressão dirigida ampliada: **121/121 Python, 102/102 JavaScript**, Ruff/formatação/diff checks aprovados; **7.957 warnings Python não auditados**. Detalhes em `docs/W192_ADMISSION_COMMIT_20261021.md` e evidências sob `output/platform_w192_admission_commit_20261021/`.

**Ainda pendente:** recuperação autorizada após queda, rollback de troca de origem, proteção contra escritores legados, persistência com encoder real, navegador real e regressão geral. W19.2 não homologada e nenhuma mudança de flag operacional.

### W19.2 — recuperação explícita e verificada (serviço experimental)

Adicionados `inspect_recovery` e `recover_document_explicit`, apenas com `durable_reindex_ownership=True`, sem API pública. A recuperação requer usuário autorizado, confirmação expressa, hashes e claim IDs exatos dos dois locks, ledger vigente, prova de exclusividade OS, auditoria obrigatória antes do takeover e revalidação no commit. Tentativas de outro processo ativo, arquivo modificado, ACL insuficiente e revogação falham de modo fechado. Evidências incluem 127 Python dirigidos, 102 JS, Chrome real (1 teste sintético) e um job concluído com Qwen3 Embedding 0.6B real e offline. Relatório: `docs/W192_EXPLICIT_RECOVERY_20261021.md`.

Regressão geral Python segmentada: 8/8 grupos aprovados; 4.280 testes aprovados, 3 ignorados, 0 falhas (excluídos slow/integration). Chrome real: um teste sintético aprovado. Encoder Qwen3 Embedding 0.6B real/offline: um vetor indexado após retomada autorizada; original preservado.

**A W19.2 ainda não está homologada.** Falta comprovar consistência após crash entre vetores/ledger/catálogo, integração autenticada na web, processos legados, CI e regressão geral. A configuração comercial permanece desativada.

### W19.2 — atomicidade entre banco vetorial e recibos RAG

Foi introduzida uma única transação SQLite ATTACH com rollback journals DELETE para vetores e seus comprovantes de origem, **exclusiva do modo experimental**. Testes controlados de exceção e morte de subprocesso provam rollback antes do commit conjunto; queda após o commit mas antes do status do catálogo é recuperada idempotentemente por confirmação explícita. Bancos WAL são recusados. Relatório: `docs/W192_VECTOR_LEDGER_ATOMIC_20261021.md`. A atomicidade não inclui o catálogo, a auditoria nem uma autoridade externa de revogação; a W19.2 permanece em validação.

### P0.W19.3 — recuperação autenticada na web, ainda experimental

Em 24/10/2026 foram acrescentados revisão e envio de recuperação por API/controle no navegador, exclusivos do serviço opt-in já existente. O padrão permanece desativado e retorna 404; nenhuma flag comercial foi habilitada. São exigidos proprietário, escrita atual, confirmação booleana estrita e checkpoints exatos. Troca de conta/logout, pedidos repetidos e resultados incertos são tratados no cliente. Relatório: [recuperação web](WEB_RECUPERACAO_AUTENTICADA_20261024.md).

Regressão dirigida: **142 Python e 112 JS aprovados**. Chrome: **19/19** no encoder determinístico e **19/19** com Qwen3 Embedding real/offline, original preservado e um vetor verificado. No modelo real: 373 ms da revisão ao 202 e 4,507 s até Indexado, uma amostra curta. Não é ensaio de grande ingestão ou homologação comercial. A transação com catálogo, escritores legados e CI permanecem gates.

### P0.T2 — tipos na base atual

Foram corrigidos 17 erros de Mypy em cinco arquivos de modelos, configuração, permissões e posse documental. **180 arquivos sem erros**, **302 testes dirigidos aprovados**; sem migração ou alteração de defaults. [Relatório](TIPOS_PLATFORM_20261024.md). Os grupos dirigidos se sobrepõem; não somar suas contagens como testes únicos.

A regressão geral de 24/10 foi consolidada: **4.394 aprovados/3 ignorados/59 desmarcados**, cobertura **78,97%**, união exata dos 4.397 selecionados. Duas fixtures antigas foram adaptadas à API/permissões v1, com 44 dirigidos aprovados; somente os dois grupos afetados foram repetidos, preservando seis grupos aprovados de fontes inalteradas. Proveniência em `output/platform_full_20261024_final/results.json`. Não resolve a falha nativa Qt em processo único. Mobile W19.3: 20/20 em 390 × 844, capturas inspecionadas. [Continuidade atual](CONTINUIDADE_WEB_20261024.md).

### P0.W19.4 — posse após catálogo já concluído

Implementada reconciliação interna e opt-in para a queda após Indexado e antes de finalizar a posse. Exige checkpoint exato, integridade/recibos completos, auditoria, autorização e exclusividade; encerra as duas posses sem repetir extração, modelo ou gravação de catálogo/vetores. Finalização parcial é explicitamente repetível. Ainda sem rota/botão e sem ativação comercial. [Relatório](WEB_RECONCILIACAO_CONCLUSAO_20261024.md).

**159 regressões dirigidas**, mypy 180 e Node 112 aprovados; ensaios reais de subprocesso em duas janelas. Índice Qwen3 real/CPU4: 1 vetor/1.024 dimensões; reconciliação 286 ms, zero modelo e fonte/índice/catálogo preservados. Chrome W19.3 revalidado 19/19. São amostras curtas, não homologação de grandes acervos ou de toda a P0. Regressão geral pós-W19.4 aprovada: **4.411 aprovados/3 ignorados/59 desmarcados**, cobertura combinada **79,01%**; oito grupos novos, escopo exato dos 4.414 selecionados, hashes e saídas conferidos. Incidente Qt em processo único permanece aberto.

### Segurança transversal ML.9/E1 — permissões explícitas v1, 24/10/2026

Após a [revisão dos quatro P0](REVISAO_SEGURANCA_P0_20261023.md), o incremento de
[permissões v1](ML_PERMISSOES_DEFAULT_DENY_V1.md) remove a autorização implícita
para módulos/ações omitidos. Contas novas comuns começam sem direitos de dados;
o bootstrap administrativo local usa uma lista explícita de módulos conhecidos.
Papéis e grants continuam revalidados durante tarefas, inclusive após revogação
por outro processo. A retomada legítima após confirmação mantém o modo salvo.

Migração offline aplicada às duas contas existentes, com backup privado, auditoria
e direitos efetivos preservados. Tokens/preferências não mudaram; Qwen3.5 9B segue
principal. Servidor reiniciado com saúde 200 e configurações sem login 401.
323 regressões de compatibilidade, rodadas finais de 766 e 286 aprovados e 112
JavaScript; contagens se sobrepõem. O incidente nativo Qt permanece aberto.

Este incremento muda o contrato de permissões e tem reversão própria no relatório;
as notas históricas de ausência de migração nas entregas W/T anteriores continuam
restritas àquelas entregas. Isolamento de memória/notificações, identidade por
dispositivo, CI e aceites globais permanecem pendentes. Próxima prioridade por
E1/E5 e ML.6/ML.9, antes de provedores externos ou treinamento com dados reais.

### Segurança transversal ML.6/ML.9/E1/E5 — privacidade v1, 24/10/2026

Aplicado o [escopo de memória/notificações v1](ML_MEMORIA_NOTIFICACOES_ESCOPO_V1.md).
Novas memórias pessoais são da conta criadora; consultas, derivados e mutações
respeitam o proprietário. Publicação de memória empresarial é administrativa e
explícita. Leitura/descarte de notificações compartilhadas usam recibos por conta;
regras pessoais também são isoladas. Alertas empresariais mantêm ACL da fonte.

Migração SQLite 5 com backup privado; quatro memórias antigas preservadas sem dono
presumido e fora do chat até revisão explícita. Qwen3.5 9B, tokens, perfis e
preferências preservados; serviço reiniciado e autenticado. 194 Python e 113
JavaScript na rodada final, Mypy dos cinco arquivos centrais e Ruff aprovados.
Não é novo aceite da suíte geral, CI ou isolamento multiempresa universal.

Próxima prioridade: identidade/revogação individual por dispositivo. As afirmações
históricas sobre memória compartilhada nas auditorias anteriores descrevem aquela
baseline; dados empresariais monoempresa com compartilhamento explícito continuam
distintos da memória pessoal. Reversão deste schema exige código/banco compatíveis.

### Segurança transversal ML.9/E1 — dispositivos v1, 26/10/2026

Aplicada [identidade e revogação individual persistente](ML_IDENTIDADE_DISPOSITIVOS_V1.md).
Login/refresh mantêm a identidade da sessão; QR é de uso único e vinculado à conta
e finalidade. Revogação passa a ser observada em HTTP, WebSocket e checkpoints dos
jobs. Companion de contas distintas não compartilha respostas. Perfil web oferece
listagem, renomeação e revogação; bearer global não autoriza companion real.

Migração offline inscreveu 81 famílias verificadas, preservando uma já atual.
164 registros de token mantiveram segredos em hash, donos, IDs e expiração.
Perfis, preferências, memórias e Qwen3.5 9B preservados; servidor reiniciado e saudável.
231 testes na rodada principal, 53 nas bordas e processo Windows específico aprovado;
117 JavaScript e Mypy dos nove arquivos avaliados. Contagens se sobrepõem.

Não fecha P0–P9 globalmente. Homologação física de celulares, escala/retencão do
cadastro, CI, incidente Qt e isolamento multiempresa continuam pendentes. Próximo
recorte ML: contrato de ranking/backfill ML.3.23. Downgrade não pode ignorar tombstones
e restaurar credenciais revogadas a partir de JSON antigo.

## 25. Reversão e governança

- Manter o snapshot de hashes e as alterações anteriores separadas. Não usar `git reset --hard`, `git clean` ou restauração integral de arquivo que apague trabalho anterior.
- O incremento não migra schema nem reescreve históricos antigos. Novos metadados são aditivos; versões anteriores podem ignorá-los.
- Reversão: retirar somente o patch PLAT-P0.1, mantendo as correções e personalizações já presentes; repetir regressões e o replay. Caso se crie commit dedicado, revertê-lo sem incluir outros arquivos/snapshots privados.
- O patch isolado permite verificar a reversão com `git apply --reverse --check output/auditoria_platform_20261020/PLAT-P0.1.patch`. O comando de verificação não altera arquivos. Aplicar a reversão somente quando necessário, revisar seu diff e repetir o replay; o resultado esperado ao reverter é reproduzir os defeitos de metadados da baseline. Não foi criado commit que misture as alterações anteriores.
- A verificação de reversão foi executada e aprovada, sem aplicar a reversão. Os links locais das evidências também foram verificados.
- Para P0.W1: `git apply --reverse --check output/platform_p0_2_20261020/P0.W1.patch` foi aprovado, sem alterar arquivos. A reversão efetiva retira somente as duas chamadas de threadpool; repetir o ensaio deve reproduzir o bloqueio conhecido. Não restaurar integralmente `core/web_api/chat.py`, que já tinha alterações anteriores.
- Para P0.W2/P0.W3: patches isolados em `output/platform_web_concurrency_20261020/P0.W2.patch` e `P0.W3.patch`; ambas verificações `git apply --reverse --check` aprovadas sem aplicar a reversão. Preservar as alterações anteriores de `ai/engine.py` e `core/web_api/app.py`.
- Para P0.W4: `git apply --reverse --check output/platform_web_listing_20261020/P0.W4.patch` aprovado sem aplicar. O patch isola o incremento em `ai/rag.py`, `core/vector_store.py` e `core/documents.py`; manter as alterações anteriores.
- Para P0.W5/P0.W6: patches isolados em `output/platform_web_restart_20261020/P0.W5.patch` e `output/platform_web_upload_20261020/P0.W6.patch`, com verificações reversas aprovadas sem aplicar. Reverter incrementos na ordem inversa de incorporação quando compartilham contexto; preservar W3/W4 e mudanças anteriores.
- Para P0.W7/P0.T1: `output/platform_web_history_20261020/P0.W7.patch` e `output/platform_typing_20261020/P0.T1.patch`; verificações reversas aprovadas sem aplicar. T1 preserva as correções funcionais anteriores de engine/chat.
- Para P0.W8: `git apply --reverse --check output/platform_web_catalog_cold_20261020/P0.W8.patch` aprovado sem aplicar. A extração preserva W4/W5 nos arquivos anteriores; os testes novos e a interceptação do caminho devem acompanhar a versão do helper durante uma reversão.
- Para P0.W9: `git apply --reverse --check output/platform_web_auth_20261020/P0.W9.patch` aprovado sem aplicar; manter as alterações anteriores no servidor. As duas versões anteriores foram carregadas apenas em processos descartáveis para a comparação, sem restaurar a árvore de trabalho.
- Para P0.W10: `git apply --reverse --check output/platform_web_document_progress_20261020/P0.W10.patch` aprovado sem aplicar. Preservar as mudanças anteriores no serviço documental e as personalizações da interface. Os testes/harness do novo contrato acompanham a versão durante uma reversão efetiva.
- Para P0.W11: `git apply --reverse --check output/platform_web_document_queue_cancel_20261020/P0.W11.patch` aprovado sem aplicar; retirar somente o incremento de fila nos quatro arquivos e preservar W10/W8 e customizações anteriores. Os testes e o novo botão acompanham o contrato durante uma reversão efetiva.
- Para P0.W12: `git apply --reverse --check output/platform_web_event_capacity_20261020/P0.W12.patch` aprovado sem aplicar; manter W9 e as demais alterações anteriores do servidor.
- Para P0.W13: `git apply --reverse --check output/platform_web_document_replacement_20261020/P0.W13.patch` aprovado sem aplicar; preservar W8/W10/W11 no serviço documental. Os testes e o novo estado `superseded` acompanham o contrato durante a reversão efetiva.
- Para P0.W14: patches isolados `output/platform_web_document_active_cancel_20261020/P0.W14.patch` e `P0.W14_support.patch`, com verificações reversas aprovadas sem aplicar. O segundo acompanha contratos de teste/harness; preservar W13 e os incrementos anteriores. Reverter incrementos posteriores primeiro quando compartilham arquivos.
- Para P0.W15: `git apply --reverse --check output/platform_web_encoder_stop_20261020/P0.W15.patch` aprovado sem aplicar. Retira somente checkpoints e a consulta de presença de controle nos dois arquivos, preservando o controle próprio de jobs de W14. Os novos testes acompanham a versão durante a reversão.
- Para P0.W16: `git apply --reverse --check output/platform_web_document_pages_20261021/P0.W16.patch` aprovado sem aplicar. Retira somente paginação/controles/versão do script, preservando W14 e os incrementos anteriores da interface. Acompanhar os seis testes do contrato e repetir os ensaios em pastas novas durante uma reversão efetiva.
- Para P0.W17: `P0.W17.patch` e `P0.W17_support.patch` em `output/platform_web_catalog_requests_20261021`, com verificações reversas aprovadas sem aplicar. O segundo acompanha a ordem sequencial do teste de respostas antigas, mantendo a mesma proteção. Preservar W16 e as mudanças anteriores de autenticação e documentos.
- Para P0.W18: `output/platform_web_task_cancel_20261021/P0.W18.patch`, com verificação reversa aprovada sem aplicar. Preservar alterações anteriores de tarefas e acesso; acompanhar os 14 testes do contrato durante uma reversão efetiva.
- Não colocar bancos, modelos, anexos, conversas, tokens nem evidências privadas no Git. Evidências sintéticas ficam em `output/auditoria_platform_20261020`.
- Não houve mudança de defaults, ativação experimental, instalação de dependências ou acesso a credenciais. Não há implantação, publicação ou homologação empresarial nesta entrega.
- Cada próximo incremento deve manter aqui: objetivo, dependências, arquivos, teste, antes/depois, limitações, reversão e gate para avançar.


### ML.3.24 — top-k autorizado (26/10/2026)

O caminho exato preenche até k trechos autorizados, com revalidação antes da
entrega. Controle legado preservado: quatro contra cinco; contrato novo:
cinco contra cinco em ensaio sintético de 5.000 vetores entre processos.
Detalhes e limites: [ML324_AUTHORIZED_TOPK.md](ML324_AUTHORIZED_TOPK.md).
Cache experimental e classificador continuam desligados. Próximo aceite:
relevância em corpus independente com embeddings locais reais.


### ML.3.25 — relevância com encoder local (26/10/2026)

Piloto com 12 documentos fictícios, 16 perguntas (quatro multilabel),
embeddings reais em ambos os lados e zero entrega de cópias da outra conta.
Recall@3 denso 100% contra 81,25% no controle simples por palavras.
Não aprova qualidade: corpus pequeno sem revisão independente, negativos e
abstenção ainda pendentes. Detalhes: [ML325_SEMANTIC_RELEVANCE_PILOT.md](ML325_SEMANTIC_RELEVANCE_PILOT.md).


## Homologação comercial — 27/10/2026

Executada homologação do perfil web local monoempresa. **Não aprovado para liberação comercial**: dependências e orçamento de cancelamento reprovaram; instalação/recuperação integral, capacidade, CI e aceite operacional seguem abertos. W19.5 incorporou revisão autenticada da conclusão sem reindexar; experimental permanece off. Regressão final: 4629 passaram, 6 ignorados, 59 desmarcados, cobertura 79,24%, oito grupos novos. Modelo real aprovou cinco casos curtos e estoque 120+20−7=133. A candidata de segurança passou 118 regressões e Chrome 16/16; restam diskcache/js2py, sem aplicação à instalação. Ver [dossiê](HOMOLOGACAO_COMERCIAL_WEB_20261027.md) e [continuidade atual](CONTINUIDADE_WEB_20261027.md). Próximo incremento: runtime comercial mínimo e dependências remanescentes, preservando os gates ML anteriores.
