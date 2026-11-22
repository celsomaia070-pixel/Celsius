# Retirada de documentos da fila — P0.W11

A biblioteca web permite **retirar da fila um trabalho ainda não iniciado**, preservando o arquivo original e oferecendo reindexação posterior. O trabalho recebe estado terminal `cancelled`; o documento mostra **Interrompido**, com filtro próprio. Trabalhos já em processamento continuam e retornam conflito 409 se uma tentativa de retirada chegar tarde.

## Contrato e implementação

- `core/documents.py`: estado verificado e alterado sob o mesmo lock usado pelo início do worker. O worker ignora entradas já retiradas. A atualização persistente do documento acontece antes de confirmar o cancelamento em memória; se falhar, a entrada continua na fila e a ação pode ser repetida. Cancelar um job antigo não altera o estado de uma reindexação posterior do mesmo documento.
- `core/web_api/documents.py`: `POST /api/v1/documents/jobs/{id}/cancel`, com propriedade e permissão de escrita; 404 para job alheio/inexistente, 409 se já iniciado, 200 com estado atual para repetição de job terminal. Concluído ou falho não é reclassificado como cancelado.
- Interface: botão **Retirar … da fila** somente quando o job está elegível e o usuário possui escrita; resposta tardia recarrega o estado atual. A exclusão de documentos mantém seu fluxo separado de confirmação.

O cancelamento não remove arquivos, vetores anteriores ou registros de origem. Uma reindexação interrompida antes de começar pode manter um índice anterior ainda válido. Não há interrupção forçada de extração, OCR, GPU ou outra chamada nativa em execução.

## Evidências

**Nove casos Python falham antes**: oito cenários de serviço/HTTP e um que executa quatro testes JavaScript. **247 regressões finais aprovadas**, cobrindo também isolamento, origem, revogação, processamento offline, reinício e contrato da biblioteca. Mypy: zero erros em 175 arquivos. Ruff, formatação e sintaxe JavaScript aprovados.

O ensaio Chrome passou em **17/17 verificações** com dois textos e indexador determinístico. Retirada observada em **193,425 ms**, incluindo clique, HTTP, atualização e consulta do estado. O trabalho ativo continuou, o retirado não chegou à extração nem ao índice, ambos os originais mantiveram os hashes e a reindexação solicitada depois concluiu.

Outro ensaio passou em **17/17 com PDFs e embeddings locais reais**: Qwen3-Embedding-0.6B em CPU, quatro threads, sem GGUF. Retirada observada em **190,863 ms**. São dois PDFs de uma página, 79 caracteres extraídos e um trecho cada; não é medição de grande acervo, cancelamento nativo ou SLA. As retenções preparatórias são controles do teste e fazem parte dos tempos de job, sem representar velocidade pura do encoder.

As tentativas candidatas que interceptavam a resposta HTML não estabeleceram o fluxo de eventos. Foram preservadas em `browser_candidate*`. As mesmas fontes, servidas normalmente pela aplicação ASGI em diretório temporário de assets, passaram em `browser_candidate_native`; não foi necessário modificar a autenticação para esse resultado. A causa específica da interação da interceptação com a conexão não foi certificada. O script final usa o atendimento nativo.

- [Consolidação e hashes](../output/platform_web_document_queue_cancel_20261020/P0.W11_results.json).
- Baseline: `before_final.xml`/log; candidata: `candidate_final.xml`; estado incorporado: `regressions_final.xml`/log.
- Navegador: `browser_final/document_queue_cancel.json`, `browser_real_pdf/document_queue_cancel.json`, screenshots da retirada e conclusão.
- Regressão geral posterior: **4.209 aprovados/3 ignorados/58 desmarcados**, cobertura **78,59%**, sem falhas/erros, gate de 50% aprovado, em `output/platform_web_post_queue_cancel_20261020`. Essa execução precede W12/W13; a execução W10 de 4.200 aprovados precede W11.

Repetir em pastas novas:

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_web_document_queue_cancel.py --run --output-dir output/reensaio_fila_novo
.\.venv\Scripts\python.exe scripts/benchmark_web_document_queue_cancel.py --run --real-encoder --output-dir output/reensaio_fila_pdf_novo
```

O segundo comando requer o encoder já disponível localmente; não baixa modelos. Nenhum default da instalação foi alterado.

## Reversão e pendências

Patch isolado: `output/platform_web_document_queue_cancel_20261020/P0.W11.patch`, com os quatro arquivos de produção. Verificação sem aplicar:

```powershell
git apply --reverse --check output/platform_web_document_queue_cancel_20261020/P0.W11.patch
```

Preservar W8/W10 e as personalizações anteriores. Os testes e o novo contrato acompanham uma reversão efetiva. A recuperação depois de reiniciar o processo continua pendente; parar/iniciar a mesma instância foi validado. Cancelamento de processamento ativo exige cooperação e um limite seguro antes da gravação do índice, ainda não implementados nesta etapa.
