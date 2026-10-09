# Plano retomável: acesso explícito a módulos

Atualizado em 05/10/2026. Projeto: `E:\PythonProjectCELSIUS`.

## Estado atual e próximo passo

Última continuação de 05/10: corrigido o formato de argumentos das chamadas
anteriores no template GGUF. A tarefa `e0e1e16ec179` já consultava o catálogo,
mas o modelo rejeitava argumentos JSON em texto. O histórico real da tarefa
agora renderiza pelo template e pelo adaptador corrigidos. 397 testes passaram;
checkpoint e permissões preservados. Detalhes e retomada no mesmo chat após
ativação do serviço em `docs/local-source-reasoning.md`.

Nova falha de 05/10, tarefa `1142643384cf`: o modelo inventou um caminho de
entrada dentro da pasta da tarefa. Corrigido com catálogo real antes do modelo
e resolução de referências de leitura inexistentes para um nome exato e único
da biblioteca autorizada. Mantidas as fronteiras entre tarefas e os grants.
A origem real foi lida; 452 testes passaram. Detalhes e pendências de ativação
e avaliação da prova universitária em `docs/local-source-reasoning.md`.

Continuação mais recente de 05/10: corrigidas as falhas de interpretação em
Memórias e Documentos relatadas na conversa `5595d1af5881`. O encaminhamento agora
preserva a fonte do comando `acesse`; listagens simples de documentos dispensam
modelo; tarefas documentais recebem ferramentas relevantes; mensagens do modelo
são compatíveis com o template GGUF instalado. A rodada ampla passou em 806
testes e, após o ajuste final, 174 testes dos caminhos afetados passaram.
Validação HTTP e diagnóstico com o template real também passaram. Ver
`docs/local-source-reasoning.md` para causas, medições e retomada. A etapa 8
continua pendente de ativação no processo aberto e avaliação da prova com
inferência real. Não houve reinício do Celsius, commit ou push nesta intervenção.

**Etapas 1–7 implementadas e verificadas; etapa 8 parcialmente executada.**
A política está conectada às entradas,
ao contexto, às ferramentas e às fontes privadas. Confirmações e retomadas
recuperam a autorização original com validação de identidade, conversa, módulos,
modo, ação e arquivos. Conforme a correção do usuário em 05/10, web e Windows
não têm botão/seletor de acesso: o usuário escreve ou fala `acesse` mais fonte
e ação. A seleção/visibilidade da sidebar não limita o acesso explícito no chat.
WhatsApp usa a identidade e as permissões reais do dono,
com validação nas confirmações e na entrega dos resultados. A chave de ativação
foi habilitada no `.env` desta instalação em 04/10/2026. A continuação da etapa 7
corrigiu a intenção, a seleção
semântica e a concisão do modelo real. As regressões do backend e das interfaces
passaram; os 16 testes do golden set final passaram com encoder local real,
incluindo todos os pisos numéricos. A validação HTTP autenticada com a chave do
`.env` passou em dados temporários. A inicialização do serviço real foi bloqueada
pela camada de execução do Codex; o registro informa apenas `blocked by policy`
e não identifica o mecanismo ou motivo detalhado. Sua compatibilidade em execução
ainda não foram verificadas. Nenhum serviço foi iniciado ou reiniciado nesta etapa.

Próximo passo: concluir a etapa 8 após o usuário iniciar o Celsius; verificar
saúde, catálogo de fontes e compatibilidade dos pedidos no serviço real.
O registro de 03/10 é histórico; a continuação de 04/10 abaixo descreve as
correções e os limites atuais. Preservar alterações locais e critérios de qualidade.
Ao concluir cada etapa, atualizar sua situação, os testes executados, seus
resultados e o próximo passo nesta mesma página. Uma etapa só está concluída
quando sua implementação e seus critérios de aceitação forem verificados.

### Continuação de 05/10: consulta sem segunda autorização

O comando `acesse <módulo>` já libera a consulta naquele pedido, por texto ou
transcrição de voz. Consultas locais e geração de saídas derivadas, quando
declaradas seguras e autorizadas, não passam por uma nova decisão semântica do JEV
e não criam aprovação adicional mesmo se o chamador enviar `force_approval`.
A validação da fonte, da conta e dos caminhos permanece obrigatória antes de
executar a ferramenta; argumentos que elevam o risco não são dispensados.
Alterações de registros, preenchimento de cópias com dados pessoais, exclusões,
envios e ferramentas desconhecidas mantêm as confirmações de efeitos existentes.

O modelo recebe uma instrução explícita para não solicitar autorização por
escrito de fontes já liberadas. Pedidos de liberação inventados pelo modelo são
descartados da resposta e dos avisos de progresso; dados consultados são usados
como resposta quando disponíveis. Esclarecer valores ausentes continua permitido.
RELATÓRIOS permite ferramentas de leitura de seus arquivos sem liberar a pasta de
DOCUMENTOS. Não houve criação de botão de acesso nem ampliação por histórico.

Arquivos: `core/module_tool_access.py`, `core/module_access.py`,
`core/module_access_context.py`, `core/decisions.py`, `ai/tools.py`, `ai/react.py`,
`tests/test_module_consultation_consent.py` e o guia de acesso.
Validação: 866 testes na rodada ampla (101,60 s); após os ajustes de leitura de
relatórios e eventos, 529 testes dos caminhos afetados passaram (36,59 s),
incluindo 37 regressões novas. Ruff e verificação das diferenças passaram.
Teste HTTP autenticado com dados temporários e ferramentas reais passou,
sem modelo e sem transporte WhatsApp real. Registros em
`data/logs/module-consultation-consent.log`, `module-consultation-consent-final.log`
e `module-consultation-consent-http.log`. Não é avaliação do GGUF ou reconhecimento
de voz real, nem medição de aceleração da inferência.

A configuração local permanece habilitada. Não havia listener na porta 8790 na
verificação desta continuação; não iniciamos nem reiniciamos o serviço. Próximo
passo: iniciar normalmente o Celsius com o código atualizado e conferir o fluxo
real. Preservadas as alterações anteriores, sem commit ou push.

## Objetivo e regras acordadas

O Celsius deve consultar dados privados somente quando o usuário escrever ou
falar o comando no pedido, por exemplo: `acesse ESTOQUE e gere um relatório`.
Não há botão ou seletor de liberação. Isso deve reduzir contexto desnecessário e
confusão de assuntos; o ganho de velocidade será medido, sem prometer aceleração
do modelo ou alteração do uso de CPU/GPU.

- Dizer ou escrever `acesse` e o nome do módulo já autoriza sua consulta naquele
  pedido. Não solicitar uma segunda liberação por escrito nem `AUTORIZAR` para
  acessar os dados. Confirmação de efeitos é independente da autorização da fonte.
- A liberação vale para o pedido ou a tarefa correspondente, não para toda a
  conversa. Outra mensagem não herda automaticamente o acesso.
- `AUTORIZAR` e `RETOMAR` preservam o acesso daquela tarefa, na mesma identidade
  e conversa. Cancelamento ou término encerra esse acesso. Tarefas antigas sem
  registro de autorização precisam de nova liberação antes de consultar dados.
- Uma frase de acesso não é senha nem substitui autenticação, permissões da conta,
  disponibilidade real do recurso, limites do modo ou confirmações de ações sensíveis.
- Configurar, esconder, retirar ou exibir um módulo na sidebar não autoriza nem
  impede consultas no chat. Fontes prontas do catálogo continuam acessíveis por
  `acesse`, mesmo com o menu neutro. O uso direto das telas administrativas mantém
  suas próprias permissões. Feature flags desligadas continuam indisponíveis.
- Sem acesso, informar: `Sem permissão para acessar ESTOQUE. Para liberar neste
  pedido, diga ou escreva: acesse ESTOQUE e ...`. Negar antes de carregar modelo ou dados
  quando a necessidade da fonte for inequívoca.
- Conversa comum, explicações gerais e pesquisa pública não exigem acesso privado.
  `Explique controle de estoque` não equivale a `Consulte meu estoque`.
- Saudações e `TAREFA:` não alteram a regra: `Olá, consulte meu estoque` exige
  acesso; `Olá, quais são suas capacidades?` continua com resposta rápida.
- Autorizar ESTOQUE permite produzir relatório ou gráfico com esses dados.
  Autorizar RELATÓRIOS sozinho não libera estoque, clientes ou outras fontes.
- Um arquivo anexado pode ser lido/preenchido para o pedido correspondente, sem
  liberar toda a base de DOCUMENTOS. A saída deve ser um arquivo real verificável.
- MEMÓRIAS controla leitura e gravação persistente, inclusive extração automática.
  O histórico necessário à conversa atual é distinto; resultados privados antigos
  precisam de tratamento de origem para não contornar a restrição atual.
- Conteúdo do modelo, documentos, páginas web e resultados de ferramentas nunca
  pode conceder ou ampliar acesso.

## Módulos e nomes aceitos

Reutilizar os identificadores de `core/modules.py`, sem criar módulos duplicados.
MEMÓRIAS é uma fonte persistente adicional, não um novo módulo empresarial.

| Nome para o usuário | Identificador existente ou fonte |
| --- | --- |
| ESTOQUE | `inventory` |
| DOCUMENTOS | `knowledge` |
| RELATÓRIOS | `reports` |
| MEMÓRIAS | `memory` (fonte persistente; não adicionada ao catálogo empresarial) |
| AGENDA | `agenda` |
| CLIENTES | `customers` |
| FORNECEDORES | `suppliers` |
| PRODUTOS E SERVIÇOS | `products_services` |
| PROCESSOS E PRAZOS | `cases_deadlines` |
| ORÇAMENTOS | `quotes` |
| FINANCEIRO | `finance` |
| CANAIS E NOTIFICAÇÕES | `notifications` |

Normalizar acentos, maiúsculas, pontuação e variantes controladas, incluindo
`FORMEDCEDORES`, sem aceitar nomes desconhecidos. Reconhecer múltiplas fontes
explicitamente pedidas e preservar o restante do comando. Não interpretar uma
frase citada ou um texto anexado como autorização.

## Etapas de implementação

### 1. Política central e reconhecimento — concluída

- Revalidar `AGENTS.md`, diferenças locais e sobreposições antes de editar.
- Criar uma política pequena, compartilhada, usando a normalização existente de
  `core/message_intent.py`; definir acesso por pedido, fontes e caminhos anexados.
- Reconhecer prefixos e seleção explícita, com validação no servidor. Separar a
  mensagem original, preservada no histórico, do comando usado no encaminhamento.
- Definir necessidade de acesso para pedidos claros; ambiguidades não devem
  liberar módulos nem forçar um especialista.
- Criar testes puros: acentos, pontuação, saudações, `TAREFA:`, múltiplos módulos,
  exemplos citados, fontes desconhecidas e comandos compostos.

Aceite: classificação determinística sem modelo, embeddings ou leitura privada;
uma simples menção ao assunto não concede acesso.

Implementação em `core/module_access.py`, com 102 testes em
`tests/test_module_access.py`. As funções não consultam serviços, dados, modelo ou
embeddings. O reconhecimento reutiliza `normalize_text`/`strip_task_prefix`,
mantém mensagem original e comando separados, reconhece nomes e aliases
controlados e distingue pedido de acesso de permissão efetivamente disponível.
A decisão exige um escopo e recebe as permissões do chamador; a integração deverá
obtê-las da identidade/configuração real, nunca do texto do modelo.

Os dados de acesso são imutáveis e não têm estado global por conversa. Caminhos
de anexos são recebidos explicitamente: o chamador ainda deverá validá-los com
`file_security` e comprovar a origem do upload. Uma decisão não valida um caminho
nem autentica o usuário por si só. Prefixos citados não concedem acesso. Navegação
como `acesse https://...` continua distinta de comandos de módulos.

O reconhecimento prévio é conservador: identifica fontes em pedidos claros, mas
não pretende deduzir todos os pedidos ambíguos. A verificação por ferramenta,
argumentos e fonte na etapa 3 continua obrigatória; fonte não identificada nunca
significa permissão implícita. `AUTORIZAR`/`RETOMAR` não concedem acesso por texto;
o resgate seguro da autorização persistida permanece para a etapa 4.

### 2. Entrada do chat e contexto seletivo — concluída

- Aplicar a política em `core/chat_service.py`, `ai/engine.py`,
  `workers/ai_worker.py` e no caminho desktop de `ui/window.py`.
- Negar pedidos inequívocos antes de preparar modelo, memória, agenda, anexos
  desnecessários, RAG ou executor. Manter anexos explicitamente enviados acessíveis.
- Remover consultas privadas automáticas do prompt quando não autorizadas;
  condicionar extração de memória à autorização explícita.
- Manter trabalho demorado fora da thread principal da interface.
- Registrar a origem privada das respostas e filtrar contexto reutilizado para
  impedir que histórico de uma tarefa anterior contorne a política.

Aceite: testes com leitores/modelo que falham se chamados comprovam ausência de
acesso nas recusas e respostas rápidas; perguntas gerais continuam usando o
modelo quando necessário, com contexto mínimo.

Implementação em `core/module_access_context.py` e integração com
`core/chat_service.py`, `ai/engine.py`, `ai/react.py`, `workers/ai_worker.py`,
os controllers da janela e `core/web_api/chat.py`.

- A recusa ocorre antes de modelo, memória, extração de anexos e executor.
  Somente a resolução do upload já registrado e o histórico da conversa são
  necessários à entrada web; nenhuma recusa extrai o conteúdo do anexo.
- A mensagem original permanece no histórico; o comando limpo chega ao
  encaminhamento. O prompt informa as fontes liberadas, preservando o sentido de
  `acesse ESTOQUE e gere um gráfico`, mesmo sem repetir estoque no comando.
- Permissões efetivas vêm da configuração e da identidade fornecida pelo servidor;
  módulos escondidos continuam distintos de módulos desativados. A lista pessoal
  não amplia os módulos disponíveis na instalação. Não há seletor novo na UI ainda.
- Contexto por pedido usa ContextVar e é restaurado em término, erro ou cancelamento.
  Conteúdo e seleção de um pedido filho não ampliam as fontes da tarefa pai.
- Memória, perfil empresarial no prompt, agenda e RAG recebem verificações de
  contexto. Consultas a memória/classificação semântica foram retiradas da thread
  principal da janela; as consultas relevantes vão para o worker. A agenda deixou
  de entrar automaticamente no prompt da janela.
- Uma consulta às memórias não inicia outra extração pelo modelo. No fluxo novo,
  aprendizado automático exige MEMÓRIAS e um candidato a declaração/pedido de
  memorização; recebe somente a fala atual do usuário, sem hipóteses do assistente.
  O worker de extração preserva o contexto original de autorização.
- Respostas, inclusive falhas/cancelamentos, têm metadados de fontes e escopo.
  O contexto enviado ao modelo omite fontes não autorizadas e respostas antigas
  sem origem confiável. Os arquivos e mensagens exibidos ao usuário são preservados.
  Essa escolha conservadora pode diminuir o contexto de conversas antigas.
- Anexos da seleção nativa têm consentimento interno imutável e validação do arquivo
  exato em `file_security`, sem ampliar raízes globais. Objetos JSON não podem
  simular esse consentimento. Anexar um arquivo não libera toda a base de documentos.
- A troca/criação de conversa durante uma resposta fica bloqueada na janela para
  preservar o escopo; é possível interromper e depois mudar de conversa.

Chave de implantação: `settings.agent.explicit_module_access`, padrão **False**.
Ela foi habilitada apenas nas configurações temporárias dos testes e medições.
Nenhum arquivo de preferências real foi alterado, e nenhum serviço foi reiniciado.
Não apresentar os guardas de entrada como substitutos das etapas 3 e 4.

### 3. Ferramentas e fontes protegidas — concluída

- Mapear ferramenta e argumentos à fonte efetivamente consultada; verificar antes
  da execução em `ai/tools.py` e nos atalhos de `ai/react.py`/`ai/engine.py`.
- Inspecionar serviços de estoque, registros, agenda, memória e RAG; impedir
  leitura indireta e carregamento de bases alheias à fonte autorizada.
- Validar caminhos em `core/file_security.py`, inclusive acesso a bancos privados
  por ferramentas de arquivos. Avaliar execução de código/comandos, que pode
  contornar verificações de ferramentas; não alegar isolamento sem comprovação.
- Filtrar ferramentas/contexto antes de seleção semântica desnecessária.
- Preservar confirmações e políticas existentes; distinguir resultado da
  ferramenta de conclusão verificada da tarefa.

Aceite: autorizar ESTOQUE não libera CLIENTES; autorizar RELATÓRIOS não libera
fontes empresariais; gerar arquivo a partir de dados já autorizados funciona.
Nenhum atalho conhecido pode ignorar a mesma política.

Implementação em `core/module_tool_access.py`, dispatcher e funções registradas
de `ai/tools.py`, entradas de ReAct/multiagente, seleção de ferramentas e serviços
privados. Causas confirmadas: o dispatcher não verificava fontes; atalhos usavam
serviços diretamente; cadastros carregavam todo o JSON; construção de serviços
de catálogo/clientes/relatórios também inicializava bases não relacionadas.

- Cada ferramenta tem política explícita. Ferramenta e argumentos são verificados
  antes da aprovação e execução; ferramentas futuras sem política são recusadas.
  Com implantação ligada, o dispatcher também recusa execução sem contexto.
  As funções do catálogo repetem a verificação, impedindo acesso direto pelo registro.
- Relatórios verificam todas as fontes reais. Estoque usa ESTOQUE; Executivo usa
  ESTOQUE, CLIENTES, FORNECEDORES, ORÇAMENTOS e PROCESSOS E PRAZOS. RELATÓRIOS
  sozinho não libera essas fontes. A geração insere o novo registro e entrega o
  arquivo produzido, sem consultar a coleção de relatórios antigos.
- Estoque, memória, fornecedores, agenda, biblioteca de documentos e RAG verificam
  acesso na construção, obtenção do singleton e operações públicas, inclusive em
  instâncias já carregadas. Catálogo não inicializa estoque; clientes não inicializa
  fornecedores; relatórios inicializam somente os serviços consultados.
- Cadastros passam a consultas SQLite filtradas por módulo, usando o helper de WAL
  e transações do projeto. Consultar um ID também restringe a consulta antes de
  desserializar o conteúdo; não revela se um ID pertence a uma fonte não autorizada.
  Escritas concorrentes são transacionais e a preparação usa o bloqueio compartilhado.
- A migração de cadastros é única, transacional e preserva o JSON original. Não
  migra dentro de um chat restrito, pois isso leria outras fontes. Dados inválidos
  cancelam toda a importação. Alterações posteriores do JSON por versões antigas
  geram erro explícito, evitando substituição silenciosa ou divergência oculta.
- Arquivos privados de infraestrutura, bancos/índices, credenciais, perfil,
  preferências, logs e backups ficam inacessíveis pelas ferramentas genéricas,
  mesmo com todos os módulos liberados. Anexos têm exceção para o arquivo exato,
  sem permitir disfarçar banco/configuração como documento. Saídas desta execução
  são legíveis somente no contexto atual. DOCUMENTOS não permite ler arquivos
  antigos de `agent_workspaces`/`chat_outputs` sem anexá-los explicitamente.
- Navegação mantém os guardas existentes de HTTP público; abrir o navegador também
  valida o destino no modo restrito. Arquivos locais, URLs com credenciais, IPs
  privados e serviços locais não contornam os módulos. Nenhuma navegação real foi
  executada para validar isso: destinos e resolução foram simulados nos testes.
- Execução arbitrária de código fica bloqueada na política restrita, inclusive com
  todas as fontes. Filtros Python e Job Objects não demonstram isolamento dos arquivos
  do host. O backend Docker existente não foi instalado nem validado neste computador;
  não apresentar esta política como sandbox do sistema operacional.
- Ferramentas sem acesso são retiradas antes dos embeddings. Classificação semântica
  adicional de especialistas é desativada no caminho restrito; não há novos agentes
  ou chamadas ao modelo. Workers de indexação preservam o contexto do pedido.
- Cancelamento é verificado antes/depois da execução. Recusas têm resultado de
  permissão, não sucesso. Confirmações destrutivas e verificação de artefatos existentes
  permanecem; sucesso de ferramenta não prova conclusão da tarefa inteira.

Validação: **79 novos testes** em `tests/test_module_tool_access.py`. Incluem bases
temporárias reais, JSON preservado, rollback completo, migração concorrente, conteúdo
de CLIENTES deliberadamente inválido que AGENDA nunca desserializa, instâncias
carregadas, anexos, fontes de relatórios, confirmação e cancelamento. O relatório
de estoque autorizado é gerado em Markdown e seu conteúdo/arquivo são verificados.
Os testes anteriores de PDF/DOCX e documentos continuam passando; não se trata de
avaliação visual de documentos ou de inferência com o modelo real.

Regressões selecionadas: 589 testes de backend/API passaram na execução ampla;
depois da inclusão de suporte ao diretório de dados fora do projeto, 179 testes
de ferramentas, política de entrada e arquivos passaram novamente, incluindo o
novo caso. A janela foi validada em processo separado com 21 testes. Total de
casos distintos nesta etapa: **611 aprovados**. Ruff e formatação passaram nos
19 arquivos de implementação/teste desta etapa; `git diff --check` passou.
Há avisos de depreciação do pytest-asyncio/Starlette; não são falhas funcionais.
A suíte completa não foi executada; fica para a etapa 7.

Medição isolada de 501 recusas reais pelo dispatcher, com configuração temporária
e stubs de importação pesada do ambiente de testes: primeira 0,091 ms, mediana
das 500 seguintes 0,0129 ms, P95 0,0141 ms. Não houve inferência, consulta de estoque,
RAG ou aprovação. Esses valores medem a barreira, não a resposta completa, modelo
frio/quente, CPU/GPU ou WhatsApp. Não há medição antes/depois do modelo nesta etapa.

Implantação: **ainda desligada**. Nenhuma base real foi migrada, serviço reiniciado,
configuração global alterada, dependência instalada ou commit/push realizado.
A mudança de armazenamento dos cadastros entra em vigor ao inicializar o serviço
com o novo código, mesmo com a chave de acesso desligada. Antes desse passo, na
implantação controlada, parar processos antigos que escrevem JSON, fazer backup,
preparar a migração fora do chat e verificar contagens/IDs. O JSON permanece como
referência, mas não recebe novas escritas. Não executar versões antigas em paralelo
nem fazer rollback de código sem reconciliar alterações novas do SQLite.

Próxima etapa: persistir o grant confiável na tarefa/aprovação e validar identidade,
conversa, módulos disponíveis e caminhos ao retomar. Saídas permitidas apenas em
memória precisarão ser recuperadas a partir de artefatos comprovados da própria
tarefa. Não recuperar permissões do texto do modelo, do histórico ou de um pedido
novo; manter recusa para tarefas antigas sem autorização registrada.

### 4. Tarefas, confirmações, cancelamento e retomada — concluída

- Persistir fontes autorizadas e escopo com a tarefa, usando os helpers existentes.
- Adaptar `ai/task_runtime.py` e `core/tool_approval.py`: confirmações e retomadas
  recuperam somente a autorização correspondente e não ampliam seu alcance.
- Tratar tarefas antigas sem autorização de forma segura e com orientação clara.
- Propagar contexto a workers/continuações, isolando conversas e requisições.
- Limpar contexto em sucesso, falha e cancelamento; manter liberação de locks e
  verificações de cancelamento antes/depois das operações demoradas.

Aceite: retomada legítima funciona; outra conversa não reutiliza a autorização;
falhas e cancelamento não deixam acesso ativo nem locks presos.

Implementação em `core/module_access_checkpoint.py`, `core/module_access_context.py`,
`core/tool_approval.py`, `core/agent_tasks.py`, `ai/task_runtime.py`, `ai/engine.py`,
`ai/multi_agent.py`, `core/chat_attachments.py`, `core/agent_artifacts.py`,
`core/chat_service.py`, `core/web_api/agents.py` e `workers/ai_worker.py`.

Causas confirmadas e correções:

- Aprovações comuns não guardavam o acesso original e eram perdidas ao reiniciar.
  A política restrita usa SQLite pelos helpers existentes, com validade de cinco
  minutos e consumo único transacional. O modo legado permanece compatível.
- Tarefas usavam o identificador bruto da conversa. Na política restrita, tarefa,
  aprovação e execução multiagente usam o escopo confiável da entrada. Na web,
  os endpoints de tarefas/execuções também exigem a identidade autenticada.
- Autorizações armazenam somente fontes concedidas, modo e arquivos específicos;
  nunca são reconstruídas do texto do modelo ou do prefixo de uma nova mensagem.
  A retomada revalida configuração, recursos disponíveis e seleção pessoal vigente.
  Ações e argumentos propostos possuem digest e não podem mudar após a confirmação.
- Anexos são copiados para entradas da própria tarefa, com segurança de caminhos
  e verificação de cancelamento. SHA-256 permite recusar anexos e saídas alterados.
  Somente saídas registradas pelas ferramentas contam como artefatos da tarefa;
  arquivos vizinhos e caminhos apenas mencionados pelo modelo não concedem acesso.
- Tarefas antigas sem registro confiável exigem uma nova tarefa com acesso explícito.
  Tarefas antigas sem escopo de identidade não são reassociadas automaticamente.
  Término, falha e cancelamento encerram a autorização; RETOMAR não republica seus
  resultados privados em uma mensagem sem acesso. Pausas legítimas preservam o grant.
- Cancelamento por outro processo é observado entre etapas e pelo callback de
  geração, com consulta do checkpoint no máximo a cada 250 ms. Escritas atrasadas
  não ressuscitam uma tarefa cancelada. Efeitos interrompidos nunca são repetidos.
- A confirmação web restrita envia AUTORIZAR com a identidade e os módulos atuais.
  Se o coordenador estiver ocupado, não grava aprovação antecipada; informa a falha
  para permitir novo envio. O modo legado conserva seu contrato anterior.
- O supervisor retomava a primeira execução à espera de aprovação, independentemente
  do código. Agora associa o código exato e exige resultado confiável da execução.
  Sucesso de ferramenta não transforma uma tarefa ainda incompleta em concluída.
- Respostas recuperadas recebem metadados das fontes originais na web e na janela,
  antes da entrega. Assim o próximo pedido público não recebe conteúdo privado
  por um histórico incorretamente marcado como sem fontes. Contextos são liberados
  em finally; não há classificação semântica adicional no encaminhamento restrito.

Validação: **39 novos casos**, sendo 38 em `tests/test_module_access_resume.py` e
um em `tests/test_desktop_module_access.py`. Usam bases/arquivos temporários reais,
ferramentas e raciocínio simulados. Incluem identidade/conversa diferentes,
revogação pessoal e por configuração, prefixo novo sem ampliação, proposta/modo
alterados, anexos múltiplos após limpeza de uploads, saídas alteradas, expiração,
reinicialização, consumo concorrente único, cancelamento durante efeito, liberação
de locks, confirmação HTTP ocupada, recuperação multiagente e histórico privado.

Regressões: **538 testes de backend/API passaram** na execução ampla, incluindo
offline, documentos, ferramentas, modos e cancelamento. A janela passou em processo
separado com **22 testes**. Depois dos ajustes finais de segurança de leitura e
expiração, os 221 casos diretamente afetados foram repetidos. Total distinto
selecionado nesta etapa: **561 aprovados**, incluindo o caso adicional de cancelamento
na recuperação com apenas um worker. Ruff, formatação e git diff --check
foram verificados nos arquivos desta etapa. A suíte completa fica para a etapa 7.

Medição local de 501 recuperações de autorização sem arquivos: primeira 0,0472 ms,
mediana das 500 seguintes 0,0078 ms, P95 0,0246 ms. Escopo e configuração sintéticos;
nenhuma consulta privada, inferência, embeddings, RAG ou rede. Mede apenas a barreira,
não a resposta completa nem o modelo frio/quente. Arquivos grandes acrescentam o
custo real de leitura e hash; não há comparação antes/depois do modelo nesta etapa.

Limites: o cancelamento é cooperativo e não desfaz um efeito que já começou. Uma
interrupção com resultado desconhecido exige revisão humana. A verificação de hash
não é isolamento do sistema operacional nem impede alterações externas entre a
checagem e o uso. Nenhuma base real foi migrada, serviço reiniciado, configuração
global alterada ou dependência instalada. Não houve commit/push. Ativação desligada.

Próxima etapa à época: **5 — seletores na web e janela Windows**, concluída abaixo.

### 5. Seletores na web e janela Windows — histórico, substituído em 05/10

- Adicionar escolha simples de fontes perto do campo de mensagem, com indicação
  de que vale apenas para aquele pedido. Respeitar configuração/permissões reais.
- Integrar contrato da API em `core/web_api/chat.py` e controles em
  `core/web_api/static/app.js`, HTML/CSS e `ui/chat/input_area.py`.
- Limpar seleção após envio aceito; preservar a escolha se o envio falhar.
- Manter atividades dos agentes recolhidas por padrão e não abrir painéis ao
  selecionar módulos ou ativar Work.

Aceite: selecionar ESTOQUE equivale ao comando explícito, não altera a sidebar
nem concede acesso permanente; interface permanece responsiva.

Implementado o botão **Acessar dados** junto ao botão Work, nas duas interfaces.
Um menu compacto permite selecionar múltiplas fontes, incluindo Memórias. O aviso
**Somente neste pedido** mostra as escolhas perto da mensagem; há remoção/limpeza
explícita. O seletor respeita os temas e não abre atividades ou painéis dos agentes.

- Catálogo comum em `core/module_access_context.py`: apenas fontes habilitadas,
  prontas e com seus recursos ativos. Memórias segue o recurso de memória e não
  cria um módulo empresarial. Esconder um módulo não o desativa nem autoriza acesso.
- API autenticada `GET /api/v1/chat/access-modules` calcula as fontes disponíveis
  da configuração e da seleção pessoal real. `POST /api/v1/chat/messages` recebe
  `access_modules`, valida identificadores/quantidade e revalida as permissões na
  entrada. Identidade e permissões enviadas pelo cliente não substituem as reais.
- A seleção equivale ao prefixo explícito e pode ser combinada com ele. RELATÓRIOS
  sozinho continua sem liberar ESTOQUE. O pedido seguinte não herda a escolha.
- Web e Windows capturam uma cópia da seleção para o envio. Limpam após o aceite;
  em falha, preservam escolha, texto e anexos para tentar novamente. Controles de
  acesso ficam indisponíveis durante o processamento. A criação automática da
  primeira conversa preserva a escolha até o envio; trocar/criar conversa
  explicitamente elimina a seleção anterior.
- Na web, sair da conta invalida escolhas e respostas atrasadas do catálogo.
  Respostas fora de ordem não sobrescrevem atualização mais recente. Uma conversa
  diferente recebida de WhatsApp/celular também elimina a escolha do rascunho.
- Nenhuma seleção é salva como autorização permanente ou preferência da sidebar.
  Os seletores ficam ocultos com a política desligada. A configuração global
  `explicit_module_access` permanece `False`; ativação e reinício são da etapa 8.

Arquivos desta etapa: `core/module_access_context.py`, `core/web_api/chat.py`,
`core/web_api/static/app.js`, `app.css`, `index.html`, `ui/chat/input_area.py` e
`ui/window.py`. Alterações anteriores do usuário/OpenCode foram preservadas.

Validação em 03/10/2026: **559 testes selecionados passaram**, sendo **527 de
backend/API** e **32 de Windows em processo separado**. São **29 novos casos**:
19 em `tests/test_module_access_picker.py` e 10 em
`tests/test_desktop_work_layout.py`. Um fixture antigo de
`tests/test_desktop_module_access.py` foi atualizado para incluir o controle de
entrada. Cobertura inclui permissões reais, módulo oculto/desativado, recurso
desligado, fontes desconhecidas, contrato legado, autenticação, acesso por pedido,
prefixo combinado, falha de envio, primeira conversa, navegação, temas, teclado,
menu com muitas fontes e Work recolhido. Regressões incluem offline, confirmações,
retomadas, cancelamento, orçamento de loops e intenções rápidas.

Comandos para repetir, sem instalar dependências:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_module_access.py tests/test_module_access_ingress.py tests/test_module_tool_access.py tests/test_module_access_resume.py tests/test_module_access_picker.py tests/test_web_api.py tests/test_web_agents.py tests/test_offline.py tests/test_message_intent.py tests/test_chat_service.py tests/test_agent_tasks.py tests/test_agent_modes.py tests/test_modules.py tests/test_operation_control.py tests/test_loop_budget.py tests/test_multi_agent.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_desktop_work_layout.py tests/test_desktop_module_access.py -q
.\.venv\Scripts\python.exe scripts/smoke_module_access_ui.py
```

O último comando usa o navegador Edge já instalado e a interface web real com
respostas HTTP simuladas, fora do pytest que simula Playwright. Não abre perfil
do usuário nem acessa serviço real. Passou com falhas de upload/envio, aceite,
pedido seguinte sem acesso, atualização de permissões, troca de conversa, logout,
respostas fora de ordem e Work recolhido. Temas claro/escuro verificados em 320 e
390 pixels, além de desktop. Capturas reais da web e do Qt foram inspecionadas.

Medição de 50 atualizações JavaScript do seletor: mediana abaixo da resolução do
relógio usado (`0,0 ms`), máximo `0,1 ms`. Mede somente atualização do DOM, sem
layout, pintura, HTTP, modelo ou carga fria/quente. Não demonstra aceleração das
respostas do Celsius. Testes de raciocínio usam mocks; a suíte completa e a medição
do modelo ficam para a etapa 7. Ruff, formatação, sintaxe JavaScript e diferenças
foram conferidos nos arquivos desta etapa.

Não houve leitura de bases privadas reais, alteração global, instalação,
reinício de serviço, commit ou push. Os seletores estão prontos para ativação
controlada; não foram ativados no Celsius em uso.

Próxima etapa à época: **6 — WhatsApp e fluxos completos**, concluída abaixo.

### 6. WhatsApp e fluxos completos — concluída

- Aplicar a mesma política às mensagens recebidas; WhatsApp não tem uma regra
  paralela de autorização. Preservar pareamento e identificação do usuário.
- Recusar com instrução curta e legível; entregar textos adequados ao WhatsApp e
  anexos reais, preservando as correções de formatação já realizadas.
- Testar transporte simulado e fluxos locais isolados. Testes que enviem mensagens
  reais a pessoas dependem de instrução explícita do usuário.

Aceite: pedido sem prefixo é negado; pedido com fonte autorizada produz o arquivo
esperado; fontes não autorizadas não entram no relatório.

Causas confirmadas: o transporte enviava o pedido ao coordenador sem identidade
nem seleção pessoal de módulos. Os controles de envio a contatos seguiam outro
caminho e suas confirmações guardavam apenas telefone/texto, sem autorização.
A fila de resultados também não revalidava as fontes. O prefixo de acesso e o
formato DOCX podiam confundir o encaminhamento; perguntas gerais reutilizavam
o especialista anterior. Respostas rápidas já terminadas recebiam um aviso de
trabalho e aguardavam outra passagem da fila. Fontes recuperadas de uma tarefa
só eram publicadas no fim da execução, depois do estado terminal; cancelamentos
podiam aparecer como encerrados antes de sua resposta estar salva.

Implementação em `core/whatsapp.py`, `core/whatsapp_outbox.py` e ajustes pontuais
em `core/chat_service.py`, com exemplos atualizados no modal WhatsApp da web:

- O dono ativo do pareamento fornece identidade e permissões pessoais ao mesmo
  coordenador usado pela web. Preferências pessoais não ampliam os módulos da
  instalação; esconder na sidebar continua distinto de desativar.
- A intenção é reconhecida no comando sem prefixo, preservando a autorização
  na mensagem que chega ao coordenador. Perguntas gerais usam Assistente; pedidos
  inequívocos de estoque permanecem em Estoque mesmo quando pedem saída DOCX.
  Conversas, capacidades e recusas rápidas retornam diretamente, sem executor,
  modelo ou aviso de tarefa em andamento.
- A procura de contato exige CANAIS E NOTIFICAÇÕES antes de resolver o nome.
  `CONFIRMAR` recupera a autorização original, revalida identidade, conversa e
  disponibilidade, e confere o destinatário/texto contra o resumo da proposta.
  Códigos continuam de uso único, com validade de dez minutos. Registros antigos
  sem autorização não são liberados quando a política está ativa.
- A fila durável guarda dono, escopo e fontes para cada entrega. Reconexão e
  `REENVIAR RESULTADO` revalidam permissões e entregam somente o resultado
  original; nunca repetem a tarefa ou uma movimentação de estoque. Resultados
  antigos sem origem confiável ficam bloqueados sob a política nova.
- Arquivos são enviados pelo identificador registrado da saída real. Falta ou
  expiração do arquivo é informada no estado da conexão, sem inventar um anexo.
  Tabelas continuam convertidas para texto legível no WhatsApp; linhas de caminho
  local geradas junto a anexos são removidas do texto enviado. O histórico no
  computador e os documentos permanecem disponíveis.
- `STATUS` informa andamento sem repetir conteúdo privado do progresso quando
  a política está ativa. `CANCELAR`, `NOVA CONVERSA`, `AJUDA`, confirmações e fila
  ocupada continuam funcionando. A ajuda mostra fontes efetivamente disponíveis
  e explica que a liberação vale apenas para o pedido.
- Metadados das fontes são definidos antes do estado/evento terminal; no
  cancelamento, a resposta é salva antes de liberar a tarefa para a entrega.

Validação em 03/10/2026: **647 testes distintos selecionados passaram**, em
processos separados: **570 regressões backend/API**, **45 novos casos de
WhatsApp** e **32 da janela Windows**. O grupo legado WhatsApp/formatação tinha
43 casos aprovados antes das alterações e permanece aprovado. Ruff, formatação,
sintaxe JavaScript e diferenças foram conferidos nos arquivos desta etapa.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_whatsapp_module_access.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_module_access.py tests/test_module_access_ingress.py tests/test_module_tool_access.py tests/test_module_access_resume.py tests/test_module_access_picker.py tests/test_web_api.py tests/test_web_agents.py tests/test_offline.py tests/test_message_intent.py tests/test_chat_service.py tests/test_agent_tasks.py tests/test_agent_modes.py tests/test_modules.py tests/test_operation_control.py tests/test_loop_budget.py tests/test_multi_agent.py tests/test_whatsapp.py tests/test_message_formatting.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_desktop_work_layout.py tests/test_desktop_module_access.py -q
.\.venv\Scripts\python.exe scripts/smoke_module_access_ui.py
.\.venv\Scripts\python.exe -m ruff check core/whatsapp.py core/whatsapp_outbox.py core/chat_service.py tests/test_whatsapp.py tests/test_whatsapp_module_access.py scripts/smoke_module_access_ui.py
.\.venv\Scripts\python.exe -m ruff format --check core/whatsapp.py core/whatsapp_outbox.py core/chat_service.py tests/test_whatsapp.py tests/test_whatsapp_module_access.py scripts/smoke_module_access_ui.py
E:\node.exe --check core/web_api/static/app.js
git diff --check
```

Os testes novos usam coordenador, persistência, política, ferramentas, relatórios
e estoque reais em diretórios temporários, com transporte WhatsApp simulado.
PDF e DOCX foram gerados, registrados, enviados ao transporte simulado e seus
conteúdos lidos para confirmar o item/quantidade e a ausência de outras fontes.
Modelo, memória, leitores alheios e executor falham se acionados nas respostas
rápidas. Cobertura inclui fontes desativadas/ocultas, permissões revogadas enquanto
um pedido espera, campos de transporte forjados, cancelamento, falha, confirmação
alterada/corrompida, retomada, reconexão, arquivo ausente e reenvio sem execução.

O fluxo de entrada de peças usou planejamento simulado, mas autorização,
checkpoint, ferramenta, persistência e alteração do estoque temporário reais:
a quantidade só mudou depois de `AUTORIZAR` e não mudou novamente ao repetir
o código ou retomar a tarefa encerrada. Não é avaliação do raciocínio do modelo.
As perguntas gerais e o cancelamento também usam respondedor simulado. A
retomada do serviço de confirmação foi testada em instância temporária, sem
reparear ou reiniciar o Celsius real.

O navegador Edge instalado executou HTML/JS reais contra respostas HTTP de
fixture: exemplos de WhatsApp com política ligada/desligada e regressões do
seletor passaram. Não acessou perfil nem servidor reais. Última amostra de 50
atualizações DOM: mediana abaixo da resolução (`0,0 ms`), máximo `0,2 ms`, sem
layout, pintura, HTTP ou modelo. Durações dos testes não medem latência de uma
resposta real. A medição do modelo frio/quente, CPU/GPU e a suíte completa
continuam reservadas para a etapa 7; avisos de depreciação do ambiente persistem.

Exemplos após a ativação controlada:

- `acesse ESTOQUE e gere um relatório de estoque em PDF`
- `acesse ESTOQUE e gere um relatório de estoque em DOCX`
- `acesse ESTOQUE e dê entrada de 3 unidades de um item no estoque`; responder
  `AUTORIZAR <código>` somente após conferir a ação proposta.
- `acesse CANAIS E NOTIFICAÇÕES e mande mensagem para João: texto`; conferir
  destinatário/texto e responder `CONFIRMAR <código>` para aquele envio literal.
- `quem é voce?`, `olá me diga as suas capacidades`, `STATUS` e `CANCELAR`
  continuam distintos de execução de tarefa e não liberam fontes privadas.

Limites: não houve envio real a contatos nem teste da disponibilidade do
transporte pareado. Recebimento/download de documentos e áudios pelo WhatsApp
não foi implementado nesta etapa; anexos de saída estão cobertos. Pedidos de
gráficos ou planejamento que dependem do modelo ainda precisam de avaliação
na etapa 7. A autorização não isola um atacante com controle total do disco/OS.
As verificações de entrega usam a disponibilidade atual, sem prometer atomicidade
com alterações externas de permissões/arquivos durante o envio.

Não houve consulta de bases privadas reais, alteração da configuração global,
instalação, reinício do serviço, mudança no pareamento, commit ou push. A chave
`explicit_module_access` permanece `False`; implementação testada com a chave
ativa apenas nos fixtures. `main.py` e `tests/test_business_records.py`, alterados
fora desta etapa, foram preservados, assim como as demais mudanças locais.

**Handoff da etapa 6 (histórico): etapa 7 — medições e regressões.**

### 7. Medições e regressões — concluída em 04/10/2026

- Medir encaminhamento, acessos a memória/RAG, classificação, espera pelo modelo,
  primeiro token e resposta completa, sem registrar conteúdo sensível.
- Comparar recusas rápidas, capacidades, pergunta geral, relatório de estoque
  autorizado e documento anexado. Separar modelo frio/quente, mocks, processamento
  local real e transporte WhatsApp; registrar amostra e condições.
- Rodar testes relevantes, offline e regressões das alterações anteriores;
  tentar suíte completa se viável. Separar grupos Qt se reaparecer falha nativa.
- Usar apenas bases temporárias e garantir que documentos, estoque e memórias
  reais não sejam alterados pelos testes.

Aceite: resultados medidos documentados; sem promessa baseada só em mocks;
falhas, cancelamento e ausência de progresso cobertos; limites conhecidos claros.

#### Alterações e causas confirmadas

- `core/turn_metrics.py`, `core/inference_guard.py` e `core/llama_cpp.py` agora
  separam carregamento do modelo, espera pelo lock e consumo real da geração.
  Em streaming, criar o gerador não mede o trabalho nativo: o cronômetro acompanha
  cada consumo e também falhas. As métricas guardam somente fases permitidas,
  tempos e estado do modelo, sem conteúdo de mensagens ou documentos.
- A primeira rodada backend teve 1.858 aprovados, um ignorado e duas falhas.
  Uma confirmou perda do resultado de uma ferramenta quando o cancelamento
  chegava depois do efeito: `executar_ferramenta` interrompia antes do checkpoint.
  `ai/task_runtime.py` agora solicita adiar somente essa verificação pós-execução,
  salva o resultado conhecido antes de verificar cancelamento/limite e antes de
  calcular hashes dos arquivos. Efeitos de resultado desconhecido continuam
  pausados e não são repetidos. As confirmações e permissões foram preservadas.
  A outra falha era o teste do diretório padrão sob a variável de isolamento;
  `tests/test_settings.py` remove a variável apenas naquele teste.
- `tests/test_direct_browser.py` cobre cancelamento depois do efeito com a
  política desligada e ligada. `tests/test_module_access_measurements.py` tem
  quatro casos de limites de medição, privacidade e liberação de locks em
  cancelamento/erro. Esses casos usam fronteiras nativas simuladas; não medem
  o desempenho do GGUF.
- `tests/test_golden_set.py` calcula seu relatório de avaliação uma vez por
  processo e reutiliza-o nas asserções do mesmo conjunto. Antes cada asserção
  reconstruía o encoder e o índice. Os rótulos, pisos e asserções não foram
  afrouxados. Não foi concluída uma rodada anterior inteira para calcular ganho
  de tempo antes/depois dessa alteração.
- `scripts/benchmark_module_access.py` mede o coordenador, ferramentas,
  persistência e modelo reais fora do pytest. Isola todos os dados e configurações
  em pasta temporária, bloqueia rede, memória, RAG e seleção semântica nos casos
  que dispensam esses recursos, e verifica os arquivos gerados. Somente a escolha
  do modelo existente é lida das preferências reais. O relatório persistido é
  `docs/module-access-measurements.json`, sem conteúdo das conversas.

#### Testes executados e resultado final

Todos os arquivos de testes foram distribuídos em quatro processos. Qt foi
separado: a tentativa inicial de combinar os três grupos nativos parou depois
dos testes de UI e seu processo de teste foi encerrado. Essa tentativa não conta
como aprovação. O serviço Celsius do usuário não foi encerrado.

| Grupo final | Aprovados | Ignorados | Falhas |
| --- | ---: | ---: | ---: |
| Backend, excluindo três arquivos Qt e golden set | 1.865 | 1 | 0 |
| `tests/test_ui.py` | 71 | 2 | 0 |
| Desktop Work e seletores de módulos | 32 | 0 | 0 |
| Golden set com embeddings reais | 9 | 0 | 7 |
| **Total de casos distintos** | **1.977** | **3** | **7** |

Os 1.968 casos aprovados fora do golden set incluem offline, permissões,
confirmações/retomadas, WhatsApp, artefatos reais em dados temporários,
cancelamento, falhas e ausência de progresso. Muitos usam mocks do modelo e
transporte conforme `tests/conftest.py`; não comprovam latência do modelo real
nem entrega pela conta WhatsApp. Ruff e formatação passaram nos dez arquivos
Python alterados nesta etapa. Persistem avisos de depreciação do ambiente.

Evidências locais ignoradas pelo Git: `data/logs/stage7-backend.xml`,
`stage7-ui.xml`, `stage7-desktop.xml`, `stage7-golden.xml` e
`stage7-model-run.log`. A rodada intermediária de medição com outras avaliações
concorrentes está em `stage7-measurements-initial.json`; ela não é a medição final.

Para reproduzir, executar pytest em processo filho com `CELSIUS_DATA_DIR`,
`CELSIUS_INVENTORY_FILE`, `CELSIUS_MEMORIAS_FILE`, `CELSIUS_CHATS_FILE`,
`CELSIUS_PREFERENCES_FILE` e `CELSIUS_CUSTOMER_PROFILE_FILE` apontando para
diretórios/arquivos temporários próprios; usar `QT_QPA_PLATFORM=offscreen`,
`HF_HUB_OFFLINE=1` e `TRANSFORMERS_OFFLINE=1` naquele processo. Não sobrescrever
configurações globais nem usar bases reais. Com esse isolamento:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --ignore=tests/test_ui.py --ignore=tests/test_desktop_work_layout.py --ignore=tests/test_desktop_module_access.py --ignore=tests/test_golden_set.py --junitxml=data/logs/stage7-backend.xml
.\.venv\Scripts\python.exe -m pytest tests/test_ui.py -q --junitxml=data/logs/stage7-ui.xml
.\.venv\Scripts\python.exe -m pytest tests/test_desktop_work_layout.py tests/test_desktop_module_access.py -q --junitxml=data/logs/stage7-desktop.xml
.\.venv\Scripts\python.exe -m pytest tests/test_golden_set.py -q --junitxml=data/logs/stage7-golden.xml
```

O benchmark abaixo cria seu próprio isolamento. Executá-lo separadamente das
avaliações pesadas, sem mudar o modelo selecionado. Ele carrega uma cópia do
modelo em seu processo, portanto exige memória disponível e não testa a sessão
do serviço aberto:

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_module_access.py --model --samples 15
```

#### Medições locais reais — 03/10/2026

Modelo configurado: `qwen-heretic-q4_k_m`, GGUF existente de 5.780.090.240 bytes.
Parâmetros usados: contexto 16.384, todas as camadas GPU, lote 1.024, threads
automáticas, mmap/mlock e aquecimento automático ativados. As medições finais
ocorreram após os processos de avaliação terminarem. O serviço web aberto pelo
usuário permaneceu intacto; não foi chamado pelo benchmark.
O benchmark recupera a escolha do GGUF, usa o perfil de inicialização desse
modelo e configurações padrão/ambiente do processo isolado; não reproduz todas
as preferências e o estado da sessão aberta.

| Caminho | Amostras | Mediana total | P95 observado | Recursos usados |
| --- | ---: | ---: | ---: | --- |
| `quem é voce?` | 15 | 222,643 ms | 228,211 ms | Coordenador/persistência; sem modelo |
| `olá me diga as suas capacidades` | 15 | 219,000 ms | 224,676 ms | Coordenador/persistência; sem modelo |
| Capacidades com `TAREFA:` | 15 | 220,280 ms | 227,568 ms | Coordenador/persistência; sem executor/modelo |
| Pedido de estoque sem liberar acesso | 15 | 221,174 ms | 228,847 ms | Recusa antes de ler dados/modelo |
| Estoque autorizado, relatório PDF | 3 | 508,067 ms | 942,151 ms | Ferramentas reais e verificação do arquivo |
| Estoque autorizado, relatório DOCX | 3 | 443,026 ms | 495,238 ms | Ferramentas reais e verificação do arquivo |
| Preencher DOCX anexado, campos fornecidos | 3 | 201,020 ms | 218,076 ms | Ferramenta real, original preservado; sem planejamento LLM |
| Aritmética no respondedor comum, modelo carregado | 3 | 2.804,254 ms | 3.509,797 ms | GGUF real, encaminhamento fixado ao modelo configurado |
| Pergunta geral no respondedor comum, modelo carregado | 3 | 7.486,152 ms | 7.555,551 ms | GGUF real, sem ferramentas/contexto privado |

O P95 com três amostras equivale ao máximo; essas amostras pequenas não estimam
uma distribuição de produção. Importações iniciais, transporte WhatsApp/API e
exibição da UI não estão incluídos. Os relatórios usam estoque sintético com um
item; não representam uma base grande. O preenchimento usa campo explícito e
não mede interpretação de um formulário complexo pelo modelo.

Comparação da política ligada/desligada no **mesmo código atual**: identidade
225,582 → 222,643 ms; capacidades 219,713 → 219,000 ms; capacidades com `TAREFA:`
218,503 → 220,280 ms (15 amostras por condição). Diferenças pequenas, sem ganho
estatístico demonstrado. Não foi executado código antigo nem reproduzida a
conversa histórica de quase oito minutos; não atribuir uma aceleração dessa
ordem somente à nova política. Seu custo isolado observado foi cerca de
0,07–0,21 ms nas últimas amostras, muito abaixo do tempo do modelo.

Carregamento real em processo novo: **4.561,306 ms**. É modelo frio no processo;
o cache de arquivos do Windows não foi limpo e o aquecimento automático foi
mantido. Não é medição de SSD frio ou primeira execução após instalar. O log
nativo confirmou Vulkan na **AMD RX 7600 e 34/34 camadas na GPU**, com buffer
de pesos Vulkan de 4.812,25 MiB. Isso comprova offload nesta medição, sem medir
a porcentagem de utilização da GPU nem explicar por si só o monitor do usuário.

No respondedor comum, as três respostas aritméticas foram corretas (`4`), os
seis pedidos gerais concluíram sem agente especializado nem sintaxe de chamada
de ferramenta visível. Primeiro token registrado: aritmética 1,12–1,16 s,
pergunta geral 1,12 s; primeiro texto visível: respectivamente 2,29–3,13 s e
2,44–4,39 s. Respostas gerais não vazias não comprovam precisão de qualquer
assunto; não foi feita avaliação factual completa dessas explicações.

Há também sondagens da interface nativa com prompt mínimo, **sem o tratamento
do respondedor comum**. A primeira aritmética levou 6,74 s e a repetição 6,21 s;
ambas terminaram, mas falharam no critério de retornar somente `4`. A explicação
nativa levou 43,86 s e atingiu o limite existente de 1.536 tokens, sem respeitar
o pedido de duas frases. O caminho comum foi substancialmente mais curto nos
casos medidos. Essas diferenças reforçam a necessidade de validar prompt/template
e concisão; não demonstram que diminuir arbitrariamente o limite resolveria a
qualidade. Não foi trocado modelo nem mudada configuração global.

CPU média do processo durante as sondagens nativas: 3,75–3,84% da capacidade
total da máquina, calculada por tempo de CPU / tempo de parede / CPUs lógicas.
Não equivale ao pico de CPU do Gerenciador de Tarefas. RAM do processo após cada
sondagem: aproximadamente 7.009–7.033 MiB, não pico e não VRAM.

Cancelamento real após o primeiro chunk nativo foi observado e liberou o lock;
a observação depois do pedido levou 0,024 ms. Esse teste cancela entre chamadas
nativas; não comprova interrupção imediata enquanto C++ carrega pesos ou processa
um chunk/prefill. As fases são aninhadas e não devem ser somadas como se fossem
independentes. Os callbacks proibidos confirmam ausência de memória/RAG/encoder
nos caminhos rápidos e nas consultas sintéticas que dispensam esses recursos;
não foi medida uma consulta real à memória ou ao RAG privados do usuário.

#### Pendências observadas em 03/10/2026 — histórico

O golden set com **Qwen/Qwen3-Embedding-0.6B local real, em CPU**, levou 484,68 s.
A construção dos vetores de ferramentas levou 260,82 s e os perfis de modos
43,45 s, conforme o progresso real do encoder. A captura de stack durante a
espera mostrou Torch/SentenceTransformer codificando ferramentas. Isso confirma
um gargalo de inicialização dessa avaliação; não é tempo do GGUF na RX 7600
nem reprodução completa de uma requisição do usuário.

| Falha observada | Resultado | Critério preservado |
| --- | ---: | ---: |
| Recall das ferramentas esperadas | 71,15% | ≥ 85% |
| Pedidos operacionais sem ferramenta | 25% | ≤ 10% |
| Acurácia de modos | 57,89% | ≥ 85% |
| Paráfrases com ferramenta capaz | 8/15 (53,33%) | ≥ 70% |
| Ganhos reais atribuídos à camada semântica | 0 | Pelo menos um |
| Comparação de ferramentas em pergunta geral F04 | Caminho atual vazio, lexical com duas ferramentas | Teste antigo exige igualdade |
| Pedido de relatório sobre Python | Seleção inclui READ_CORE | Teste de tópico exige ausência |

Não tratar as sete falhas como sete vulnerabilidades comprovadas. F04 revelou
uma expectativa antiga: remover ferramentas de uma pergunta geral é desejável,
mas a asserção exige igualdade com o caminho lexical. O teste de READ_CORE
infere ativação do piso a partir do conjunto final, que também pode vir da
seleção semântica. A avaliação de modos chama `resolve_mode`, que prioriza
comandos e palavras-chave e só classifica semanticamente pedidos operacionais
sem modo resolvido; não mede a execução completa do agente. Ainda assim, os
resultados baixos de capacidade e
paráfrases são pendências reais, não justificativa para reduzir os critérios.

**Primeira ação pendente naquele registro: etapa 7, triagem e correção semântica.**
Inspecionar `evals/harness.py`, `evals/cases.py`, `tests/test_golden_set.py`,
`ai/tool_retrieval.py`, `core/message_intent.py`, `core/agent_modes.py` e
`ai/react.py`. Reproduzir por caso em bases temporárias e com modelo de embeddings
já carregado, separando intenção incorreta, seleção incorreta e expectativa
antiga. Corrigir contratos de teste somente com justificativa verificável;
preservar os pisos numéricos. Medir cache de ferramentas/perfis e o benefício
de evitar recomputação antes de mudar parâmetros/dependências. Revalidar os
casos operacionais, gerais, autorizados e negados e executar novamente o golden
set. Avaliar concisão do prompt/template do GGUF com critérios explícitos.
Não ativar a etapa 8 enquanto o aceite estiver pendente.

`explicit_module_access` permanece **False** globalmente; True somente nos
fixtures e no benchmark isolado. Dados reais, pareamento e serviço aberto foram
preservados. Não houve instalação, reinício, commit ou push. `main.py` e
`tests/test_business_records.py`, já modificados por terceiros, não foram editados.

#### Continuação em 04/10/2026 — qualidade, cache e modelo real

Causas confirmadas e mudanças incrementais:

- Os filtros tinham decisões diferentes para consulta local, conversa e ação.
  `ai/tool_retrieval.py` passou a usar a intenção compartilhada, sem rejeitar uma
  consulta já reconhecida por outro filtro. Foram corrigidos singular/plural,
  pedidos de código, referências a memórias, consultas locais e pesquisa pública.
  Consultas claras a estoque, clientes, fornecedores e agenda dispensam o encoder.
  Identidade, capacidades e perguntas gerais continuam sem seleção de ferramentas.
- O cache dos vetores de ferramentas era descartado ao mudar o subconjunto ou
  sua ordem. Agora reaproveita cada descrição e invalida somente a descrição ou
  modelo alterado. A consulta usa a instrução de recuperação compatível com o
  encoder; perfis de modos deixaram de embutir o prompt longo de políticas.
  Orientação de consultas e documentos conferida no
  [modelo oficial Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B).
  Políticas e permissões continuam sendo aplicadas separadamente.
- A mesma consulta era codificada para ferramentas e modos no mesmo pedido.
  Agora seu vetor é reaproveitado somente no contexto daquele pedido. O cache
  guarda hash/chave e vetor, sem registrar texto privado na telemetria. Descrições
  públicas ficam em RAM; não foi criado cache persistente entre inicializações.
  Locks compartilhados são canceláveis e liberados em erro; resultados parciais
  de uma codificação cancelada não são publicados como cache válido. Em CPU,
  descrições são codificadas em lotes de quatro, com verificações entre lotes.
- A classificação lexical confundia pesquisa pública seguida de relatório com
  Documentos e contrato do cliente com Executor. Essas operações têm prioridade
  específica, respeitando modo escolhido explicitamente. A seleção semântica de
  consultas de leitura não propõe ferramentas que exigem confirmação; candidatos
  lexicais e pedidos explícitos de gravação mantêm suas regras de autorização.
- O GGUF continuava pensando internamente mesmo em pedidos explícitos de uma
  resposta mínima. O respondedor comum usa `enable_thinking=False` somente para
  perguntas gerais com formato breve explícito, sem ferramentas ou tarefa, e
  somente quando o template instalado oferece suporte. O handler de metadados é
  chamado por pedido, sem modificar o handler global. Pedidos complexos mantêm
  raciocínio; modelos/templates incompatíveis mantêm o caminho anterior. Não
  houve redução arbitrária do limite de tokens, troca de modelo ou dependências.
- A comparação denominada lexical usava por engano o seletor híbrido. Foi
  corrigida para `select_lexical_only`. Perguntas gerais devem ter zero ferramentas;
  o teste do piso agora o isola dos candidatos semânticos. Uma referência sem
  contexto, `e o preço dele?`, não deve preservar uma busca web lexical indevida:
  sua perda ainda conta contra o recall, sem alterar rótulos ou pisos. A cobertura
  ganhou um teste rápido específico. Os pisos de recall, modos, paráfrases e
  excesso de ferramentas foram preservados, sem novos skips ou xfails.
- O harness não executa ciclos do LLM. Métricas de sucesso de tarefa, reflexão,
  esgotamento e recuperação de erros agora são `null`, com zero casos executados
  pelo LLM, em vez de aparentarem medições reais de 0%.

Avaliação com **encoder local real**, 115 casos, 104 com ferramenta esperada:

| Critério | Antes (03/10) | Depois (seletor final) | Piso preservado |
| --- | ---: | ---: | ---: |
| Recall: alguma ferramenta esperada oferecida | 71,15% | 85,58% (89/104) | ≥ 85% |
| Casos operacionais sem ferramenta | 25% | 3,85% (4/104) | ≤ 10% |
| Modo correto | 57,89% | 94,74% (18/19) | ≥ 85% |
| Paráfrases com ferramenta esperada | 8/15 | 12/15 (80%) | ≥ 70% |
| Perguntas gerais com ferramentas | 0/11 | 0/11 | Sem novas ferramentas |
| Ferramentas oferecidas por caso, média | Ver relatório anterior | 4,83 | ≤ 6 |

Resultado final em `docs/semantic-routing-regression-final.json`; mede decisão,
não execução nem conclusão de tarefas. A precisão de candidatos é **25,5%** e
15/104 casos ainda não oferecem a ferramenta esperada. Quatro não oferecem
nenhuma: G01, H03, E13 e G08, incluindo referências ambíguas sem contexto.
Persistem candidatos irrelevantes em alguns pedidos e a diferença de modo C06
(Estoque versus Executor esperado). Não apresentar os pisos aprovados como
compreensão perfeita ou como teste de envio real pelo WhatsApp.

O novo script `scripts/benchmark_semantic_routing.py` usa bases temporárias,
encoder real offline e decisões sem efeitos de ferramentas. O relatório
`docs/semantic-routing-measurements.json` é a linha de base capturada nesta
continuação; `semantic-routing-after.json` e `semantic-routing-final.json` são
experimentos intermediários, apesar do nome do segundo, e não representam o
seletor final. No segundo experimento, três mudanças de subconjunto/ordem após
aquecimento levaram **1,17 ms**, sem nova chamada ao encoder. Isso demonstra
reuso, não custo zero para uma pergunta nova ou entre processos. A preparação
inicial de descrições e as consultas novas em CPU continuam custosas: uma
avaliação completa leva minutos. Não foi medida uma redução isolada e controlada
desse custo; execuções concorrentes não são comparação rigorosa de desempenho.

Nova medição com **o mesmo GGUF real `qwen-heretic-q4_k_m`**, RX 7600/Vulkan,
34/34 camadas offloaded. Benchmark isolado, respondedor comum real, sem memória,
RAG, ferramentas ou transporte nos dois casos gerais. Três amostras por caso:

| Caso no fluxo comum, modelo carregado | Antes, mediana | Depois, mediana |
| --- | ---: | ---: |
| `2 + 2`, somente o resultado | 2,804 s | 1,374 s |
| Explicação do céu azul em duas frases | 7,486 s | 3,250 s |

Aritmética: 3/3 retornaram `4`. Explicação: 3/3 terminaram em duas frases, sem
agente ou sintaxe interna de ferramentas. Primeiro texto visível: 1,055–1,091 s.
Esses casos curtos melhoraram aproximadamente 51% e 57%, respectivamente;
não garantem ganho igual para qualquer assunto nem qualidade factual ampla.
Processo frio carregou o GGUF em **7,462 s**, contra 4,561 s antes: não houve
melhoria medida no carregamento. Cache do Windows não foi limpo, e o início
coincidiu com testes curtos; condições não foram perfeitamente controladas.
As sondagens nativas mínimas, fora do respondedor comum, continuam longas e uma
atinge o limite existente. Não confundir esse controle com o novo fluxo breve.

No mesmo benchmark, 15 amostras por resposta rápida tiveram medianas próximas
de **148 ms**, sem modelo/encoder/RAG. Relatório sintético de estoque: PDF
**426 ms**, DOCX **362 ms** (três amostras); formulário anexado com campo explícito
**148 ms**. Arquivos e persistência reais, bases pequenas temporárias, sem
planejamento do LLM ou entrega real pelo WhatsApp. Cancelamento real após o
primeiro chunk foi observado em **0,0224 ms** e liberou o lock; não comprova
interrupção imediata dentro de um prefill/codificação/carregamento nativo.
Dados em `docs/module-access-measurements-stage7b.json`; linha de base em
`docs/module-access-measurements.json`. Telemetria contém medidas e critérios,
não respostas privadas, documentos ou credenciais.

Validação geral: **1.905 testes de backend passaram, um ignorado** (243,02 s);
**71 testes de UI passaram, dois ignorados** (3,88 s); **32 da janela Windows
passaram** (7,33 s). Reexecução curta após o último teste acrescentado: 68 passaram
(intenção e fronteira do modelo), incluindo um caso novo que não estava na
passagem ampla. **16 testes do golden set final passaram** em 243,06 s, com o
encoder real; todos os pisos foram preservados. A passagem anterior tinha uma
única falha na exigência lexical indevida de G01, corrigida conforme explicado.
Total distinto: **2.025 passaram e três foram ignorados**, em grupos separados;
não somar novamente os 68 casos reexecutados. XML/logs em
`data/logs/stage7b-backend`, `stage7b-ui`, `stage7b-desktop` e
`stage7b-golden-final`. Processos separados evitam misturar mocks e Qt com o
encoder real. Ruff e formatação passaram nos 17 arquivos Python desta continuação;
`git diff --check` passou, com avisos de conversão LF/CRLF existentes no workspace.

Limites restantes: embeddings em CPU ainda têm preparação fria lenta; não há
cache em disco, avaliação completa de raciocínio de agentes, pesquisa web ao vivo,
envio a contatos nem avaliação de memória/RAG privados. Cancelamento funciona
nas fronteiras controladas, sem interromper imediatamente todos os kernels
nativos. O serviço não foi reiniciado por esta execução. O processo Python web
observado no início (11772) não estava mais presente na conferência final, e
nenhum processo Python ou listener nas portas 8765/8000/8080 foi encontrado.
Isso não valida a saúde de um executável empacotado ou serviço em outra porta;
revalidar o estado de execução na etapa 8. A configuração global foi preservada:
`explicit_module_access` foi usado como True somente em fixtures/benchmark.
Pareamento e dados reais preservados; `main.py` e
`tests/test_business_records.py` não foram editados nesta continuação. Nenhum
commit, push, instalação ou alteração de configuração global foi feito.

### 8. Ativação e documentação — configuração ativada; serviço pendente

- Revisar diferenças finais e permissões; não fazer commit ou push sem autorização.
- Atualizar documentação de módulos, interface e exemplos de uso por canal.
- Antes de ativar, verificar tarefas e filas em andamento. Se necessário, reiniciar
  somente o serviço autorizado, preservando WhatsApp, arquivos e outros serviços.
- Confirmar saúde do serviço e compatibilidade dos pedidos após a ativação.

Aceite: informar o que está implementado, testado e ativado; listar limitações
restantes e explicar como liberar uma fonte sem confundir com aprovação de ações.

#### Execução em 04/10/2026

- `AGENTS.md`, diferenças e configuração reais revalidados. Nenhum processo
  Celsius/Python estava em execução, nem a API na porta configurada 8790.
  Não foi interrompida operação ativa. As mudanças externas em `main.py` e
  `tests/test_business_records.py` foram conferidas por hash e preservadas.
- Inspeção somente de leitura dos stores, sem imprimir mensagens, documentos,
  destinatários ou credenciais: 59 tarefas concluídas, 16 falhas, quatro pausadas,
  duas aguardando confirmação e sete em planejamento. Os 13 registros não
  terminais não tinham autorização de módulos registrada. Foram preservados,
  sem concessão retroativa; retomada exige novo pedido conforme a etapa 4.
- WhatsApp: 11 entradas concluídas, uma interrompida, nenhuma na fila ou em
  execução; quatro entregas já enviadas, nenhuma pendente; nenhuma confirmação
  de contato; store de aprovações de ferramenta e agendamentos ausentes.
  Pareamento salvo habilitado, sessão existente, sem indicação de revogação.
  Não foi enviada mensagem real nem alterado o pareamento.
- `AgentModeSettings` não é persistido por `save_local_preferences`. Foi usado
  o mecanismo existente de configuração `.env`/Pydantic, sem criar outro store
  nem mudar o padrão do código. Acrescentada apenas a linha
  `CELSIUS_AGENT__EXPLICIT_MODULE_ACCESS=true`, preservando os bytes anteriores.
  Configuração inteira comparada antes/depois: somente essa propriedade mudou.
  As preferências, modelos, permissões e módulos habilitados não foram alterados.
  `.env.example` recebeu uma opção comentada para outras instalações.
- Cópia protegida anterior e hashes para conferência foram salvos em
  `data/rollouts/module-access-stage8/`, fora do versionamento. Não publicar essa
  cópia: o arquivo de ambiente pode conter segredos. Para desativar futuramente,
  mudar apenas a chave, sem sobrescrever configurações posteriores com o backup.
- `scripts/smoke_module_access_activation.py` lê a chave do `.env` real, mas usa
  stores temporários e conta sintética com autenticação real. Passou com saúde,
  bloqueio de HTTP não autenticado, catálogo ativo, identidade/capacidades em
  Work sem modelo, recusa de estoque e relatórios PDF por prefixo e seletor.
  Conteúdo do PDF e download HTTP foram verificados. O pedido seguinte, na mesma
  conversa, perdeu corretamente o acesso. Preparação do modelo falha se chamada;
  ferramentas, geração, registro, persistência e autenticação são reais. Não é
  teste de credenciais ou bases do usuário, inferência nem transporte ao vivo.
  A primeira tentativa do smoke revelou dois problemas do próprio script:
  respondedor proibido também bloqueava o atalho real de relatório, e limpeza
  temporária não fechava uma conexão SQLite no Windows. Corrigidos no script,
  sem mudanças em autorização ou produção; a reexecução passou.
- Guia de uso e retorno à configuração anterior em `docs/module-access-guide.md`.
  A janela Python também lê a chave na próxima inicialização. Executável
  empacotado não recebe automaticamente o `.env` do checkout.
- Regressão de preparação: **253 testes passaram**, 41,45 s, cobrindo settings,
  catálogo, retomadas, WhatsApp, entradas e offline. **32 testes Qt passaram**,
  13,94 s; total distinto nesta etapa: **285 aprovados**, sem falhas ou skips.
  Smoke HTTP ativado passou. Smoke web com HTML/JS reais e HTTP de fixtures
  passou nos fluxos de seleção/envio/falha/troca de conversa, Work recolhido e
  temas/telas pequenas. Seus três envios foram simulados, sem servidor real.
  Ruff/formatação e diferenças passaram nos arquivos desta etapa. Evidências
  em `data/logs/stage8-preflight`, `stage8-desktop`, `stage8-activation-smoke.log`
  e `stage8-web-ui.log`. Esses resultados não substituem a conferência da API
  e do WhatsApp conectados depois da inicialização real.
- A revisão automática de aprovação rejeitou o comando `Start-Process` para
  iniciar a API em segundo plano, com a única razão **“blocked by policy”**.
  O usuário já autorizou a ativação; o bloqueio não foi uma falta de autorização
  na conversa. A política da ferramenta não permite escalada nesta execução.
  Nenhum servidor foi iniciado por essa tentativa, e a mesma ação não foi
  repetida por outro mecanismo. Saúde HTTP real, reconexão WhatsApp e interface
  contra o servidor ativo ainda não foram verificados.

**Primeira ação ao retomar:** o usuário inicia o servidor conforme o guia; ler
este registro e revalidar o estado/diferenças, tarefas e filas. Confirmar HTTP
`/api/v1/health`, login existente, catálogo **Acessar dados**, recusa sem fonte,
pedido autorizado e pedido seguinte sem acesso, evitando alterações desnecessárias
nas bases. Conferir a conexão WhatsApp sem enviar mensagens a contatos.
Não criar autorização para tarefas antigas; não alterar pareamento; não fazer
commit/push. Não repetir benchmarks reais da etapa 7 sem mudança relevante.

#### Ajuste solicitado em 05/10/2026: somente comando, sidebar independente

A instrução atual substitui os seletores da etapa 5 e as condições antigas que
tratavam escolhas da sidebar como permissões de dados. Resultados anteriores
são históricos e não descrevem o novo contrato.

- Removidos botão, menu, resumo, escolhas temporárias e payload de seleção do
  composer web e Windows. Work, voz, anexos e atividades recolhidas continuam.
  Atualizada a versão dos assets para evitar JavaScript antigo com HTML novo.
  Texto digitado/transcrito chega ao mesmo reconhecedor de `acesse`.
- `permitted_modules` usa fontes prontas do catálogo e feature flags reais;
  deixa de usar `settings.modules.enabled`, que configura módulos do perfil/menu.
  Preferências pessoais `enabled`/`sidebar_visible` também não restringem consultas
  pelo chat, confirmações ou entregas do WhatsApp. Nenhuma preferência real foi
  modificada, e consultar um módulo não o faz reaparecer no menu.
- A API rejeita `access_modules` não vazio: cliente antigo não concede acesso
  por seleção sem comando. O catálogo permanece disponível para informação,
  sem controle de seleção na interface. Autorizações internas já registradas de
  tarefas continuam imutáveis e revalidadas em confirmações/retomadas; não há
  herança para a próxima mensagem comum.
- Autenticação, contas inativas/somente leitura, escopo de identidade/conversa,
  disponibilidade real de recursos, integridade das propostas e confirmações
  sensíveis permanecem. Recursos com feature flags desligadas ou não prontos
  continuam indisponíveis. Escolha visual não é autorização nem revogação:
  testes de revogação agora verificam conta, recurso ou disponibilidade real,
  preservando cobertura de adulteração e acesso entre contas.
- Regressões HTTP autorizam AGENDA, CLIENTES, FORNECEDORES e ESTOQUE com sidebar
  global/pessoal neutra e negam o pedido seguinte sem prefixo. Voz transcrita usa
  wake word e parser reais, sem medir reconhecimento de áudio ao vivo. Smoke
  autenticado gerou/baixou PDF real de estoque em base temporária com sidebar
  neutra; seleção via API sem comando foi recusada.
- Smoke web com HTML/JS reais e HTTP de fixtures passou sem botão/menu,
  preservando comando/anexo em erro de upload/envio e enviando o pedido seguinte
  sem autorização implícita. Temas claro/escuro em 320/390 pixels e Work recolhido
  verificados. **341 testes backend passaram** (38,09 s); **28 Qt passaram**
  (18,83 s); **251 regressões adicionais passaram** (55,13 s), incluindo três
  casos novos de voz transcrita. Há 38 casos de entrada repetidos entre os grupos:
  **582 testes distintos aprovados**, sem falhas/skips na validação final.
  A primeira execução backend tinha três referências antigas já corrigidas em
  código carregado e um timeout de PDF durante execução concorrente; a reexecução
  final completa do grupo passou sem aumentar limites. Ruff/formatação passaram
  nos 13 arquivos Python; sintaxe JS e `git diff --check` passaram.

Evidências em `data/logs/module-command-backend-final`, `module-command-desktop`,
`module-command-regressions`, `module-command-http` e `module-command-web-ui`.
Guia atual: `docs/module-access-guide.md`. Sem bases reais nos testes, envio
real a contatos, commit, push ou instalação. A chave do `.env` permanece ativa.
O listener 8790 não foi encontrado nesta conferência; não houve nova tentativa
de iniciar o serviço bloqueado anteriormente. As mudanças Python valem na próxima
inicialização. Etapa 8 continua pendente quanto à validação do serviço real.

## Registro de continuidade

| Data | Etapa | Situação / evidência | Próxima ação |
| --- | --- | --- | --- |
| 02/10/2026 | Preparação | AGENTS.md e estado local lidos; plano salvo. Nenhuma nova política ativada. | Etapa 1 |
| 02/10/2026 | 1 | Biblioteca central e 102 testes novos; 176 testes selecionados passaram; Ruff passou. Sem alteração dos fluxos em execução. | Etapa 2: aplicar decisões nas entradas web/desktop antes de consultas ou preparação de recursos |
| 02/10/2026 | 2 | Entradas e contexto seletivo integrados; 50 testes novos. 408 testes backend e 21 nativos passaram em processos separados (429 distintos). Ruff passou. Chave de implantação desligada. | Etapa 3: verificar ferramentas, serviços e caminhos antes de acessar fontes privadas |
| 03/10/2026 | 6 | WhatsApp integrado às permissões reais; confirmações e entregas revalidadas. 647 testes selecionados passaram (570 backend, 45 novos WhatsApp, 32 Qt); navegador com fixtures passou. Arquivos PDF/DOCX reais em base temporária; transporte/planejamento simulados. Implantação desligada e pareamento real preservado. | Etapa 7: medir caminhos reais e tentar suíte completa, preservando bases privadas e separando testes Qt |
| 03/10/2026 | 7, parcial | Instrumentação e correção de cancelamento verificadas; 1.977 aprovados, 3 ignorados, 7 falhas no golden set real. Medianas: capacidades 219 ms, pergunta geral GGUF 7,49 s; RX 7600 com 34/34 camadas. Dados/resultados em docs/module-access-measurements.json. Implantação desligada. | Concluir aceite da etapa 7: triagem das sete falhas semânticas e da concisão nativa; revalidar antes da etapa 8 |
| 04/10/2026 | 7, concluída | Intenção compartilhada, cache por descrição/pedido, consultas claras sem encoder e template breve verificadas. 2.025 distintos aprovados, 3 ignorados; golden real 16/16 em 243,06 s. Recall 85,58%, modos 94,74%, gerais 0/11 com ferramentas. Modelo real carregado: aritmética 1,374 s, explicação em duas frases 3,250 s; 34/34 camadas Vulkan. Implantação desligada e serviço aberto preservado. | Etapa 8: conferir tarefas/filas/permissões, ativar controladamente e validar compatibilidade; embeddings frios em CPU e transporte real continuam limites explícitos |
| 04/10/2026 | 8, parcial | Chave ativada no .env, única propriedade alterada, backup privado salvo. Fila WhatsApp vazia; 13 tarefas antigas não receberam autorização. 285 testes passaram; smoke autenticado com PDFs para download e smoke web passaram em dados temporários. Pareamento e mudanças externas preservados. Start-Process rejeitado pela revisão automática: blocked by policy; API real ainda sem listener 8790. Guia em docs/module-access-guide.md. | Usuário inicia servidor/janela Python; conferir saúde, login, catálogo, recusas/pedidos autorizados e reconexão WhatsApp. Não repetir ação bloqueada por outro mecanismo; não conceder acesso retroativo |
| 05/10/2026 | Ajuste das etapas 5/8 | Botão/seletor removidos; acesso somente por comando, sidebar global/pessoal independente. 582 testes distintos aprovados; smoke web e PDF autenticado passaram em dados temporários. Preferências reais preservadas; .env ativo. | Conferir o serviço após iniciar a instalação Python; não reintroduzir seletor nem tratar o menu como permissão |

### Evidências da etapa 2

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_module_access_ingress.py tests/test_chat_service.py tests/test_module_access.py tests/test_message_intent.py tests/test_offline.py tests/test_capabilities_report.py tests/test_operation_control.py tests/test_settings.py tests/test_web_api.py tests/test_memory.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_desktop_module_access.py tests/test_desktop_work_layout.py -q
```

Resultado: 408 backend e 21 nativos passaram em processos separados. São 38
novos casos de integração e 12 novos casos nativos. Após os últimos ajustes de
cancelamento/indicação de fontes no prompt, os 38 casos de integração passaram
novamente. Ruff foi executado nos arquivos alterados. A suíte completa ainda
não foi executada; continuam os avisos de depreciação do ambiente de testes.

Medição isolada: cinco pedidos `TAREFA: Ola, consulte meu estoque`, com a nova
política habilitada, passaram pelo coordenador real e pela persistência de
conversas em pasta temporária. Modelo, memória e respondedor eram proibidos por
callbacks que falhariam se usados. Dependências pesadas foram substituídas pelos
stubs de importação de `tests/conftest.py`; não é teste do modelo real.

| Amostra | Política (ms) | Primeiro texto (ms) | Total do coordenador (ms) |
| --- | --- | --- | --- |
| 1 | 5,837 | 194,597 | 239,627 |
| 2 | 0,140 | 94,297 | 139,575 |
| 3 | 0,124 | 92,934 | 137,338 |
| 4 | 0,127 | 94,455 | 139,811 |
| 5 | 0,121 | 92,063 | 137,993 |

Mediana total: **139,575 ms**. Não incluem inicialização do aplicativo, API,
entrega WhatsApp ou exibição Qt. O modelo não foi usado em nenhuma amostra;
a primeira chamada não representa modelo frio. Não foi medida novamente a
latência do fluxo antigo, nem a qualidade/desempenho do modelo em tarefas reais.
Não houve troca de modelo, dependências, configuração global, commit ou push.

### Handoff da etapa 2: etapa 3 — histórico

- Verificar `executar_ferramenta` em `ai/tools.py` antes da aprovação e da execução.
  Mapear ferramenta + argumentos à fonte, inclusive relatórios de várias bases.
  Usar `current_access()`/grant imutável; conteúdo do modelo não pode conceder acesso.
- Proteger serviços e atalhos que consultam dados diretamente. O ContextVar ainda
  controla **contexto**, não os métodos dos stores. Chamadas internas administrativas
  fora do chat não devem ficar sujeitas a um estado global de liberação do chat.
- `module_context_allowed` permite o caminho legado quando não há contexto ativo.
  Portanto, não usá-lo como única barreira de segurança de ferramentas públicas.
  Todas as entradas de inferência precisam estabelecer contexto quando a política
  estiver ativa; verificar também caminhos de equipe/execução autônoma.
- Conferir seleção de ferramentas para pedidos cujo prefixo diz a fonte mas cujo
  comando é genérico (`acesse ESTOQUE e gere um gráfico`). O prompt informa a fonte;
  seleção e atalhos ainda precisam usar a mesma autorização sem perder o assunto.
- Guardar leitura de arquivos/bancos privados e avaliar execução de código/comandos;
  não afirmar que um processo arbitrário está isolado só porque o dispatcher foi
  protegido. Tratar o JSON compartilhado de `core/business_records.py` sem perda
  ou carregamento de módulos alheios, conforme o levantamento anterior.
- Etapa 4 continua obrigatória: tarefa retomada pode reutilizar prompt/arquivos
  persistidos. Autorizações e escopos precisam ser congelados e validados na
  retomada; tarefas antigas sem registro devem exigir nova liberação.
- O filtro de escopo do modelo não implementa isolamento completo das APIs de
  histórico entre usuários. Revalidar permissões/ownership existentes antes de
  afirmar segurança para múltiplos usuários ou fazer migrações de conversas.
- Não ativar a implantação ainda. Preservar todos os arquivos locais modificados,
  incluindo as correções anteriores e esta etapa; não fazer commit ou push.

### Evidências da etapa 1

Comandos de validação executados:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_module_access.py tests/test_message_intent.py tests/test_offline.py tests/test_capabilities_report.py -q
.\.venv\Scripts\python.exe -m ruff check core/module_access.py tests/test_module_access.py
.\.venv\Scripts\python.exe -m ruff format --check core/module_access.py tests/test_module_access.py
```

Resultado: 176 passaram (102 de acesso, 41 de intenção, 9 offline e 24 de relatório
de capacidades). Avisos de depreciação do pytest-asyncio/Python 3.14 continuam;
não houve falha nesses grupos. A suíte completa não foi executada nesta etapa.
O teste de política proíbe abertura de arquivos e importação de modelo/serviços
durante as chamadas, detectando consultas privadas indevidas nesse componente.

Medição local da biblioteca real, 500 chamadas por caso, após importação dos
módulos puros em namespace isolado para não executar a inicialização do aplicativo:

| Caso | Mediana (ms) | Percentil 95 (ms) |
| --- | --- | --- |
| Pedido de estoque sem acesso | 0,0555 | 0,0631 |
| Estoque autorizado + relatório | 0,0925 | 0,1165 |
| Identidade | 0,0194 | 0,0258 |
| Capacidades | 0,0243 | 0,0298 |
| Pesquisa pública | 0,0466 | 0,0558 |
| Múltiplas fontes | 0,0946 | 0,1152 |

Esses tempos incluem reconhecimento, decisão e formação da eventual recusa,
sem mocks de classificação. Não incluem inicialização do Celsius, chat, modelo,
Qt, arquivos ou WhatsApp. Nenhum módulo de inferência foi importado nessa medição.
Não há comparação antes/depois de resposta completa nem de CPU/GPU nesta etapa.
Nenhum serviço foi reiniciado, dependência instalada ou configuração global
alterada; não houve commit/push.

### Levantamento anterior para a etapa 2 (histórico)

- Usar `parse_module_access` somente com a mensagem atual do usuário e a seleção
  explícita validada da interface. Usar `decide_module_access` com permissões
  reais, escopo da conversa/identidade e anexos já validados.
- Preservar `original_text` no histórico; usar `command` no encaminhamento.
  Tratar comando vazio (apenas liberação de acesso) com orientação rápida, sem
  assumir uma tarefa nem conceder acesso a mensagens futuras.
- Usar `decision.denial` para pedidos claros; não preparar anexos/modelo/dados
  antes dessa verificação. Pedidos não identificados ainda precisam das barreiras
  da etapa 3. Não anunciar proteção completa com apenas a entrada do chat alterada.
- Inspeção anterior encontrou leitura antecipada de memórias e agenda em
  `ui/window.py` (`_start_ai_response`, `_build_system_prompt`) e classificação
  de agente antes do worker. Revalidar e mover trabalho necessário ao worker.
- `core/chat_service.py` prepara modelo e memórias em `_run_turn`;
  `workers/ai_worker.py` prepara anexos antes de `gerar_resposta`. Todos os caminhos
  precisam aplicar a mesma decisão, inclusive o respondedor de imagens.
- Leitura de história, extração automática e metadados de respostas também precisam
  respeitar a origem privada. Não usar a lista de módulos visíveis como permissão.
- `core/business_records.py` atualmente carrega um JSON com registros de vários
  módulos no construtor. Na etapa 3, avaliar como impedir carregamento de dados
  alheios à fonte permitida, sem migração ampla nem perda dos registros existentes.
- Revalidar arquivos e diferenças: esta etapa adicionou somente a biblioteca e
  seus testes, além de atualizar o plano. Alterações anteriores continuam locais.

Trabalho anterior preservado, separado deste plano:

- Correção de relatório das capacidades que era encaminhado para estoque/CRM:
  detalhes e medições em `docs/capabilities-report-routing.md`.
- Ajuste da janela Windows para Work na barra inferior, com atividades recolhidas:
  detalhes e limitações de testes em `docs/desktop-web-parity.md`.
- Esses arquivos e outras alterações locais ainda não estão commitados. Os testes
  registrados neles são históricos; não comprovam a futura política de módulos.

## Como retomar depois de interrupção ou limite

Atualização adicional — compromissos `marcados`: a frase exata que falhou no
histórico agora usa a consulta direta da Agenda, sem modelo. A agenda instalada
foi lida com sucesso (dois compromissos, sem alteração), e **388 testes passaram**.
O encerramento de ciclos mantém a proteção contra repetição, mas deixa de mostrar
instruções internas do agente na resposta final. Detalhes e medições estão na
atualização mais recente de `docs/local-source-reasoning.md`. A porta 8790 estava
sem serviço na última inspeção; o Codex não encerrou nem iniciou processos.
**A primeira etapa pendente continua sendo abrir o Celsius atualizado e validar
a sessão real**, preservando as demais alterações e sem commit/push.

Atualização adicional de 05/10/2026: o comando `Acesse, agenda` agora reconhece
a vírgula, e `verifique todos os compromissos listados` consulta a agenda sem
modelo ou confirmação adicional. Perguntas sobre a incubação/vínculo do projeto
Celsius sem fonte explícita recebem a indicação de acesso a Memórias, em vez
de chegar ao modelo sem evidência. Uma fonte Documentos já liberada ou anexo
continua suficiente para verificar esse fato nessa fonte. **616 testes passaram**
e o teste HTTP com dados temporários confirmou as consultas sem modelo; consulte
`docs/local-source-reasoning.md` para resultados e limitações. Preservar todas as
alterações locais. **A primeira etapa pendente continua sendo a ativação normal
do serviço e a avaliação na sessão real**, inclusive a prova de Matemática
Discreta; não considerar bases sintéticas como essa avaliação.

Atualização de 05/10/2026: correções adicionais de agenda e continuidade estão
implementadas. A agenda simples consulta todos os registros quando solicitado,
sem modelo, sem confirmação de leitura e sem referências internas na resposta.
Confirmações legítimas apresentam descrições legíveis, preservando os códigos
necessários aos comandos pelo WhatsApp. Textos do modelo não podem emitir uma
confirmação falsa copiada do histórico.

A intervenção de agenda passou em 469 testes e em teste HTTP autenticado com
dados sintéticos (três consultas entre 174 e 179 ms, sem modelo). A atualização
posterior de continuidade corrige a perda de metadados entre duas validações do
histórico; veja `docs/conversation-continuity.md` para progresso e medições.
Após ambas as correções, 830 testes relevantes passaram e o teste HTTP sintético
autenticado foi repetido com sucesso. Isso não constitui avaliação do modelo real.
Preservar todas as alterações anteriores. A etapa 8 continua pendente de ativação
e avaliação na sessão aberta; não considerar os testes como reinício do serviço.

1. Ler `AGENTS.md` e este arquivo. Revalidar o estado real com `git status` e
   diferenças, pois o usuário ou OpenCode podem ter alterado o projeto.
2. Localizar a primeira etapa não concluída e seu último registro. Se houver
   alteração parcial, inspecionar e validar antes de repetir ou substituir código.
3. Registrar arquivos alterados, testes/comandos e resultados, pendências concretas
   e próximo passo ao finalizar cada etapa ou antes de uma interrupção conhecida.
   Não salvar credenciais, documentos completos ou conteúdo sensível aqui.
4. Não marcar como concluído trabalho apenas planejado, testes interrompidos ou
   serviço que ainda executa código antigo. Se necessário, subdividir a etapa.
5. Não depender da memória do chat ou de uma retomada automática após cinco horas.
   O plano fica no disco; quando houver disponibilidade, o usuário pode enviar:

   > Continue o plano de docs/explicit-module-access.md a partir da primeira etapa
   > pendente. Leia AGENTS.md, preserve minhas alterações e atualize o registro de
   > progresso com os testes e o próximo passo. Não faça commit ou push.
