# Limpeza segura do projeto

## Estrutura mínima de execução

O código necessário para iniciar o Celsius está nestes pontos:

```text
main.py
core/       serviços, segurança, persistência e API web
ai/         modelo, ReAct, RAG e ferramentas
workers/    tarefas fora da interface
ui/         janela desktop
processors/ leitura e conversão de arquivos
integrations/ integrações externas opcionais
resources/  modelos auxiliares, ícones e recursos de execução
```

`tests/`, `integration_tests/`, `scripts/`, `tools/`, `installer/` e `docs/` são
suporte de desenvolvimento, validação, instalação e estudo. Removê-los reduz o
tamanho do repositório, mas também remove testes, diagnósticos ou a capacidade
de gerar o instalador; por isso permanecem separados do núcleo.

## O que é regenerável

As pastas `build/`, `dist/`, `celsius.egg-info/`, `.pytest_cache/`,
`.ruff_cache/`, `.mypy_cache/`, `.tmp/` e todos os `__pycache__/` são saídas
locais regeneráveis. Elas não fazem parte da execução e podem ser removidas
quando o ambiente permitir a exclusão. Nesta rodada a revisão de segurança
bloqueou a exclusão automática; nenhum contorno foi usado.

Estado atual medido (remoção manual pendente):

| Pasta | Tamanho | Origem |
| --- | ---: | --- |
| `dist/` | 1.489,7 MB | pacote gerado pelo build |
| `__pycache__/` (3.968 pastas) | 602,8 MB | bytecode do interpretador |
| `build/` | 516,1 MB | intermediário do build |
| `.mypy_cache/` | 173,5 MB | cache do typecheck |
| `.pytest_cache/`, `.ruff_cache/`, `celsius.egg-info/`, `.tmp/` | < 1 MB | caches e metadados |

Para remover manualmente, com o ambiente fechado:

```powershell
Remove-Item -Recurse -Force build, dist, celsius.egg-info, .pytest_cache, .ruff_cache, .mypy_cache, .tmp
Get-ChildItem -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
```

Nada disso afeta `data/`, `backups/`, `resources/`, `voices/`, `logs/`,
`.venv/`, `kev-venv/` nem o código versionado; tudo é reconstruído no próximo
build ou na próxima execução de `pytest`/`ruff`/`mypy`.

## O que não deve ser apagado como peso morto

- `data/`: conversas, bancos, índices, artefatos e configurações de execução.
- `backups/`: cópias de recuperação dos bancos locais.
- `resources/`: modelos auxiliares, ícones e arquivos necessários ao runtime.
- `voices/`: modelos/arquivos de voz quando o recurso estiver habilitado.
- `.venv/` e `kev-venv/`: ambientes que podem sustentar o modelo ou o JEV/KEV.
- `integrations/whatsapp/`: ponte opcional, mas necessária quando o WhatsApp está ativo.

## Arquivos de diagnóstico na raiz — concluído

Os scripts `check_*.py`, `fix_*.py`, `run_*.py`, `analyze.py`,
`print_metrics.py`, `cleanup_window.py` e o artefato `pytest_output.txt`
foram removidos da raiz. A varredura confirmou que nenhum deles é importado
pelo núcleo nem referenciado por código, teste ou script; a única menção
documental (`docs/agent-decisions-performance.md`) descreve uma etapa antiga e
foi ajustada. Todos estão versionados, então o Git permite recuperá-los se um
diagnóstico antigo voltar a ser útil.

O que permanece na raiz é executável ou configurável de verdade: `main.py`,
`pyproject.toml`, `requirements*.txt`, `pylock.toml`, `.env*`, os `.bat`/`.sh`
de instalação e execução, `celsius.spec` (PyInstaller), `docker-compose.yml`,
`Dockerfile`, documentação e os bancos/dados locais já cobertos pelo
`.gitignore`.

## Regra para futuras limpezas

Antes de remover qualquer arquivo, verificar três coisas: se está versionado,
se há referência textual a ele e se contém dados do usuário. A limpeza deve ser
feita em uma etapa própria, com cópia recuperável e uma execução completa dos
testes depois. O código central deve continuar comentando decisões e contratos
em português; comentários que apenas repetem o nome da linha devem ser evitados.
