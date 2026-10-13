# ML.0.4 — auditoria de SQL dinâmico, RSS e CI

**Revisão de 13/10/2026.** O job Security continua executando o Bandit com severidade média e o `pip-audit --strict`. Nenhum dos dois foi desativado nem teve o limiar reduzido.

## Decisão sobre os avisos B608

Bandit B608 é heurístico: identifica SQL montado por concatenação, mesmo quando os trechos dinâmicos são constantes e dados são vinculados com `?`. Foram examinadas **18 ocorrências exatas** e marcadas individualmente com `# nosec B608` **somente nessas linhas**, não por arquivo ou categoria global. As premissas precisam ser reavaliadas caso mude a origem dos fragmentos SQL.

| Módulo | Casos | Por que são controlados |
| --- | ---: | --- |
| `core/agenda_pages.py` | 3 | `_START_EXPR`, `_STATUS_EXPR`, `RECORD_ORDER_SQL` e `_SEARCH_COLUMNS` são constantes; status, datas e texto são `?` |
| `core/agenda_reminders.py` | 1 | função de data, expressão de ordem e cláusulas fixas; ID `agenda` é parâmetro |
| `core/business_records.py` | 4 | `RECORD_ORDER_SQL`, `_scope_filter` com número de `?` derivado de módulos autorizados; filtros concatenados de expressões fixas e dados vinculados |
| `core/enterprise_migration.py` | 5 | nomes lidos de `sqlite_master` escapados como identificadores (`"" `), ou constantes `agent_runs` / `agent_tasks`; valores de atualização são vinculados |
| `core/relationship_views.py` | 2 | `kind` aceita exclusivamente `customers` ou `suppliers`; colunas e aliases vêm de tuplas fixas; busca e filtros são `?` |
| `core/sqlite_store.py` | 2 | gatilhos gerados exclusivamente dos nomes fixos `inventory_items`, `inventory_movements`, `memories` e ações `INSERT`, `UPDATE`, `DELETE` |
| `core/suppliers.py` | 1 | condições são expressões fixas, campos JSON são parâmetros e texto externo permanece vinculado |

**Bloqueio preservado:** qualquer novo ponto B608 sem revisão individual continua fazendo o Bandit falhar. Essas exceções são para alertas heurísticos de SQL local, **não** para bibliotecas vulneráveis.

## Parser RSS e dependências

`core/web_rss_safety.py` usa `defusedxml.ElementTree.fromstring`, além dos limites já existentes de tamanho, profundidade, elementos, quantidade de itens, recusa de `DOCTYPE`/`ENTITY` e UTF-8 inválido. `defusedxml>=0.7.1,<1.0` foi acrescentada como dependência direta ao `pyproject.toml`; os requisitos derivados e `pylock.toml` foram regenerados e validados.

Na execução anterior, o `pip-audit` passou a varrer dependências reais e o Bandit encontrou os 19 pontos (18 B608 e 1 B314). Agora Bandit encerra com **0 achados de severidade média/alta**. A auditoria `pip-audit` **precisa ser confirmada novamente no GitHub** após resolver/instalar os pacotes correspondentes, sem exceções novas.

## Limites

Revisão estática não substitui avaliação de injeção na arquitetura nem teste em ambiente Linux. Comando local:

```powershell
.\.venv\Scripts\python.exe -m bandit -r core/ workers/ ai/ -c pyproject.toml --severity-level medium
.\.venv\Scripts\python.exe tools/sync_requirements.py --check
.\.venv\Scripts\python.exe tools/lock_requirements.py --check
```

A atualização de `pytest_unconfigure` para drenar eventos Qt em runner Linux é **tentativa de mitigação do segfault após todos os testes**, ainda não é prova de correção. Os testes, a cobertura e o exit code continuam obrigatórios.
