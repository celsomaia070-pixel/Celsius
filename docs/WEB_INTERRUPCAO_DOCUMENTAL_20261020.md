# Interrupção cooperativa de documentos em processamento — P0.W14

A web permite solicitar a interrupção durante extração, espera pelo índice ou embeddings. O pedido retorna **202 / cancelling**; a tela informa que a etapa atual precisa terminar. O job só vira **cancelled** depois da parada observada. O original permanece disponível e a reindexação pode ser solicitada depois.

## Limite seguro de parada

Antes de gravar vetores, o RAG chama uma fronteira interna sincronizada com o controle do job. Um pedido anterior é atendido antes de persistir. Se a gravação já começou, a solicitação retorna 409 e a finalização continua. Não se interrompe uma thread ou chamada nativa à força.

Jobs aceitos em segundo plano têm sinal de parada próprio; conservam a identidade, concessões e verificações atuais de permissão copiadas da solicitação. O controle herdado continua sendo o padrão dos demais fluxos. O caminho de espera pelo lock do RAG passou a cooperar com cancelamento.

A interface mantém revisões crescentes de job e descarta respostas antigas de catálogo, evitando restaurar uma etapa anterior ou apagar visualmente um pedido de parada. Sair da conta limpa a biblioteca e invalida leituras pendentes. O estado **Interrompido** pode ser mostrado a partir do job em memória quando falha a gravação desse estado; o erro fica explícito e não há promessa de recuperação após reiniciar o processo.

## Evidências

- Baseline de sete casos novos: **seis falham, um controle já passa**. O bloqueio de parada durante gravação já era conservador; faltavam pedido ativo, parada durante espera pelo lock, tratamento terminal e independência do controle de jobs aceitos.
- **291 regressões finais aprovadas**, incluindo oito casos de interrupção, doze controles de operação e seis testes JavaScript, além de fila, substituição, origem, permissões, acesso offline e sessões. Mypy zero erros em 175 arquivos; Ruff/formatação/sintaxe aprovados.
- A simulação do teste de etapas passou a implementar a mesma sinalização de fronteira usada pelo indexador real. Foi preservada a asserção da etapa antes de gravar; o código não ampliou cancelamento a operações opacas de indexadores injetados.
- Chrome com **PDF de duas páginas, oito trechos e Qwen3-Embedding-0.6B CPU/quatro threads**: **12/12 verificações**. Pedido observado em **54,935 ms**; saúde HTTP independente em **14,110 ms** durante a parada; terminal observado em **31.889,792 ms** desde o clique.
- Zero vetores persistidos na interrupção, hash original preservado, estado visível sem reload e reindexação posterior concluída com oito trechos e prova da origem correta. Sem GGUF e sem aplicação Qt.

A candidata anterior registrou pedido em 121,430 ms e terminal em 33.186,954 ms. Os dois ensaios mostram a mesma deficiência restante nesta versão: o lote nativo de embeddings demora cerca de 32–33 segundos para retornar. O tempo de confirmação não equivale à parada efetiva. A reindexação usa dois lotes de quatro textos; não se mede aqui throughput de um grande acervo. A candidata W15 investiga checkpoints internos em CPU sem alterar os vetores.

A primeira suíte geral posterior abortou por **violação nativa de acesso no processamento de eventos Qt**, código -1073741819. O log foi preservado; não há XML final nem aprovação dessa execução. A pilha mostra `pytestqt.plugin._process_events`, sem causa raiz demonstrada. A execução isolada de reinício do servidor, UI e diálogos paginados terminou com **96 aprovados e dois ignorados**. A ordem diálogos/UI/reinício voltou a abortar; UI/reinício e diálogos/reinício, separadamente, passaram. A repetição geral em `output/platform_web_post_active_cancel_retry_20261020` concluiu com **4.228 aprovados/3 ignorados/58 desmarcados**, cobertura **78,65%**, sem falhas/erros. Isso aprova a regressão dessa execução, mas não encerra a investigação da ocorrência nativa intermitente. Não houve alteração de produção em Qt para tentar contornar o sintoma.

[Resultados, hashes e limites](../output/platform_web_document_active_cancel_20261020/P0.W14_results.json). Evidência final em `regressions_final.xml`, `js_candidate.log` e `browser_final_real/document_active_cancel.json`; screenshots da interrupção e do original preservado. A consolidação geral posterior fica em `output/platform_web_post_active_cancel_20261020`. A suíte W12/W13 de 4.219 aprovados precede esta alteração.

Repetir em pasta nova, com o encoder já instalado:

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_web_document_active_cancel.py --run --real-encoder --output-dir output/reensaio_interrupcao_novo
```

Sem `--real-encoder`, o harness usa vetores determinísticos para testar o fluxo, sem carregar pesos. O script restaura o método de observação do encoder depois de encerrar os workers.

## Reversão

Produção: `P0.W14.patch`, em `core/documents.py`, `core/operation_control.py`, `ai/rag.py`, `core/web_api/documents.py` e `core/web_api/static/app.js`. Ajustes dos contratos anteriores em testes/harness: `P0.W14_support.patch`. Ambos ficam em `output/platform_web_document_active_cancel_20261020` e têm verificação reversa sem aplicação.

```powershell
git apply --reverse --check output/platform_web_document_active_cancel_20261020/P0.W14.patch
git apply --reverse --check output/platform_web_document_active_cancel_20261020/P0.W14_support.patch
```

Durante uma reversão efetiva, testes e controles devem acompanhar o contrato. Preservar W13 e as alterações anteriores. Não houve mudança de defaults experimentais, permissões, modelo instalado, migração ou exposição de rede. A próxima investigação deve reduzir a espera dentro do encoder sem alterar seus vetores ou comprometer a reutilização do modelo.
