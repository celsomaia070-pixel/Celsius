# Celsius — correção de PDF grande/digitalizado para resumos

Data: 14/10/2026. Branch: agent/consolida-web-seguranca.

## Reprodução

O arquivo enviado na conversa tem 398 páginas e 68.267.552 bytes
(aproximadamente 65,1 MiB). As páginas examinadas não possuem texto
selecionável: a leitura precisa de OCR local. O arquivo não foi copiado
para o computador Windows do Celsius.

A API do chat limitava qualquer anexo a 50 MiB, embora o processador
PDF tivesse teto próprio de 300 MiB. Portanto, o envio era recusado
antes de iniciar a extração. O processamento rápido de scans
também só amostrava seis páginas.

## Implementação

- core/chat_attachments.py, core/chat_service.py e core/web_api/chat.py:
  PDF usa o teto específico de 300 MiB por padrão; outros formatos
  continuam com 50 MiB. A API impõe esse limite ao Content-Length
  declarado e ao conteúdo efetivamente recebido.
- processors/pdf.py: livros digitalizados com mais de 100 páginas
  são amostrados com OCR local até 18 páginas distribuídas pelo
  documento, com cobertura mínima de 12 antes de parada antecipada
  por texto suficiente. PDFs menores mantêm o limite anterior
  de seis páginas. Cache versionado.
- core/pdf_staged_read.py: leitor incremental de até 20 páginas
  por chamada, OCR local em páginas sem texto, cursor next_page,
  hash SHA-256 da fonte, estados de páginas ilegíveis/truncadas
  e limites de tempo, tamanho e caracteres.
- ai/tools.py: ler_arquivo aceita paginas e inicio para leitura
  progressiva no arquivo já autorizado, sem ultrapassar pastas
  permitidas. Busca com termo_busca permanece separada.
- core/pdf_focus.py: pesquisa aceita teto seguro 300 MiB com hash
  em streaming e diferencia PDF sem camada textual com
  requires_ocr=true e status=ocr_required.
- ai/react.py: a orientação do modelo exige declarar cobertura real,
  não confundir uma amostra inicial com resumo integral e, quando
  disponível, continuar com ler_arquivo/paginas até next_page.

Nenhum novo modelo foi baixado, nem o NLI/ML.2 foram ativados.
## Uso recomendado

Depois de enviar o PDF no chat, solicitar o resumo dos pontos
principais. Para leitura aprofundada, o agente pode chamar
ler_arquivo(caminho=arquivo.pdf, inicio=1, paginas=8)
e continuar usando next_page em cada resposta.

Uma amostra de 18 páginas distribuídas ao longo do livro pode
orientar um resumo preliminar; **não comprova que todas as 398 páginas
tenham sido lidas**. Para resumo integral, é necessário processar
todos os lotes e consolidar o resultado ao longo de várias etapas.
O OCR pode falhar em imagens difíceis, o que deve ser relatado.
Essa etapa não cria automaticamente uma tarefa de resumo integral
de 398 páginas em uma única inferência.

## Segurança e testes

Os testes usam somente PDFs sintéticos, inclusive um de 398 páginas
com OCR simulado. O livro real foi inspecionado no anexo do chat
apenas para identificar formato, tamanho e ausência de texto.
Não foi transferido ao computador remoto.

Novo teste: tests/test_large_scanned_pdf_summary.py
Regressões: tests/test_processors.py, tests/test_pdf_focus_h1.py,
tests/test_chat_service.py, tests/test_module_tool_access.py,
mais os testes de RAG/documentos e autorização.

Nada foi implantado, enviado por push ou migrado de bases reais.
Foram preservadas as modificações não commitadas de outras frentes.
