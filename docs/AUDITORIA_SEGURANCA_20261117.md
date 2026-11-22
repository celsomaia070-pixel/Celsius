# Auditoria de segurança Celsius — 17/11/2026

## Escopo e método
Revisão autorizada do checkout principal em `E:\PythonProjectCELSIUS`, sem alterações no Plano ML ou no laboratório NCM. Análise estática do servidor web, política de autenticação, rede, empacotamento Docker, gerenciamento de dependências e testes de regressão. Ferramentas: Bandit 1.9.4, pip-audit 2.10.1, Ruff, pytest, Git e revisão manual. Não houve exploração de rede externa, acesso a dados de clientes, modificação de segredos nem publicação de artefatos.

## Achados confirmados e correções
| Risco | Evidência | Ação/resultado |
| --- | --- | --- |
| Alto — segredos no build Docker | Não existia `.dockerignore`, e o Dockerfile fazia `COPY . .`. Arquivos pessoais, bancos, modelos e credenciais podiam entrar no contexto e na imagem. | Criado `.dockerignore` com whitelist e exclusões recursivas; Dockerfile passou a copiar explicitamente o código de runtime. Corrigido no repositório; imagem real não testada (Docker ausente). |
| Alto/Médio — publicação de serviço | `docker-compose.yml` publicava `8790:8790` em todas as interfaces por padrão. Não foi constatado processo escutando nessa porta durante a inspeção. | Padrão alterado para `127.0.0.1:8790`; LAN exige configuração `CELSIUS_PUBLISH_HOST`. Não equivale a liberar acesso público com segurança. |
| Médio — servidor incorreto no container | Dockerfile tentava `main.py --web-mode`, argumento não implementado pelo `main.py` atual. Healthcheck usava HTTP. | Entrada corrigida para `python -m core.web_api --host 0.0.0.0 --port 8790 --allow-lan`, com HTTPS e healthcheck HTTPS. CLI validada; o container não pôde ser construído neste PC. |
| Alto/Médio — quatro alertas no lock anterior | `opentelemetry-api 1.45.1`: CVE-2026-126360; `pypdf 6.21.3`: CVE-2026-119203/119204/119205. | Mínimos atualizados para 1.45.2 e 6.21.4; requirements sincronizados e lock regenerado. 148 pacotes, 11 atualizações necessárias ao grupo OpenTelemetry/pypdf, 137 versões mantidas. Auditoria do novo lock: sem vulnerabilidades conhecidas adicionais, com 2 ocorrências ignoradas por exceção existente. |
| Alto — ambiente Python ainda desatualizado | Auditoria separada de 267 pacotes efetivamente instalados: 194 registros de vulnerabilidade em 18 pacotes; número inclui ocorrências repetidas e não mede explorabilidade. Exemplos: `pypdf 6.18.0`, `opentelemetry-api 1.44.0`, `Pillow 12.3.0`, `PyJWT 2.13.0`, `aiohttp 3.14.3`. | **PENDENTE**: atualizar em ambiente controlado e repetir regressões. A venv em uso não foi alterada para evitar impacto no desenvolvimento principal. O lock corrigido não atualiza automaticamente o ambiente instalado. |

## Resultados automatizados
- **pip-audit --locked:** passou após correções; duas ocorrências permanecem explicitamente ignoradas segundo `SECURITY.md` (incluindo exceção de `diskcache`).
- **pip-audit da venv:** 194 alertas (18 pacotes), 2 ignorados; não ignorar essa divergência na avaliação de prontidão para release.
- **Bandit (core, ai, workers, ui, processors):** 0 alertas altos, 2 médios, 74 baixos. Alertas médios em `core/device_access.py:289` (apenas trechos SQL fixos e parâmetro vinculados) e `core/vector_store.py:316` (placeholders `?` gerados programaticamente, IDs como argumentos separados). Não foi demonstrada injeção SQL nesses pontos; nenhum ajuste necessário sem nova evidência.
- **pytest — API web, pesquisa web e Docker hygiene:** 61 aprovados.
- **pytest — sandbox, file security, device access e hardening:** 206 aprovados, 1 ignorado.
- **Ruff do novo teste:** passou.
- **CLI web:** `python -m core.web_api --help` validou o comando.
- **Geração e sincronização:** `tools/sync_requirements.py --check` e `tools/lock_requirements.py --check` passaram.
- **Git diff --check:** sem erro de whitespace; avisos de normalização LF/CRLF são do ambiente Windows.

## Itens pendentes antes de produção
1. Criar nova venv limpa ou janela de manutenção, instalar requisitos/lock corrigidos, repetir pip-audit **da venv instalada**, testes e smoke tests. Verificar com atenção `js2py`, cujos avisos não listaram correção, e ferramentas apenas de desenvolvimento que não devem integrar o runtime.
2. Construir e inspecionar a imagem Docker em máquina com Docker: verificar conteúdo real, usuário de execução, certificados, healthcheck, persistência, volumes e publicação de portas. O container ainda não foi endurecido para usuário não-root.
3. Revisar a exceção `PYSEC-2026-2447` em `diskcache` periodicamente; auditoria com `--ignore-vuln` não prova eliminação desse risco.
4. Concluir ensaios dinâmicos em ambiente isolado e autorizado para autenticação/ACL, CSRF, endpoints de arquivo, SSRF por DNS rebinding, upload malicioso, subprocessos e permissões de agentes. A revisão estática e os testes existentes não cobrem todas as classes de ataque.
5. Não expor serviços à internet com certificados autoassinados; definir TLS confiável, autenticação, política de atualização e controles de operação antes de qualquer acesso remoto público.

## Arquivos modificados nesta intervenção
`.dockerignore` (novo), `Dockerfile`, `docker-compose.yml`, `pyproject.toml`, `requirements.in`, `requirements.txt`, `requirements-web.in`, `pylock.toml`, `tests/test_docker_build_hygiene.py` (novo) e este relatório. O restante do checkout principal possuía muitas mudanças não commitadas antes da auditoria; nenhuma delas foi sobrescrita intencionalmente. Não houve commit, push, restart ou implantação.

## Critério de conclusão
**Endurecimento do código e do lock concluído nesta etapa; segurança operacional NÃO homologada.** Especialmente: a venv ativa ainda possui alertas conhecidos, e a imagem Docker não foi executada. Qualquer declaração de sistema totalmente protegido seria incorreta.
