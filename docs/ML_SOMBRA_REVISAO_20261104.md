# ML — retomada dirigida do observador documental (04/11/2026)

## Decisão e escopo

**Resultado: teste integrado sintético aprovado; piloto de observação ainda experimental e DESLIGADO por padrão.** Não aprova semântica, produção, chat com GGUF real ou conclusão das etapas ML.3–ML.11. Não houve alteração da configuração persistente do usuário, reinício do Celsius, commit nem push nesta retomada. A fonte e a conta do teste foram criadas em diretório temporário.

Documento de origem: `HANDOFF_ML_SOMBRA_20261104.md`. A árvore Git já continha muitas alterações rastreadas e arquivos não rastreados anteriores; todos foram preservados. Base informada no handoff: `247291a00a4d0aedc696d23477f47d1c78953d70`.

## Teste de navegador e correção do cenário

- Chrome/Playwright + FastAPI/Uvicorn em `127.0.0.1` e porta efêmera, resposta e fonte **sintéticas**. Sem modelo GGUF ou consulta a conversas reais.
- Primeira execução desta retomada falhou: o campo de mensagem estava oculto porque o teste forçava `showAppScreen()` enquanto a autenticação assíncrona o retornava ao login.
- Teste alterado para pareamento inicial isolado, cadastro e login **reais no próprio navegador**, sem forçar a exibição da interface.
- Segunda execução alcançou o chat, mas a fonte simulada tinha `owner_id=local`, diferente da conta autenticada: o diagnóstico `literal_checks_failed` evidenciou a restrição de conta.
- Fonte do cenário positivo vinculada à conta sintética criada. Nova execução: `1 passed` em 4,09 s. Verificado envio pelo navegador, resposta HTTP íntegra, texto exibido e `document_shadow.status=literal_checks_passed` com `semantic_entailment_verified=False`.

## Revisão de segurança dirigida

| Controle | Resultado local e limite |
| --- | --- |
| Opt-in | `settings.rag.experimental_answer_shadow=False` por padrão; a flag só foi ativada nos objetos temporários de teste. |
| Identidade/permissão | Fonte gerenciada é resolvida via `managed_structured_source`, que usa principal do contexto, escopo por conta, `protect_source('knowledge')`, `require_module` e revalidação; resposta de outra conta não foi aprovada no navegador. Não comprova cobertura universal de todos os canais. |
| Revogação/fonte vigente | Verificador resolve novamente a fonte após localizar a citação; teste adicional revoga entre as duas resoluções e falha; testes do catálogo cobrem ciclo de vida de fonte gerenciada. Corridas posteriores ao último check não são eliminadas matematicamente. |
| Cancelamento | Adicionado teste que cancela durante a resolução. O coordenador descarta `document_shadow` e limpa IDs temporários no cancelamento. Resultado `cancelled`, sem diagnóstico positivo publicado. |
| Falha do piloto | Exceção no resolvedor retorna somente `unavailable` e não altera o texto da resposta; não autoriza execução de ferramentas ou acesso adicional. |
| Privacidade | Métrica pública contém apenas código de status, duração em ms e `semantic_entailment_verified=False`; perguntas, trechos e IDs temporários não são expostos no diagnóstico. Logs e sistemas externos não foram homologados aqui. |
| Números/colchetes | Casos dirigidos: rótulo de citação com ano numérico não é tratado como número da resposta; ano pedido pela pergunta precisa constar da fonte; número entre colchetes dentro da citação literal permanece sujeito ao vínculo com fonte. |
| Injeção e semântica | Filtro de instruções não confiáveis é propositalmente estreito; `literal_checks_passed` verifica literalidade e sobreposição lexical, **não** entailment, conflitos semânticos, cobertura completa ou ausência de alucinação. |

## Execuções proporcionais

1. `python -m pytest tests/test_rag_shadow_browser.py -q --tb=short`: **1 passed** na execução final isolada.
2. Regressão dirigida com `test_rag_answer_shadow.py`, `test_rag_shadow_browser.py`, `test_managed_structured_source.py` e casos escolhidos de `test_chat_service.py`, `test_web_api.py` e `test_document_flow_answer.py`: **30 passed**, 16,89 s.
3. Após ajuste de cancelamento, três testes específicos (cancelamento durante o resolvedor, cancelamento comum, modo sombra positivo): **3 passed**, 1,66 s.
4. `ruff check` nos arquivos-chave: aprovado. `ruff format --check` aprovado após formatar `tests/test_chat_service.py`; `git diff --check` sem falhas. Os avisos de CRLF são do Git no Windows.

Avisos de depreciação de `pytest_asyncio`/AnyIO no Python 3.14 foram emitidos; não representam falha dos testes. Os totais acima são de execuções distintas, **não** uma suíte única de 34 casos nem um aceite global. Os tempos de execução são custo dos testes, não latência de produção. Não houve medição estatística de p95, overhead em CPU com GGUF ou fluxo com documentos reais.

## Próximos gates (sem aprovação antecipada)

1. Priorizar V1–V4 do fluxo documental: conjunto independente revisado/congelado, com autorização, fontes, conflito, abstenção e julgamento humano; não reutilizar como holdout corpus já observado. O caso alterado `cond-test-09` do condomínio ainda requer reconfirmação, conforme `ML_PRIORIDADE_FLUXO_DOCUMENTAL.md`.
2. Reexecutar **uma vez**, depois do congelamento, o conjunto independente conforme protocolo e orçamento predefinidos. As avaliações anteriores de Ateliê Aurora, Estação Cedro, Posto Serra e Viveiro Vale não aprovaram qualidade; não tratá-las como sucesso por regressão dev.
3. Medir custo de respostas compostas, overhead incremental e falha/offline com evidência real; o atual modo sombra não substitui avaliação semântica e não verifica respostas naturais (`unsupported_format`).
4. Manter fora do Celsius normal até aceite explícito, CI e homologação de segurança/canais. ML.3 segue em avaliação; ML.4–ML.11 permanecem abertas conforme plano principal.
