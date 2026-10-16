# Listagem comprovada de alunos em Documentos

## Diagnóstico real

Na conversa examinada antes da ativação, a conta possuía oito arquivos originais na
biblioteca e 127 trechos no índice. Havia menções a alunos em 23 trechos.
Um dos pedidos observados levou 18,65 segundos e registrou zero ferramentas,
sem fases de RAG ou catálogo. Portanto, não comprovava ausência de alunos.
Esse registro não atesta a versão carregada no processo anterior; comprova
que aquele pedido não passou pela leitura documental necessária.

Corrigir somente a classificação e orientar o modelo foi insuficiente para
garantir uma enumeração. Uma busca semântica por poucos trechos também não
pode comprovar uma lista de todos os nomes.

## Implementação

- Nova consulta `listar_alunos_documentos`, somente de leitura, vinculada à
  permissão Documentos. O comando `acesse` continua obrigatório na política
  estrita. Não há confirmação adicional para essa leitura.
- A gramática conservadora de consultas diretas reconhece o pedido completo
  de listagem, inclusive variações simples. Não descarta filtros ou ações
  compostas: esses pedidos seguem para o fluxo dos agentes.
- A consulta não carrega LLM, embeddings ou RAG. Lê os arquivos originais da
  biblioteca gerenciada da conta. Não usa outros módulos ou nomes nos títulos
  como evidência de identificação de alunos.
- Usa campos explicitamente rotulados, como `Nome da criança` e `Aluno`, e
  colunas explícitas de alunos. Suporta DOCX, PDF textual, ODT, XLSX e os
  formatos de texto já aceitos pelo extrator de campos.
- Agrupa grafias equivalentes e entrega as fontes por nome. Não distingue
  pessoas homônimas. Campos de professores/responsáveis e modelos em branco
  não são convertidos em alunos.
- Verifica caminhos, propriedade da conta e bytes antes/depois da extração;
  revalida acesso antes de devolver dados. A consulta respeita cancelamento e
  prazo. Arquivos alterados, ausentes ou não verificáveis aparecem como pendência.
- Há limites de 200 arquivos por consulta, 32 MiB por arquivo e 200 páginas
  por PDF. Exceder um limite produz indicação de cobertura parcial.
- O trabalho roda em segundo plano, separado da faixa de consultas locais
  breves; não ocupa a fila rápida da agenda. Nenhum novo agente foi criado.

## Testes e medição

- Bateria de documentos, roteamento, modos, política, acesso e offline:
  **409 passaram**.
- Bateria de consulta, integridade/cancelamento, coordenação, desktop e
  WhatsApp: **190 passaram**. Há sobreposição entre as baterias.
- Foram usados arquivos reais e fictícios em DOCX, PDF, ODT e XLSX. Testes
  cobrem duplicatas, leitura de toda a biblioteca além do top-k, cabeçalhos,
  professores, formulários vazios, arquivo ausente/alterado, outra conta,
  ausência de `acesse`, cancelamento e não carregamento do modelo.
- Verificação com os oito arquivos reais da conta: **quatro nomes** encontrados.
  No coordenador de produção, com histórico de teste isolado e a biblioteca
  real somente para leitura, o pedido terminou em **5.669 ms**, modo Documentos,
  intenção de consulta, única fonte `knowledge`, modelo `not_used`.
- O teste não gravou uma conversa de teste no histórico normal. O registro
  agregado, sem nomes ou conteúdo integral de documentos, está em
  `.tmp/enterprise-plan/DOCUMENTOS-ALUNOS-20261015/real-chat-result.json`.
- Esses tempos vêm de execuções distintas, com carga/cache não controlados;
  não são garantia de desempenho nem comparação estatística.

## Ativação e limites

Após o usuário encerrar o serviço anterior, a API atualizada foi iniciada na
mesma porta 8790, com HTTPS e o mesmo armazenamento. O acesso à página foi
verificado com o certificado local: HTTP 200. Sessão operacional do serviço:
67644, processo 15868 nesta ativação; esses identificadores são temporários.
O aceite na interface autenticada foi concluído: o usuário respondeu
**“A lista de alunos com as fontes”**. O histórico normal também confirmou quatro
nomes e resposta sem erro. A medição dessa chamada real foi de **6.927 ms**,
com `model_state=not_used`, leitura documental de 6.685 ms e sem inferência/RAG.
Nenhuma senha ou token foi solicitado. A ativação foi validada por HTTP 200,
telemetria da resposta e confirmação do próprio usuário.

A saída informa nomes **identificados nos campos reconhecidos**, não garante
um cadastro escolar integral. Nomes apenas em prosa, imagens, tabelas PDF sem
rótulos ou documentos existentes somente no índice podem exigir outra etapa.
Não há OCR novo, consulta institucional externa nem inferência de nomes.

Alterações anteriores de áudio, aparência e outros trabalhos foram preservadas.
Sem commit ou push. Cópias dos arquivos anteriores a este pacote estão no
diretório temporário de diagnóstico.
