# P0.W6 — persistência de upload fora do laço HTTP

A rota assíncrona recebia o corpo do documento e chamava `submit_upload()`
diretamente. Criação de arquivo, permissões do Windows e registro da origem
podiam impedir outras requisições de avançar no mesmo laço HTTP.

Somente essa chamada passa a usar o threadpool existente. Tamanho máximo,
streaming de recebimento, metadados decodificados, validações, códigos de erro
e contrato 202 permanecem iguais. O contexto da conta segue para a thread.
Nenhuma gravação passa a dispensar a aprovação ou permissão já exigida.

## Evidência

Reprodução ASGI com usuário autenticado, pausa controlada de 1 s dentro da
persistência e requisição independente a health. Antes, health só avançava
depois da liberação; depois, avançou com o upload ainda retido.

| Medida observada desde o início do upload | Antes | Depois |
|---|---:|---:|
| Health concluído | 1006.112 ms | 69.645 ms |
| Health durante espera | Não | Sim |
| Conta preservada / envio aceito | Sim / 202 | Sim / 202 |

Isso mede disponibilidade sob espera sintética, não latência de disco, rede,
embeddings ou SLA. O tempo do próprio upload não foi acelerado pelo threadpool.

**154 regressões passaram**, incluindo biblioteca, reinício, fontes,
permissões, isolamento e offline. Chrome com embeddings locais reais: **13/13**,
upload antes/depois de reinício, sessão, eventos e originais preservados. Chat
usou resposta rápida; não houve inferência GGUF. Sem erros JavaScript/Qt.

Uma primeira tentativa de teste não abriu a sessão inicial da aplicação e
falhou no cadastro; foi corrigido somente o harness. Seu log ficou preservado
como `before_harness`, fora da medição válida do defeito.

Produção: `core/web_api/documents.py` (import e chamada de threadpool).
Teste: `tests/test_web_document_upload_responsiveness.py`.
[Relatório JSON](../output/platform_web_upload_20261020/P0.W6_results.json).

```powershell
.venv\Scripts\python.exe -m pytest tests/test_web_document_upload_responsiveness.py tests/test_documents.py tests/test_web_service_restart.py tests/test_document_listing_concurrency.py tests/test_web_api.py tests/test_web_cookie_owner_scope.py tests/test_resource_access.py tests/test_module_access_ingress.py tests/test_offline.py -q -m "not slow and not integration"
git apply --reverse --check output/platform_web_upload_20261020/P0.W6.patch
```

O patch isola este incremento. Não restaurar o repositório nem outros arquivos.
Próximo incremento: reproduzir a espera nas rotas do histórico de conversas e
retirar operações comprovadamente bloqueantes do laço HTTP com o mesmo contexto.
