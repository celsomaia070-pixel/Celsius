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
| P2 | Chat aciona consultas reais a agenda e estoque | Resposta extraída de registros fictícios; permissões; contagens corretas; sem LLM falsamente alegado | **Validado no piloto Chrome com e sem autorização** |
| P3 | Planilhas/relatórios a partir dos módulos | Arquivo .xlsx real e verificável, aparecendo no chat e baixável; sem link fictício; vínculo à conta | **Agenda, estoque, relatório gerencial de estoque, clientes, orçamentos e fornecedores XLSX validados no piloto; outros módulos pendentes** |
| P4 | Voz integrada aos fluxos empresariais | Transcrição e confirmação na interface, dados fictícios, sem escrita silenciosa, testes no hardware | **Confirmação visual reforçada (inclusive autorização de baixa), Chrome 11/11 com STT simulado; microfone/STT reais pendentes** |
| P5 | Promoção gradual para instalação principal | Gate somente leitura, backup verificável, cherry-pick de um único pacote homologado, teste de regressão e rollback | **Pré-gate e ensaio de restauração QA implementados; promoção bloqueada (Pillow ativo, CI, 25 alertas, árvore principal suja e requisitos humanos)** |
| P6 | Homologação para produção e clientes | CI Windows/Ubuntu, segurança de dependências, distribuição repetível, restauração e cancelamento nativo | Bloqueada |

## Método de promoção

- **Piloto:** implementar e testar no worktree comercial em separado.
- **Preparar promoção:** identificar alterações mínimas do Pn; comparar com a árvore principal suja e resolver conflitos sem apagá-la; testar na cópia de implantação, preferencialmente criada do commit principal conhecido.
- **Integrar:** transferir apenas uma funcionalidade aprovada, preservar backup + manifesto e permitir reversão do commit. Nunca fazer merge em massa.
- **Verificar:** abrir o próprio aplicativo e demonstrar o caminho do usuário final; anotar evidência, versão e resultado.
- **Se algo falhar:** parar integração daquele pacote, manter dados de teste, reverter somente o pacote na cópia, documentar causa e próxima ação.

## Estado atual (atualizar toda vez)

- Data da retomada atual: **13/11/2026** (planejamento iniciado em 12/11).
- Worktree comercial: `E:\PythonProjectCELSIUS\Celsius-comercial-20261106`.
- Branch base: `codex/integracao-comercial-20261106`; commit de referência anterior ao piloto: `8ff19e26bd42e4a21f5f39a13711bb119a1c1e03`.
- Árvore principal: `E:\PythonProjectCELSIUS`, branch `agent/consolida-web-seguranca`, HEAD `db5f8ac`, com vários arquivos modificados/não rastreados. **NÃO alterar nem limpar**.
- `main` remota conferida em `c536c4f5a6ecb1886f9b2463521ca8ab8924442a`.
- PR #18: aberto, em rascunho; PR #17 aberto; nenhum merge realizado nesta trilha.
- Conclusão: **P0/P1 concluídos; P2 validada no Chrome; P3 agenda e estoque em XLSX validados no Chrome**, incluindo downloads reais conferidos com openpyxl. A nova verificação de estoque também recusou download de outra conta (HTTP 404). Os relatórios XLSX de estoque, clientes, orçamentos e fornecedores da P3 foram implementados e validados com indicadores e relação integral. O relatório de orçamentos separa valores ausentes de valores informados, identifica a ausência de conciliação de itens e não inventa receita. Relatórios de catálogo e outros módulos ainda pendentes. **P4: revisão visual antes do envio de solicitações empresariais por voz implementada e testada em Chrome com transcrição simulada, inclusive autorizações de estoque pendentes; roteiro de microfone real preparado, não executado**; falta validar microfone físico e transcrição acústica real, e verificar as garantias de confirmação do fluxo de escrita com hardware. O piloto **não** substitui a versão principal instalada.
- Atalho de execução: `ABRIR_CELSIUS_PILOTO.cmd` no worktree comercial; abre `scripts/iniciar_piloto_incremental.py` com perfil persistente `piloto-001`, IP `127.0.0.1`, segurança de ensaio offline e módulos empresariais habilitados.
- Base QA separada: `.tmp/implantacao-incremental/qa-gestao-001` (criada pelo teste em Chrome); base inicial do usuário: `.tmp/implantacao-incremental/piloto-001`.
- O ensaio QA registrou login, cliente, compromisso, orçamento e persistência em recarga. O verificador `scripts/validar_retomada_piloto.py` reabriu a mesma base com o **novo launcher** e confirmou novamente os quatro registros na interface após reinício do servidor. Nenhum dado real foi utilizado.
- Execução P2/P3 reproduzida em três perfis QA sintéticos: `qa-chat-p2-004`, `qa-chat-p2-005` e `qa-chat-p2-006`. No perfil novo `qa-chat-p2-006`, **P2=pass, P3 agenda=pass e P3 estoque=pass**, sem carregar modelo. Ambos os XLSX foram obtidos por download autenticado e conferidos com openpyxl após reinícios independentes do servidor. A conta secundária criada pelo administrador não conseguiu baixar o XLSX do proprietário (HTTP 404).
- Regressão ampliada local anterior: 478 aprovados/1 falhou (teste legado de entrega de modelo DOCX); a falha permaneceu aberta na ocasião e não foi ocultada; sua correção posterior está documentada na nova linha de desempenho do chat abaixo. Na retomada de 13/11, uma suíte direcionada de agenda, estoque, ferramentas, autorização, chat e roteamento aprovou **462/462 testes**, além dos cinco contratos de fonte. Os verificadores de requisitos e lock já haviam passado na etapa anterior. CI hospedado permanece dependente da liberação de cobrança.
- Commit anterior à retomada P5 atual: `6ac0e542a59b412838b68635e6f54b32fc68c589` (timeouts corrigidos). Nesta retomada, adicionar apenas verificador P5, ensaio de QA e documentação; registrar o novo hash após commit e manter PR #18 em rascunho, sem merge.
- P4 Chrome: `.tmp/implantacao-incremental/qa-chat-p2-008/p4_voice_review_e2e_report.json` (11/11 cenários aprovados em 13/11; a transcrição continua simulada). Inclui revisão para os três relatórios P3 e nova exigência de confirmação visual para autorização de estoque por voz. Os dados da agenda e a entrega do XLSX são reais na base fictícia. Nenhuma captura física de áudio foi efetuada. Guia presencial de operação: `docs/HOMOLOGACAO_VOZ_P4_MICROFONE_20261113.md`.
- Testes P4 JS: cobertura de classificação ampliada para módulos P3, aprovações e comandos operacionais; 135/135 testes JS aprovados. Nova opção do launcher `--qa-explicit-access` só funciona em perfil `qa-*` (smoke HTTP PASS) e liga o requisito de autorização explícita por módulo para o teste presencial, sem alterar o piloto padrão. Histórico: regressão antiga teve 365/367 aprovados por dois timeouts, e DOCX falhou em outro ensaio; na retomada seguinte os três testes reproduzidos passaram após corrigir dois carregamentos semânticos desnecessários. A regressão dirigida atual aprovou **582/582 Python**, incluindo essas três falhas, e **135/135 JS**. **A suíte integral e os testes de CI hospedados ainda não estão homologados.**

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

## Uso das novas funcionalidades no piloto

1. Iniciar `ABRIR_CELSIUS_PILOTO.cmd` no diretório comercial e entrar com **conta fictícia**.
2. Registrar um compromisso futuro na área Tarefas/Agenda e um produto de teste no Estoque.
3. Na conversa, pedir `acesse agenda e liste meus compromissos` ou `acesse estoque e liste o estoque`; conferir os registros reais da base de teste. Sem acesso, deve negar a consulta.
4. Pedir `acesse agenda e gere uma planilha de minha agenda`; o chat deverá anexar `agenda-celsius.xlsx` com os compromissos armazenados, sem precisar do LLM. Uma agenda vazia resulta em aviso honesto sem arquivo vazio.
5. Pedir `acesse estoque e gere uma planilha do meu estoque`; a resposta deve anexar `estoque-celsius.xlsx` com **todos** os itens do estoque autorizado, suas quantidades e limites, sem carregar o modelo. Sem permissão não gera arquivo; em estoque vazio avisa sem inventar registros.
5a. Pedir `acesse estoque e gere um relatorio do meu estoque em excel`; a resposta deve anexar `relatorio-estoque-celsius.xlsx` com abas **Resumo** (7 indicadores exatos: itens, unidades, vazios, críticos, normais, excessos, reposição) e **Estoque** (listagem integral). A permissão exigida é apenas a leitura explícita do estoque; a planilha não altera saldos nem ativa o módulo genérico de relatórios.
5b. Pedir `acesse clientes e gere um relatorio de clientes em excel`; o chat anexa `relatorio-clientes-celsius.xlsx` com abas **Resumo** (contagem total, ativos, inativos e demais situações) e **Clientes** (todos os cadastros autorizados com campos comerciais selecionados, sem documentos de identificação e notas). Não gera arquivo vazio; exige autorização de CLIENTES e mantém download privado ao solicitante.
5c. Pedir `acesse orcamentos e gere um relatorio de orcamentos em excel`; o chat entrega `relatorio-orcamentos-celsius.xlsx` com abas **Resumo** (cadastros, aprovados, rascunhos, valor informado, valor aprovado informado, sem valor e sem conciliação) e **Orçamentos** (propostas integrais com status, cliente, validade, valor disponível, reconciliação e responsável). Valores não informados permanecem vazios, sem zero fictício; não é projeção de faturamento. Necessária permissão explícita para ORÇAMENTOS; download permanece privado ao proprietário.
5d. Pedir `acesse fornecedores e gere um relatorio de fornecedores em excel`; o chat entrega `relatorio-fornecedores-celsius.xlsx` com abas **Resumo** (cadastrados, ativos, inativos, demais situações e categorias distintas informadas) e **Fornecedores** (listagem completa dos fornecedores autorizados, com campos comerciais selecionados). Não inclui documento ou notas; não inventa dias de entrega, nem altera registros. Exige permissão explícita para FORNECEDORES e mantém o arquivo privado ao dono.
6. O arquivo é oferecido pelo sistema de anexos privados do Celsius. A permissão de receber arquivos XLSX **não** habilita upload de XLSX; as permissões de módulos e de proprietário seguem necessárias.

Reexecutar as verificações de navegador usando uma base **QA nova** para a P2 e a mesma para a P3:

```powershell
cd E:\PythonProjectCELSIUS\Celsius-comercial-20261106
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\validar_chat_empresarial_p2.py --profile qa-chat-p2-007
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\validar_agenda_excel_p3.py --profile qa-chat-p2-007
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\validar_estoque_excel_p3.py --profile qa-chat-p2-007
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\validar_relatorio_estoque_p3.py --profile qa-chat-p2-007
# Relatório de clientes: utiliza cadastro fictício persistente de gestão
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\validar_relatorio_clientes_p3.py --profile qa-gestao-001
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\validar_relatorio_orcamentos_p3.py --profile qa-gestao-001
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\validar_relatorio_fornecedores_p3.py --profile qa-gestao-001
```

Usar outro identificador novo em execuções futuras: o script P2 rejeita perfis QA já preenchidos para evitar confusão com dados anteriores. Nenhum teste deve ser executado na pasta principal `data` do Celsius.

## P4 — Voz com revisão de comandos empresariais (piloto)

Implementação nesta sessão: `core/web_api/static/app.js`, `index.html`, `composer.css`. Comandos transcritos que mencionam agenda, estoque, Excel/planilhas ou verbos potencialmente operacionais **permanecem no campo de texto** e exibem `Confirmar envio` e `Descartar`. A confirmação envia **o texto visível e editável**, permitindo corrigir erros do reconhecimento. O descarte remove o rascunho e não envia requisição. Conversa comum por voz continua com o comportamento automático anterior. A autorização por módulo e as confirmações de operações de escrita são políticas adicionais do backend, não são substituídas por esse painel. A autorização vocal especial de uma movimentação de estoque continua restrita a um código pendente único e ao tipo de operação correspondente.

Verificação de Chrome com `scripts/validar_voz_empresarial_p4.py`: injeta áudio sintético e **simula somente a saída da transcrição**, sem usar microfone ou modelo Whisper real; os botões e estados do navegador, o chat, o roteamento, as permissões, o banco do perfil QA e os downloads Excel são reais. No perfil `qa-chat-p2-006`: **7/7 verificações passaram**, inclusive edição do texto antes do envio, negação sem permissão e descarte de solicitação de baixa sem mudança de saldo. Há também 133/133 testes JS aprovados (incluindo a suíte de aprovação vocal de estoque). Não afirmar homologação do áudio real.

Para reproduzir em dados fictícios após carregar um perfil QA pré-existente:

```powershell
cd E:\PythonProjectCELSIUS\Celsius-comercial-20261106
node --test tests/js/*.test.cjs
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\validar_voz_empresarial_p4.py --profile qa-chat-p2-006
```

**Pendência obrigatória antes de concluir P4:** verificar presencialmente no PC autorizado com a pessoa controlando o microfone: permissão de captura do navegador em localhost, reconhecimento acústico local, edição do texto, confirmação, negação, download, interrupção e falhas de transcrição. Não coletar voz nem carregar modelo sem essa ação. Validar no desktop primeiro; acesso em celular por outra rede exige túnel/HTTPS e homologação separada.

## Evidências e diário

| Momento | Implementação | Testes realizados | Resultado | Próxima ação |
| --- | --- | --- | --- | --- |
| 12/11 inventário | Pastas, branches, PRs e guardrails revisados | Leitura sem alterar worktree principal | Confirmado `main` e original preservados | Validar P1 com smoke e UI real |
| 12/11 P1 | Launcher persistente e atalho Windows; validação de perfis e rejeição de links | 12 testes pytest + Ruff + 2 smokes HTTP 200 | Aprovados; dados fora da pasta principal | Teste de UI real |
| 12/11 P1 UI | Cliente, agenda, orçamento e login na interface Chrome real | `validacao_ui_20261112.json`, seis passos, nenhum erro JS | Aprovado; registros após reload | Verificar reinício do servidor |
| 12/11 P1 reinício | Retomar o mesmo perfil QA no novo launcher | `validacao_retomada.json`, login e 3 registros conferidos no navegador após restart | Aprovado; quatro passos sem erro | P2: chat consulta agenda e estoque com permissões |
| 12/11 regressão | Piloto, agenda e roteamento; requisitos e lock | 252/252 pytest; Ruff; formatação; geradores `--check`; `git diff --check` | Aprovados localmente, sem substituir CI Ubuntu | Commit/push do pacote P1 |
| 12/11 P2 UI | Comandos de agenda e estoque com autorização; negação sem acesso; respostas reais no chat | `.tmp/implantacao-incremental/qa-chat-p2-004/p2_chat_e2e_report.json`; Chrome + 10 testes de contratos | Sete verificações, sem erros; nenhuma das quatro consultas precisou de LLM | P3 XLSX real da agenda |
| 12/11 P3 UI | `exportar_agenda_excel`, validação de dados, anexo do chat, download autenticado | `.tmp/implantacao-incremental/qa-chat-p2-004/p3_xlsx_e2e_report.json`; 6 etapas Chrome; testes `test_agenda_excel_p3.py` | Aprovado; 1 compromisso fictício lido da base e conferido no XLSX; acesso sem permissão negado; uploads não foram liberados para XLSX | Expandir P3 para estoque e relatórios |
| 12/11 P2/P3 repetição | Nova base de teste `qa-chat-p2-005` | `p2_chat_e2e_report.json` e `p3_xlsx_e2e_report.json` na mesma base QA; Chrome e download HTTP | **P2=pass, P3=pass**, sem erros; 1 linha de compromisso existente no Excel | Registrar commits, ampliar planilhas e voz |
| 13/11 P3 estoque | `inventory_xlsx.py`, `exportar_estoque_excel`, autorização por módulo, bloqueio de fórmulas, saída integral e entrega como anexo | `tests/test_inventory_excel_p3.py`: 15/15; Chrome `.tmp/implantacao-incremental/qa-chat-p2-005/p3_stock_xlsx_e2e_report.json`: 6/6 | XLSX com 17 unidades conferidas; acesso sem permissão e download por outra conta negados | Repetir em perfil novo e avançar P4 |
| 13/11 QA limpa | P2, P3 agenda e P3 estoque reexecutados sobre perfil `qa-chat-p2-006` | Três JSON em `.tmp/implantacao-incremental/qa-chat-p2-006/`; 7 + 6 + 6 verificações Chrome; pytest regressão 462/462, 5/5 contratos de fonte | **Todos aprovados**; XLSX reais verificados; usuário secundário sem acesso ao download, sem LLM | Commit/push; P4 voz e relatórios complementares |
| 12/11 regressão ampliada | P2/P3 + testes legados de chat, políticas, agenda, download e ferramentas | 479 testes coletados: **478 aprovados e 1 falhou** (`test_template_request_delivers_download_even_when_model_only_drafts_in_chat`); repetição isolada também falhou/travou | **Não homologar suíte geral**. O ensaio usou cargas de embedding demoradas; alteração experimental do timeout no teste foi revertida. Falha permanece para diagnóstico separado | Rodar gates de fonte, registrar pendência e manter produção bloqueada |
| 13/11 P4 — voz empresarial | Painel de revisão de transcrição antes do chat, confirmação e descarte, conversa comum preservada | `tests/js/*.test.cjs`: 133/133; Chrome `.tmp/implantacao-incremental/qa-chat-p2-006/p4_voice_review_e2e_report.json`: 7/7; Node syntax | Aprovado com STT **simulado**; consulta da agenda e Excel do estoque reais; baixa descartada não alterou saldo | Validar captura de microfone e transcrição real com intervenção do usuário |
| 13/11 regressão Python P4 | Suites de estoque, agenda, chat, autorização, roteamento e Jarvis | 367 coletados, **365 aprovados e 2 falharam** (timeouts legados de memória/anexos); ambas as falhas reproduzidas isoladamente; contratos de fonte 5/5 | **Ainda não homologar o conjunto**; inicialização de embeddings foi observada em uma das falhas, mesmo sem alteração Python nesta etapa | Investigar os timeouts antigos sem ajustar o teste para esconder o problema |
| 13/11 QA P4 limpa | Testes reais de UI e módulos P2/P3/P4 em base sintética recém-criada `qa-chat-p2-008` | `p2_chat_e2e_report.json`, `p3_xlsx_e2e_report.json`, `p3_stock_xlsx_e2e_report.json`, `p4_voice_review_e2e_report.json` em `.tmp/implantacao-incremental/qa-chat-p2-008/` | **26/26 verificações de navegador aprovadas** (7 P2 + 6 P3 agenda + 6 P3 estoque + 7 P4); todos sem modelo LLM; transcrição P4 simulada | Commit/push e teste presencial do microfone real |
| 13/11 P3 relatório gerencial | `gerar_resumo_estoque_excel`: duas abas `Resumo` e `Estoque`, indicadores calculados a partir de todos os itens, sem alterar saldo | 14/14 testes próprios, 180/180 de regressão de relatórios, e segunda regressão 323/323 (inclui agenda, estoque, chat direto, roteamento e permissões), 5/5 contratos de fonte, Ruff, compilação, requirements e lock; Chrome `.tmp/implantacao-incremental/qa-chat-p2-008/p3_inventory_report_e2e_report.json`: **7/7** | Aprovado: 17 unidades da válvula, anexo privado, download de conta secundária negado HTTP 404, acesso sem permissão negado, saldo inalterado; sem carregar modelo | Testar ambiente físico P4 e ampliar relatórios a outros módulos com fontes explícitas |
| 13/11 P3 relatório de clientes | `customers_xlsx.py`, `gerar_relatorio_clientes_excel`: total, ativos/inativos/demais situações, relação integral com campos comerciais selecionados e texto protegido de fórmula | 14/14 testes novos; **337/337 testes dirigidos de regressão**, **133/133 JavaScript**, **5/5 contratos de fonte**, Ruff e compilação, requirements e lock; Chrome `.tmp/implantacao-incremental/qa-gestao-001/p3_customer_report_e2e_report.json`: **7/7** | Aprovado: registro fictício `Cliente Ficticio Alfa` presente no XLSX real, acesso sem permissão negado, download de outra conta bloqueado HTTP 404, cliente persistiu; sem LLM nem dados reais | P4 microfone físico com operador, relatórios de orçamentos e revisão das falhas legadas |
| 13/11 P3 relatório de orçamentos | `quotes_xlsx.py`, `gerar_relatorio_orcamentos_excel`: dados reais dos orçamentos locais autorizados, abas `Resumo` e `Orçamentos`; diferencia valor ausente, proposta aprovada, rascunho e ausência de reconciliação | **19/19 testes específicos; 421/421 testes dirigidos Python; 133/133 JavaScript; 5/5 contratos de fonte; Ruff, formatação, compilação e requirements/lock aprovados; Chrome `.tmp/implantacao-incremental/qa-gestao-001/p3_quotes_report_e2e_report.json`: 8/8** | Aprovado em QA: proposta fictícia R$ 250,00 conferida no XLSX baixado; sem autorização negado, usuário secundário HTTP 404, dados do orçamento inalterados; LLM não utilizado | Testar voz com microfone real e, se aplicável, relatórios de fornecedores sem inventar dados de pipeline |
| 13/11 P3 relatório de fornecedores | `suppliers_xlsx.py` + `gerar_relatorio_fornecedores_excel`: somente registros autorizados, abas `Resumo` e `Fornecedores`, status, categorias e campos comerciais selecionados | **14/14 testes próprios; 474/474 Python dirigidos; 133/133 JS; 5/5 contratos de fonte; Ruff, formatação, requisitos, lock e compilação aprovados; Chrome `.tmp/implantacao-incremental/qa-gestao-001/p3_suppliers_report_e2e_report.json`: 8/8** | Aprovado com fornecedor fictício persistente: XLSX real baixado e conferido; negação sem permissão; conta secundária não obteve o anexo (HTTP 404); dados preservados; nenhum documento/nota exposto; sem LLM | Prioridade P4: teste físico do microfone com operador; revisar os gates de produção antes de P5 |

| 13/11 P4 reforço de voz | Ampliação de comandos P3/operacionais que exigem prévia de texto; autorização por voz de baixa/entrada de estoque não resolve cartão nem envia até confirmação humana. Texto do botão de gravação corrigido para "Parar e transcrever". Launcher QA com `--qa-explicit-access` só para perfil `qa-*`; roteiro presencial do microfone criado sem gravação automática | **Chrome P4: 11/11 com transcrição simulada**, `.tmp/implantacao-incremental/qa-chat-p2-008/p4_voice_review_e2e_report.json`; **JS 135/135; Python dirigidos 485/485**; smoke do iniciador QA HTTP 200; Ruff e sintaxe JS | Aprovado **somente** para revisão visual, descarte, permissões e XLSX de teste. **Microfone físico e acurácia do STT ainda NÃO TESTADOS**; três timeouts legados de chat fora desta regressão | Operador executar `docs/HOMOLOGACAO_VOZ_P4_MICROFONE_20261113.md`, sem capturar áudio remotamente |

| 13/11 P4/P5 — cold-start do chat | Removida segunda classificação semântica durante execução de turno já roteado em `core/chat_service.py`; pedidos com template anexado preservam seleção lexical + ferramentas DOCX explícitas sem inicializar o ranking semântico desnecessário em `ai/react.py`. Modos e ranking semântico para outros pedidos preservados | Antes: **3/3 testes falharam** por timeout (2 chat e 1 DOCX), com fase `embedding_load` de 3–4,7 segundos em pedidos sintéticos. Depois: **3/3 aprovados sem alterar limites**, **134/134 regressão de núcleo**, **582/582 regressão dirigida de chat + negócio**, **135/135 JavaScript**, **5/5 contratos de fonte**, requirements/lock aprovados; testes de regressão específicos adicionados em `tests/test_chat_service.py` e `tests/test_tool_retrieval.py` | Corrigidas as três falhas reproduzidas no branch comercial isolado; entrega DOCX real via TestClient e seleção semântica para outros fluxos confirmadas. Ainda não é validação de latência em hardware com modelo real, nem CI hospedado | Validar fluxos no Chrome e promover só após gates P5/P6; P4 STT acústico pendente |

| 13/11 P5 gate + rollback QA | Gate somente leitura `scripts/verificar_prontidao_p5.py`: verifica branches, Git, Pillow declarado/instalado, source/lock, Dependabot, GitHub Actions, PR e pendências de P4/backup real. Ensaio `scripts/ensaiar_reversao_p5.py --profile qa-chat-p2-008` recria backup e restauração em pasta ignorada no worktree; SQLite via backup API e SHA-256; sem dados reais | **31/31 testes P5**; primeira execução real do gate: 25 alertas Pillow abertos na branch padrão, pacote local `Pillow 12.3.0` contra exigência `>=13,<14`, Actions bloqueado por faturamento, PR rascunho, árvore principal com 170 alterações. Ensaio QA: **110 arquivos**, **7 SQLite íntegros**, **62 voláteis excluídos na repetição**, sem novos arquivos de origem no último ensaio, hashes iguais entre backup e restauração | **Gate P5 bloqueado conforme esperado.** Fonte dos requisitos corrigida no branch comercial, mas ambiente instalado ainda não. Restauração QA validada; **rollback da instalação real NÃO testado**; guia `docs/GATE_P5_SEGURANCA_E_REVERSAO_20261113.md` | Validar ambiente virtual independente e CI; P4 física com operador; autorização prévia para backup da instalação real |

## Checklist ao encerrar cada sessão

- [ ] Anotar branch e hash do último commit local/remoto.
- [ ] Anotar exatamente os arquivos modificados e o estado do Git.
- [ ] Anotar resultados de testes, caminhos dos logs e aquilo que NÃO foi validado.
- [ ] Atualizar o **Estado atual**, a tabela de evidências e a **próxima ação concreta**.
- [ ] Confirmar que nenhuma migração, merge, alteração ML/NCM ou escrita em dados reais ocorreu.
- [ ] Enviar commit/push somente dos arquivos planejados, sem `git add .`.

## Próxima ação concreta

**Próxima ação prioritária de P4:** executar o roteiro `docs/HOMOLOGACAO_VOZ_P4_MICROFONE_20261113.md` e validar captura de microfone e reconhecimento acústico local no hardware **somente com participação explícita do operador** e registros fictícios. Conferir transcrição, revisão humana, confirmação e descarte, autorização dos módulos, download e falha acústica; **não iniciar microfone em segundo plano**. A P3 agora contempla Excel de agenda, estoque, relatórios de estoque, clientes, orçamentos e fornecedores; novos relatórios de catálogo devem ter fontes explicitamente autorizadas e não afirmar pipeline comercial ou receita futura inexistente. Em paralelo, monitorar a correção dos três timeouts de chat agora aprovada nos ensaios direcionados (a última regressão dirigida de 582 testes **inclui os três testes anteriormente falhos**), repetir no CI Windows/Ubuntu quando o bloqueio de faturamento for resolvido e preservar validações de acurácia dos embeddings em testes próprios. A promoção P5 ao Celsius principal continua bloqueada até haver backup/rollback, revisão da árvore principal suja e gates de segurança, não merge amplo dos PRs.
