# P5 — Gate de segurança e ensaio de reversão (13/11/2026)

**Decisão:** implantação principal **BLOQUEADA**. Este documento e os dois scripts não fazem merge, promoção, instalação de pacotes nem alterações em dados reais. Todo o trabalho foi executado no worktree comercial isolado `E:\PythonProjectCELSIUS\Celsius-comercial-20261106`.

## 1. Evidências verificadas em 13/11/2026

| Verificação | Evidência observada | Decisão |
| --- | --- | --- |
| GitHub Dependabot, branch padrão | **25 alertas abertos, todos do Pillow** (3 críticos, 14 altos e 8 moderados). API REST de Dependabot, manifesto `requirements.txt` da branch padrão. | Não promover |
| Manifestos no piloto | `requirements.txt` e `pyproject.toml` (extras `documents` e `all`) exigem `Pillow>=13.0,<14.0`; geradores de requirements e lock passaram. | Fonte consistente; não prova ambiente |
| Pacote Python instalado no ambiente compartilhado | **Pillow 12.3.0**, inferior ao piso declarado (13.0). | Não usar o ambiente compartilhado para certificação P5 |
| Árvore principal | Branch `agent/consolida-web-seguranca`; **170 entradas** no status local por ocasião da inspeção. Lista de arquivos **não** registrada no relatório para evitar divulgar caminhos privados. | Não limpar, sobrescrever, fazer rebase, cherry-pick ou merge |
| GitHub Actions | A execução do último commit local não iniciou jobs por restrição de faturamento/limite de gastos na conta GitHub. | CI multi-SO não homologado |
| PR #18 | `OPEN`, `DRAFT`, base `agent/consolida-web-seguranca`. | Não efetuar merge |
| P4 | Chrome aprovado com transcrições **simuladas**. Microfone físico e reconhecimento acústico real ainda não testados com operador. | Não marcar P4 como homologada |
| Backup e rollback da instalação real | Nenhum backup validado nem ensaio autorizado para arquivos reais. | Gate P5 continua bloqueado |

**Por que os alertas ainda aparecem?** A API lista os alertas da branch padrão, enquanto a correção da faixa declarada (`>=13.0`) está no branch comercial. Além disso, a `.venv` ativa está em `12.3.0`. **Uma alteração no requisito, sozinha, não atualiza pacotes instalados nem fecha alertas no branch padrão.** Não instalar `Pillow 13` na `.venv` compartilhada sem um novo plano de ambiente isolado.

## 2. Gate de pré-produção somente leitura

No PowerShell, a partir do worktree comercial:

```powershell
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\verificar_prontidao_p5.py
```

O comando consulta `git`, os requisitos locais, a versão instalada no ambiente Python, os resultados do GitHub Actions, o PR #18 e os alertas abertos via `gh`. Só exibe dados não secretos e **retorna código 2** enquanto a implantação está bloqueada. Não executa `pip install`, `git reset`, `git checkout`, `git merge` ou mudanças de dados.

Se estiver sem autenticação/rede, `--offline` registra evidências externas como **desconhecidas** (não como aprovadas). Uma execução offline não libera implantação. O script também exige evidência presencial do microfone e de backup real; não há parâmetro para autorizar ambos automaticamente.

Testes automatizados: `tests/test_p5_release_gate.py`, com cenários de Pillow vulnerável, diferença de manifesto, falha de CI, alertas abertos, PR rascunho, árvore suja e indisponibilidade de rede.

## 3. Ensaio de backup/restore **somente de QA**

O ensaio foi executado sobre **`qa-chat-p2-008`**, perfil contendo apenas registros fictícios e não localizado na instalação principal:

```powershell
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\ensaiar_reversao_p5.py --profile qa-chat-p2-008
```

Resultado final repetido: **110 arquivos com SHA-256 igual entre backup/restauração; 7 bancos SQLite verificados por `PRAGMA integrity_check`; 62 arquivos voláteis (locks e WAL/SHM) excluídos da cópia de arquivos**. Após fechar explicitamente todas as conexões SQLite, a execução repetida manteve a contagem de arquivos do perfil QA igual antes e depois (172/172). Os bancos SQLite foram capturados pela API de backup transacional do SQLite, incluindo o estado confirmado em WAL, e restaurados em cópias novas. Os dados-fonte QA não foram substituídos. Evidência local:

`E:\PythonProjectCELSIUS\Celsius-comercial-20261106\.tmp\implantacao-incremental\p5-rehearsals\p5-qa-snapshot-spti4ss3\verification.json`

A pasta de ensaio está ignorada pelo Git e é acessível somente localmente. Os testes de unidade `tests/test_p5_qa_backup_rehearsal.py` validam restauração e integridade SQLite, rejeição de diretórios fora de `qa-*`, limite de tamanho e recusa de links simbólicos/junções (quando suportados).

**Limitação explícita:** isso valida o **mecanismo de snapshot e restauração de uma base QA pequena**, não é backup da instalação principal, dos modelos, nem ensaio de reversão de uma atualização real. Há diferenças de volume, permissões e estado aberto de arquivos que devem ser consideradas antes da P5.

## 4. Gates seguintes, em ordem segura

1. Resolver o faturamento/limites da conta GitHub e obter execução real dos jobs Windows/Ubuntu em todos os alvos. Uma falha anterior por faturamento **não** conta como falha de código nem como aprovação.
2. Planejar um **runtime separado** do piloto com Pillow no intervalo `>=13.0,<14.0` e validar o grafo completo de dependências e o tratamento de imagens; não atualizar a `.venv` compartilhada com o Plano ML/NCM.
3. Revisar e resolver as 25 ocorrências no fluxo GitHub apropriado, verificando a segurança da branch padrão; não descartar alertas em massa sem mitigação.
4. Realizar P4 acústica com o operador e microfone físico conforme `docs/HOMOLOGACAO_VOZ_P4_MICROFONE_20261113.md`. Não capturar som sem ação humana.
5. Definir e obter autorização para **backup verificável** da instalação principal e de seus dados, com políticas de privacidade; criar cópia independente para ensaiar integração, rollback e comparação de dados, sem alterar a árvore original suja.
6. Integrar somente uma funcionalidade aprovada por pacote; não realizar merge amplo do PR #18 no estado atual. Produção P5/P6 requer evidências próprias de rollback, dependências, CI, segurança e comportamento no hardware.

**Resultado da sessão:** ferramentas preventivas P5 entregues e ensaio QA aprovado; promoção **não autorizada**. O risco real de vulnerabilidades e o descompasso da `.venv` permanecem abertos.
