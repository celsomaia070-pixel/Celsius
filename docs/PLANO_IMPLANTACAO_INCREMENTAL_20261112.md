# Plano de implantação incremental — Celsius AI

> Registro retomável. Atualizar a seção **Estado atual** e a tabela de evidências ao encerrar cada sessão.
> Início: 12/11/2026. Dono do produto: usuário. Executor: assistência técnica sob autorização.
> **NÃO confundir piloto local com homologação de produção.**

## Objetivo

Entregar funcionalidades utilizáveis do Celsius com frequência, sem esperar a homologação comercial inteira nem perder a possibilidade de voltar atrás. A prioridade é **uso real do aplicativo web**, com confirmação por testes de interface e registros; não apenas código escrito.

## Regras inegociáveis

1. **Não sobrescrever a árvore principal** `E:\PythonProjectCELSIUS`: há alterações locais não commitadas e experimentos do Plano ML. A branch `main` remota também fica preservada até integração direcionada aprovada.
2. **Não modificar NCM, Plano ML, modelos GGUF, dados empresariais reais, credenciais ou configurações de produção.** Testar em `Celsius-comercial-20261106/.tmp`, com contas e dados fictícios separados.
3. Cada pacote funcional tem branch/commit identificável, testes dirigidos, ensaio no aplicativo, plano de rollback e critério de aceite. Não juntar os PRs #16/#17/#18 indiscriminadamente.
4. Não iniciar servidores em LAN; somente `127.0.0.1`. A restrição de rede do Python é defesa de ensaio e não substitui firewall. Não ativar provedores externos automaticamente.
5. Nenhuma mudança de schema ou migração automática de dados reais sem backup verificável e aprovação explícita. Escritas empresariais exigem autorização/confirmacão.
6. Risco de `diskcache` (CVE-2025-69872), wheels Windows 3.11/3.12 incompletos e cancelamento de inferência nativa continuam **gates de produção**. Podem coexistir com um **piloto supervisionado** de dados fictícios.
7. GitHub Actions está bloqueado por cobrança/limite da conta (mensagem observada em 12/11). Testes locais **não** substituem a validação Ubuntu; registrar ambos separadamente.

## Marcos e entrega

| Etapa | Funcionalidade/entrega | Aceite necessário | Estado |
| --- | --- | --- | --- |
| P0 | Inventário e plano retomável; separação de ambiente e dados | Caminhos, branch, riscos e retomada registrados | Concluído |
| P1 | **Celsius Piloto** aberto em navegador na mesma interface web, com base local persistente e isolada | HTTP 200, login, agenda, clientes e orçamento navegáveis, reinício sem perder dados fictícios, ausência de erro JS relevante | Validado localmente (piloto; não produção) |
| P2 | Chat aciona consultas reais a agenda e estoque | Resposta extraída de registros fictícios; permissões; contagens corretas; sem LLM falsamente alegado | Pendente |
| P3 | Planilhas/relatórios a partir dos módulos | Arquivo .xlsx real e verificável, aparecendo no chat e baixável; sem link fictício; vínculo à conta | Pendente |
| P4 | Voz integrada aos fluxos empresariais | Transcrição e confirmação na interface, dados fictícios, sem escrita silenciosa, testes no hardware | Pendente |
| P5 | Promoção gradual para instalação principal | Backup verificável, cherry-pick somente do pacote homologado no piloto, teste de regressão e rollback | Bloqueada pelos riscos da árvore principal |
| P6 | Homologação para produção e clientes | CI Windows/Ubuntu, segurança de dependências, distribuição repetível, restauração e cancelamento nativo | Bloqueada |

## Método de promoção

- **Piloto:** implementar e testar no worktree comercial em separado.
- **Preparar promoção:** identificar alterações mínimas do Pn; comparar com a árvore principal suja e resolver conflitos sem apagá-la; testar na cópia de implantação, preferencialmente criada do commit principal conhecido.
- **Integrar:** transferir apenas uma funcionalidade aprovada, preservar backup + manifesto e permitir reversão do commit. Nunca fazer merge em massa.
- **Verificar:** abrir o próprio aplicativo e demonstrar o caminho do usuário final; anotar evidência, versão e resultado.
- **Se algo falhar:** parar integração daquele pacote, manter dados de teste, reverter somente o pacote na cópia, documentar causa e próxima ação.

## Estado atual (atualizar toda vez)

- Data: **12/11/2026**.
- Worktree comercial: `E:\PythonProjectCELSIUS\Celsius-comercial-20261106`.
- Branch base: `codex/integracao-comercial-20261106`; commit de referência anterior ao piloto: `8ff19e26bd42e4a21f5f39a13711bb119a1c1e03`.
- Árvore principal: `E:\PythonProjectCELSIUS`, branch `agent/consolida-web-seguranca`, HEAD `db5f8ac`, com vários arquivos modificados/não rastreados. **NÃO alterar nem limpar**.
- `main` remota conferida em `c536c4f5a6ecb1886f9b2463521ca8ab8924442a`.
- PR #18: aberto, em rascunho; PR #17 aberto; nenhum merge realizado nesta trilha.
- Conclusão: **P0 concluído, P1 validado em navegador e após reinício** com dados fictícios; P2 pendente. O piloto **não** substitui a versão principal instalada.
- Atalho de execução: `ABRIR_CELSIUS_PILOTO.cmd` no worktree comercial; abre `scripts/iniciar_piloto_incremental.py` com perfil persistente `piloto-001`, IP `127.0.0.1`, segurança de ensaio offline e módulos empresariais habilitados.
- Base QA separada: `.tmp/implantacao-incremental/qa-gestao-001` (criada pelo teste em Chrome); base inicial do usuário: `.tmp/implantacao-incremental/piloto-001`.
- O ensaio QA registrou login, cliente, compromisso, orçamento e persistência em recarga. O verificador `scripts/validar_retomada_piloto.py` reabriu a mesma base com o **novo launcher** e confirmou novamente os quatro registros na interface após reinício do servidor. Nenhum dado real foi utilizado.

## Comandos de retomada (PowerShell no Windows)

```powershell
cd E:\PythonProjectCELSIUS\Celsius-comercial-20261106
git status -sb
git log -3 --oneline
Get-Content docs\PLANO_IMPLANTACAO_INCREMENTAL_20261112.md
# Primeiro conferir a árvore e os testes; depois abrir o piloto:
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\iniciar_piloto_incremental.py --profile piloto-001 --smoke
# Para a sessão de demonstração interativa:
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\iniciar_piloto_incremental.py --profile piloto-001
```

O perfil `piloto-001` fica em `.tmp/implantacao-incremental/piloto-001`; usar o mesmo perfil retoma seus dados fictícios, sem tocar em `E:\PythonProjectCELSIUS\data`. Para iniciar outro cenário, usar outro identificador, por exemplo `piloto-002`. Sem reiniciar o servidor antigo na mesma base.

## Evidências e diário

| Momento | Implementação | Testes realizados | Resultado | Próxima ação |
| --- | --- | --- | --- | --- |
| 12/11 inventário | Pastas, branches, PRs e guardrails revisados | Leitura sem alterar worktree principal | Confirmado `main` e original preservados | Validar P1 com smoke e UI real |
| 12/11 P1 | Launcher persistente e atalho Windows; validação de perfis e rejeição de links | 12 testes pytest + Ruff + 2 smokes HTTP 200 | Aprovados; dados fora da pasta principal | Teste de UI real |
| 12/11 P1 UI | Cliente, agenda, orçamento e login na interface Chrome real | `validacao_ui_20261112.json`, seis passos, nenhum erro JS | Aprovado; registros após reload | Verificar reinício do servidor |
| 12/11 P1 reinício | Retomar o mesmo perfil QA no novo launcher | `validacao_retomada.json`, login e 3 registros conferidos no navegador após restart | Aprovado; quatro passos sem erro | P2: chat consulta agenda e estoque com permissões |
| 12/11 regressão | Piloto, agenda e roteamento; requisitos e lock | 252/252 pytest; Ruff; formatação; geradores `--check`; `git diff --check` | Aprovados localmente, sem substituir CI Ubuntu | Commit/push do pacote P1 |

## Checklist ao encerrar cada sessão

- [ ] Anotar branch e hash do último commit local/remoto.
- [ ] Anotar exatamente os arquivos modificados e o estado do Git.
- [ ] Anotar resultados de testes, caminhos dos logs e aquilo que NÃO foi validado.
- [ ] Atualizar o **Estado atual**, a tabela de evidências e a **próxima ação concreta**.
- [ ] Confirmar que nenhuma migração, merge, alteração ML/NCM ou escrita em dados reais ocorreu.
- [ ] Enviar commit/push somente dos arquivos planejados, sem `git add .`.

## Próxima ação concreta

**P2**: verificar a solicitação real pelo chat de leitura de compromissos, com autorização explícita do módulo agenda e teste de resposta que reflita os registros da conta fictícia; repetir com conta sem permissão e confirmar recusa. Depois validar estoque e vínculo entre resposta e módulo. O pedido `gere planilha da minha agenda` ficará em P3: deve produzir XLSX baixável com os registros da agenda, sem fingir que uma planilha vazia representa exportação. Não promover à árvore principal antes de isolar suas alterações locais.
