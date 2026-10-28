# P0.W7 — histórico sem bloquear o laço HTTP

Listar, abrir e excluir conversas chamava o coordenador síncrono diretamente
nas rotas assíncronas. Sob espera de armazenamento, outra requisição HTTP
não avançava. As três chamadas passam a usar o threadpool já empregado no
envio de mensagens, feedback, consulta de jobs e cancelamento.

Propriedade, autenticação, política de exclusão, formato e erros 404/409 são
conferidos pelos mesmos serviços. Nenhum conteúdo ou credencial foi usado
fora de dados fictícios isolados.

## Reprodução e medição

Conta autenticada, conversa fictícia real e serviço original. Cada operação
foi retida por barreira de 1 s antes do acesso ao armazenamento. A requisição
independente a health só concluía após a barreira antes da correção; depois,
concluiu com a operação ainda retida, mantendo a identidade correta.

| Operação retida | Health antes | Health depois |
|---|---:|---:|
| list | 1012.437 ms | 6.194 ms |
| get | 1003.226 ms | 6.550 ms |
| delete | 1012.261 ms | 5.807 ms |

Uma medição por operação, sem percentis ou SLA. O trabalho de armazenamento
continua sujeito aos próprios locks; ele deixa de ocupar o laço HTTP.

**204 regressões aprovadas**. A primeira rodada ampla teve uma falha
no teste de reinício: seu helper reutilizava o singleton de conversas de outros
testes e encontrou 45 conversas fictícias em vez de uma. O helper passou a
injetar `ConversationManager` do diretório da própria fixture, mantendo as
mesmas asserções de preservação/contagem. A rodada com falha foi preservada
como `regressions_first`; não se atribui essa contaminação à alteração de rota.
O getter global que ignora diretórios posteriores permanece um ponto de auditoria
para cenários com várias instâncias no mesmo processo, sem promessa multiempresa.

Produção: `core/web_api/chat.py`. Teste novo:
`tests/test_web_history_responsiveness.py` (três operações).
[Relatório JSON](../output/platform_web_history_20261020/P0.W7_results.json).

```powershell
.venv\Scripts\python.exe -m pytest tests/test_web_history_responsiveness.py tests/test_web_document_upload_responsiveness.py tests/test_web_cancel_responsiveness.py tests/test_web_api.py tests/test_chat_service.py tests/test_chat_queue.py tests/test_chat_terminal_states.py tests/test_web_service_restart.py tests/test_web_cookie_owner_scope.py tests/test_websocket_cancel_cleanup.py tests/test_module_access_ingress.py tests/test_resource_access.py tests/test_offline.py -q -m "not slow and not integration"
git apply --reverse --check output/platform_web_history_20261020/P0.W7.patch
```

Patch isolado preserva alterações anteriores de chat, incluindo W1. Reverter
na ordem inversa dos incrementos se houver contexto compartilhado.
Segue regressão geral consolidada e conferência de tipos; a inspeção não
estabelece que todas as rotas HTTP já estejam livres de esperas síncronas.
