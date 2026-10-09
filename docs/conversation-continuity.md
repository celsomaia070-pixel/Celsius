# Continuidade da conversa — 05/10/2026

## Problema confirmado

A conversa analisada tratava de tabela-verdade. Perguntas subsequentes com
pronomes e uma correção explícita foram respondidas como se tratassem da origem
do Celsius e, depois, de outro assunto. O histórico estava salvo.

O encaminhamento web/WhatsApp filtrava o histórico conforme usuário e fontes
permitidas, exportando somente `role/content`. O normalizador também descartava
metadados. A segunda validação, na entrada do ReAct, classificava esses registros
como legado sem origem confiável. Em uma conversa com escopo de usuário, isso
eliminava o histórico permitido antes da inferência. A reprodução local registrou
8 e 10 mensagens elegíveis tornando-se zero no caminho anterior.

Além disso, web e janela cortavam o histórico antes da seleção por relevância
(40 e 20 mensagens), e o orçamento protegia os últimos itens da classificação
por relevância em vez dos últimos registros cronológicos.

## Alterações implementadas

- Origem e autorização acompanham o histórico interno até a última validação.
  A validação continua obrigatória; nenhuma bandeira enviada pelo cliente pode
  substituí-la. Os metadados são retirados antes de enviar mensagens ao modelo.
- A seleção considera todo o histórico permitido da mesma conversa. Mantém até
  40 registros, com aproximadamente 24 recentes e pares antigos relevantes,
  respeitando depois o orçamento de contexto existente. Pedidos sobre a primeira
  pergunta também podem recuperar o início permitido.
- Referências curtas, correções, pronomes e continuações recebem um aviso breve
  com citações das perguntas anteriores do usuário. Não há resposta pronta sobre
  um assunto específico nem substituição da pergunta atual.
- Correções do usuário prevalecem sobre interpretações anteriores do assistente.
  Afirmações anteriores do modelo não são apresentadas como fatos confirmados.
- O orçamento preserva o último intercâmbio por posição cronológica e atende à
  redução solicitada. Não remove registros repetidos pelo valor do dicionário.
- A seleção lexical usa um cache somente durante a chamada, sem persistir texto
  ou gerar embeddings. A fase `conversation_context` mede o custo sem registrar
  conteúdo da conversa.

Memória da conversa é o histórico permitido, não acesso automático ao módulo
MEMÓRIAS. Dados de outro usuário, anexos e respostas de módulos sem autorização
atual continuam excluídos. Nenhum módulo é liberado porque foi mencionado antes.

## Medições e validação

- Reprodução de registros locais: segunda validação anterior 0 mensagens;
  segunda validação corrigida preservou 8 e 10 mensagens elegíveis. Os conteúdos
  e identificadores da conversa não foram gravados no relatório de medição.
- Preparação sintética, 10 repetições: 20 mensagens = média 0,139 ms;
  200 mensagens = 4,145 ms; 2.000 mensagens = 53,853 ms, máximo 62,436 ms.
  O cenário de 2.000 registros selecionou 26 mensagens. Mede seleção, não a
  velocidade de resposta ou a qualidade do modelo.
- Testes novos verificam captura do histórico entregue à interface do modelo,
  correções e pronomes, recuperação de assunto antigo, corte por orçamento,
  isolamento de fontes/identidades e fluxos web/WhatsApp. O texto da resposta
  nesses testes é simulado; não é uma avaliação do GGUF real.
- Regressão final: **830 testes passaram**, sem falhas ou skips, em 99,35 s.
  Abrange continuidade, orçamento, persistência, módulos/autorização, tarefas,
  agenda, encaminhamento, web, WhatsApp, janela Windows e execução offline.
  Não foi executada a suíte completa do projeto.
- Teste HTTP autenticado do rollout passou novamente com ferramentas locais e
  registros sintéticos; identidade, bloqueios, relatório PDF e agenda preservados.
- Ruff e verificação de diferenças passaram. A suíte usa uma variável de ambiente
  somente no processo de testes para manter os testes legados com rollout desligado;
  os cenários de módulos ativam explicitamente a política nas configurações isoladas.
  A configuração instalada e o serviço aberto não foram alterados por esses testes.

Artefatos locais: `data/logs/conversation-context-benchmark-final.log`,
`data/logs/conversation-continuity-final.xml` e testes em
`tests/test_conversation_continuity.py`. O benchmark pode selecionar uma conversa
existente pelo argumento `--conversation`; apenas contagens são exibidas.

## Etapas para retomar

1. Diagnóstico e correção do caminho de histórico: implementados.
2. Regressões, medições locais e documentação: concluídas; resultados acima.
3. Ativação na sessão aberta e avaliação com o modelo real: pendentes.
   O serviço aberto não foi reiniciado por esta intervenção. A inicialização
   anterior em segundo plano foi rejeitada pela revisão automática, com a
   mensagem `blocked by policy`, sem justificativa detalhada. Não contornar a
   restrição com outro mecanismo de criação de processos.

Após ativar, repetir uma conversa nova: apresentar um conceito, perguntar sobre
sua origem com pronome, corrigir o referente, pedir um exemplo e mudar de assunto.
Comparar respostas com o contexto efetivamente recebido pelo modelo. Não trocar
modelo ou aumentar configurações globais antes dessa avaliação.

Limites: seleção de trechos antigos é lexical; paráfrases sem termos compartilhados
podem não recuperar o registro desejado. A janela de contexto permanece finita,
e um modelo pode errar mesmo recebendo o histórico correto. Os testes não
comprovam desempenho no transporte real do WhatsApp nem fidelidade factual do LLM.
