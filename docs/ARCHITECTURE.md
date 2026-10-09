# Arquitetura

O Celsius e uma aplicacao desktop local, orientada a modulos. A interface fica em
PySide6, enquanto tarefas pesadas rodam em workers para nao travar a janela.

Para uma leitura didatica em portugues, consulte [Guia de codigo](GUIA_CODIGO_PT.md).

## Visao Geral

```text
Usuario
  |
  v
ui/  -> workers/ -> ai/ -> core/
  |        |        |       |
  |        |        |       +-- settings, modelos, memoria, sandbox
  |        |        +---------- engine, RAG, ferramentas, navegacao
  |        +------------------- IA, microfone, TTS, codigo
  +---------------------------- chat, anexos, kanban, dialogos
```

## Modulos Principais

### `main.py`

Ponto de entrada. Inicializa configuracao, logging, container, modelo e janela
principal.

### `core/`

Camada de servicos compartilhados:

- `settings.py`: configuracao central com Pydantic.
- `config.py`: catalogo de modelos e compatibilidade legado.
- `model_router.py`: escolha de modelo por perfil/capacidade + roteamento Jev/Kev (`MultiModelManager.route_and_invoke`).
- `model_downloader.py`: download sob demanda de modelos.
- `conversations.py`: persistencia de conversas.
- `memory.py`: memoria semantica (SQLite + cache de embeddings).
- `inventory.py`: estoque (SQLite com migracao automatica do JSON legado).
- `agent_tasks.py`: store duravel de tarefas agênticas (SQLite, vocabulário `created/planning/waiting_confirmation/running/paused/cancelled/failed/completed`).
- `sqlite_store.py`: camada SQLite compartilhada (WAL + lock entre processos).
- `json_persistence.py`: escrita atomica para arquivos JSON duravels.
- `sandbox.py`: execucao controlada de codigo (subprocesso local ou backend opcional via Docker).
- `file_security.py`: validacao de caminhos, roots permitidas, travessia, confirmacao de escrita.
- `turn_routing.py`: plano barato e unico (`TurnPlan`) compartilhado entre web, desktop e WhatsApp; planeja sem executar nada.
- `message_intent.py`: classifica a intenção do texto (conversa, pergunta, consulta, tarefa).
- `module_access.py`: interpreta `acesse <modulo>` na mensagem do usuario.
- `module_access_context.py`: ingress confiavel da vez (ContextVar), preflight e guardas de entrada.
- `module_access_checkpoint.py`: captura/restaura a autorizacao de uma tarefa pausada junto com os arquivos (sha256).
- `module_tool_access.py`: exige as fontes autorizadas antes de cada ferramenta (`enforce_tool_access`).
- `capabilities.py`: relatorio das funcionalidades do produto, sem ler dados de estoque/clientes.
- `conversation_context.py`: selecao barata de registros para continuidade de conversa.
- `model_messages.py`: normaliza mensagens para o template do modelo local.
- `chat_service.py`: coordenador de conversa usado pela API web e pelo WhatsApp.
- `audit_log.py`: JSONL `logs/audit.jsonl` (task_id, modo, user, step, tool, args, jev/policy decision, confirmation, result, error, cancelled).
- `decision_calibration.py`: carregar/medir/calibrar outcomes Jev (`logs/decision_outcomes.jsonl`).
- `extras.py`: deteccao de extras opcionais (documentos, voz, web, docker).
- `telemetry.py`, `metrics.py`: observabilidade opcional.

### `ai/`

Camada de inteligencia:

- `engine.py`: orquestra resposta da IA.
- `react.py`: ciclo de raciocinio/acao.
- `tools.py`: ferramentas chamadas pela IA.
- `rag.py`: busca hibrida e contexto documental.
- `agents.py`: agentes especializados (modos agênticos).
- `browser.py`: automacao web.

### `ui/`

Interface grafica:

- `window.py`: janela principal.
- `chat/`: area de chat, mensagens e entrada.
- `controllers/`: ponte entre UI, workers e persistencia.
- `theme/`: tokens, esquemas e stylesheet.
- `kanban_view.py`: gerenciamento visual de estoque.
- `task_panel.py`: painel de tarefas agênticas (seletor modo, plano, passos, confirm/cancel/pause/continue, historico, Jev status).

### `scripts/`

Utilitarios e testes de integracao:

- `jev_smoke_test.py`: teste real Jev/Kev (health, noul, score, choice, routing, tool guard, RAG gate, fallback). Salva `jev_smoke_test_results.json`.

## Fluxo de uma Mensagem

1. Usuario digita ou anexa arquivos na UI.
2. `ui/window.py` coleta texto e anexos.
3. `WorkerController` envia a tarefa para `AIWorker`.
4. `AIWorker` processa anexos com `processors/`.
5. `core/module_access.py` lê se o pedido libera algum módulo; `core/message_intent.py`
   classifica a intenção; `core/turn_routing.py` produz um `TurnPlan` único.
6. Consultas diretas resolvem sem modelo; o restante vai para `ai/engine.py`
   montar contexto, memoria, RAG e ferramentas.
7. **Se modo agêntico ativo e `TAREFA:`**: `ai/task_runtime.py` cria `AgentTaskStore`, planeja passos, executa com guard Jev + politica deterministica, aguarda confirmacoes.
8. Modelo local gera resposta.
9. Worker emite sinais para atualizar a UI.
10. Conversa e memoria sao persistidas.

## Modos Agênticos e Painel de Tarefas

6 modos em `core/agent_modes.py`:
- `assistente` (default): leitura + memoria, sem planejamento
- `executor`: leitura + escrita + relatórios, planeja
- `documentos`: RAG + leitura, planeja
- `estoque`: estoque + relatórios, planeja
- `pesquisador`: web + leitura + RAG, planeja, rede
- `desenvolvedor`: codigo + arquivos, planeja

Desktop: `ui/task_panel.py` (seletor, plano, passos, botoes confirm/cancel/pause/continue, historico, Jev status).
Web: `core/web_api/agents.py` (GET/POST tasks/{id}/detail|plan|steps|confirm|cancel|history, GET mode/current).

Voz: `_apply_task_voice_command` em `ui/window.py` processa "consulte andamento", "cancele tarefa", "confirma", "nao confirme", "pause", "continue".

## Segurança

- Sandbox: `core/sandbox.py` (timeout, memoria, output limit, network block, cooperative cancel, fallback seguro).
- File security: `core/file_security.py` (validate_path, allowed_roots, traversal block, write confirmation).
- Audit log: `core/audit_log.py` JSONL `logs/audit.jsonl` (task, mode, user, step, tool, args, jev/policy decision, confirmation, result, error, cancelled).
- Tool policy: `core/tool_policy.py` (allowlist por modo, risk READ/DERIVED/WRITE/DESTRUCTIVE/EXTERNAL/IRREVERSIBLE, Jev so adiciona confirmacao, fail-closed).
- Acesso a modulos: `core/module_access*.py` e `core/module_tool_access.py`.
  O modelo nunca concede acesso: a liberacao vem do texto do usuario no ingresso
  (`acesse ...`), fica em `ContextVar`, e cada ferramenta revalida as fontes e os
  caminhos antes de rodar. Sem contexto de autorizacao a ferramenta e recusada
  (`Ferramenta sem contexto de autorizacao deste pedido`).

## Memoria de Longo Prazo nas Conversas

- Duas fontes: o historico efemero da conversa (JSON em `data/conversations/`) e a
  memoria duravel (SQLite `memorias.db`).
- Apos cada turno concluido, desktop e web chamam `extract_and_store_async()`
  com as ultimas mensagens; o extrator usa o LLM local com um prompt dedicado e
  salva apenas fatos novos (`MemoryService.add_unique`, que descarta
  quase-duplicatas lexicais).
- Na busca, desktop (`get_memories_for_ai`) e web (`_load_memories`) montam uma
  consulta por turno recente via `memory_query_context()` e mesclam os
  resultados com `MemoryService.search_multi()`, em vez de buscar so a ultima
  mensagem.
- Controles em `MemorySettings`: `auto_extract_facts`, `extraction_max_facts` e
  `extraction_recent_messages` (todas ligadas por padrao).

## Dados Locais

Os diretorios abaixo guardam dados da maquina do usuario e nao devem ir para o
Git:

- `resources/`
- `cache/`
- `rag_vectors.sqlite3` e arquivos auxiliares do indice local
- `inventory.db*` e `memorias.db*` (bancos SQLite gerados em runtime)
- `data/conversations/`
- `voices/`
- `logs/`
- `data/`
- `build/`
- `dist/`

## Privacidade e Modo Offline

O Celsius roda inteiramente na maquina do usuario:

- **Pipeline de documentos e 100% local**: os `processors/`, o RAG
  (`ai/rag.py`) e o indice vetorial (`core/vector_store.py`) nao usam socket,
  http nem nenhuma chamada de rede. Cada commit deve preservar isso — o suite
  `tests/test_offline.py` bloqueia a rede e garante que processar, indexar e
  buscar documentos funciona sem qualquer saida da maquina.
- **Telemetria desligada por padrao** (`CELSIUS_TELEMETRY__ENABLED=false`). Quando
  o perfil exige operacao local (`customer.local_offline_required=True`, padrao),
  a telemetria nem sequer e inicializada — em `core/app_context.py` e tambem em
  `core/telemetry.py` — e a inicializacao registra "MODO OFF-LINE".
- **Modelos locais**: LLM (GGUF), embeddings e Whisper sao locais; na primeira
  execucao em modo fonte, pesos que ainda nao existem em cache podem ser
  baixados do Hugging Face/OpenAI (apenas binarios de modelo, nenhum conteudo do
  usuario).
- **Ferramentas de internet** (pesquisa web, navegacao, e-mail futuro) existem
  mas exigem aprovacao humana explicita (`core/tool_approval.py`).
- **Pastas autorizadas** (`security.allowed_file_roots`): o agente so le arquivos
  dentro da pasta do projeto e de pastas extras configuradas. A pasta do projeto
  e sempre autorizada; a adicao de pastas extras estende o acesso, nunca reduz.
  Configuravel pelo painel de configuracoes (uma pasta por linha) ou via env
  `CELSIUS_SECURITY__ALLOWED_FILE_ROOTS` (array JSON).
- **Escrita segura**: a ferramenta `criar_editar_arquivo` grava apenas dentro
  das mesmas pastas autorizadas, somente em extensoes texto (`txt`, `md`, `csv`,
  `json`), e esta em `SENSITIVE_TOOLS` (`core/tool_approval.py`) — exige
  aprovacao humana explicita. Sobrescrita gera backup `*.bak`; `criar` nunca
  sobrescreve um arquivo existente. Não ha edicao in-place de binarios.

Os testes de regressao de privacidade são: `tests/test_offline.py`.

## Persistencia

- Conversas ficam em arquivos JSON atomicos (`core/json_persistence.py`):
  o conteudo e escrito em um temporario, sincronizado com `fsync` e movido por
  `os.replace`, evitando arquivos corrompidos em queda de energia.
- Estoque e memoria usam SQLite (`core/sqlite_store.py`, banco ao lado do JSON
  legado, WAL + `synchronous=FULL`). Na primeira abertura o JSON e migrado
  automaticamente para o banco e o JSON original e mantido como backup.
- Embutimentos da memoria sao cacheados em `*.embeddings_cache.npy`.

## Extras Opcionais

A instalacao base (`pip install celsius`) fica leve. PDF/OCR, voz, web/mobile e
Docker vivem em `[project.optional-dependencies]` e importam suas dependencias
de forma lazy:

```powershell
pip install celsius[all]
pip install celsius[documents]  # PDF, OCR, DOCX, ODF, PDFs de relatorio
pip install celsius[voice]      # transcricao Whisper e TTS
pip install celsius[web]        # API local (mobile) e automacao de navegador
pip install celsius[docker]     # backend de sandbox via Docker
```

`core/extras.py` informa no runtime qual extra esta faltando e como instalar.

## Decisoes de Projeto

- Preferir operacao local e privada.
- Baixar modelos sob demanda.
- Manter configuracao em `.env` e `core/settings.py`.
- Evitar travar a UI com workers.
- Usar testes para proteger modulos criticos como settings, sandbox, RAG e
  roteamento de modelos.
