# Correção de consultas a Memórias e Documentos

Atualizado em 05/10/2026. Projeto: `E:\PythonProjectCELSIUS`.

## Continuação: formato dos argumentos no template GGUF

Tarefa `e0e1e16ec179`, pedido de dez questões do PDF de Matemática Discreta:
o catálogo foi consultado com sucesso. A primeira chamada ao modelo falhou com
`Can only get item pairs from a mapping.` e a tarefa ficou pausada.

O template real de `qwen-heretic-q4_k_m` usa `tool_call.arguments|items` para
renderizar chamadas anteriores. O histórico do executor preserva argumentos como
texto JSON, conforme o contrato OpenAI. Mesmo a chamada do catálogo com `"{}"`
causava a exceção antes de qualquer inferência. A normalização anterior das
mensagens de sistema não cobria esse contrato dos argumentos de ferramentas.

Correção localizada em `core/model_messages.py` e `core/llama_cpp.py`: na entrada
do template GGUF padrão que exige objeto de argumentos, os argumentos JSON das
chamadas anteriores são convertidos para dicionários numa cópia da entrada.
IDs, resultados, Unicode, listas e objetos aninhados são preservados. O histórico
e o checkpoint originais continuam em formato OpenAI. Templates que não exigem
esse formato e handlers personalizados não recebem essa conversão. JSON inválido
ou um valor escalar/lista não vira silenciosamente um objeto vazio; falha com
mensagem clara e libera o lock do modelo. Não modifica a execução, aprovações ou
permissões das ferramentas, nem troca o modelo ou instala dependências.

O diagnóstico `scripts/check_model_message_template.py --task-id e0e1e16ec179`
leu somente o checkpoint existente. Com o template instalado, reproduziu a
mesma exceção no histórico real e em chamadas com argumentos vazios/preenchidos.
Todos renderizaram corretamente após a conversão, também pelo adaptador real
do Celsius. O backend desse diagnóstico apenas renderiza o template: não carrega
tensores nem gera respostas. Isso comprova o reparo desse erro de integração,
mas não a qualidade da prova produzida pelo GGUF.

Validação: **397 testes passaram em 45,37 s**, incluindo streaming, lock,
retomadas, políticas, documentos e WhatsApp. `tests/test_model_messages.py`
adiciona 20 regressões; sete testes adicionais em `test_llama_warmup.py` verificam
o adaptador e a liberação do lock. Ruff, formato e diferenças passaram.
Registros em `data/logs/gguf-tool-history-regression.log`, `.xml` e
`data/logs/gguf-tool-history-task-replay-final.json`.

A tarefa real não foi modificada nem retomada durante o diagnóstico. O serviço
observado era PID 14808, iniciado às 18:00:30, antes desta correção. Próximo passo:
reinício normal do serviço e `RETOMAR e0e1e16ec179` no mesmo chat. A autorização
e o catálogo já consultado pertencem à tarefa original e devem ser validados na
retomada normal. Ainda é necessário conferir a prova final com inferência real.
Não houve reinício nesta intervenção, commit ou push.

## Continuação: PDF confundido com arquivo de outra tarefa

O pedido de dez questões universitárias falhou na tarefa `1142643384cf`.
O modelo propôs `ler_arquivo` com o nome original do PDF dentro da pasta da
própria tarefa nova. Esse arquivo não existia ali: o upload está armazenado com
nome interno na biblioteca `data/documents/files`. A proteção recusou o caminho
inventado antes de executar a ferramenta. Não foi acesso negado ao módulo.

Correção incremental em `ai/react.py`, `ai/task_runtime.py` e `core/documents.py`:

- Tarefas com acesso a Documentos consultam o catálogo real antes da primeira
  chamada ao modelo. O resultado fica registrado como uma etapa de leitura e
  não se repete nas fatias/retomadas. Não adiciona chamada ao modelo.
- O prompt distingue caminhos reais dos arquivos de origem e a pasta reservada
  às novas saídas.
- Somente referências inexistentes diretamente na pasta da própria tarefa,
  produzidas pelas ferramentas de leitura `ler_arquivo`/`processar_arquivo`,
  podem ser corrigidas para um arquivo de nome exato no catálogo autorizado.
  É necessário `knowledge` no grant atual, correspondência única e validação
  normal dos caminhos. Os argumentos solicitados são preservados no checkpoint.
- Arquivos existentes, caminhos de outras tarefas, ferramentas de escrita,
  falta de acesso e nomes sem correspondência não são redirecionados. Nomes
  duplicados pausam com pedido de esclarecimento. As permissões não foram ampliadas.

A reprodução do caminho incorreto com um catálogo temporário copiado dos
metadados do PDF real leu a origem oficial e extraiu **11.570 caracteres**.
Não alterou a biblioteca, a conversa ou a tarefa original; não usou o modelo.

Validação: **452 testes passaram em 56,33 s**, incluindo preenchimento de
documentos, retomadas, fronteiras de acesso, WhatsApp e offline. A regressão
da prova agora usa a frase completa de dez questões, nome original diferente
do nome interno armazenado, ambas as ferramentas de leitura e tanto caminho
correto quanto caminho inventado na pasta da tarefa. Em cada variante, o PDF
é extraído e um DOCX real com dez questões é criado/verificado. A redação das
questões vem de um modelo roteirizado; isso não mede qualidade universitária
nem inferência do GGUF. O arquivo de regressões agora contém 25 testes.

Registros: `data/logs/document-task-source-resolution.log` e `.xml`.
Ruff e verificação das diferenças passaram. O processo da porta 8790 observado
era PID 4648, iniciado às 17:52:20, antes das alterações das 17:55. Não foi
reiniciado nesta intervenção. Próximo passo: ativar o código por reinício normal
e repetir o pedido para avaliar a prova com o modelo real. A tarefa original
permanece failed e não deve ter sua autorização encerrada reaberta manualmente.
Nenhum commit, push, troca de modelo ou instalação de dependência.

## Estado e causas confirmadas

Implementação e regressões concluídas. Ativação no processo aberto e avaliação
da geração da prova com inferência real continuam pendentes.

A conversa `5595d1af5881` apresentou os três problemas relatados. A tarefa
`e39477526c43` tentou `listar_arquivos`, `listar_documentos_rag` e `listar_estoque`;
as três chamadas falharam por estarem fora dos esquemas oferecidos naquela etapa.
O bloqueio de ausência de progresso foi consequência dessas falhas e permanece ativo.

O reconhecimento de `acesse MEMÓRIAS` concedia corretamente o acesso, mas retirava
o prefixo antes da classificação da pergunta. Sem a palavra Memórias, o fluxo
classificava a consulta como geral e não buscava registros. A inspeção somente
de leitura confirmou que a base real contém um registro relacionando o Celsius
à incubadora Tech Unimar. O PDF de matemática discreta também está na biblioteca,
com status Indexado e 25 trechos. Não foram alterados esses dados ou a conversa.

A montagem do contexto adicionava mensagens de sistema entre chamadas e podia
acumular as injeções anteriores de memória de trabalho. O template do modelo
instalado `qwen-heretic-q4_k_m` rejeita essas mensagens. O diagnóstico com o
template real reproduziu literalmente `System message must be at the beginning.`
nos dois cenários; ambos renderizaram após a normalização. Nenhum tensor foi
carregado e não houve inferência nesse diagnóstico.

## Alterações

- A classificação recebe a fonte concedida pelo contexto confiável do pedido.
  Web, janela Windows e executor preservam essa intenção após remover o prefixo.
  Isso não concede acesso novo e não o transfere para o pedido seguinte.
- Consultas simples às Memórias usam os registros locais sem modelo; a ausência
  de registro é descrita como ausência de evidência, sem afirmar que o fato é falso.
- Listagens completas do catálogo de Documentos usam uma consulta direta, sem
  inferência, embeddings, pesquisa semântica ou equipe de agentes. Pedidos com
  filtros, operações adicionais ou leitura de conteúdo permanecem no executor.
- Pedidos exclusivos a Documentos recebem ferramentas de catálogo, leitura e
  geração de documento. Preenchimentos recebem suas ferramentas específicas.
  Pedidos compostos com pesquisa pública mantêm as ferramentas web.
- `core/model_messages.py` prepara uma única mensagem de sistema inicial.
  Mensagens de sistema tardias viram contexto adicional tratado como dados;
  mensagens de ferramentas e identificadores das chamadas são preservados.
  O adaptador nativo também normaliza suas entradas. O executor não acumula
  as injeções de memória em seu histórico persistido.
- Foi adicionada a medição `document_catalog`. Nenhuma configuração de modelo,
  dependência, configuração global ou política de ações sensíveis foi alterada.

## Validação e medições

Rodada ampla: **806 testes passaram em 68,29 s**, cobrindo os módulos, chat,
histórico, retomadas, política de ferramentas, cancelamento, WhatsApp e offline.
Depois do ajuste que preserva pesquisas web compostas e normaliza o contexto
antes da injeção de memória: **174 testes passaram em 6,79 s**. Os grupos se
sobrepõem; não somar os totais. Ruff e `git diff --check` passaram.

`tests/test_local_source_reasoning.py` contém 16 regressões, incluindo as três
frases originais, acentos/pontuação, pedidos compostos, falta de evidência,
sidebar neutra e ausência de acesso herdado. A geração da prova usa um modelo
roteirizado, mas catálogo, leitura do PDF, executor e criação/verificação do DOCX
são reais em arquivos temporários. Esse teste não avalia a qualidade do GGUF.
Dois testes adicionais exercitam o adaptador real com um backend simulado,
incluindo streaming e liberação do lock.

O teste HTTP autenticado foi ampliado com Memórias e Documentos, usando serviços
locais reais e dados sintéticos. O carregamento de modelos e embeddings é
proibido nesse teste. A primeira execução encontrou um arquivo SQLite temporário
ainda aberto ao limpar os dados no Windows; o script agora coleta conexões
descartadas antes da limpeza. A execução final terminou com sucesso.

| Consulta | HTTP: três amostras (ms) | Mediana (ms) |
| --- | --- | --- |
| Memórias / Tech Unimar | 418,495; 397,675; 401,628 | 401,628 |
| Catálogo de Documentos | 187,943; 173,100; 173,837 | 173,837 |

Todas as amostras indicaram `model_state=not_used`. Não medem entrega WhatsApp,
voz real, interface Qt, qualidade da prova ou desempenho de inferência.

Na conversa real anterior, os registros indicavam aproximadamente 99,22 s para
a prova (73,34 s na seleção de ferramentas), 11,40 s para Memórias e 42,77 s
para o catálogo que falhou. Esses registros reais anteriores e os testes com
bases sintéticas não constituem comparação controlada de aceleração.

Registros: `data/logs/local-source-reasoning.log`,
`data/logs/local-source-reasoning.xml`,
`data/logs/local-source-reasoning-http-final.log`,
`data/logs/local-source-model-template.json` e
`docs/local-source-reasoning-measurements.json`.

Comandos adicionais para retomar a validação:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_local_source_reasoning.py tests/test_llama_warmup.py tests/test_message_intent.py tests/test_conversation_continuity.py tests/test_module_consultation_consent.py tests/test_tool_retrieval.py tests/test_agent_platform.py -q
.\.venv\Scripts\python.exe -m scripts.smoke_module_access_activation
.\.venv\Scripts\python.exe -m scripts.check_model_message_template
```

## Próximos passos

### Atualização de 05/10/2026 — compromissos marcados e resposta de ciclo

O histórico real confirmou a frase `Acesse, agenda e liste todos os compromissos
marcados.` na conversa `5acce5fa566d`, com autorização somente para Agenda.
A resposta levou 40.360,798 ms, marcou modelo frio e interrompeu três chamadas
malsucedidas. A palavra `marcados` não era aceita pelo caminho direto.
Os argumentos e o erro específico dessas chamadas não estavam persistidos no
histórico consultado; não atribuir as falhas à falta de autorização sem evidência.

`core/direct_actions.py` agora reconhece `marcados` e `que estão/foram marcados`,
preservando filtros e operações adicionais para o agente. As regressões incluem
a frase exata na web/Work e no WhatsApp com transporte simulado; uma consulta
com `todos` também verifica compromissos além de 365 dias. Não houve ampliação
de permissões, remoção do limite de repetições ou mudança do modelo.

`ai/react.py` mantém a instrução de recuperação para o modelo na trajetória e
apresenta ao usuário apenas o motivo da interrupção, sem `Mude de estratégia`,
nomes de ferramentas ou instruções para ajustar argumentos. Cada erro de
ferramenta desse fluxo registra nome e código do erro, sem argumentos, conteúdo
da agenda ou credenciais, para permitir diagnosticar uma recorrência.

Validação final: **388 testes passaram em 62,70 s**, cobrindo agenda, limites de
loops, web, WhatsApp simulado, fontes locais, retomadas, consentimento, política
de ferramentas e continuidade. Ruff e verificação das diferenças passaram.
Antes da correção, as duas variantes novas falharam na classificação direta.

Além dos testes com bases temporárias, a leitura da agenda instalada funcionou
com o comando de acesso e encontrou **dois compromissos**, sem confirmação
adicional. A frase exata foi repetida três vezes pelo motor local atualizado,
com chamadas ao modelo/executor proibidas: 45,941 ms; 3,092 ms; 1,925 ms.
Nenhum compromisso foi alterado nem conversa nova criada. São tempos do motor,
sem HTTP, interface ou transporte WhatsApp; não são comparação controlada com
o tempo de 40,36 s da conversa anterior nem avaliação de inferência do GGUF.

Registros: `data/logs/agenda-marked-regression.log`,
`data/logs/agenda-marked-regression.xml` e
`data/logs/agenda-marked-real-read.json`. A porta web 8790 estava sem serviço
na última checagem. Nenhum processo foi encerrado ou iniciado nesta intervenção.
A primeira etapa pendente segue sendo abrir normalmente o Celsius com o código
atualizado e validar a sessão real, inclusive a prova de Matemática Discreta.

### Atualização de 05/10/2026 — incubação e vírgula no comando de acesso

A conversa relatada confirmou dois desvios: a pergunta sobre a incubação do
projeto local era classificada como assunto geral, permitindo uma resposta do
modelo sem evidência; a vírgula logo após `acesse` ficava fora dos separadores
aceitos. Além disso, `veja` e `verifique ... listados` não usavam o caminho direto
da agenda. Antes das correções, os testes novos reproduziram 14 falhas, com
176 testes existentes passando nesse grupo inicial.

Correções incrementais:

- `core/message_intent.py` identifica perguntas sobre vínculo, incubação e origem
  do projeto Celsius ou do projeto/empresa do usuário. A política exige Memórias
  quando nenhuma fonte foi liberada; não abre esse módulo implicitamente e não
  transforma ausência de consulta em uma resposta negativa. Perguntas gerais
  sobre incubadoras, escala Celsius e Celsius Network continuam assuntos gerais;
  pesquisas públicas explícitas mantêm o encaminhamento web.
- `core/module_access.py` aceita `Acesse, agenda`, inclusive com artigos,
  saudações e `TAREFA:`. Aspas, exemplos, negação e nomes desconhecidos continuam
  sem conceder acesso. Documentos explicitamente liberados ou um anexo podem ser
  a fonte da verificação, sem exigir uma segunda fonte em Memórias.
- `core/module_access_context.py` conserva essa fonte na segunda validação do
  executor. Não concede novas fontes a subtarefas.
- `core/direct_actions.py` aceita `veja`, `verifique` e `confira`, com os sufixos
  `listados`, `cadastrados`, `agendados` e `registrados`. Pedidos completos com
  `todos` consultam todos os registros, sem modelo nem segunda confirmação.
  Filtros de situação, datas, operações adicionais e palavras ambíguas como
  `estados` continuam fora desse atalho; não são silenciosamente descartados.

Validação final: **616 testes relevantes passaram em 49,98 s**, incluindo web,
worker Windows, WhatsApp com transporte simulado, retomadas, memória/histórico,
cancelamento, política de ferramentas, adaptador do modelo e offline. Ruff e
verificação das diferenças passaram. Não foi executada a suíte completa nem
inferência real do GGUF nesta intervenção.

O teste HTTP autenticado usa serviços reais com bases temporárias sintéticas:

| Consulta | Tempo HTTP completo (ms) |
| --- | --- |
| Pergunta sobre incubação, sem `acesse` — indicação de Memórias | 158,817 |
| Agenda: `traga todos os meus compromissos` | 166,359 |
| `Acesse, agenda e verifique todos os compromissos listados` | 167,787 |
| `Acesse, agenda e veja todos os compromissos cadastrados` | 163,912 |
| Memórias / incubação — três amostras | 427,371; 419,994; 408,288 |

Todas as amostras marcaram `model_state=not_used`; os carregamentos do modelo e
embeddings eram proibidos. Não representam inferência, transporte real WhatsApp
nem comparação controlada antes/depois. Registros:
`data/logs/project-facts-agenda-regression.log`,
`data/logs/project-facts-agenda-regression.xml` e
`data/logs/project-facts-agenda-http.json`.

A instância web inspecionada era o PID 14036, iniciado às 18:55:19, antes das
alterações desta intervenção (19:03–19:06). A etapa 8 permanece pendente de
reinicialização normal e verificação na sessão real. Não houve reinício,
mudança de configuração global, instalação, commit ou push. A tentativa anterior
de iniciar o serviço pelo Codex foi rejeitada por `blocked by policy`, sem motivo
detalhado; não foi usado outro mecanismo para contornar a rejeição.

1. Preservar as alterações locais do usuário/OpenCode e ler `AGENTS.md` antes
   de continuar. Não fazer commit/push sem autorização.
2. Ativar o código atualizado por uma reinicialização normal do Celsius. Na
   última inspeção, o processo web da porta 8790 era o PID 11576, iniciado às
   17:30:33, antes dessas alterações. Não foi reiniciado nesta intervenção.
   Uma inicialização anterior pelo Codex recebeu `blocked by policy`; não usar
   outro mecanismo para contornar essa rejeição.
3. Repetir as três frases na sessão real e conferir fontes, DOCX/PDF baixável,
   ausência de segunda autorização para leitura e tempo até a resposta.
   A tarefa pausada foi preservada; uma retomada deve continuar respeitando
   sua autorização e os limites de progresso, sem apagar etapas anteriores.
4. Medir a inferência real da prova com o modelo já carregado, sem duplicar
   a carga do modelo enquanto a instância aberta usa a GPU. Registrar os tempos
   e avaliar se as questões realmente correspondem ao PDF. Não prometer que
   mudanças de encaminhamento resolvem qualquer alucinação do modelo.
