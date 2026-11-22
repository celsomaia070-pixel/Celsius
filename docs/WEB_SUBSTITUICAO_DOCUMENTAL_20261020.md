# Preservação de documentos substituídos durante processamento — P0.W13

Um resultado atrasado da versão anterior de `contrato.pdf` podia sobrescrever os campos do novo upload com a referência ao arquivo antigo já removido pela substituição. A versão nova permanecia no armazenamento, mas deixava de ser acessível pela biblioteca e sua indexação falhava. Uma falha antiga também podia marcar a versão nova como **Revisar**. O replay usa somente arquivos fictícios.

## Correção

Cada job fica vinculado ao nome interno do arquivo correspondente ao envio que o criou. A biblioteca verifica essa versão ao iniciar e antes de gravar o resultado. Substituição e gravação final compartilham o lock do serviço; trabalho antigo termina como `superseded`, sem sobrescrever o documento atual. Uma entrada já substituída na fila é encerrada antes de extrair ou indexar a versão nova outra vez.

O caminho de falha verifica a mesma versão antes de atualizar **Revisar**. A importação síncrona também preserva a versão nova. A gravação final usa os campos atuais do registro, conservando título e categoria editados enquanto o índice era criado.

Mudança de produção restrita a `core/documents.py`. O identificador interno de versão não é enviado no job público. Prova de fonte, permissões e processamento local seguem os mecanismos existentes. O estado terminal adicional é `superseded`; a biblioteca apresenta o job mais recente do documento.

## Evidências

- **Cinco casos falham antes; dois controles já passam**: versão substituída depois do índice, falha antiga, substituição ainda na fila, edição de metadados e importação síncrona; controles de mesmo nome em contas diferentes e exclusão sem ressurreição.
- **270 regressões finais aprovadas**, incluindo documentos, fila, reinício, RAG, origem, revogação, autenticação, eventos e funcionamento offline. Mypy zero erros em 175 arquivos; Ruff/formatação aprovados.
- Chrome com **PDFs distintos e embeddings locais reais**, mantendo o mesmo ID de documento. Antes, o primeiro job alegava concluído, o novo falhava com documento indisponível, o catálogo ficava vazio e o download retornava 404. A baseline preservada registra `passed=false` e seis verificações funcionais negativas.
- Depois: **11/11 verificações**. Job antigo como substituído, versão nova disponível ainda durante processamento, estado do job mais recente preservado, índice concluído, download com hash novo e catálogo RAG verificado contra o hash da nova origem; sem reload, erro JavaScript ou aplicação Qt.

São dois PDFs de uma página, quatro trechos cada, com Qwen3-Embedding-0.6B local em CPU/quatro threads, sem GGUF. O harness retém o retorno da primeira indexação para reproduzir a janela de disputa. As durações de job incluem essa retenção e o processamento; não medem ganho de throughput ou SLA.

[Consolidação, hashes e resultados](../output/platform_web_document_replacement_20261020/P0.W13_results.json). Baseline em `before.xml` e `browser_before_real/document_replacement.json`; após em `regressions_final.xml` e `browser_final_real/document_replacement.json`. Screenshots mostram o resultado da substituição. Regressão geral W12/W13: **4.219 aprovados/3 ignorados/58 desmarcados**, cobertura **78,62%**, sem falhas/erros e gate de 50% aprovado, em `output/platform_web_post_replacement_20261020`. Essa execução precede W14.

Ensaio repetível em pasta nova:

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_web_document_replacement.py --run --real-encoder --output-dir output/reensaio_substituicao_novo
```

## Limites e reversão

A coordenação cobre substituições pela mesma instância da biblioteca. Não adiciona comparação transacional entre vários processos, isolamento multiempresa, cancelamento de chamada nativa ou reparação automática de registros antigos. Um trabalho obsoleto já iniciado pode terminar a computação antes de ser descartado; a nova versão permanece protegida.

Patch isolado: `output/platform_web_document_replacement_20261020/P0.W13.patch`. Verificar sem aplicar:

```powershell
git apply --reverse --check output/platform_web_document_replacement_20261020/P0.W13.patch
```

Preservar W8/W10/W11 e os demais campos anteriores. Os novos testes e o estado terminal acompanham a versão durante uma reversão efetiva. Nenhuma migração, implantação, mudança de default experimental ou exposição adicional de rede foi realizada.
