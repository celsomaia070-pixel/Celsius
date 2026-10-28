# P0.W19.1 — Visibilidade segura de processamento documental não confirmado

Data: 21/10/2026. Escopo: Celsius web comercial, processamento local.
**Estado: implementado e validado em regressões direcionadas. Recuperação efetiva após queda permanece pendente.**

## Defeito e escopo
No diagnóstico anterior, após encerrar somente o subprocesso sintético responsável pela extração, uma nova instância da biblioteca apresentava o documento original como `status=Processando`, `processing=null`. Os registros sobrevivem em SQLite, mas `_jobs` e `_latest_jobs` existem apenas em memória. Não é possível inferir que o trabalho acabou: outra instância do serviço pode estar executando a indexação no mesmo armazenamento.

O incremento evita apresentar esse estado como execução comprovada, **sem marcar como falho, interrompido ou reiniciar qualquer tarefa automaticamente**. O status persistido, o original, o índice e a permissão continuam intocados.

## Mudanças
- `core/documents.py`: item da biblioteca gerenciada expõe `processing_unconfirmed=true` apenas quando o estado persistido é `Processando` e a instância atual não pode fornecer metadados de job. Não inspeciona outros processos nem escreve no banco durante a leitura.
- `core/web_api/static/app.js`: apresenta "Situação não confirmada", com explicação e aviso "Execução não confirmada nesta instância · verifique o servidor". O status de API continua `Processando` para compatibilidade com filtros e clientes. Reindexação automática ou manual pelo botão permanece indisponível para `Processando`.
- A atualização do catálogo **não reintroduz** um job local antigo quando o servidor diz que não confirmou a execução; um evento isolado de job não comprova sua validade: dispara nova consulta ao catálogo, que é a fonte da confirmação.
- `core/web_api/static/index.html`: revisão da URL do script para invalidar cache antigo.
- `tests/test_document_process_visibility.py`: três casos com dados fictícios: dois objetos de serviço lendo o mesmo SQLite durante extração bloqueada controladamente, conteúdo original preservado, nenhuma indexação duplicada ou escrita de correção na listagem, recuperação da visualização após conclusão da instância original e isolamento de metadados entre duas contas.
- `tests/js/document_progress.test.cjs` e `tests/js/document_requests.test.cjs`: aviso, conservação da proibição de reindexar, descarte de estado antigo e retorno a estado confirmado ao receber evento.

## Evidência e comandos
- `node --test tests/js/*.test.cjs`: **102/102 aprovados**.
- `.venv\Scripts\python.exe -m pytest -q tests/test_document_process_visibility.py tests/test_documents.py tests/test_document_job_progress.py tests/test_document_queue_cancel.py tests/test_document_replacement_concurrency.py -m "not slow and not integration" --disable-warnings --maxfail=1`: **79/79 aprovados**, 1.580 avisos não auditados.
- `python -m ruff check core/documents.py tests/test_document_process_visibility.py`: sem erros.
- `python -m ruff format --check core/documents.py tests/test_document_process_visibility.py`: aprovado após formatar somente o arquivo de teste novo.
- `node --check core/web_api/static/app.js` e `git diff --check` nos arquivos envolvidos: aprovados.
- Repetida queda **controlada somente do subprocesso sintético criado para o ensaio**, em `.tmp/probe_document_crash_w191.py`, evidência `output/platform_document_process_crash_w191_20261021/probe.json`: fonte original preservada, `Processando` e `processing=null` reproduzidos e `processing_unconfirmed=true` na nova instância. Nenhum servidor do usuário foi encerrado. Não houve navegador real, CI remoto, suíte Python geral nem recuperação automática. O diagnóstico anterior está em `DIAGNOSTICO_RECUPERACAO_DOCUMENTAL_20261021.md`.

## Riscos e próxima etapa W19.2
**O documento ainda poderá continuar bloqueado em `Processando` após uma falha real.** Isso é intencional até haver proteção contra dois processos escrevendo no mesmo índice. Implementar posse durável e verificável para cada trabalho (ID e versão do documento, processo/instância proprietária, coordenação entre processos e sinal inequívoco de que o worker anterior não está ativo). A expiração de um relógio, a falta de registro em memória ou apenas um PID não são prova suficiente de exclusividade.

Só então disponibilizar recuperação explícita autorizada com revalidação de usuário, fonte, versão, hash/ledger e permissões; resguardar índice anterior, gravação e interrupção; impedir reprocessamento duplicado e substituição por resultados antigos. Exercitar queda sintética durante extração e durante indexação, duas instâncias ao mesmo tempo, reindexação concorrente, troca de conta, revogação, arquivo ausente e reinicialização do mesmo serviço. Não matar outros processos ou modificar instalações reais nos testes.

As alterações permanecem sem commit, publicação, migração de schema, alteração de modelo, de RAG/cache experimental ou de política de ACL. Preservar arquivos e patches históricos W1–W18 e todos os trabalhos anteriores não commitados.
