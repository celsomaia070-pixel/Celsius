# Janela Windows e referência web

Atualização de 02/10/2026.

O botão Work saiu do cabeçalho e passou para a barra inferior, acima do campo
de mensagem. A mesma barra mostra o modelo configurado e o controle de Voz.
Anexo, microfone, enviar e interromper permanecem junto à mensagem. As cores
e o alinhamento seguem os tokens existentes da interface web; a coluna de
mensagens e a barra de escrita têm largura máxima de 900 px.

Ativar Work mostra apenas o acesso compacto à atividade. As etapas ficam
recolhidas e o registro completo da tarefa exige outro clique. Atualizações,
mudança de tema e navegação para o chat não expandem esses conteúdos.
Reativar Work ou mudar de conversa recolhe o acompanhamento. O botão de
interrupção continua acessível durante a execução, mesmo com detalhes fechados.

O painel antigo de tarefas foi preservado dentro do registro sob demanda,
incluindo seleção de modo, confirmação, pausa, cancelamento e retomada.
O seletor de modo volta a comunicar a escolha ao campo de entrada. A alternância
Ctrl+W foi corrigida. Mudanças de tema atualizam também o registro e seus passos.
As mensagens curtas ocupam altura proporcional ao texto, evitando cartões com
grandes áreas vazias.

## Verificação

- Nove testes novos exercitam posição dos controles, estado recolhido, cliques,
  atualizações, temas, navegação, atalho, interrupção e redimensionamento.
- 24 testes de layout/chat e 19 de tema/sidebar passaram em execuções separadas.
- Ruff e renderização dos componentes foram usados na validação visual.
- Uma execução conjunta de testes Qt e API terminou com violação de acesso
  nativa do Qt; não foi concluída uma suíte completa. Os grupos acima foram
  verificados isoladamente e passaram.
- As imagens de revisão são de uma janela de teste com dados de exemplo, sem
  inferência, registros privados nem comandos reais enviados ao Celsius.
- A janela real já não estava aberta durante a revisão. As mudanças passam
  a valer ao abrir novamente a aplicação com este checkout.

## Proposta em discussão: acesso explícito a módulos

O usuário propôs frases como `acesse ESTOQUE e gere um relatório` para evitar
consultas involuntárias. Este documento registra a proposta; o bloqueio ainda
não foi implementado.

A recomendação é liberar fontes de dados por pedido/tarefa, reconhecendo a frase
do usuário ou uma seleção explícita na interface. O acesso deve ser validado no
backend antes de memória, agenda, RAG e ferramentas, inclusive atalhos diretos.
Conteúdo de documentos, sites e mensagens do modelo nunca concede acesso.
A liberação acompanha confirmações e retomadas da mesma tarefa e não amplia
permissões de usuário nem substitui aprovação de alterações/destruições/envios.

Relatórios e gráficos são saídas: autorizar estoque permite gerar um relatório
a partir do estoque. Autorizar somente `RELATÓRIOS` não deve liberar outras bases.
Anexos enviados pelo usuário podem ser lidos para o pedido correspondente sem
liberar toda a base de documentos. Memórias persistentes ficam separadas do
histórico necessário à conversa atual. O ganho de desempenho precisa ser medido;
esse controle não substitui otimizações de inferência.

O plano de implementação por etapas, com critérios de aceitação e registro para
retomada, está em [explicit-module-access.md](explicit-module-access.md).
Salvar o plano não ativa a política; consultar seu estado antes de continuar.
