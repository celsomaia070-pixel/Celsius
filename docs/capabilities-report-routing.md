# Relatórios de funcionalidades — 02/10/2026

## Problema confirmado

Na conversa local, o pedido `faça um relatorio completo de suas funcinalidade`
produziu um relatório executivo de estoque e CRM. O atalho de relatórios
empresariais assumia a fonte `Executivo` quando o assunto não era reconhecido.
Os registros eram reais, mas pertenciam a um assunto diferente do solicitado.
Não foi medida novamente a duração da resposta antiga.

## Correção

- Reconhecimento compartilhado de relatórios sobre as capacidades do Celsius,
  com normalização de acentos, pontuação, `TAREFA:` e o erro de digitação observado.
- Conteúdo obtido das configurações, dos modos e do catálogo de ferramentas.
  Recursos configurados não são apresentados como integrações comprovadamente
  disponíveis; permissões e dependências continuam necessárias.
- PDF por padrão e DOCX quando solicitado; criação pela ferramenta existente,
  entrega pelo mecanismo de anexos e verificação do arquivo real.
- Esse caminho dispensa modelo, embeddings, memória, RAG e dados empresariais.
  A seleção de agentes e as permissões existentes continuam sendo respeitadas.
- Pedidos compostos continuam no fluxo normal. Relatórios empresariais exigem
  um assunto empresarial explícito; um pedido genérico não exporta todo o estoque.
- A palavra `completo` deixa de acionar indevidamente a verificação de preenchimento
  de formulário. Comandos como `complete` e `preencha` preservam essa verificação.
- Uma retomada reutiliza a etapa já planejada, evitando uma segunda geração no
  mesmo caminho. Cancelamento anterior à execução não cria arquivo.

## Validação

261 regressões passaram nos testes de relatórios, navegador, tarefas, modos,
chat, intenção, WhatsApp, política de ferramentas e anexos. Em uma execução
posterior, os 24 testes de capacidades e os 9 testes offline passaram, incluindo
as duas novas verificações de cancelamento e retomada. São 272 casos distintos.
Ruff e verificação de diferenças passaram.

Uma avaliação isolada no computador, com a frase original, executou o coordenador
e a geração real de cinco PDFs. Acesso ao modelo e a dados empresariais foi
bloqueado para detectar qualquer uso indevido. Os textos extraídos dos PDFs
continham o catálogo de capacidades, sem contagens de estoque.
Tempos totais do coordenador: 804,53; 447,76; 471,72; 467,68; 468,96 ms.
O modelo não foi utilizado. Esses valores não incluem transporte pelo WhatsApp;
não foi enviada mensagem de teste para a conta real.

O reconhecimento direto cobre pedidos simples sobre o próprio Celsius.
Pedidos compostos, assuntos diferentes e anexos utilizam os fluxos normais,
que ainda podem depender do modelo. Esta correção não comprova a disponibilidade
de todas as ferramentas nem elimina erros do modelo em outros assuntos.
