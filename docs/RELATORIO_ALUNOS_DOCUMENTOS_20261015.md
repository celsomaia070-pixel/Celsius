# Relatório dos alunos: criação, fontes e continuidade

## Causa confirmada

O detector de preenchimento também aceitava “faça/gera relatório”. Quando o
modelo alegava ter criado um arquivo sem executar a ferramenta, a proteção
substituía a resposta por uma solicitação de formulário em branco e caminhos
exatos. A proteção contra arquivos fictícios era necessária; sua classificação
e sua orientação estavam erradas para um relatório novo.

O pedido “faça um relatorio com as informações de cada aluno” também não
identificava antecipadamente a necessidade de consultar Documentos. Pela
política atual, a autorização continua limitada ao próprio pedido: uma
listagem anterior não libera consultas privadas nos próximos turnos.

## Correção

- Separação entre criar documento e preencher modelo; ambos conservam a
  exigência de geração real antes de afirmar que existe um arquivo.
- Rota direta conservadora para relatório coletivo de alunos. Não ignora
  filtros, nomes específicos ou ações compostas: esses seguem para os agentes.
- Sem `ACESSE DOCUMENTOS`, a entrada responde com a instrução completa para
  repetir o pedido autorizado. Não carrega modelo nem lê a biblioteca.
- Com o comando, gera DOCX editável por padrão ou PDF quando solicitado,
  usando o exportador e o armazenamento de downloads existentes.
- Compila texto original por aluno identificado em campos explícitos. Mantém
  fontes, divergências e versões; não cria diagnósticos ou avaliações novas.
  Documentos com vários alunos ficam numa seção conjunta para evitar atribuir
  dados de uma pessoa a outra. Nome de arquivo não prova identidade.
- Respeita propriedade da conta, permissão de leitura e revogação, valida
  arquivos/caminhos e revisão antes/depois da leitura. O novo arquivo não
  altera os documentos de origem; não exige permissão para editá-los.
- Mantém cancelamento/prazo e os limites da consulta de alunos. Há orçamento
  explícito para a compilação, com pendências se fontes forem omitidas. Imagens,
  cabeçalhos, rodapés e objetos incorporados podem exigir revisão manual.
- Nenhum novo modelo, embedding, agente, dependência ou chamada de rede.

## Validação

- Bateria principal de documentos, formulários, proveniência, permissões,
  roteamento, coordenação, downloads e funcionamento offline: **650 passaram**.
- Bateria final da correção, ferramentas, consulta de alunos e política por
  ferramenta: **176 passaram**, com 84 testes sobrepostos à bateria principal.
  Total de casos distintos nas duas baterias: **742**. Suíte completa não executada.
- Ruff check e formatação dos treze arquivos de código/testes alterados: passaram.
- Regressões incluem a frase exata, acentos/TAREFA, Word/PDF reais, ausência de
  autorização, ausência de arquivos, cancelamento, outras contas, divergências,
  fonte compartilhada, limite explícito e falso anúncio de arquivo pronto.
- Aceite isolado com o coordenador real e os oito arquivos da conta: listagem,
  follow-up sem acesso negado e repetição autorizada gerando um DOCX persistente.
  O arquivo foi reaberto e seu conteúdo textual validado: quatro alunos,
  aproximadamente 24 mil caracteres, cobertura 8/8, sem omissão por limite.
- Tempo medido do relatório: **5.686 ms**, modelo `not_used`. Negativa do pedido
  sem acesso: **129 ms**. São amostras locais isoladas, não médias estatísticas.
  Não medem qualidade/desempenho do modelo, pois este caminho não o utiliza.
- Histórico/artefatos de teste ficaram em área temporária isolada. O histórico
  normal não recebeu conversas artificiais. Telemetria agregada sem nomes ou
  conteúdo integral: `.tmp/enterprise-plan/RELATORIO-ALUNOS-20261015/real-result.json`.

## Retomada e uso

Comando: `ACESSE DOCUMENTOS: faça um relatório com as informações de cada aluno`.
Para PDF, acrescente `em PDF`. O relatório é uma compilação documental com
fontes, não uma avaliação pedagógica nova nem garantia de leitura de imagens.
Homônimos e inconsistências de identificação precisam de revisão humana.

Cópias anteriores a este pacote estão em
`.tmp/enterprise-plan/RELATORIO-ALUNOS-20261015/`. Alterações anteriores do
usuário/OpenCode foram preservadas. Sem commit ou push.

O aceite do download deste novo relatório na interface autenticada ainda
depende do teste do usuário; não se confunde com a validação isolada acima.
