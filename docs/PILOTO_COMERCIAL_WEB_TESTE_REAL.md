# Celsius Web — auditoria de navegador real e IA local

Data: 14/10/2026. Branch: agent/consolida-web-seguranca.
Escopo: SOMENTE Web. Testes em Google Chrome headless/Playwright.
Servidor HTTP local 127.0.0.1 com porta efêmera; configuração,
usuários, uploads, dados de estoque e PDFs em diretório temporário.
Nenhum cadastro do operador ou cliente foi utilizado.

## Reteste apos correcao do PDF (14/10/2026)

- Resumos simples e somente de leitura de anexos agora usam chamada direta ao
  modelo, sem iniciar o loop ReAct ou ferramentas empresariais.
- Qwen3 GGUF real, Chrome/Playwright com dados ficticios:
  chat 30,4 s (partida a frio); resumo de PDF 15,1 s (modelo carregado).
  Ambos completaram, sem erros de JavaScript. O resumo citou corretamente
  prazo de 3 dias uteis E estoque inicial de 12 unidades.
- Runner de medicao usa a mesma configuracao isolada no chat e no roteador:
  evitou recarregar o Qwen3 com n_gpu_layers/num_ctx divergentes. Isto nao
  e uma medicao de SLA ou prova de velocidade na instalacao do cliente.
- Regressao especifica: 29/29 testes aprovados. Novo Chrome de estoque/login:
  16/16 etapas aprovadas, sem erros JavaScript.
- Restricao consciente: a rota direta fornece ao modelo somente os primeiros
  5.000 caracteres extraidos; quando o texto excede esse limite, a resposta
  deve avisar que o arquivo nao foi resumido integralmente. PDF grande,
  multipaginas, microfone fisico e celular real continuam sem homologacao.
- Relatorios: .tmp/piloto_comercial/jarvis_real_model_1792007981.json
  e .tmp/piloto_comercial/chrome_web_e2e_1792007844.json.

## Reteste de gestao empresarial pelo Chrome

- Cliente ficticio Alfa cadastrado pela interface WEB.
- Compromisso ficticio criado na agenda pelo formulario.
- Orcamento ficticio de R$ 250,00 cadastrado pela interface WEB.
- Os tres registros persistiram apos recarregar a pagina; sem erro JavaScript.
- O teste habilita explicitamente os modulos customers/quotes no perfil
  isolado. Eles podem nao aparecer em uma instalacao com modulos desabilitados.
- Resultado: 6/6 verificacoes, Chrome real; relatorio em
  .tmp/piloto_comercial/gestao_chrome_1792008389.json.
- Nao confundir cadastro e persistencia com homologacao de envio de proposta,
  integracao financeira, notificacoes externas ou multiusuario em producao.

## Sucessos comprovados da primeira rodada

- 479 execuções de testes automatizados em 7 grupos web-only aprovadas;
  alguns arquivos de teste são repetidos nos grupos.
- Chrome real: 16/16 etapas aprovadas de criação de usuário, login,
  navegação, HTTP health, sessões, upload de anexo PDF, reload e logout.
- Cadastro de Parafuso de teste WEB com 12 unidades, saída de 3,
  histórico de movimentação e persistência de saldo 9 após F5.
- WebSocket emitia exceção assíncrona não recolhida ao sair; limpeza
  via cancelamento e await gather de ambas tarefas corrigiu o log;
  nova execução no Chrome encerrou sem erro.
- Qwen3 8B GGUF local carregou e respondeu pelo chat real do navegador:
  "Teste concluido com sucesso.", job completed, lane model, ~48 s
  incluindo startup e preparação; não foi resposta simulada.
- Um 404 observado pelo primeiro script na consulta da tarefa era
  falha do próprio script: enviava raw fetch sem Authorization: Bearer.
  O runner corrigido alcançou a tarefa completed sem erro 404.
- Correção de escopo da autenticação web quando a sessão chega só
  com cookie HttpOnly access_token. Agora o middleware vincula
  o principal da conta autenticada em vez de usar indevidamente
  a sessão de pareamento como principal LOCAL. Testes com duas
  contas confirmam chat individual e estoque empresarial compartilhado.
- Resumo de PDF anexado que cita "estoque" não pede mais automaticamente
  autorização do módulo de dados reais da empresa. Testes confirmam
  que "consulte meu estoque" continua exigindo consentimento.

## Pendências da primeira rodada (histórico; ver reteste acima)

P0 — RESUMO COM IA DE PDF NÃO APROVADO. Um PDF fictício real com uma
página e dados "3 dias úteis" e "12 unidades" foi anexado e teve
texto extraído (79 caracteres). O primeiro teste negou ESTOQUE por
falso positivo; após a correção, o pedido chegou ao Qwen3 8B,
mas continuava running após 95 segundos. O roteador enviou o pedido
simples ao loop ReAct e carregou o modelo novamente. A fidelidade
do resumo NÃO pôde ser comprovada. Não incluir esse fluxo na
demonstração antes de completar uma chamada real dentro do prazo.

P1 — LATÊNCIA DE ARRANQUE DO JARVIS. A primeira pergunta real levou
cerca de 46 a 48 segundos (carregamento do modelo, roteamento,
pré-aquecimento e inferência). Logs mostraram recarregamento do mesmo
Qwen3 com configurações diferentes (n_gpu_layers=0 e -1) durante
os testes isolados. Medir e corrigir a configuração de modelo
e budget antes do encontro com clientes, sem afirmar SLA.

P1 — Não há teste real ainda de microfone físico, Chrome em celular,
reconhecimento de voz, orçamentos pela UI, PDF com mais de 60 MB nem
implantação com clientes. Esses fluxos não estão aprovados.

O script de smoke acessou a rota /api/v1/agenda/events e recebeu 405;
essa não foi uma rota usada pela UI e não representa falha comprovada
na agenda. Corrigir o endpoint de diagnóstico futuramente.

## Reproduzir no equipamento autorizado

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m scripts.piloto_comercial_chrome_e2e --run
    .\.venv\Scripts\python.exe -m scripts.piloto_comercial_model_real_e2e --run --timeout 95

O teste de Chrome cria dados descartáveis e retorna exit 0 para as
16 etapas; o teste de modelo retorna código 2 se resumo falhar.
Os relatórios ficam em .tmp/piloto_comercial e não são versionados.

Próximo trabalho de produto: tornar resumo de arquivo anexado
uma rota de resposta direta e limitada por tempo/tokens, sem chamar
agentes de estoque; verificar a resposta em CPU/GPU com o modelo
local de verdade. Tratar atrasos e cancelamentos no Web Chat.

Critério comercial: demo com login, chat e estoque pode ser preparada
com dados fictícios e modelo pré-carregado; resumo de PDF ainda é
P0 para anunciar tal função. Voz e instalações reais continuam pendentes.
Nenhum recurso foi exposto à internet e não há homologação empresarial.
