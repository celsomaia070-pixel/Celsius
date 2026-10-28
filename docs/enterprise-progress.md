# Progresso da evolução empresarial

Registro: 07/10/2026. Plano principal: `PLANO_EVOLUCAO_EMPRESARIAL.md`.

## E0.1/E0.2 — referência local e protocolo

Estado: concluídos no escopo de inventário, contratos e medições sintéticas sem inferência.
Avaliação de modelo real, transporte e outros equipamentos continua pendente em E3/E6/E7.

Entregas: ferramenta de inventário/testes com prazo e relatório privado, identificação dos testes
de encoder real, medição de 30 amostras para respostas rápidas, matriz de capacidades/canais e
classificação das falhas existentes. Protocolo e comandos em `enterprise-baseline.md`.

Sobreposições: preservadas mudanças anteriores em golden set, benchmark e mensagem do navegador.
Acrescentados marcadores/contagem de amostras/erro estruturado; não removidas asserções nem
restaurada cegamente a regra anterior do arquivo legado. Cópias em `.tmp/enterprise-plan/E0-20261007`.

Validação: nove testes do baseline e seis testes leves do golden set passaram. Antes da correção
do navegador, bateria com 509 aprovados e duas falhas; depois, 510 aprovados e uma falha. A falha
remanescente exige decidir o contrato de alterações no JSON de cadastros empresariais em E1.2.

## E1.1 — persistência do estoque e histórico

Estado: implementado e validado em dados sintéticos; ativação em serviços existentes pendente.

Critérios atendidos no escopo: operação grava somente o item alterado e sua movimentação;
saldo/histórico confirmados numa transação; histórico acima de 200 preservado; cache detecta
alterações em WAL; testes com dois processos e restauração de backup. Retenção/paginação em
grande escala e isolamento dos usuários pertencem aos pacotes seguintes.

Arquivos: `core/inventory.py`, `core/sqlite_store.py`, `tests/test_inventory_persistence.py` e
`scripts/benchmark_inventory_persistence.py`. Incluídos no inventário/bateria da referência.
Cópias anteriores em `.tmp/enterprise-plan/E1-20261007`; nunca alterado o estoque real na validação.

Decisões e funcionamento:

- Cada escrita consulta a versão atual do item dentro de `BEGIN IMMEDIATE`, sem recarregar
  toda a coleção; helpers SQLite mantêm WAL e durabilidade FULL.
- Cache usa revisão transacional e identidade do arquivo. Triggers contam INSERT/UPDATE/DELETE,
  incluindo SQL de outro escritor. Substituição atômica do arquivo invalida cache mesmo quando
  o número da revisão é igual. Não confiar só em tamanho/data do arquivo principal.
- Schema 3 acrescenta metadados/triggers sem remover tabelas ou registros. Importação do JSON
  tem marcador persistente; esvaziar o estoque não reimporta itens que foram excluídos.
- JSON ilegível ou registros malformados não são ignorados silenciosamente. Migração aborta;
  original permanece preservado e a escrita não é apresentada como concluída.
- Notificações saem depois da confirmação da transação. Falha ou cancelamento antes da
  confirmação desfaz saldo e movimento, invalida cache e libera recursos.
- Exclusão de item não apaga seu histórico. Registros já descartados pela versão antiga não
  são recuperados automaticamente; investigar backups em pacote específico, com acesso autorizado.

Testes: 12 novas regressões cobrem histórico, rollback, cancelamento, WAL, escritor SQL, substituição
atômica, linhas não relacionadas, dois processos, importação única, JSON inválido e backup/restore.
Bateria dirigida de estoque/operações/memória/relatórios/desktop/ferramentas/baseline:
**142 aprovados, 16,58 s**. Lint e formatação dos dez arquivos de código alterados verificados.
Depois, a regressão de importação parcial e os testes do baseline foram conferidos em uma bateria
suplementar: **21 aprovados, 4,09 s**. Esses conjuntos se sobrepõem; não somar como casos únicos.
Após acrescentar diagnóstico seguro de futuros timeouts, os **dez testes do baseline** passaram
novamente em 0,64 s. Não foi repetida a suíte ampla só para produzir um número verde.
Tipagem de `core/inventory.py` e `core/sqlite_store.py` aprovada com imports externos silenciados;
isso não comprova aprovação da tipagem do projeto inteiro.

### Medição antes/depois

Artefato: `data/enterprise_baselines/e1-stock-before-after-2026-10-07.json`.
Compara cópias de código e helpers anteriores com a implementação nova; schemas respectivos,
mesmo processo/máquina, dados sintéticos, 30 entradas por caso e 300 movimentos iniciais.
Hashes das duas versões no artefato. Nenhum LLM, interface ou transporte participa.

| Itens | Mediana antes | Mediana depois | p95 antes | p95 depois | Histórico antes/depois |
| --- | --- | --- | --- | --- | --- |
| 1.000 | 15,783 ms | 4,162 ms | 16,289 ms | 4,701 ms | 200 / 330 esperados |
| 10.000 | 102,465 ms | 3,701 ms | 112,522 ms | 4,043 ms | 200 / 330 esperados |

Em 10 mil itens, mediana cerca de 27,7 vezes menor nesse cenário de escrita. Isso não demonstra
o mesmo ganho no chat, geração do modelo ou WhatsApp. Inicialização e consultas que retornam
coleções ainda podem carregar todos os itens/movimentos; paginação/busca seletiva permanecem em E2/E7.

Reproduzir com a cópia local preservada:

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_inventory_persistence.py --before-snapshot .tmp/enterprise-plan/E1-20261007 --samples 30 --output data/enterprise_baselines/stock-comparison.json
```

### Limitações e ativação

O serviço aberto não foi reiniciado. Antes de ativar, fazer backup consistente do banco real,
interromper os escritores antigos, alinhar versões e verificar migração/restore num diretório isolado.
Uma versão antiga ainda pode regravar o histórico com a política anterior; não manter processos
antigos e novos escrevendo durante implantação. Downgrade de código não é rollback validado do banco.
Na entrega E1.1, fornecedores, backups de conversa, JSON legado e ACL ainda estavam pendentes.
Fornecedores/backups/legados foram tratados no pacote E1.2 abaixo; ACL continua em E1.3.

Suíte ampla de contratos: interrompida automaticamente no limite de **240 s**, registrada como
`timeout`/incompleta em `data/enterprise_baselines/e1-unit-after-2026-10-07.json`. Não houve aprovação
global. Essa execução não produziu resumo XML final; seus resultados parciais não foram contabilizados.
O runner agora conserva somente os últimos nomes de arquivos de teste em futuros timeouts, sem
mensagens ou conteúdo, para localizar outra espera longa. Investigar testes lentos ainda sem marca
e bloqueios de UI em pacote próprio; não repetir indefinidamente a suíte sem diagnóstico.

## E1.2 — fornecedores, backups de conversa e arquivos legados

Estado: implementado e validado com dados sintéticos em 07/10/2026; ativação real pendente.

Causas confirmadas: fornecedores usavam cache por processo e escondiam falhas de gravação;
backups versionados não eram atômicos e ordenavam `v10` antes de `v9`; cadastros aceitavam
assinaturas alteradas silenciosamente. Backup automático abrangia apenas estoque/memórias;
nomes com precisão de segundos podiam colidir e a retenção era compartilhada entre bancos.

Entregas:

- `SupplierService` mantém sua API/campos/IDs, mas grava em `suppliers.db`, usando o helper
  SQLite existente, WAL/FULL e operações incrementais. Atualização lê a linha dentro de
  `BEGIN IMMEDIATE`; não apaga/reinsere a coleção. Leituras consultam o banco atual, sem cache
  obsoleto ou objetos retornados capazes de alterar o estado persistido em memória.
- Importação única do JSON, marcador/assinatura duráveis, validação de campos e verificação
  de mudança durante importação. Falha desfaz tabelas/linhas criadas na transação; não sinaliza
  sucesso. O JSON original permanece byte a byte como cópia de recuperação. Excluir todos os
  fornecedores não reimporta os registros antigos. Cancelamento antes do commit faz rollback.
- `core/legacy_storage.py` centraliza o contrato para fornecedores/cadastros: mudança no JSON
  após migração bloqueia consulta/escrita/reabertura com mensagem de reconciliação, preservando
  ambos os arquivos. Não reimportar nem adotar assinatura nova silenciosamente. API devolve
  HTTP 409, código `legacy_storage_conflict` e explicação sem conteúdo privado.
- Mantida a compatibilidade anterior dos cadastros migrados sem assinatura: referência atual
  é preenchida e um aviso explica que mudanças anteriores não puderam ser verificadas.
  Essa compatibilidade não comprova que o legado estava intacto.
- Backups versionados e arquivo principal de conversa usam o helper JSON com flush/fsync/replace.
  Permissões são aplicadas ao temporário antes de escrever conteúdo. Falhas comuns limpam o
  temporário; processo interrompido pode deixar temporário privado, que não é tratado como backup.
- Ordenação numérica, retenção normal de cinco versões, nomes estranhos preservados e validação
  de caminhos/versões. Leitura/rotação usam lock compartilhado entre processos. `add_message`
  serializa leitura, alteração, gravação e incremento da versão, evitando perda de mensagens.
- Rotação do histórico só ocorre após gravar a conversa principal. Se essa gravação falhar,
  backups anteriores permanecem e pode existir uma versão candidata adicional; próximo save
  usa a maior versão conhecida, preservando essa evidência em vez de sobrescrevê-la.
- Backup SQLite automático agora inclui fornecedores e cadastros. A API online lê o WAL sem
  forçar checkpoint; cópia temporária recebe permissões, passa por integrity_check/fsync e só
  depois é publicada. Nomes únicos, origem aberta somente para leitura, lock por banco e retenção
  de dez backups por banco. Falha preserva os anteriores e gera aviso seguro no encerramento.

Sobreposições: preservados os guardas `acesse`, a API dos fornecedores, escopo SQL dos cadastros,
compatibilidade de assinatura ausente e mudanças anteriores de estoque/schema. Snapshot pré-E1.2
em `.tmp/enterprise-plan/E12-20261007`; sem reset, commit/push ou alteração de dados empresariais reais.

### Validação e medições

Arquivo novo: `tests/test_enterprise_persistence.py`, com **30 regressões**. Cobertura: JSON
inválido/importação parcial, importação única, falha SQL, cancelamento, instâncias em WAL,
dois processos de fornecedores, divergência dos legados, rotação após versão 9, falhas de
fsync/replace, interrupção de processo antes do replace, permissões antes do conteúdo,
falha da conversa principal, dois processos de mensagens, backup corrompido e travessia de caminhos.
Restauração em diretório isolado comprovou IDs/campos, mensagens/títulos e vínculo de cadastro
empresarial com fornecedor; banco restaurado passou em integrity_check. Isso usa arquivos reais
sintéticos; não é apenas um mock de criação de artefato nem acesso ao banco do usuário.

- Antes: quatro grupos existentes, **139 aprovados e uma falha**, 7,46 s. Falha reproduzida:
  `test_legacy_file_changed_by_old_version_does_not_replace_sqlite_records`.
- Primeira bateria após implementação: **166 aprovados**, 15,03 s.
- Após ampliar o backup automático/SQLite/API: **53 aprovados**, 16,29 s, incluindo estoque,
  fornecedores, relacionamentos e restore. Os conjuntos se sobrepõem; não somar os resultados.
- Bateria ampliada isolada: **626 aprovados, zero falhas, 107,495 s**. Artefato com metadados e
  hashes: `data/enterprise_baselines/e12-after-2026-10-07.json`. Escopo: contratos locais e mocks
  onde aplicável; não é a suíte completa nem valida WhatsApp real ou inferência.
- Depois dessa bateria, ajuste do nome da exceção para o padrão do lint e aviso de assinatura
  ausente. Regressão final de persistência/cadastros/escopo/diálogos Windows: **114 aprovados**,
  11,94 s. O artefato anterior identifica o código anterior a esses dois ajustes; não alterar
  retroativamente seus hashes. Não há mudança de contrato causada pela renomeação.
- Tipagem dos seis módulos de persistência aprovada com imports externos silenciados. Ruff e
  formatação dos dez arquivos de código da entrega verificados. Isso não aprova lint/tipagem
  globais. Avisos de depreciação de plugins de teste continuam; sem novas dependências instaladas.

Comando da referência ampliada:

```powershell
.\.venv\Scripts\python.exe scripts\enterprise_baseline.py --suite quick --measure none --timeout 180 --output data/enterprise_baselines/e12-after-2026-10-07.json
```

Tempos são da execução de testes, com conjuntos diferentes; não são medidas de aceleração do
Celsius. Nenhum modelo real foi carregado e não foi avaliada entrega em canais nesta etapa.

### Limitações e procedimento de ativação

- Serviço aberto não reiniciado e dados reais não migrados nesta rodada. Antes de ativar,
  parar os escritores antigos, guardar cópias consistentes dos bancos/JSON originais e verificar
  contagens, IDs e vínculos na cópia isolada. Não manter versão JSON antiga escrevendo junto da nova.
- Rollback de uma importação que falha é testado; downgrade após novas escritas não é seguro:
  o JSON original não recebe os novos fornecedores. Reconciliação/exportação revisada fora do chat
  é necessária antes de voltar para código antigo. Não apagar metadados para contornar o bloqueio.
- Detecção usa tamanho/data do arquivo, evitando varrer coleções privadas em cada pedido. Mudanças
  que preservem deliberadamente esses metadados podem passar despercebidas; mero toque no arquivo
  pode bloquear por cautela. Havendo conflito, comparar as duas bases com serviço parado,
  revisão humana e cópias recuperáveis, sem sobrescrever uma com a outra automaticamente.
- Backups de cada banco são consistentes individualmente; não existe uma transação global entre
  bancos ou entre o JSON principal de conversa e seu backup. Versões candidatas não equivalem à
  conclusão da operação. `save` com snapshot antigo não faz merge automático de edições; apenas
  o append de mensagens foi serializado. Controle otimista e propriedade ficam nos próximos pacotes.
- O helper de permissões mantém a política existente de avisar quando ACL não puder ser aplicada;
  não foi comprovado isolamento entre contas Windows. Persistência/histórico de outros serviços
  não foram unificados nem a retenção/exportação completa resolvida.
- Interrupção de processo foi testada; queda física de energia do SSD não foi simulada.
  Consultas completas de fornecedores ainda leem a coleção; paginação/índices e redução de esperas
  por locks, partida e I/O da UI pertencem a E2/E7. E1.2 não é evidência de melhora de latência do LLM.

## E1.3 — propriedade e permissões de acesso

Estado: concluída no escopo de código e validação sintética. A ativação nos serviços
existentes, a migração revisada dos donos antigos e os demais critérios globais de E1 são separados.

### Causas confirmadas

- O histórico avançado tinha parâmetros de usuário, mas o chat principal, downloads, jobs e eventos
  não mantinham um dono imutável em todos os caminhos. Filtrar a interface não protege a API.
- O escopo de tarefas dependia da flag de rollout; desligá-la removia a separação por conta.
- Workers do WhatsApp identificavam o dono na configuração, mas não vinculavam essa identidade
  à execução. O companion de celular podia executar como operador local em vez da conta pareada.
- Cache de contas/tokens ficava desatualizado entre processos; gravar perfil antigo podia restaurar
  direitos ou senha antigos. Notificações empresariais não filtravam a fonte pela permissão da conta.
- O store do supervisor permitia substituir um checkpoint de outro dono mediante conflito de ID.

### Entrega e sobreposições

- `core/resource_access.py`: identidade confiável por contexto, permissões de fonte/ação, dono e
  scope pessoal. Principal autenticado vem do serviço de contas; mensagem/modelo não escolhe ator.
- `core/users.py`, `web_api/auth_users.py`: concessões administrativas por módulo, atualização
  durável com locks, revogação visível a outro processo e bootstrap fechado se há cadastros ilegíveis.
  Login/perfil não restauram grants/senha antigos. Logs de cadastro não copiam email ou credencial.
- `conversations.py`, `conversation_history.py`: dono em conversa/versões, preservado em gravações,
  filtros de busca antes da paginação e guarda de históricos/compartilhamentos. Links publicados
  voluntariamente mantêm a semântica de compartilhamento. Legado sem dono permanece `local`.
- `chat_service.py`, `chat_attachments.py`, `chat_outputs.py`, `documents.py`: jobs, uploads e
  downloads vinculados ao dono; worker conserva identidade/resolver; conta/fontes são revalidadas
  durante a resposta. Dono da saída continua verificável após reabrir o store.
- `agent_tasks.py`, `agent_schedule.py`, `ai/multi_agent.py`, `web_api/agents.py`: scopes por conta,
  propriedade imutável de checkpoints, confirmação/cancelamento protegidos e agendamento sob a
  identidade atual do dono. O reservador interno não transfere propriedade nem duplica despacho.
- `module_tool_access.py`, `module_access_context.py`, `business_records.py`, `web_api/app.py`:
  permissões nas rotas, ferramentas e serviços em cache; consultas genéricas por ID não contornam
  a fonte bloqueada. `acesse` não eleva privilégios; sidebar continua independente.
- `web_api/events.py`, `proactive_notifications.py`, `web_api/notifications_api.py`: eventos
  pessoais por conta; avisos empresariais respeitam fontes permitidas; regras globais requerem
  administrador na API. A assinatura global é reservada ao encaminhador interno do celular.
- `whatsapp.py`, `web_api/mobile_bridge.py`: identidade do pareamento em comandos, controles e
  entrega; companion web preso à mesma conta, com revogação e bloqueio de reutilização por outra.
- Reaproveitados o rollout, `copy_context` dos documentos/memória, normalização, contratos do chat,
  persistência E1.1/E1.2 e confirmações já existentes. Não houve restauração de arquivos sobre mudanças
  do usuário/OpenCode, novas chamadas ao modelo, dependências ou alterações de configuração global.
  Cópias prévias de arquivos centrais estão em `.tmp/enterprise-plan/E13-20261007`; a cópia não
  abrange todos os arquivos acrescentados à inspeção. O diff do Git inclui trabalhos anteriores.
- Testes antigos de WhatsApp/retomada passaram a inspecionar como a conta dona, reproduzindo o
  contexto da API. Pedidos de módulo usam `acesse`; controles mantêm o grant original validado.

Regras, tabela de recursos, canais, política do legado e procedimento de ativação documentados em
[propriedade-e-permissoes.md](propriedade-e-permissoes.md).

### Evidência

- Primeira bateria ampliada: **775 aprovados, zero falhas, 128,65 s**, relatório
  `data/enterprise_baselines/e13-after-2026-10-07.json`. Esse relatório precede as correções finais.
- Verificações incrementais: isolamento por HTTP/WebSocket, nomes de fontes, jobs/anexos,
  revogação durante resposta, duas contas e dois processos; transporte externo/modelo simulados.
  A bateria de celular/web/ACL passou com **87 testes em 44,16 s**; a nova bateria de propriedade
  passou com **30 testes em 14,55 s**, antes de acrescentar a variação de revogação por módulo.
  Essa variação passou em **2 testes em 3,28 s**. Essas contagens se sobrepõem; não devem ser somadas.
- Ruff check e format passaram nos **27 arquivos Python** do pacote.
- Bateria final ampliada: **932 aprovados, zero falhas/erros/skips, 145,103 s**, incluindo
  **31 cenários novos de propriedade/permissões**. Relatório
  `data/enterprise_baselines/e13-validated-2026-10-07.json`.
  Antes deste pacote, E1.2 registrava 626 testes em 107,495 s; a bateria foi ampliada, então
  esses tempos não comparam desempenho do produto. O relatório intermediário
  `e13-final-2026-10-07.json` tinha 897 testes e precede as correções adicionais do companion.

Comando repetível da bateria final:

```powershell
.\.venv\Scripts\python.exe scripts\enterprise_baseline.py --suite quick --measure none --timeout 240 --output data/enterprise_baselines/e13-validated-2026-10-07.json
```

Fixtures usam arquivos/SQLite reais em diretórios temporários, HTTP/WebSocket local e processos
Windows separados. Servidor do companion, RPC WhatsApp e respostas de modelo são simulados.
Não foram feitos envios reais, migração em base real, inferência, teste de GPU ou certificação
multiempresa. Tempo de execução da suíte não é latência do Celsius. A suíte completa não foi
declarada aprovada; a execução unitária integral anterior excedeu seu prazo, conforme E0.

### Limites e primeiro pacote pendente

- Janela Windows/companion direto continuam como operador local confiável. Login dessa janela,
  mapeamento revisado dos registros antigos e restauração conjunta devem ser fechados na ativação.
  Não atribuir dados antigos à primeira conta nem reativar aprovações/agendamentos na migração.
- Concessões omitidas herdam o papel existente; configurar os grants mínimos do piloto antes de
  várias contas. Fontes empresariais são compartilhadas numa instalação monoempresa; bibliotecas
  e memórias não se tornam bancos pessoais. Isolamento de empresas e de contas Windows é futuro.
- Os alertas empresariais têm estado de leitura compartilhado. Mudanças empresariais de uma conta
  não são difundidas automaticamente às outras, salvo avisos explicitamente identificados pela
  fonte; atualizações de telas de equipe ainda exigem refresh. Não ampliar eventos pessoais.
- Revogação é revalidada em checkpoints/callbacks; não apaga texto entregue anteriormente nem
  certifica preempção imediata de inferência nativa sem callbacks. Retenção/exportação, auditoria
  de todos os caminhos diretos e recuperação global entre bancos continuam pendentes de E1.
- Serviços existentes não foram reiniciados. Sem commit/push, exclusão de dados reais ou efeitos
  externos. Pareamentos e configuração do modelo foram preservados.

Próximo pacote: **E1.4 — migração controlada de propriedade e fechamento de E1**: preparar um
migrador revisável com backup/restauração, conferir vínculos dos canais locais, concluir lacunas
de rastreabilidade/retenção e só então ativar a versão validada. Responsividade/fila/modelo seguem
em E2/E3 após os pré-requisitos das fontes afetadas; não prometer redução de latência pela ACL.

Ao retomar: ler AGENTS.md, plano, este registro e propriedade-e-permissoes.md; conferir alterações
atuais e relatório final, avançar do primeiro pacote pendente e registrar nova evidência.

## E1.4 — preparação de migração e recuperação controlada

Estado: ferramenta administrativa e regressões implementadas; **E1 não encerrada em produção**.
Decisão humana registrada: “Manter no operador local por enquanto”. Não escolher primeira conta,
reassociar automaticamente scopes ou transferir biblioteca/memórias para uma conta pessoal.

### Alterações deste pacote

- `core/enterprise_migration.py` e `scripts/enterprise_migration.py`: simulação de metadados,
  preparação em pasta nova, verificação e recuperação conjunta em outro diretório novo.
  Fontes de dados e arquivos configurados fora de `data/`, inclusive `.env`, têm mapa explícito.
  Caches de modelos e baselines são excluídos, com decisão visível no manifesto. Não apagar originais.
- `core/sqlite_store.py`: cópia SQLite exata pela API de backup (inclui WAL), integridade, prazo,
  leitura sem criar WAL quando não existe e suporte explícito a extensão `.sqlite3` nas transações.
  O comportamento padrão `.json` → `.db` dos serviços existentes foi preservado.
- Candidato: legado local em conversas/versões/saídas; fontes empresariais JSON preparadas antes
  do acesso seletivo; memórias conservam origem/conversa. Checkpoints não terminados encerrados,
  aprovações expiradas, schedules/canal suspensos, tokens invalidados. Resultados terminados,
  entregas já enviadas, credenciais de pareamento e backups históricos conservados.
- WhatsApp: vínculo incompatível com o dono é removido apenas da configuração do candidato;
  o canal cria conversa própria após reativação. Histórico local não é transferido. Vínculo que
  já pertence ao dono é mantido. Relatório conta scopes/donos/versões que ainda exigem revisão.
- `core/audit_log.py`, `core/store_audit.py`, `core/module_tool_access.py`, `business_records.py`,
  `users.py`: metadados das gravações diretas e alterações de contas, lock entre processos, `fsync`,
  identificador de evento/recurso e hash do registro retornado quando disponível. Argumentos/erros
  textuais de ferramentas omitidos; logs de exclusão de contas não copiam email.
- Política por classe e protocolo em [migracao-e-retencao.md](migracao-e-retencao.md), incluindo
  limites do conjunto, caminhos absolutos, rotação ainda não implementada e recuperação sem replay.

Sobreposições: mantidos ACL/`acesse`, transações e proteção de legado de E1.1–E1.3. Alterações
anteriores suas/OpenCode não foram revertidas. Cópias antes das edições estão em
`.tmp/enterprise-plan/E14-20261007`; o diff do Git ainda reúne trabalhos de etapas anteriores.
Contra essas cópias, edições nos serviços existentes foram pequenas: SQLite +54/-3 linhas,
auditoria +43/-7, guarda de serviços +18/-1, cadastros +6/-2, contas +25/-1 e baseline +6/-0.
Novos migrador, testes e documentação são arquivos separados; não foi refeita a arquitetura.

### Evidência e medições

- Primeiros testes de migração: 18 aprovados em 42,68 s, depois 26 aprovados em 50,88 s.
  Inicialmente os testes reproduziram criação de sidecars por leituras SQLite e uma chamada de
  teste sem argumento `default`; corrigidos. Esses resultados precedem as ampliações finais.
- Bateria ampliada: **961 aprovados, zero falhas/erros/skips, 263,282 s**;
  `data/enterprise_baselines/e14-validated-2026-10-07.json`. Incluiu 29 cenários E1.4.
- Nova bateria após cache/canais/vínculos: **964 aprovados, zero falhas/erros/skips, 245,246 s**;
  `data/enterprise_baselines/e14-final-2026-10-07.json`. Incluiu 32 cenários E1.4 e precede
  apenas a exigência final de ACL privada antes de copiar, validada separadamente abaixo.
- Verificação final após exigir ACL privada: **118 aprovados, zero falhas/erros/skips, 73,358 s**,
  com **33 cenários de migração** e regressões de SQLite, caminhos, políticas de ferramenta e contas.
  `data/enterprise_baselines/e14-privacy-2026-10-07.json` registra fontes finais e lista exata dos
  cinco arquivos testados. Runner preservado em `.tmp/enterprise-plan/E14-20261007/validate_final.py`.
  Esse resultado se sobrepõe aos 964 anteriores; não somar contagens. Exigência de privacidade
  acrescenta recusa antes da cópia e seu teste, sem alterar a lógica dos demais módulos/canais.
- Ruff check/format nos dez arquivos Python do pacote passou.
- Simulação de metadados na base real passou: 38.399 arquivos, 28.132.312 bytes no conjunto
  selecionado; 10 itens/20 movimentos, 8 cadastros, 4 memórias, 110 tarefas, 37 entradas e 32
  entregas WhatsApp. Contagens lidas enquanto serviços podem estar ativos: não são um snapshot
  conjunto nem teste funcional de transporte/inferência. Sem leitura de conteúdo na simulação.
  A tentativa inicial recusou links do cache Hugging Face/Whisper; os recursos derivados foram
  excluídos explicitamente, sem enfraquecer a proteção dos documentos/dados empresariais.

Comando da bateria ampliada:

```powershell
.\.venv\Scripts\python.exe scripts\enterprise_baseline.py --suite quick --measure none --timeout 420 --output data/enterprise_baselines/e14-final-2026-10-07.json
```

Testes usam arquivos e bancos reais temporários: saldos, conteúdo/hash das linhas, recuperação
conjunta, corrupção, mudança concorrente da origem, falha/interrupção, prazo de backup, dono local,
duas contas e dois processos de auditoria. O teste de link empresarial simula o indicador de link;
a recusa de symlink de cache foi observada na instalação real. As fixtures de binários deste
migrador verificam preservação de bytes, não layout Word/PDF. A bateria de documentos existente
permanece incluída. Mocks nos cenários de modelo/canais continuam identificados no baseline.
Não foram medidos modelo real, GPU, latência de respostas, envio real ou migração da base real.
Os tempos das suítes não medem responsividade e não devem ser somados/comparados como benchmark.
A suíte completa não foi executada nem declarada aprovada nesta etapa.

### Primeiro item pendente / retomada

1. Revisar o mapa real em janela de manutenção; encerrar todos os escritores antes de `prepare`.
   Não declarar `--writers-stopped` enquanto desktop/web/companion/WhatsApp estiverem ativos.
2. Gerar conjunto real novo e demonstrar recuperação numa pasta nova; verificar contagens,
   saldos, origens, documentos e vínculos. Resolver `requires_review`, contas/concessões e caminhos
   absolutos de runtime sem transferir o legado local. Validar login/`acesse`/downloads/canais.
3. Ativar somente após revisão desse resultado concreto; reabilitar canais/schedules separadamente,
   sem reaproveitar aprovação antiga ou reenviar operação de estoque. Registrar aceite real.
4. Antes de prometer rastreabilidade completa, fechar auditoria e transação na mesma unidade,
   versões de domínio nas operações sem registro retornado e rotação/exportação operacional.
   A falha de auditoria hoje é sinalizada no log, sem desfazer/repetir efeito já confirmado.

Janela e companion direto continuam como operador local por decisão deste piloto; não são login
multiusuário do Windows. Dados empresariais são compartilhados numa instalação; multiempresa,
proteção contra administrador do SO e leitura individual de alertas permanecem fora desse aceite.
Não houve reinício, commit/push, exclusão de dados reais, envio externo ou mudança de modelo/env.

Ao retomar: ler AGENTS.md, este registro e `migracao-e-retencao.md`; conferir o working tree,
fontes e evidência. Avançar do primeiro item acima; não repetir os pacotes antigos nem declarar
E1 encerrada apenas porque a preparação passou em fixtures.

## E1.4 — fechamento transacional (continuação em 07/10/2026)

O aceite de destino do legado já foi dado pelo usuário: **manter no operador `local`**.
Isso não equivale a aceite de funcionamento de todos os canais nem à troca da instalação ativa.
Estado: diário transacional implementado; validação e cópia real registradas abaixo.

Lacuna confirmada: os serviços salvavam o dado e só depois acrescentavam o evento JSONL.
Implementado `core/transaction_audit.py`: contexto confiável de origem/ator e diário SQLite
no mesmo commit, incluindo operações sem objeto retornado. Falha/cancelamento/revogação antes
do commit desfaz dados e evento. Revisão monotônica por banco, sem argumentos/conteúdo.
Commits antecipados via helper recebem diário; escapes por scripts/SQL/release/autocommit
são recusados nos caminhos auditados. Cadastros/agenda/relatórios derivam a origem autorizada;
gerar relatório de estoque continua exigindo só a liberação da fonte, sem novo `acesse relatórios`.
Memórias recarregam o estado persistido após rollback, evitando cache de alteração que falhou.

Contas: `_audit` acompanha a gravação JSON atômica, sem exposição na API pública; exclusão mantém
apenas ID, marcador e eventos. Perfil antigo não revive conta removida nem restaura senha/permissões.
`auth_version` revoga sessões na mesma gravação da senha/desativação, mesmo se a limpeza de tokens
falhar. A projeção JSONL continua auxiliar e não provoca replay de efeito confirmado.
CLI `scripts/enterprise_audit.py` exporta páginas privadas com hash/revisão, sem purgar histórico.
Também permite rotação administrativa da projeção: arquivo histórico privado confirmado antes
do arquivo vazio, mesmo lock dos gravadores, sem sobrescrever histórico nem aceitar dado empresarial
como origem. Falha pode deixar duplicação verificável, não perda; diário transacional não é purgado.
SQL externo, conversas, documentos e canais não são abrangidos automaticamente pelo novo diário;
não se promete versão histórica reconstruível de cada linha, auditoria universal ou proteção do SO.

Sobreposições preservadas: cópias anteriores às edições em
`.tmp/enterprise-plan/E14-audit-20261007`. Comparação contra esse snapshot, não contra Git HEAD:
SQLite +85/-2, guarda de módulo +3/-1, cadastros +21/-3, contas +69/-30, memórias +23/-17,
migrador +8/-3 e baseline +6/-0, antes da guarda final adicional de autocommit/savepoint.
Não foram revertidas edições do usuário/OpenCode. Alteração no migrador limita processos de ACL:
cópia nova herda a pasta privada; recusa antes de copiar se essa proteção falhar. Contas excluídas
deixam de contar como proprietários válidos na revisão do candidato.

Validações iniciais: 45 testes de SQLite/contas/cadastros/fornecedores passaram em 11,29 s.
Primeira bateria nova identificou uma regressão no início da transação do estoque e um nome de
método incorreto no teste; corrigidos. Na sequência, 173 regressões passaram em 34,97 s.
Testes diretos iniciais de estoque podem acrescentar metadados sintéticos à projeção `audit.log`
da configuração padrão; esse log foi preservado. A bateria final usa o ambiente isolado do baseline.

Bateria ampliada anterior à guarda final de savepoint/autocommit: **1.017 aprovados, zero
falhas/erros/skips, 223,678 s**, `data/enterprise_baselines/e14-transaction-audit-2026-10-07.json`.
Hashes das fontes conferidos e iguais após essa bateria. Esses tempos são execução de testes,
não latência do produto. SQLite, processos Windows, falhas e arquivos são reais temporários;
LLM/embeddings/transporte são mocks. Sem medição de inferência/GPU nem envio real ao WhatsApp.
Não somar às baterias anteriores nem apresentar a suíte quick como suíte completa.

Validação final e recuperação real: em andamento nesta continuação. Comandos concretos:

```powershell
.\.venv\Scripts\python.exe scripts/enterprise_baseline.py --suite quick --measure none --timeout 420 --output data/enterprise_baselines/e14-transaction-final-2026-10-07.json
.\.venv\Scripts\python.exe scripts/enterprise_migration.py prepare --writers-stopped --bundle .tmp/enterprise-plan/E14-real-20261007-audit/bundle
```

Validação após guardas de autocommit/savepoint: **1.020 aprovados, zero falhas/erros/skips, 265,536 s**;
`data/enterprise_baselines/e14-transaction-final-2026-10-07.json`. Inclui 28 cenários do novo
diário, 34 de migração e regressões de memórias, contas, acesso, documentos e canais da suíte quick.
Hashes das fontes conferidos e iguais após essa bateria; precede apenas a rotação manual da projeção.
Variação de tempo inclui concorrência
com a cópia administrativa e não representa desempenho do modelo. Ruff check/format dos 11
arquivos Python do pacote passou; `git diff --check` nos arquivos alterados passou.

A cópia real encontrou **38.399 arquivos** no conjunto selecionado. A herança de ACL do novo
backup foi conferida em um arquivo copiado: uma única regra herdada, Allow/FullControl; identidade
não foi impressa. A conferência integral do bundle e a restauração ainda precisam terminar.

Antes da cópia: nenhuma aplicação Celsius encontrada na lista de processos e nenhuma escuta nas
portas 8790/8791/8765. Só testes isolados e ferramentas desta continuação estavam em execução.
Não parar processos do usuário. `prepare` compara origem antes/depois e falha se houver mudança.
Nenhum banco empresarial real é atualizado pelo preparo: backup/candidato ficam fora de `data`.
Depois de `prepared`, verificar o bundle e restaurar em pasta nova; registrar resultado, contagens
e `requires_review`. Se o comando ainda estiver em execução ao retomar, conferir seu processo/
manifesto antes de repetir: destinos existentes não são sobrescritos.

Primeiro pendente após a evidência desta continuação: revisar os vínculos reais sinalizados,
caminhos absolutos e permissões; validar login/`acesse`/downloads/canais sem replay; registrar
aceite funcional de produção. Antes do piloto prolongado, definir rotação/retenção dos logs
históricos (o diário transacional não é purgado). Todos os leitores de contas precisam usar a
mesma versão antes de novas gravações `_audit`. Não houve commit/push nem mudança de modelo/env.

## E1.4 — recuperação real e fechamento da auditoria em 08/10/2026

Este registro atualiza os itens que estavam em andamento acima. O legado permanece no
operador `local`, conforme aceite já recebido; donos existentes de contas são conservados.
Estado: preparo/restauração real concluídos; validação final da auditoria registrada abaixo.
**E1 ainda não tem aceite funcional na instalação ativa.**

Falha adicional confirmada: um SQL COMMIT compilado enquanto a conexão não tinha origem
auditada podia ser reutilizado depois, sem nova consulta ao authorizer do SQLite. O teste
`test_binding_audit_invalidates_previously_allowed_commit_statement` falhou antes da correção
(`DID NOT RAISE`, 3,09 s). `set_audit_operation` agora reinstala o authorizer e invalida os
statements preparados. O mesmo teste passou depois: **1 aprovado, 5,93 s**. Essa mudança
mantém as transações e evita uma confirmação sem o diário; não envolve modelo ou rede.

Validações intermediárias preservadas: após rotação privada, **1.024 aprovados, zero
falhas/erros/skips, 211,933 s**, `data/enterprise_baselines/e14-audit-complete-2026-10-07.json`.
Após eliminar uma validação de caminho duplicada por arquivo no migrador: **118 aprovados,
zero falhas/erros/skips, 67,795 s**, `e14-audit-paths-final-2026-10-07.json`.
Ambas precedem a correção do cache de statements; não somar contagens sobrepostas nem
interpretar tempos das suítes como rapidez de inferência.

Validação final após corrigir o cache de statements: **1.025 aprovados, zero falhas/erros/skips,
252,378 s**, `data/enterprise_baselines/e14-audit-final-2026-10-08.json`. Hashes das fontes do
relatório conferidos e iguais ao código final. Comando: `scripts/enterprise_baseline.py --suite
quick --measure none --timeout 420 --output data/enterprise_baselines/e14-audit-final-2026-10-08.json`,
executado com o Python da `.venv`. Inclui 33 cenários de auditoria, 34 de migração e regressões
de memórias, contas, políticas/acesso, documentos e canais. SQLite/arquivos/processos são reais
temporários; modelo/embeddings/transporte são mocks. Ruff check/format nos 12 arquivos Python
do pacote e `git diff --check` passaram. A suíte completa não foi executada nesta continuação;
não apresentar a suíte quick como validação de inferência, GPU, entrega WhatsApp ou produção.

### Preparo e recuperação real

- Conjunto: `.tmp/enterprise-plan/E14-real-20261007-audit/bundle`; estado `prepared`,
  política `legacy_stays_local`, ativação `manual_review_required`. `prepare` conferiu as
  origens antes/depois e verificou o conjunto integralmente, sem trocar a instalação ativa.
- Catálogos: 38.399 arquivos de origem, 38.397 no backup, 38.398 no candidato. Os dois WALs
  foram incorporados pelo backup SQLite; o candidato acrescentou metadado de uma saída antiga.
  A diferença de contagem não significa perda de dados. Caches/modelos estão fora do conjunto;
  suas pastas originais continuam preservadas.
- Recuperação em pasta nova: `.tmp/enterprise-plan/E14-real-20261007-audit/recovered`.
  O restaurador publicou `recovery.json` com `state=verified` somente após comparar todos os
  arquivos e hashes lógicos SQLite. É recuperação do backup original, não do candidato.
  `activation=forbidden` é marcador administrativo; não impede sozinho que alguém abra a
  aplicação nessa pasta. Ela contém operações originais e não deve ser usada como runtime.
- Verificação independente: conjunto de nomes corresponde ao manifesto (excluindo locks/
  sidecars transitórios); integridade, hashes lógicos e contagens dos **10 bancos**, hashes dos
  **57 documentos** e **2 arquivos de contas** correspondem. O runner de leitura fica em
  `.tmp/enterprise-plan/E14-audit-20261007/verify_real_recovery.py`.
- Evidência privada: `data/enterprise_baselines/e14-real-recovery-2026-10-08.json`. Contém
  contagens e decisões, sem documentos, credenciais ou texto de conversas. Estoque recuperado:
  10 itens/20 movimentos; cadastros: 8; memórias: 4; vetores: 66.
- Revisão do candidato: 2 conversas, zero donos órfãos, zero versões com dono divergente,
  zero scopes de schedules pendentes. Há **111 checkpoints** com scope de conversa ausente
  (110 tarefas e 1 execução): 72 completed, 19 failed, 20 cancelled; todos com autorização
  encerrada. São 89 scopes legados simples e 22 qualificados. Preservar como história sem
  reatribuir à conversa atual, transferir dono, apagar ou retomar. Status histórico completed
  não prova entrega verificada de arquivo/tarefa. `requires_review` permanece verdadeiro no
  manifesto; não foi falsificado para permitir ativação.
- No candidato, schedules/canal ficam desativados, aprovações antigas expiradas e operações
  pendentes encerradas. Vínculo incompatível do WhatsApp foi removido da configuração do
  candidato; chaves de pareamento conservadas. Nenhuma mensagem externa foi enviada.

### Primeiro item pendente / retomada

1. Revisar o mapa de runtime e suas raízes: estoque e memória configurados fora de `data/`
   também pertencem ao conjunto. Não ativar apenas a subpasta de dados nem substituir caminhos
   históricos globalmente. Verificar login/permissões, `acesse` e downloads por dono esperado.
2. Antes de qualquer troca, parar escritores e comparar novamente as origens. O snapshot foi
   preparado em 07/10; uso posterior pode torná-lo desatualizado. Se houver divergência,
   preparar outro conjunto novo e verificar sua recuperação; não sobrescrever este histórico.
3. Validar janela/web/celular e canais com todos os leitores atualizados, sem replay de ações,
   agendamentos, aprovações ou entregas antigas. Registrar o aceite funcional separadamente.
4. Definir periodicidade/retenção das projeções antes de piloto prolongado. Rotação manual e
   exportação privada já existem; nenhuma expiração automática do diário foi introduzida.

Alterações do usuário/OpenCode preservadas, sem commit/push ou atualização de dependências,
modelo e configuração global. Sem medição nova do LLM/GPU ou transporte real do WhatsApp.

## E1.4 — revisão de runtime e contratos após migração em 08/10/2026

Avanço no primeiro pendente: mapa das raízes, atualização do snapshot e validação do fluxo
de acesso/download após preparar a migração. **Ainda não é aceite da instalação ativa.**
Nenhum serviço existente foi reiniciado nem banco real substituído.

Implementado `core/enterprise_preflight.py` e ação `review` na ferramenta administrativa:
verifica integralmente o bundle, compara as raízes configuradas e mapeia arquivos do candidato,
incluindo estoque/memórias externos. `.env`, perfis e preferências não são reaproveitados
automaticamente. `--check-sources --writers-stopped` compara o catálogo completo da origem
com hashes/metadados e conteúdo lógico SQLite; divergência sinaliza `needs_review`, sem ativar.
Sem essas flags, atualização fica `not_checked`. Destino do relatório precisa ser novo/privado;
terminal imprime somente estado/contagens. `production_ready` permanece falso mesmo com
integridade/raízes conferidas: login, interface/canais e aceite do ambiente ativo são outra etapa.
Revisão não bloqueia escritores nem garante atualização depois do instante da conferência.
É comando administrativo offline; não acrescenta varreduras/modelos ao caminho do chat.

Preservação: snapshot dos arquivos sobrepostos antes das edições em
`.tmp/enterprise-plan/E14-preflight-20261008`. Nenhuma alteração sua/OpenCode foi revertida;
produção alterada somente na ferramenta administrativa e no inventário de fontes do baseline.

### Validação incremental

- 13 cenários novos: mapa externo/interno, recusa sem parada de escritores, mudança de raízes,
  corrupção, atualização/conteúdo SQLite, arquivo acrescentado/removido, CLI sem sobrescrita
  e fluxo HTTP autenticado após migração. Total do arquivo de migração: 47 testes.
- Primeira execução nova: 9 aprovados/2 falhas em 25,09 s; as falhas eram fixtures usando
  banco ainda não criado na origem e rota de escrita inexistente (405). Corrigidos os testes
  para alterar o banco real de tarefas da fixture e usar `/api/v1/inventory`; não foi
  enfraquecida a autorização nem alterada uma rota de produção para fazer o teste passar.
- Fluxo integrado: candidato sintético copiado para outro runtime privado; login pela API,
  conta com leitura do estoque, sidebar neutra, `acesse estoque` → PDF real extraído/baixado,
  bloqueio de fornecedor, escrita negada (403), download de outra conta negado (404), próximo
  turno sem herdar acesso, revogação aplicada. Original e bundle permanecem íntegros.
  Modelo e embeddings não são chamados. Contas/senhas são sintéticas; nenhum dado de acesso
  real é usado. Aplicação ASGI real em TestClient, sem servidor TCP ou transporte no telefone.
- 11 cenários iniciais passaram em 26,65 s; os dois testes administrativos adicionais
  passaram em 9,91 s. Resultados sobrepostos, não somar contagens.
- Bateria ampliada: **1.036 aprovados, zero falhas/erros/skips, 302,927 s**;
  `data/enterprise_baselines/e14-preflight-final-2026-10-08.json`, timeout 600 s.
  A coleta precedeu os dois testes adicionais de CLI; hashes de produção iguais ao código
  final, somente `tests/test_enterprise_migration.py` mudou depois dessa coleta.
- Verificação final de todo o arquivo de migração: **47 aprovados, zero falhas/erros/skips,
  93,352 s**; `data/enterprise_baselines/e14-runtime-contracts-final-2026-10-08.json`.
  Hashes de todas as fontes conferidos e iguais ao código final. Runner isolado preservado
  em `.tmp/enterprise-plan/E14-preflight-20261008/validate_preflight.py`.
- Ruff check/format nos quatro arquivos Python do pacote e `git diff --check` passaram.
  Não houve medição de modelo/GPU, transporte real de WhatsApp/celular ou suíte completa.
  Tempos acima medem testes, não a responsividade do produto nem o prazo administrativo.

### Revisão na configuração real

Antes da revisão: nenhuma aplicação Python/Celsius ativa ou escuta nas portas 8790/8791/8765;
os processos posteriores eram desta revisão e de testes isolados. A configuração local lida
sem inicializar serviços tem `explicit_module_access=true`; estoque/memórias estão fora de `data`.
Comando de revisão real (resultado registrado depois de concluir a comparação):

```powershell
.\.venv\Scripts\python.exe scripts\enterprise_migration.py review --bundle .tmp/enterprise-plan/E14-real-20261007-audit/bundle --check-sources --writers-stopped --output data/enterprise_baselines/e14-runtime-review-2026-10-08.json
```

Primeiro pendente após esta conferência: executar o aceite de login/concessões, `acesse`, downloads
e interfaces/canais na instalação ativa, sem reativar operações antigas. Caso a origem divirja,
preparar outro conjunto novo antes de trocar dados. A revisão não substitui o teste das contas e
aparelhos reais. Papel viewer continua com as restrições existentes; o piloto sintético validou
uma conta user com concessões de módulos, sem mudar papéis. Definir periodicidade/retenção antes
do piloto prolongado. Sem commit/push, mensagens externas, instalação de dependências ou alteração
de modelo/env. Não declarar E1 fechada só por esses contratos estarem aprovados.

Resultado real concluído: integridade do backup/candidato verificada e **todas as sete raízes
configuradas correspondem ao manifesto**. Estoque e memórias externos têm JSON e banco no
candidato; preferências/perfil estão em `data`; legado de chats externo não existia na origem
e não foi inventado na cópia. A conferência administrativa levou aproximadamente **13 min
40 s** de relógio (processo iniciado às 05:16:50 UTC, relatório às 05:30:30 UTC), incluindo
verificação integral de cerca de 38 mil arquivos e concorrência com testes. Não é benchmark
de chat, tempo exclusivo de hash ou medição de inferência. Registrar melhoria futura de
progresso/prazo e custo dessa ferramenta; não enfraquecer checks ou excluir chaves para acelerá-la.

**Origem divergente: dois arquivos alterados**, zero acrescentados/removidos. São
`data/whatsapp/connection.json` e `data/whatsapp/status.json`; hashes/tamanhos/mtime mudaram.
Metadados de modificação atuais: **08/10/2026 03:01:54 UTC**, anteriores a esta continuação.
Nenhum conteúdo, telefone, credencial ou identidade foi impresso. Não foi identificado o ator
da alteração; não atribuir ao usuário, OpenCode ou um teste sem evidência. Todos os demais
arquivos do catálogo correspondiam ao snapshot no instante da revisão. Não restaurar por cima
dessas mudanças. O comando retornou exit code 1, `state=needs_review`, `production_ready=false`,
como esperado para snapshot desatualizado. Configuração e sessão originais foram preservadas.
Após a revisão, não havia Python/Celsius ativo; três processos Node existentes não correspondiam
à ponte identificada do Celsius e não foram encerrados.

Evidências privadas: `data/enterprise_baselines/e14-runtime-review-2026-10-08.json` e
`e14-runtime-drift-2026-10-08.json`. Classificação usa apenas metadados/fingerprints; não é nova
verificação integral após o instante da revisão. O primeiro diagnóstico percorreu os caminhos
do WhatsApp por usar um prefixo de sessão diferente; o resultado foi agregado sem expor nomes
de chaves. A segunda leitura excluiu arquivos de sessão do WhatsApp e apresentou somente
metadados; hashes dos demais arquivos foram lidos sem apresentar seu conteúdo.

**Primeiro item pendente atualizado:** com escritores encerrados, preparar e verificar um
**novo conjunto** que inclua a configuração atual do WhatsApp; conservar este bundle e a
recuperação como históricos. Demonstrar recuperação do novo conjunto e repetir `review`,
sem trocar a instalação ativa nem reativar canal/aprovações/entregas antigas. Depois executar
o aceite nas interfaces/contas reais. A revisão, os contratos após migração e seus regressivos
estão entregues; E1 permanece sem aceite funcional de produção. Não repetir E1.1–E1.3.

## E1.4 — atualização do snapshot real (continuação em 08/10/2026)

Iniciada preparação de **novo conjunto** em
`.tmp/enterprise-plan/E14-real-20261008-refresh/bundle`, preservando o conjunto anterior e
suas evidências. Nenhum processo Python/Celsius/ponte identificado nem escuta nas portas
8790/8791/8765 antes da preparação. Processos Node de outros programas conservados.
Antes de iniciar a cópia, fontes de código iguais aos hashes da última validação final
(47 testes). Depois foi implementada a melhoria limitada de recuperação descrita abaixo;
não foram repetidos benchmarks de modelo sem mudança relevante no pipeline.

Comando em andamento ao abrir este registro:

```powershell
.\.venv\Scripts\python.exe scripts\enterprise_migration.py prepare --writers-stopped --bundle .tmp/enterprise-plan/E14-real-20261008-refresh/bundle
```

Ao retomar, conferir o manifesto e se o comando terminou; não repetir `prepare` no mesmo
destino. Depois de conclusão bem-sucedida, demonstrar `restore` em pasta nova
`.tmp/enterprise-plan/E14-real-20261008-refresh/recovered` e executar `review` com comparação
das origens/raízes. O helper `.tmp/enterprise-plan/E14-refresh-20261008/status.py` apresenta
somente contagens; não certifica integridade nem o término do processo por si só.
As cópias antes destas edições de documentação ficam no mesmo diretório do helper.
Backup/candidato novos permanecem separados da instalação; nenhum canal, agendamento,
aprovação ou entrega antiga será reativado por essa preparação.

Preparação concluída com exit code 0 às ~05:57 UTC, iniciada às ~05:40 UTC
(aproximadamente 18 minutos de relógio, com concorrência dos testes em parte do período).
38.399 entradas originais, 38.397 no backup e 38.398 no candidato; os dois WAL foram
integrados às cópias SQLite e o candidato acrescentou o sidecar de saída previsto.
A rotina confirmou origens inalteradas durante o preparo e verificou integralmente as
duas partes. O processo de preparo iniciou com a implementação anterior ao ajuste de
recuperação; o comportamento de preparo/verificação padrão foi preservado e passou nos
55 testes do código atual. O novo ajuste só é usado explicitamente na recuperação.

Recuperação e revisão iniciadas às **05:57:43 UTC**:

```powershell
.\.venv\Scripts\python.exe scripts/enterprise_migration.py restore --bundle .tmp/enterprise-plan/E14-real-20261008-refresh/bundle --destination .tmp/enterprise-plan/E14-real-20261008-refresh/recovered --backup-only-recovery
.\.venv\Scripts\python.exe scripts/enterprise_migration.py review --bundle .tmp/enterprise-plan/E14-real-20261008-refresh/bundle --check-sources --writers-stopped --output data/enterprise_baselines/e14-runtime-review-refresh-2026-10-08.json
```

Na inicialização dessas operações, nenhum processo Python/Celsius/ponte identificado ou
escuta nas portas previstas. Os processos administrativos compartilham apenas leitura do
bundle; a recuperação grava somente seu destino novo e a revisão somente o relatório privado.
Conferir ambos os exit codes antes de certificar término; não repetir em destinos existentes.

### Recuperação independente do candidato

Limitação confirmada na revisão: `restore_backup` sempre verificava o candidato e o backup;
um candidato corrompido impedia recuperar originais íntegros. Adicionado argumento administrativo
explícito `backup_only=True` e CLI `restore --backup-only-recovery`. O comportamento padrão
continua verificando as duas partes. A opção valida manifesto preparado, inventário exato,
SHA-256/tamanho/tabelas/hash lógico SQLite do backup; exige destino novo, separado e privado;
compara a recuperação e registra escopo `backup_only`, com ativação proibida. Não é ferramenta
do agente e não certifica o candidato. Manifestos incompletos ou backups danificados continuam
recusados. Arquivos afetados: `core/enterprise_migration.py`, `scripts/enterprise_migration.py`,
`tests/test_enterprise_migration.py` e documentação de migração. Cópias prévias preservadas em
`.tmp/enterprise-plan/E14-refresh-20261008/before-recovery-option`.

Validação isolada final: **55 aprovados, zero falhas/erros/skips, 117,562 s**. Oito cenários novos
cobrem danos/arquivo extra/remoção no candidato, corrupção/extra/traversal no backup, limites
de destino/proteção privada e CLI com escopo explícito. Os 47 casos anteriores também passaram,
incluindo recusa padrão do candidato danificado e contratos HTTP após migração sintética.
Relatório privado: `data/enterprise_baselines/e14-recovery-contracts-2026-10-08.json`.
A suíte anterior de 47 casos levou 93,352 s: baterias diferentes, não comparação de velocidade
do produto. Ruff nos três Python alterados passou; `diff --check` desses arquivos/documentos
passou. Verificação global de diff encontrou espaços finais preexistentes em
`ui/chat/input_area.py:82` e `:281`, fora do pacote; não alterados. A bateria ampliada anterior
de 1.036 testes não foi repetida para este ajuste administrativo; suas evidências não são
testes novos. Nenhum LLM/GPU/telefone real foi medido nesta entrega.

### Revisão do conjunto atualizado — resultado real

`review` terminou com exit code 0, `state=reviewed`, todas as **sete raízes correspondentes**
e `source_freshness={state:matches, added:0, removed:0, changed:0}`. Relatório criado em
**08/10/2026 06:02:36,642 UTC**, aproximadamente **4 min 54 s** após iniciar a operação
(05:57:43 UTC). Mede o procedimento administrativo, com cache/concorrência não controlados;
não atribuir a redução frente aos ~13 min 40 s da revisão anterior a ganho de código ou de LLM.
O novo conjunto contempla as alterações de configuração/estado do WhatsApp preservadas na
origem, sem revertê-las. Evidência: `data/enterprise_baselines/e14-runtime-review-refresh-2026-10-08.json`.
A correspondência é válida no instante da revisão; revalidar se houver uso/mudança antes de ativar.
`production_ready=false`: permanece necessário aceite de login/concessões, `acesse`, downloads
e interfaces/canais ativos. Recuperação separada ainda em andamento ao registrar este resultado;
aguardar seu término e a conferência independente antes de encerrar o pacote offline.

### Fechamento do pacote offline e primeiro item pendente

Recuperação terminou com exit code 0 e `state=recovered`, **38.397 arquivos**,
`verification_scope=backup_only`, `activation=forbidden`. Fim observado às **06:07:18 UTC**:
aproximadamente **9 min 35 s** desde o início, incluindo a validação integral do backup,
cópia e comparação do destino, concorrência com a revisão e intervalo de observação.
Não é benchmark do produto nem demonstra ativação. Inventário independente da recuperação
igual ao backup; hashes/valores lógicos e contagens conferidos novamente em **10 bancos,
57 documentos e 2 arquivos de contas** (helper concluído em 4,202 s de relógio).
Documentos foram conferidos por integridade dos arquivos, sem afirmar renderização ou qualidade
de conteúdo. Os 111 checkpoints históricos continuam com autorização fechada: 72 completed,
19 failed, 20 cancelled. Esses estados antigos não certificam conclusão de objetivos.

Evidência independente privada:
`data/enterprise_baselines/e14-real-recovery-refresh-2026-10-08.json`.
Consolidado: `data/enterprise_baselines/e14-refresh-closure-2026-10-08.json`, estado
`completed_in_offline_scope`, sete raízes revistas e **47 hashes de fontes ainda iguais à
versão que passou nos 55 testes**. O consolidado referencia os relatórios de testes, recuperação
e revisão; não interpreta a revisão anterior de origem divergente como vigente. No encerramento,
nenhum processo Python/Celsius identificado ou escuta nas portas 8790/8791/8765. Não houve
troca de dados/configuração ativa, alteração de `.env`, reinício de canal, mensagens externas,
instalação, troca de modelo, commit ou push. Arquivos originais e conjuntos históricos preservados.

**Pacote concluído:** snapshot atualizado, recuperação integral e revisão offline das origens/raízes.
**E1 permanece em andamento**, com `production_ready=false`. O primeiro item pendente passa a ser
o **aceite funcional da instalação em ativação controlada**: login e concessões com contas reais,
`acesse` seletivo, downloads com dono correto e vínculos na janela/celular/WhatsApp. Preparar essa
janela a partir do mapa revisado, sem executar o aplicativo sobre a recuperação original nem
reabilitar tarefas/aprovações/agendamentos/entregas antigas. Dados legados continuam no operador
`local`, conforme aceite já dado; não perguntar novamente nem transferi-los por inferência.
Revalidar o snapshot se houver mudanças/uso da origem antes da troca. Não repetir `prepare`,
`restore` ou geração de relatórios em destinos já existentes. Modelo real, GPU e transporte real
continuam sem medição/aceite novo; não apresentar a bateria isolada como validação desses fluxos.

### E1.4 — aceite TCP/interface e modelo nativo (08/10/2026)

Retomada depois do limite, sem descartar o trabalho anterior. Ambiente privado em
`.tmp/enterprise-plan/E14-acceptance-20261008/runtime`, copiado do candidato integralmente
verificado: 38.398 arquivos, sete caminhos mapeados, SQLite comparado logicamente.
Backup, candidato, recuperação e instalação original continuam separados. Servidor real Uvicorn
em `http://localhost:8792/app`, somente loopback; celular/WhatsApp desativados nessa cópia.
Não repetir `prepare_runtime.py` em destino existente. `serve.py` reutiliza as contas sintéticas
já criadas ao reiniciar e exclui essas contas do indicador de login humano.

O usuário confirmou login; a interface foi observada autenticada com sua conta original copiada.
Os quatro casos foram operados pelo Codex no navegador real, não apresentados como pedidos
digitados pelo usuário: identidade, recusa sem `acesse`, PDF do estoque e pergunta geral no Work.
PDF baixado pelo link da interface: bytes iguais à saída registrada e dono igual ao da conversa.
Atividade do Work permaneceu recolhida. O monitor da instalação original não encontrou os
quatro casos solicitados anteriormente; não confundir esse monitor com o aceite do piloto.
HTTP simples em 8790 havia falhado porque a instalação naquele momento usava HTTPS.
Probe HTTPS validou o certificado local numa CA restrita ao cliente: saúde 200, acesso anônimo
401. O usuário tratou o aviso no navegador; nenhuma validação TLS global foi desativada.

**Falhas confirmadas e correções pequenas:**

- Permissão de escrita de relatórios era conferida apenas depois da exportação. Conta sem essa
  permissão podia deixar arquivo órfão apesar de receber recusa. `BusinessWorkflowService`
  agora verifica `reports/write` antes de consultar a fonte ou criar diretório/arquivo. O comando
  `acesse ESTOQUE` continua suficiente para selecionar a fonte; não se exige ler a coleção de
  RELATÓRIOS. A concessão da conta para criar saídas é uma regra distinta, sem nova confirmação.
- Nome de relatório usava apenas título e segundo do relógio. Dois pedidos iguais no mesmo
  segundo podiam substituir o arquivo. Acrescentado identificador único ao nome, preservando
  saídas anteriores. Teste com relógio fixo confirma dois caminhos e conteúdo anterior íntegro.
- JEV/KEV local indisponível em `127.0.0.1:8009`: cada chamada recriava o provedor, repetia
  conexão recusada e perdia cerca de dois segundos. Cliente agora conserva o provedor e aguarda
  15 s depois de uma falha antes de tentar novamente. Não guarda respostas/decisões; sucesso
  restaura chamadas normais, mudança de endpoint/modelo recria o provedor. Políticas determinísticas
  e aprovações obrigatórias continuam vigentes. Indicador de saúde padrão passa a consultar o
  provedor real, em vez de assumir disponibilidade na ausência de provedor injetado.

Fontes alteradas neste pacote: `core/workflows.py`, `core/decisions.py`,
`tests/test_module_tool_access.py`, `tests/test_decisions.py`. Cópias anteriores preservadas
em `before-permission-fix`; mudanças preexistentes do usuário/OpenCode mantidas. Nenhum modelo,
dependência, configuração global ou `.env` alterado; nenhum commit/push ou mensagem externa.
Reiniciado apenas o servidor privado para carregar as alterações verificadas.

**Validação:** 202 testes de acesso/migração/auditoria aprovados em 140,76 s; 219 de decisões,
roteamento/política/consentimento em 4,70 s; nove offline em 26,31 s; após proteger nomes de
arquivos, 109 de acesso/fluxos/relatórios em 8,99 s. Baterias se sobrepõem; não somar como casos
distintos. Oito regressões novas: quatro formatos recusados antes de qualquer saída, colisão de
nomes, espera/reconexão sem cache de decisões, saúde real e mudança de endpoint. Ruff e formatação
dos quatro arquivos passaram. Suíte completa não repetida; avisos de depreciação das dependências
de teste permanecem. XMLs privados no pacote de aceite registram as três baterias correspondentes.

Pelo TCP real, três contas sintéticas com senhas reais e serviços sem mocks confirmaram:
anônimo/senha errada recusados; identidade/capacidades com `TAREFA:` sem modelo/RAG;
recusa sem `acesse`; estoque oculto gerando PDF com os dez nomes de itens da fonte; agenda com
vírgula sem aprovação adicional; escrita e módulos proibidos recusados; revogação respeitada na
sessão existente; acesso não permanece liberado na pergunta seguinte; download/conversa/job
de outra conta retornam 404. WebSocket real entregou conclusão apenas ao dono. A primeira
bateria recusou o PDF porque a fixture não tinha `reports/write`; a bateria seguinte testou
expressamente essa recusa sem arquivo e concedeu apenas criação de saídas à fixture, mantendo
leitura de relatórios antigos proibida. Relatórios iniciais preservados, sem reinterpretá-los
como aprovados: `e14-tcp-acceptance-*.json` no diretório privado de baselines.

**Medições reais, sem mocks:** Qwen3 8B Q4_K_M, contexto 16.384, `n_gpu_layers=-1`, modelo existente.
Log nativo confirmou Vulkan/RX 7600, **37/37 camadas na GPU**, buffer de modelo 4.455,34 MiB,
KV 2.304 MiB e computação 304,75 MiB; fallback CPU falso. Não foi medida porcentagem de utilização
da GPU. Carga isolada 8,192 s; gerações diretas pequenas 1,705/1,175 s; pipeline real com escolha
de modelo fixada respondeu à aritmética em 1,466 s. Esse pipeline não mede seleção automática.
Marcadores de raciocínio aparecem na saída bruta do teste nativo que permite raciocínio, mas
não apareceram nas respostas da interface; não interpretar saída bruta como vazamento na UI.

Na interface real com seleção automática: identidade 0,243 s, recusa 0,108 s, PDF 0,559 s
(tempos salvos antes da persistência final). Pergunta pública de duas frases no Work: **14,133 s
frio**, carga 7,515 s e inferência 4,147 s; outra pergunta curta **6,198 s quente**, preparação
2.020,006 ms e inferência 3,842 s. Depois da correção de reconexão, seleção automática real
no TCP registrou preparação **2,023/2,053 ms**, respostas **3,271/2,864 s** e primeiro token
visível em aproximadamente **174 ms**. Primeiro pedido após reinício ainda levou 13,395 s,
incluindo carga 7,295 s e a primeira tentativa ao JEV parado. Consultas/prompt/histórico e
comprimento de resposta diferem; medir a redução da espera observada, não prometer ganho universal.
A espera pode voltar numa primeira tentativa após 15 s; JEV/KEV continua indisponível.

Cancelamento pelo HTTP real depois do primeiro trecho visível: **113 ms**, estado `cancelled`,
trava liberada e turno seguinte concluído. Pedidos longos demoraram 16–20 s até o primeiro trecho
visível devido ao raciocínio; isso continua uma limitação a medir. Primeira checagem de cancelamento
falhou ao ler estado de trava antigo no monitor periódico de 2 s; nova checagem aguardou atualização
e passou. Não era falha demonstrada de liberação. Primeira preparação do benchmark nativo falhou
por diretório ausente no helper e coexistência com outro modelo carregado/cópia em andamento;
repetição criou esse diretório no ambiente de teste e mediu separadamente, sem alterar produção.

Evidências privadas: `e14-native-model-acceptance-retry-2026-10-08.json`,
`e14-ui-acceptance-warm-2026-10-08.json`, `e14-live-cancellation-retry-2026-10-08.json`,
`e14-decision-retry-native-2026-10-08.json`. Não contêm credenciais/documentos/conversa completa.

Conferência final do código completo: **14 verificações TCP aprovadas**, incluindo o PDF com
nomes únicos após a última reinicialização do piloto. Consolidado privado:
`data/enterprise_baselines/e14-controlled-acceptance-2026-10-08.json`, estado
`completed_in_private_pilot_scope`. XMLs contabilizam **447 casos distintos**; mais nove offline
aprovados, totalizando 456 distintos nas baterias relevantes. Os 47 hashes anteriormente
registrados continuam iguais; os quatro arquivos deste pacote têm hashes adicionais no
consolidado. Não houve alteração concorrente desses 47 arquivos detectada na conferência.

**E1 continua em andamento; `production_ready=false`. Primeiro item pendente:** aceite físico
na janela Windows e nos canais celular/WhatsApp, incluindo resposta recebida no telefone com
vínculo da conta e download correto. O piloto não habilita esses canais. Foi perguntado ao usuário
se o WhatsApp habitual está conectado; aguardar essa informação sem enviar mensagens a contatos.
Antes de substituir/ativar dados na instalação, rever origens novamente: a revisão das 06:02 UTC
não certifica frescor depois do uso da aplicação. Legado permanece no operador `local`.
Não executar sobre a recuperação original, reproduzir tarefas históricas ou reinstalar modelos.

### E1.4 — janela Windows, PDF aceito e entrega móvel (08/10/2026)

**Estado: em andamento, piloto privado; instalação original não substituída.** O usuário
confirmou: viu o PDF e ele foi gerado corretamente. Esse aceite visual conclui o documento da
janela Windows no escopo demonstrado; não certifica transporte no telefone ou WhatsApp.

**Causas confirmadas na janela:** depois de remover `acesse estoque`, o pedido genérico
`gere um relatório em PDF` perdia sua fonte e podia selecionar Documentos. O caminho errado
carregou Qwen3-Embedding-0.6B na CPU para seleção de ferramentas: 72.307,675 ms nessa fase,
72.546,795 ms até cancelar. Trata-se de uma execução interrompida, não da duração de um relatório
concluído. Agora o roteamento conserva a fonte autorizada quando é exclusivamente Estoque e o
pedido completo é um relatório simples. Filtros, pedidos compostos, outras fontes e modos
explicitamente selecionados continuam seguindo suas regras. Não foi trocado o modelo.

Na Qt real, o mesmo pedido terminou em **815,782 ms** e depois **1.982,995 ms**, primeiro trecho
visível em 735,018/1.911,557 ms, modelo descarregado nas duas execuções. Processos e caches diferem;
não extrapolar como ganho universal. Work permaneceu com detalhes recolhidos; identidade, recusa
sem `acesse`, agenda com vírgula e interrupção foram exercitados sem aquecimento pelo `main.py`.
A janela usa o operador **LOCAL**; não demonstrou login de conta ou histórico compartilhado
automaticamente com a conta web.

Links de relatórios na Qt passaram de QTextEdit para QTextBrowser com navegação automática
desativada. Apenas o identificador exato do relatório registrado é encaminhado. Worker revalida
principal, permissão `reports/read`, pasta gerenciada, existência e extensão antes de abrir o
arquivo no aplicativo padrão, fora do trabalho pesado da thread Qt. O clique abriu o PDF real.
A inspeção automatizada do visual foi interrompida pelo Computer Use porque a URL do navegador
não pôde ser determinada com confiança; a confirmação visual posterior veio do usuário.

Arquivos do pacote anterior: `core/direct_actions.py`, `core/turn_routing.py`, `ai/react.py`,
`ui/chat/message_bubble.py`, `ui/chat/chat_view.py`, `ui/window.py`,
`workers/report_open_worker.py`; novos testes de contexto de relatório e links da Qt. Há cópias
anteriores em `before-channel-fix` no pacote privado. Mudanças do usuário/OpenCode preservadas.

**Validação anterior preservada:** 267 aprovados em 57,78 s; repetição Qt offscreen 29 em 5,82 s;
isolados Qt 115 aprovados/2 pulados em 16,63 s; canais 71 em 28,75 s; nove offline em 11,20 s.
Deduplicação dos cinco XMLs: **433 casos aprovados distintos e dois pulados**. A bateria de 267
registrou uma exceção COM Windows 0x8001010d durante processamento Qt apesar de exit 0; a repetição
offscreen separada passou. Uma tentativa mista de 188 casos foi interrompida e não tem conclusão:
não foi contada. Ruff dos arquivos tocados passou; três arquivos UI já tinham diferenças de
formatação antes das edições, não foram reformatados inteiramente. Suíte completa não repetida.

O TCP real da versão anterior passou em **12 cenários nomeados** (há subverificações), registrados
em `e14-tcp-acceptance-channels-2026-10-08.json`: PDF de uma página, 27.254 bytes, dez nomes da
fonte confirmados, turno 900,002 ms sem modelo; propriedade, revogação, permissões e WebSocket.
Isso atualiza a contagem descritiva anterior de 14 verificações sem apagar evidências.

**Causas confirmadas no companion web:** o evento de conclusão continha anexos, mas o encaminhador
publicava só texto/áudio. Além disso, respostas imediatas podiam terminar dentro de `submit` antes
de a ponte registrar o job; o encaminhador descartava a conclusão. No primeiro aceite TCP/TLS,
o PDF chegou, mas a recusa sem `acesse` expirou em 30 s por essa corrida. O relatório reprovado
`e14-mobile-tcp-delivery-2026-10-08.json` foi preservado.

Correção incremental: `core/chat_service.py` notifica a ponte da criação antes de publicar eventos
ou executar a resposta; `core/web_api/mobile_bridge.py` mantém o dono do turno e libera apenas
saídas registradas da conta e entregues nesta sessão, até 100 identificadores. Downloads revalidam
conta, arquivo, limite/extensão e caminho gerenciado. `core/mobile_access.py` publica os metadados,
exibe links com `textContent` e identificadores locais válidos e transmite os bytes sem guardar
o arquivo inteiro em memória. O endpoint exige sessão pareada; conta desativada não recebe mais
texto/áudio em cache ou arquivos. Não foram introduzidos botões de acesso aos módulos.
`core/web_api/app.py` conecta os callbacks e os anexos ao companion.

Dez regressões novas em `tests/test_mobile_delivery.py`: dono/job, metadados reais, arquivos de
outra conta ou não entregues, arquivo removido/fora da pasta, pareamento/download HTTP real,
revogação, HTML seguro, conclusão antes do retorno de submit e encaminhador real. As transcrições
e transportes WhatsApp continuam simulados nas baterias automatizadas. Primeira bateria de nove
casos teve uma falha no helper por nome inexistente em `app.state`; corrigido o teste para usar a
ponte efetivamente ligada ao servidor. Depois, 187 casos passaram em 75,28 s; após a corrida,
14 específicos passaram em 5,02 s. Bateria final e consolidação abaixo/na evidência privada.

**Aceite local TCP/TLS real após a corrida:** seis cenários passaram em fixture sintética privada,
Uvicorn e companion HTTPS reais, certificado local verificado, nenhum mock de modelo/transporte.
QR de uso único, cookie, capacidades sem modelo **232,497 ms**, PDF de uma página/25.124 bytes
com os dois nomes sintéticos conferidos **679,197 ms**, recusa sem `acesse` **157,963 ms**,
recusa de downloads estrangeiros/anônimos e revogação bloqueando cache e arquivo.
Evidência: `e14-mobile-tcp-delivery-retry-2026-10-08.json`. São tempos até consulta HTTP da conclusão,
não latência medida de Wi-Fi/telefone. TTS local Piper é um placeholder não habilitado: não foi
produzido áudio nem acessado Edge TTS. Certificado, configurações e dados eram exclusivos da
fixture; servidor temporário foi encerrado. Isso não representa teste no aparelho físico.

**Primeiro pendente:** resposta e PDF recebidos no telefone e WhatsApp real, com vínculo de conta.
A disponibilidade/pareamento do WhatsApp foi perguntada ao usuário; não inferir aprovação ou
conexão do silêncio. O companion legado iniciado diretamente pela Qt mantém o caminho LOCAL;
integração/aceite de anexos desse caminho também permanece pendente, separado do companion web
testado. Antes de substituir dados, revalidar origens e fechar a auditoria no escopo da instalação.
Legado permanece LOCAL; `production_ready=false`. Não houve commit/push, reinstalação, mudança
de modelo/.env/configuração global, reutilização de chaves WhatsApp ou envio a contatos.

**Fechamento deste pacote:** bateria final com os callbacks corrigidos: **254 aprovados em
84,01 s**, incluindo coordenador, relatórios, acesso, web, canais e nove offline. Ruff e formatação
dos seis arquivos do pacote móvel passaram. Os avisos de depreciação pytest-asyncio/Starlette
persistem. `git diff --check` global encontrou espaços anteriores em `ui/chat/input_area.py`;
não foram removidos como parte deste pacote. Suíte completa não executada.

Consolidado imutável: `data/enterprise_baselines/e14-desktop-mobile-acceptance-2026-10-08.json`.
Os XMLs dos pacotes sucessivos reúnem **526 casos distintos aprovados e dois pulados**, depois
de deduplicar; esse número não descreve uma única execução final de 526 testes. Foram registrados
63 hashes atuais; entre 51 fontes da referência anterior, 48 permanecem iguais e três mudanças
correspondem ao pacote móvel (`chat_service`, `mobile_bridge`, `web_api/app`). Isso não audita
arquivos fora do conjunto comparado. O primeiro helper TCP exibiu URLs do QR temporário da fixture
no logger HTTP; esse código foi consumido e o servidor encerrado. A repetição silenciou esse
logger e não registrou URL de pareamento/credenciais no relatório. Nenhum QR/chave real foi usado.

Reiniciado somente o servidor privado de `http://localhost:8792/app`, por marcador de encerramento
e nova inicialização oculta. Login sintético e capacidades após reinício: conclusão sem modelo
em **240,814 ms**. Dados originais, janela privada e chaves de canais preservados. O piloto ainda
mostra WhatsApp desconectado; não foi feito pareamento automático. Primeiro pendente permanece
o aceite físico e o caminho móvel legado descritos acima, antes de qualquer ativação original.

### E1.4 — entrega móvel da janela Windows e aceite humano do WhatsApp (08/10/2026)

**Estado: integração nativa concluída no escopo LOCAL/TLS privado; E1 em andamento.**
O usuário confirmou que o WhatsApp normal está conectado, recebeu a resposta ao pedido
`Acesse estoque e gere um relatório em PDF` e abriu o arquivo. É aceite humano de um cenário
real de transporte/arquivo na instalação normal; não foi cronometado, e não certifica todos os
comandos, papéis, voz, recuperação ou uma versão recém-reiniciada do servidor.

**Causas e correções confirmadas:** o AIWorker nativo não ativava o coletor de saídas. Agora,
somente quando o turno móvel não é uma resposta rápida, ele inicializa a guarda de arquivos na
thread do worker, captura o principal do chamador e emite metadados antes da conclusão. O
WorkerController conserva os anexos desse turno e os limpa no próximo, na falha e no cancelamento.
Arquivos parciais não são publicados como entregas concluídas. A janela grava os metadados na
conversa, mostra links registrados e publica anexos no companion. O abridor nativo reconhece
também identificadores exatos de saídas e resolve dono/pasta/arquivo em worker; formatos de
execução não são abertos automaticamente.

`DesktopMobileOutputs` mantém uma guarda própria em `desktop_mobile_outputs`, criada sob demanda,
e até 100 IDs entregues por sessão. O telefone não pode explorar a pasta ou baixar outro arquivo
só porque pertence ao operador; precisa de sessão pareada e ID efetivamente publicado. Registro,
dono, caminho gerenciado, existência, formato e tamanho são conferidos no pedido de download.
O runtime encaminha esse pedido apenas ao sink ativo; antes da janela existir e depois de
desanexá-la, o arquivo não está disponível. O caminho nativo continua **LOCAL**, sem introduzir
login de conta na Qt. Seu QR delega acesso ao operador da janela; não é certificado como sessão
web multiusuário. Conta e revogação do companion web seguem o contrato testado no pacote anterior.

Callbacks HTTP de texto/voz agora só emitem comandos; mudanças de widgets/modo ficam no slot Qt.
Uma reserva curta protege o intervalo até esse slot receber o pedido, recusando envios simultâneos
e liberando a reserva se o sinal falhar ou o slot terminar. O slot revalida se a janela ficou
ocupada. A confirmação de recebimento HTTP captura a versão da resposta **antes** do callback:
texto, voz com dict e voz com tuple já não perdem uma conclusão que aconteceu antes do ACK.
O campo de agentes continua recolhido; não foram criados seletores de módulos.

Arquivos: `core/desktop_mobile_outputs.py`, `core/mobile_access.py`, `core/app_context.py`,
`workers/ai_worker.py`, `workers/report_open_worker.py`, `ui/controllers/worker_controller.py`,
`ui/window.py`, `ui/chat/chat_view.py`, `ui/chat/message_bubble.py`,
`tests/test_desktop_mobile_outputs.py`, `tests/test_mobile_delivery.py`, `tests/test_app_context.py`.
Sobreposições limitadas às integrações existentes; alterações do usuário/OpenCode preservadas.
Cópias anteriores dos cinco arquivos iniciais em `.tmp/enterprise-plan/E14-native-mobile-20261008`.
Não houve commit/push, troca de modelo, instalação de dependência ou mudança global/.env.

**Aceite local real:** QApplication/ModernChatWindow offscreen, HTTP/TLS, worker, ferramentas,
estoque copiado e PDF reais, sem mocks de inferência/transporte e sem aquecimento de `main.py`.
Certificado local verificado. Capacidades chegaram em **238,491 ms**; PDF de uma página,
27.431 bytes, dez nomes da fonte confirmados, **1.551,283 ms**; recusa sem `acesse` **274,746 ms**.
Cinco cenários passaram, inclusive download anônimo/não publicado recusado. Work/painel ficaram
fechados; houve link nativo registrado; modelo permaneceu descarregado. Após a proteção dos
pedidos simultâneos, repetir o mesmo percurso deu capacidades **238,741 ms**, PDF **1.285,850 ms**
(27.399 bytes) e recusa **211,834 ms**, também com os dez nomes. Variações de tempo/processo/cache
não constituem uma comparação universal de desempenho. Evidências imutáveis:
`e14-native-mobile-tls-retry-2026-10-08.json`, `e14-native-mobile-tls-queue-2026-10-08.json`.

Limites do teste real: renderização offscreen não é uma nova inspeção visual no aparelho ou na
janela física; a revisão visual do PDF anterior continua sendo o aceite do usuário. Piper local
é um placeholder não habilitado, usado somente na configuração privada para impedir Edge TTS;
geração de áudio falhou explicitamente e não foi certificada. A primeira tentativa TLS falhou no
cliente do helper; a repetição restaurou SSLContext stdlib nesse processo, como a inicialização
web já faz, mantendo validação do certificado. O servidor TLS de produto não foi reconfigurado.
Essa evidência reprovada foi preservada. Duas tentativas iniciais do helper usaram nomes de método
inexistentes (`items`, `get_items`); corrigido para `get_all_items`, sem alterar o serviço de estoque.

**Regressões:** 12 novos casos nativos cobrem coletor, dono, sinal antes da conclusão, atalhos sem
modelo/store, cancelamento/falha, reset entre turnos, thread HTTP sem widgets, reserva de pedido,
sink fechado e links/stream da tarefa. Três casos HTTP adicionais cobrem conclusão antes do ACK.
Bateria Qt final: **148 aprovados e dois pulados em 12,68 s**. A primeira bateria de canais teve
207 aprovados/uma falha porque o fake do bootstrap não tinha o callback novo `attachment`; o fake
foi atualizado para esse contrato, incluindo assert do callback ligado. Resultado final abaixo.
Ruff dos arquivos alterados passou; não foi reformatado o conjunto de arquivos UI já divergente.

Há uma instância normal `python -m core.web_api` escutando em 8790/8787, além do piloto 8792.
Ela e o pareamento original foram preservados, sem login impersonado, replay de tarefas ou envios
a contatos. O aceite WhatsApp veio do usuário, não de código enviando mensagens. Os servidores
temporários do teste nativo foram encerrados; o teste não mudou preferências da instalação original.

**Primeiro pendente:** aceite físico do companion por navegador no telefone (texto/PDF e depois
voz), com versão e identidade de canal identificadas; fechar revisão atual das origens e auditoria
na instalação antes de qualquer substituição de dados. A necessidade de login multiusuário nativo
deve continuar explícita; esta entrega conserva o operador LOCAL. `production_ready=false`.

**Fechamento verificável deste pacote:** a bateria final de canais passou com **208 testes em
100,03 s**; junto à bateria Qt, são **356 aprovados distintos e dois pulados**, em execuções
separadas. Suíte completa não executada. Os avisos de depreciação das dependências continuam;
nenhuma dependência foi alterada. Ruff check dos 12 arquivos do pacote passou; format check dos
nove arquivos fora da UI já divergente também passou. Não somar indiscriminadamente resultados
dos pacotes anteriores a esses números.

Piloto privado de `http://localhost:8792/app` encerrado pelo seu marcador e reiniciado de forma
oculta com o código atual. Após reinício, login de conta sintética e pedido de capacidades com
prefixo TAREFA concluíram em **321,210 ms**, via TCP real, sem modelo, anexos ou módulos de dados.
O processo normal em 8790/8787 permaneceu em execução, com pareamento preservado. O código de
uma janela Windows já aberta não foi recarregado por esse reinício do piloto web.

Consolidado imutável: `data/enterprise_baselines/e14-native-mobile-acceptance-2026-10-08.json`,
68 hashes de fontes e resultados JUnit/TLS vinculados. Comparação com as 63 fontes da evidência
anterior encontrou somente as sete sobreposições esperadas deste pacote; cinco fontes adicionais
passaram a integrar a evidência. Não é auditoria geral de todo o diff existente.

Limite de continuidade: os links de arquivos nativos são restritos aos IDs publicados na sessão
atual (até 100). Reabrir um histórico após reiniciar a janela não restaura essa liberação; é
necessária nova entrega do arquivo. Essa restrição está registrada, sem certificar persistência
de downloads entre sessões. E1 permanece em andamento, com navegador físico do telefone, voz e
revisão atual de origens/auditoria como primeiras pendências. WhatsApp: aceite humano concluído
para resposta/PDF, sem afirmar que o serviço normal já carregou todas as alterações deste pacote.

### E1.4 — aceite físico do celular, voz local e correção do lock Windows (08/10/2026)

**Estado: aceite humano de voz e download no navegador móvel registrado; auditoria/ativação
definitiva continuam pendentes.** O usuário confirmou a tela do globo, que o microfone transcreve,
responde e fala, e que baixou o PDF no celular. Não foi confirmado separadamente o espelhamento
da resposta no computador. O aceite WhatsApp de resposta/PDF da entrega anterior permanece válido.
Essas confirmações são evidência humana, sem cronômetro e sem identificar por si só o hash do
código carregado pelo serviço utilizado. Não somar teste de transporte a certificação de todas
as contas, efeitos, modelos ou recuperação.

**Correções limitadas:** `core/mobile_voice.py` antes podia baixar Whisper ao transcrever, tinha
um cache único sem nome de modelo e não serializava inicialização/inferência. Agora resolve
somente o modelo já existente em disco, valida sua raiz pelo mecanismo de segurança e exige
`model.bin` e `tokenizer.json`. A inspeção da versão instalada do faster-whisper confirmou que
seu fallback pode buscar o tokenizer remotamente, mesmo com `local_files_only=True`; a ausência
é recusada antes do construtor. Falta de modelo recebe erro compreensível, sem expor o caminho
do cache. Sem instalação, troca de modelo ou mudança global de ambiente.

O cache considera o nome configurado e só troca a referência depois de carregar com sucesso.
Um lock conserva a inferência até consumir o gerador lazy de segmentos; sua espera tem limite
de dez segundos e aceita cancelamento, com liberação em exceções. Cancelamento é verificado
antes/depois do carregamento e entre segmentos. Não é cancelamento forçado de uma chamada C++
já em execução. WAV inválido, silêncio, fala muito curta ou duração acima de 30 s são recusados
antes de carregar o modelo. O navegador já encerra a gravação em 15 s; não foi ampliada sua captura.

**Falha real da auditoria:** na primeira bateria ampliada, 168 testes passaram e um falhou.
`test_audit_two_processes_keeps_complete_lines` encontrou PermissionError no flush de inicialização
do arquivo `.lock`. Em `core/json_persistence.py`, dois processos podiam observar tamanho zero
e tentar escrever o byte antes de adquirir o lock; no Windows, o concorrente já podia bloquear
essa região. Movida somente a inicialização para dentro do bloqueio adquirido. Windows permite
bloquear além do EOF; no POSIX o flock também não depende de um byte preenchido. Se a inicialização
falhar, os locks de arquivo e thread são liberados. Dois testes determinísticos novos verificam
ordem e falha; o teste real com dois processos passou após a alteração.

Arquivos deste pacote: `core/mobile_voice.py`, `core/json_persistence.py`,
`tests/test_mobile_voice.py`, `tests/test_json_lock_initialization.py`, registro/plano de continuidade.
Cópias anteriores dos três arquivos existentes em `.tmp/enterprise-plan/E14-voice-audit-20261008`.
Alterações preexistentes preservadas; sem commit/push ou reformatação geral. A bateria ampliada
final e o consolidado são registrados abaixo após seu término.

**Medição real do código final:** duas falas artificiais pt-BR geradas pela voz SAPI já instalada,
Whisper small CPU/int8 já em cache, HTTPS com certificado validado, bridge/coordenador e PDF
reais em fixture privada. Não houve mocks de transcrição ou transporte. Reconhecimento direto:
capacidades com Whisper frio **3.396,442 ms**, relatório com Whisper quente **2.233,203 ms**.
Percurso HTTPS com Whisper quente: capacidades **2.386,313 ms**; relatório/arquivo **3.011,351 ms**,
uma página com o item sintético correto. LLM não usado. Não é benchmark de microfone real, Wi-Fi,
GPU, qualidade de fala livre ou de TTS. Guard de rede permitiu somente loopback; sondagem UDP de
rota LAN foi explicitamente desabilitada no helper, sem alterar o produto. Nenhum download externo
de modelo/tokenizer aconteceu. Evidência: `e14-real-voice-verified-2026-10-08.json`.

Os helpers anteriores ficam preservados: um tentou atribuir a propriedade somente leitura
`settings.whisper_model`; corrigido no helper para `settings.model.whisper_model`. Outro interrompeu
a sondagem UDP de rota com RuntimeError; ajustada sua guarda para OSError e escopo de roteamento,
sem tráfego externo. O ensaio anterior ao guard de tokenizer também passou, mas não substitui a
evidência final. Piper segue placeholder nos helpers, portanto saída TTS local não foi certificada;
voz reproduzida no aparelho é aceite humano do provedor configurado no serviço, sem afirmar que
esse provedor funciona offline. Nenhuma configuração de voz da instalação original foi trocada.

**Observação atual da instalação, somente leitura:** raízes configuradas correspondem às sete
origens do bundle anterior. Quick_check SQLite passou em estoque, memórias, fornecedores e
registros empresariais. Estes últimos têm um evento durável com sequência/identificador/formato
válidos. Os três primeiros ainda não têm `audit_events`; não houve efeito novo para criar diário
nem backfill fabricado. Duas contas lidas: uma com diário consistente e uma legada sem diário;
zero diário inválido. São observações pontuais, não confirmação de auditoria completa de dados
antigos nem snapshot consistente de todos os módulos simultaneamente. Relatório privado:
`e14-live-audit-observation-2026-10-08.json`, sem conteúdo empresarial ou credenciais.

Não foi declarado `writers_stopped`: usuário está usando o aplicativo/canais e foram observadas
pontes relacionadas ao Celsius. Só o piloto estava em 8792 no início; depois 8787 apareceu no mesmo
PID do piloto, demonstrando companion ativo nesse processo. Isso não identifica sozinho a sessão
física testada nem permite reiniciar o processo mantendo seu QR/sessão. Piloto e canais ativos
preservados; servidores temporários dos testes encerrados. Freshness do bundle não foi certificado.

**Primeiro pendente ao retomar:** identificar a versão/processo e os dados do serviço usado no
aceite, preparar uma janela sem escritores e revalidar origens/snapshot/diários antes da ativação
definitiva. Não repetir o aceite WhatsApp, voz ou download como se fossem ainda não realizados;
não declarar o aplicativo `production_ready` com base apenas nesses cenários.

**Validação final fechada:** `voice-audit-verified.xml` contém **283 aprovados, zero falhas,
erros ou pulados, em 169,116 s**. Inclui arquivos/canais, nove offline, persistência, migração,
contas/permissões e concorrência transacional. Primeiro XML reprovado de 169 testes preservado;
dois processos da auditoria agora passaram tanto no teste isolado quanto na bateria ampliada.
Ruff check e format check dos quatro arquivos Python alterados passaram. Suíte completa não
executada. Avisos de depreciação das dependências permanecem; nenhuma dependência foi alterada.

Na retomada posterior às interrupções, nenhum processo Celsius/ponte ou porta de serviço foi
encontrado; somente o comando administrativo abaixo ficou em execução. **Revisão do snapshot
antigo iniciada, ainda sem certificar resultado neste registro:**

```powershell
.\.venv\Scripts\python.exe scripts\enterprise_migration.py review --bundle .tmp\enterprise-plan\E14-real-20261008-refresh\bundle --check-sources --writers-stopped --output data\enterprise_baselines\e14-runtime-review-post-mobile-2026-10-08.json
```

Antes de repetir qualquer comando, conferir término/relatório e estado dos escritores. Se a
revisão indicar origens divergentes, preservar esse bundle/evidência e preparar novo conjunto;
não sobrescrever nem ativar o candidato antigo. Não encerrar serviços abertos pelo usuário em
outra retomada sem avaliar tarefas/sessões. Consolidação de voz/lock: helper administrativo
`.tmp/enterprise-plan/E14-voice-audit-20261008/close_verified_package.py`, saída privada
`e14-voice-audit-acceptance-2026-10-08.json`; exige destino novo e informa o estado desta revisão.

Consolidado de voz/lock gravado: `data/enterprise_baselines/e14-voice-audit-acceptance-2026-10-08.json`.
É evidência fechada dos testes/aceites desse pacote; a revisão de snapshot ainda estava em andamento
quando foi gravado, portanto sua marca `pending` não certifica nem invalida o futuro resultado.
Consultar separadamente `e14-runtime-review-post-mobile-2026-10-08.json` ao terminar a revisão.

**Revisão concluída:** exit code 1 previsto para divergência, `state=needs_review`, raízes
correspondentes e `source_freshness=diverged`: **9.647 adicionados, 4.574 removidos e 2.775 alterados**.
São entradas do conjunto inteiro (incluindo infraestrutura); não equivalem a essa quantidade de
documentos ou registros empresariais modificados. Comando de leitura levou aproximadamente
12 min 33 s de relógio; não é tempo de chat/modelo. Bundle antigo íntegro, mas seu candidato não
é atual para substituir a instalação. `production_ready=false`, nenhuma ativação realizada.

Próxima operação autorizada de preparação: novo conjunto, preservando original e todos os
conjuntos anteriores. Escritores Celsius/ponte devem continuar encerrados; não declarar sucesso
sem término e verificação do manifesto. Destino novo:

```powershell
.\.venv\Scripts\python.exe scripts\enterprise_migration.py prepare --writers-stopped --bundle .tmp\enterprise-plan\E14-real-20261008-post-mobile\bundle
```

Depois de preparar, verificar recuperação em destino novo e comparar origens novamente antes
de iniciar runtime de aceite atualizado. Não sobrescrever o piloto anterior nem substituir a
instalação original automaticamente. Não copiar/reexecutar tarefas antigas ou reativar WhatsApp
a partir desse candidato. O consolidado de voz/lock permanece fechado; a evidência de snapshot
posterior é separada. Ao retomar, conferir a existência/estado desse novo manifesto/processo
antes de repetir `prepare`, que exige destino novo.

Preparação desse novo conjunto iniciada em 08/10/2026, aproximadamente 20:56 no horário local,
após conferir novamente ausência de escritores/portas Celsius. Inventário atual: **43.472 entradas**.
Helper de contagem `.tmp/enterprise-plan/E14-voice-audit-20261008/post_mobile_status.py` confirma
somente existência/quantidade, inclusive arquivos auxiliares de locks; não é percentual nem
certificação de integridade. No último ponto de acompanhamento, manifesto `preparing`, backup
com 43.484 arquivos físicos vistos (auxiliares inclusos) e candidato ainda não iniciado. Conferir
o processo e seu término antes de restaurar/revisar; não repetir em destino já existente. Dados
originais preservados e nenhuma ativação efetuada.

**Preparação post-mobile concluída com exit code 0**, aproximadamente 21 min 54 s após iniciar.
Manifesto `prepared`, política `legacy_stays_local`, 43.472 entradas no catálogo das origens e
43.469 no candidato final (contagens filtradas do manifesto, distintas da contagem física com
locks/SHM). A própria rotina verificou backup/candidato e origens inalteradas durante a cópia.
É preparação privada, não ativação. Próximos comandos, em destinos novos, para provar recuperação
e revisar a atualidade antes de abrir qualquer runtime atualizado:

```powershell
.\.venv\Scripts\python.exe scripts\enterprise_migration.py restore --bundle .tmp\enterprise-plan\E14-real-20261008-post-mobile\bundle --destination .tmp\enterprise-plan\E14-real-20261008-post-mobile\recovered --backup-only-recovery
.\.venv\Scripts\python.exe scripts\enterprise_migration.py review --bundle .tmp\enterprise-plan\E14-real-20261008-post-mobile\bundle --check-sources --writers-stopped --output data\enterprise_baselines\e14-runtime-review-post-mobile-fresh-2026-10-08.json
```

Comandos podem compartilhar a leitura do bundle já verificado; recuperação escreve apenas seu
destino novo e revisão apenas seu relatório privado. Ao retomar, conferir processos/resultados
de ambos antes de repetir. Não restaurar sobre os dados originais ou sobre o piloto antigo.

### E1.4 — recuperação post-mobile e piloto sem chaves de transporte (08/10/2026)

Recuperação post-mobile concluída com exit code 0: **43.469 arquivos** conferidos contra o
backup; `recovered/recovery.json` informa `verified`, `backup_only` e `activation=forbidden`.
É prova de recuperação em pasta separada, sem substituir a instalação e sem autorização de
uso dessa pasta como runtime. Revisão fresca terminou às 21:24:22 locais: sete raízes
correspondentes, bundle íntegro e **zero entradas adicionadas, removidas ou alteradas** nas
origens no instante da revisão. Evidência privada:
`data/enterprise_baselines/e14-runtime-review-post-mobile-fresh-2026-10-08.json`.
Essa atualidade não é contínua; nova escrita posterior requer nova avaliação antes de uma troca.

Os quase 43 mil arquivos são majoritariamente chaves de sessões WhatsApp atuais/revogadas.
Backup e candidato completos permanecem preservados. Para testar o código atual, novo piloto
em `.tmp/enterprise-plan/E14-post-mobile-pilot-20261008/runtime` copia somente os arquivos
necessários ao runtime sem as pastas `whatsapp/session` e `whatsapp/revoked-session-*`.
Transporte externo continuará desativado; essa cópia parcial não é backup de produção nem
substitui os testes físicos já aceitos pelo usuário. Todos os arquivos selecionados são
conferidos por hash (SQLite por conteúdo lógico e tabelas) antes/depois da cópia.

Helper `E14-post-mobile-pilot-20261008/prepare.py` confere as 71 fontes da bateria de 283 testes,
o marcador de recuperação, o estado da revisão e fechamento de autorizações/checkpoints
históricos. O preparo está em andamento neste registro; conferir término e marcador antes
de iniciar o serviço. Ele exige destino novo e nunca deve ser repetido sobre cópia existente.
Helpers `serve.py` e `check_tcp.py` versionados dos cenários anteriores: acrescentam identidade
de código carregado, mantendo login, permissões, `acesse`, PDF e isolamento via TCP real.
Não certificam GPU, WhatsApp físico ou latência de Wi-Fi novamente. Não houve alteração nas
fontes do produto nesta continuação, commit, push ou instalação de dependências.

**Preparo final concluído:** 290 arquivos do candidato copiados e conferidos para o piloto;
43.179 arquivos de chaves WhatsApp ficaram somente no conjunto completo preservado. Nenhuma
sessão original foi removida, revogada ou reconectada. Marcador de preparo e relatório privado
`e14-post-mobile-preflight-2026-10-08.json` gravados. Os 116 checkpoints de tarefas/execuções
conferidos estão terminais e com autorização fechada (76 completed, 19 failed, 21 cancelled).
As 111 referências históricas a escopos ausentes permanecem preservadas, sem reatribuição.
Contagem de checkpoints inclui tarefas e execuções; não representa 116 objetivos realizados.

**Aceite TCP atual: 15 cenários aprovados, sem mocks**, em cópia real com contas sintéticas.
Servidor iniciado oculto somente em loopback, `http://localhost:8792/app`, sem transporte externo.
Os 71 hashes de fontes correspondem à bateria de 283 testes anterior e ao serviço carregado.
Testados: login/recusa, consulta sem `acesse`, permissões de saída antes de exportar, estoque
oculto na sidebar, PDF real com os dez itens da cópia, acesso não persistente entre turnos,
agenda com vírgula e sem segunda confirmação, escrita recusada, isolamento entre contas,
revogação na mesma sessão e eventos WebSocket por proprietário. Token de autenticação anterior
do piloto não deve ser reutilizado: entrar novamente com o login usual, sem enviar senha aqui.

| Pedido/cenário | Tempo completo do job no piloto | Modelo |
| --- | ---: | --- |
| `quem é voce?` | 518,407 ms | não usado |
| `TAREFA: olá me diga as suas capacidades` | 173,250 ms | não usado |
| Consulta ao estoque sem `acesse` (recusada) | 188,436 ms | não usado |
| `Acesse, agenda...` | 183,297 ms | não usado |
| `Acesse estoque e gere um relatório em PDF` | 983,635 ms | não usado |

São amostras locais, não percentis, promessa de tempo ou medição de Wi-Fi/WhatsApp/GPU. O
download e a verificação do PDF fazem parte do cenário TCP, cujo relógio externo foi 1.083,077 ms;
o tempo do job é uma medição separada. Nenhum comparativo antes/depois universal foi inferido.
Relatório: `e14-post-mobile-tcp-acceptance-2026-10-08.json`; consolidado imutável desta execução:
`e14-post-mobile-closure-2026-10-08.json`. A bateria de 283 testes não foi repetida nem somada
aos 15 cenários como se fossem uma nova suíte. Não foi executada a suíte completa nesta retomada.

**Ponto de retomada:** preparo, recuperação e aceite do piloto atual fechados nesse escopo.
E1 continua sem declaração de produção pronta: revisar o lançamento da instalação normal e
identidade do código nos canais físicos antes de sua ativação final. Não refazer snapshots ou
pedir novamente os aceites humanos já recebidos só para atualizar datas. Comparar origens
novamente apenas se houver uso delas para uma troca real; nunca servir a pasta de recuperação
ou o candidato imutável. Qt permanece LOCAL, sem login por conta. Retenção de logs/sessões para
uso prolongado ainda precisa de decisão operacional, sem apagar histórico automaticamente.
Após essa revisão de ativação, próximo pacote do plano é E2: responsividade/partida/fila.

### Revisão do lançamento normal e E2.1 — opcionais sob demanda (08/10/2026)

**Revisão:** somente nosso piloto estava ativo. Atalhos da área de trabalho `CELSIUS (2)` e
`CELSIUS WEB` apontam para batchs existentes em E:\PythonProjectCELSIUS, que usam a `.venv`
do projeto. O atalho do Menu Iniciar apontava para `AppData/Local/Programs/Celsius/Celsius.exe`,
inexistente. Foi corrigido por substituição do arquivo de atalho temporário para
`.venv/Scripts/pythonw.exe "E:\PythonProjectCELSIUS\main.py"`, diretório de trabalho do projeto.
Backup anterior: `.tmp/enterprise-plan/E21-startup-20261008/before-Celsius.lnk`; não executar o
desinstalador antigo nem copiar o piloto sobre a instalação normal. Não iniciamos a janela
normal ou a ponte WhatsApp para essa revisão.

Configuração efetiva conferida por leitura de `.env` + perfil/preferências (sem `initialize`
da instalação original): acesso explícito ativo, móvel habilitado, web 8790, Qwen3 8B presente.
O primeiro inventário leu somente ambiente e mostrou móvel falso; usar o relatório **efetivo**
`e21-effective-normal-review-2026-10-08.json`, que inclui as preferências. Helper preliminar
usou `web.enabled` inexistente, falhou antes de gravar; corrigido para `web.port`. Leitura
SQLite somente de estados: tarefas 75 completed/19 failed/8 paused/3 waiting_confirmation/
9 planning/1 cancelled, uma execução completed, zero aprovações ainda válidas; inbox
44 completed/1 failed/1 interrupted e entregas 45 sent. Estados antigos foram preservados;
essa inspeção não concede retomada nem comprova sucesso dos objetivos. Evidência inicial
`e21-normal-installation-review-2026-10-08.json`; não contém conteúdos, contatos ou credenciais.

**Sobreposições preservadas:** `main.py`, `core/app_context.py` e `core/chat_service.py` já tinham
alterações anteriores. Guardadas cópias `before-*` no pacote E21 antes das edições. Não foram
revertidos backups adicionais de fornecedores/cadastros, callback de anexos móveis, controles
de módulos ou outras mudanças do usuário/OpenCode. Não houve refatoração ampla ou purga.

**Alterações de produto:**
- `core/app_context.py`: logging não importa Edge TTS/transformers/sentence-transformers;
  embeddings/ferramentas/Whisper sem pré-carga por padrão. `preload_optional=True` permite
  aquecimento explícito; consumidores continuam carregando sob demanda, com seus caches.
- `main.py`: removido aquecimento RAG automático após abrir janela; saúde periódica delegada
  ao novo `core/model_health.py`. Fechamento do monitor registrado antes do shutdown do contexto.
- `core/model_health.py`: no máximo um worker por checagem, ignora modelo frio/inferência
  ocupada, usa modelo ativo e parâmetros do roteador, checa cancelamento antes da recuperação
  e não deixa erro impedir checagens futuras. Nenhum stop/start roda na thread Qt do timer.
- `core/chat_service.py`: respostas conhecidas e recusas imediatas podem concluir em outra
  conversa enquanto uma inferência está ativa. Não substituem o job pesado/cancelamento;
  mesma conversa permanece serializada para não inverter histórico. Segunda inferência ainda
  é recusada; isso não implementa a fila geral de E2 ou uma pista de ferramentas concorrentes.

**Medição real, escopos separados:** subprocessos novos, rede bloqueada, sem GGUF carregado:
bootstrap de logging **38.421,690 ms antes**, **0,485 ms depois**; import do contexto 304,567 e
312,402 ms respectivamente. O antes importou as três bibliotecas opcionais, o depois nenhuma.
Inclui os imports reais e setup de logging; não é tempo de abertura total nem ganho garantido
para todos os PCs. A primeira utilização de embeddings/voz agora arca com sua carga fria.
Evidências `e21-bootstrap-before-2026-10-08.json` e `e21-bootstrap-after-2026-10-08.json`.

Smoke Qt real em cópia privada, offscreen, sem modelo/canais/Jarvis/captura: import da janela
1.524,943 ms; construção/show/processEvents **2.393,605 ms**; dez ticks de timer, nenhuma importação
de transformers/sentence-transformers/faster-whisper. Não é validação no monitor físico nem
medição do startup completo. Esse tempo de construção ainda precisa reduzir/sair do caminho
bloqueante. Evidência `e21-window-smoke-2026-10-08.json`; a base original não foi alterada.

**Validação:** bateria de 178 aprovados, zero falhas/pulados, 40,051 s no JUnit; inclui chat,
cancelamento, dados/permissões e nove offline. Novos testes bloqueiam respondedor/saúde com mocks
para provar concorrência, cancelamento e heartbeat Qt real; não medem velocidade do LLM.
Acrescentado teste da ligação real QTimer/fechamento no entrypoint. Primeira revisão desse teste
falhou por resolução do monkeypatch após isolamento de módulos e lint de nome Qt; corrigido no
teste. `entry-final.xml` reprovado preservado; `entry-verified.xml`: **21 aprovados**, 1,316 s
JUnit. Há sobreposição com a bateria de 178, não somar. Ruff check/format check dos oito arquivos
alterados passaram. Suíte completa não executada; deprecações de pytest-asyncio/Starlette persistem.

**Piloto atualizado:** apenas o piloto anterior encerrado pelo seu marcador. Mesma cópia privada
reiniciada com 75 hashes de fonte verificados; histórico/arquivos/sessões do original preservados.
`http://localhost:8792/app`, transporte externo desativado. **15 cenários TCP reais passaram** com
contas sintéticas e PDF da cópia: identidade 260,036 ms, capacidades 182,660 ms, agenda 188,438 ms,
relatório PDF 837,236 ms de job (927,468 ms cenário com download/verificação). São amostras locais,
sem LLM usado, não comparação controlada antes/depois da inferência nem percentis de Wi-Fi.
Relatório `e21-tcp-acceptance-2026-10-08.json`; status `server-status-e21.json` no runtime existente,
marcador de término `stop-server-e21`. Não reutilizar o script antigo cujo marcador já encerrou.

Consolidado fechado: `data/enterprise_baselines/e21-startup-acceptance-2026-10-08.json`, com
76 hashes incluindo a revisão final de `tests/test_main.py`, escopos/mocks e referências.
Sem commit/push, dependências/modelo/configuração global alterados, base substituída ou envios
externos. E2.1 concluída **nesse escopo**; E2 permanece em andamento e não é aceite de produção.
**Primeiro pendente E2.2:** janela antes da carga GGUF/serviços, estados de preparação/falha/
cancelamento, depois fila limitada por identidade e consultas locais independentes. A carga
GGUF e partes da construção da janela ainda executam no caminho principal. Qt continua LOCAL;
cancelamento nativo continua cooperativo. Não repetir backup ou testes físicos já aceitos sem
novo motivo. O atalho normal usará as mudanças na próxima abertura do projeto.

### E2.2 — 08/10/2026 — partida em worker e fila limitada (validada no escopo abaixo)

Implementado: janela antes da carga GGUF/serviços, estados de preparação/pronto/falha/cancelamento,
decisão de download pela thread Qt e encerramento fora da interface. Pedidos que precisam do modelo
mantêm o rascunho durante a preparação; identidade/capacidades conhecidas podem responder sem carga.
Coordenador usa FIFO limitada (8 pedidos pesados no total, 2 por identidade, incluindo o ativo),
cancelamento retira o item da espera, mede `queue_wait` e impede excluir conversa com pedido pendente.
Falha antes do turno publica aviso para o dono correto; conversas/ACL e comando `acesse` preservados.
Não é ainda prioridade interativa, isolamento completo das consultas locais ou fila compartilhada
com a janela Qt, que conserva seu controle de uma resposta por vez.

82 fontes fixadas em `.tmp/enterprise-plan/E22-startup-20261008/sources.json`; cópias `before-*`
guardadas antes das alterações. Apenas o piloto E21 encerrado pelo marcador próprio. Piloto E22
usa a mesma cópia privada em `http://localhost:8792/app`, status `server-status-e22.json`, encerramento
`stop-server-e22`. Sem envio externo, substituição da base original, alteração do modelo ou dependências.
15 cenários TCP passaram; executados simultaneamente com testes, seus tempos não são nova linha-base.
352 regressões passaram. Os quatro testes novos de estados da janela entraram na suíte geral posterior.

Medição real offscreen, GGUF Qwen3 8B existente, cópia privada, autodetecção/KEV/serviços externos
excluídos: construção/show/processEvents da janela 831,175 ms; pronta 16.037,626 ms após show;
identidade respondida durante preparação em 320,860 ms após show (pedido agendado para 100 ms).
1.020 ticks Qt, maior intervalo 108,539 ms; encerramento verificado. RX 7600 reconhecida, Vulkan,
`n_gpu_layers=-1`, sem fallback CPU. Não é tempo completo da instalação normal, utilização medida
da GPU ou comparação controlada com a janela anterior. `e22-native-startup-2026-10-08.json`.

Primeira suíte geral abortou perto de 91% com violação de acesso nativa no processamento de eventos
Qt em `test_ui`; não há JUnit completo nem causa nativa comprovada. Bloco isolado: 71 passaram,
2 pulados. Corrigida preparação de dois testes: evitar serviços/timers desnecessários e inicializar
base C++ até na janela parcial. Revisão isolada também 71/2; segunda execução completa passou:
**2.561 aprovados, 3 pulados, 10 desmarcados** por `not slow and not integration`, 378,78 s de CLI,
357,495 s no JUnit. Log `full-suite-verified.log`, JUnit `full-suite-verified.xml` no pacote E22.
Bateria adicional
iniciada com os testes antigos ficou sem avançar após UI e foi encerrada apenas nos seus PIDs
verificados; não contar como aprovação. Não ocultar essas tentativas na evidência final.

Ruff check/format check passaram nos arquivos alterados, inclusive testes de UI. Avisos antigos
de pytest-asyncio, Starlette e renomeação de duckduckgo_search continuam; não foram instaladas libs.
As baterias se sobrepõem: não somar 352 + 2.561 + 71.

**Inferência e fila reais após a suíte:** mesma pergunta geral sintética, sem leitura de módulos
nem artefatos/ações externas, Qwen3 8B/Vulkan existente. Modelo frio significa objeto não carregado
no processo; cache de disco/driver do sistema não foi esvaziado. Total **40.611,408 ms**, preparação
9.488,158 ms (carga nativa 7.402,054), inferência 30.810,713 ms; primeiro token 35.741,243 ms,
primeiro visível 39.707,234 ms. Identidade em outra conversa concluiu em **187,785 ms** durante
a carga. Limites por identidade, admissão de outro usuário, recusa de cancelamento cruzado e
cancelamento dos dois pedidos na fila sem modelo foram verificados pela API real.

Primeiro coletor consultava jobs a 10 Hz: ultrapassou 240 requisições/minuto e recebeu HTTP 429;
isso reprovou o coletor, não a geração, que concluiu. Evidência reprovada preservada em
`e22-native-queue-2026-10-08.json`; job frio recuperado/verificado após término. Sem alterar o
limite da API, coleta revista a 2 Hz passou (`e22-native-queue-verified-2026-10-08.json`). Com
modelo carregado, mesma pergunta levou **31.377,734 ms** (inferência 29.033,405) e **6.147,025 ms**
na repetição (inferência 3.805,276). Preparação quente ~2.044–2.056 ms; token visível 30.497,695
e 5.258,513 ms. Identidade paralela quente **171,024 ms**. A chave histórica
`identity_during_model_load` do relatório revisado representa geração quente, indicada pelo
`initial_model_state_this_run=warm`; no consolidado esse escopo está explicado.

São amostras, não percentis, velocidade garantida ou comparação antes/depois de otimização da
inferência. Ainda não separamos prefill/decodificação, contagem de tokens ou motivo da variação;
não atribuir a cache, contexto ou raciocínio sem medir. Frio/quente não garantem a mesma latência.
Modelo carregado, GPU disponível, `n_gpu_layers=-1`, `cpu_fallback=false`, inferência ociosa no fim.
KEV local recusou conexão e houve fallback determinístico; KEV e canais físicos não têm novo aceite.

Consolidado fechado: `data/enterprise_baselines/e22-startup-acceptance-2026-10-08.json`, 82 hashes
mais hash de `tests/test_ui.py`, resultados/escopos e tentativas reprovadas. Piloto E22 permanece
na cópia privada; original/pairing/documentos preservados. As mudanças estarão no próximo início
pelo atalho do projeto; inicialização completa da instalação normal ainda não foi medida.
Depois das medições, apenas esse piloto foi reiniciado frio para liberar VRAM; script
`serve_idle.py`, status `server-status-e22.json`, marcador de encerramento `stop-server-e22-idle`.
Os marcadores E21/E22 anteriores já existem: não reutilizar seus scripts para servir o piloto.

**Primeiro pendente E2.3:** separar custo de preparação, prefill e geração; medir tamanho do contexto
e rota de pergunta geral sem ferramentas antes de escolher redução/otimização; consultas locais
independentes do worker pesado e prioridade/espera justa. Depois reduzir construção da janela e
ajustar stream/refresh. Não trocar modelo/configurações globais nem ampliar agentes sem evidência.
E1 original e E2 completa ainda não são aceite de produção; Qt segue LOCAL, retenção prolongada
continua pendente, cancelamento nativo é cooperativo. Não repetir snapshots ou testes físicos já aceitos.

## E2.3.1 — seleção do modelo e pedidos breves — 09/10/2026

Estado: E2.3.1 concluído no escopo validado abaixo; E2.3 continua em andamento.

**Causas medidas:** `_ensure_model_ready` real quente levou 0,436/0,069/0,054 ms. O antigo
`model_prepare` acumulava também `route_and_invoke`: primeira seleção 2.098,335 ms, seguintes
2,845/2,562 ms. Perfil apontou ~2.097 ms em `urllib.request.urlopen`, com ~2.069 ms na conexão
HTTP local recusada. Não era espera em lock nem checagem pesada de saúde do GGUF. Como respostas
longas ultrapassavam o intervalo anterior de 15 s, cada turno voltava a tentar o JEV desligado.
Evidências `e23-prepare-profile-2026-10-09.json` e `e23-route-profile-before-2026-10-09.json`.

**Alterações incrementais:** preservado fallback e precedência do seletor de modelos. Intervalo
após falha passa a 60/120/240/300 s; saúde positiva anunciando o modelo configurado antecipa
recuperação, sem criar nova sondagem por pergunta. Troca de endpoint/modelo recria o provedor.
Lock não bloqueante evita duplicar consultas concorrentes e sempre é liberado, inclusive no
cancelamento. Cancelamento/deadline conferidos antes/depois da chamada e do caminho de erro;
falha opcional não engole um cancelamento ativo. A chamada HTTP em curso continua cooperativa,
limitada pelo timeout existente. Autorizações obrigatórias e acesso explícito não foram removidos.

Métricas novas `model_readiness`, `model_routing`, `local_decision`; agregado `model_prepare`
preservado para compatibilidade. A decisão local está dentro da seleção: não somar subfases
e agregado. Sem texto, credenciais ou documentos nos relatórios. Contadores de prefill e geração
nativos foram colhidos apenas no harness privado; não há ainda coleta contínua em produção.

Outro achado: filtro breve aceitava “em uma frases”, mas não “em uma frase curta”. Pedido geral
ficava com `allow_reasoning=true` mesmo solicitando uma única frase. Corrigido singular e
“numa frase”/“em apenas uma frase”. Pedidos profundos/detalhados, operações e `TAREFA:` explícito
continuam fora dessa política breve. Nenhuma resposta geral fixa foi adicionada; usa o modelo
com a opção breve já existente, sem mudar o handler global ou retirar contexto.

**Medição antes/depois da consulta opcional:** mesmo endpoint local indisponível, duas tentativas
separadas por 30 s, cópia do provedor anterior preservada. Antes 2.063,709/2.044,634 ms; depois
2.062,664/0,031 ms. A primeira falha continua custando ~2 s. Não representa velocidade de geração.
Arquivos `e23-retry-before-2026-10-09.json` e `e23-retry-after-2026-10-09.json`.

**GGUF real após pré-carga/aquecimento:** Qwen3 8B existente, RX 7600/Vulkan, `n_gpu_layers=-1`,
sem fallback CPU. Mesma pergunta geral sintética em nova conversa e repetição também em nova
conversa, sem ler módulos/memórias/RAG, sem anexos, ferramentas ou envio externo. Ambas as
chamadas enviaram 2 mensagens/3.523 caracteres, teto inalterado 1.536 tokens. Modelo já carregado;
primeiro contexto de pergunta não reutilizado, segundo reutilizado. Não são inferências frias.

| Parcela | Antes do reconhecimento do singular | Depois |
| --- | ---: | ---: |
| Resposta completa, primeiro contexto | 8.547,243 ms | 4.181,823 ms |
| Primeiro conteúdo visível, primeiro contexto | 7.760,662 ms | 3.448,456 ms |
| Prefill nativo, primeiro contexto | 1.180,117 ms / 939 avaliações | 1.183,872 ms / 943 avaliações |
| Decodificação nativa, primeiro contexto | 4.845,060 ms / 194 avaliações | 623,972 ms / 25 avaliações |
| Resposta completa, repetição | 7.406,929 ms | 874,931 ms |
| Primeiro conteúdo visível, repetição | 6.627,496 ms | 137,632 ms |
| Prefill nativo, repetição | 0 ms / 1 avaliação | 0 ms / 1 avaliação |
| Decodificação nativa, repetição | 6.935,102 ms / 276 avaliações | 645,473 ms / 26 avaliações |

Contadores `n_p_eval`/`n_eval` são avaliações do backend, incluindo conteúdo interno, não contagem
de palavras/tokens visíveis nem estimativa. Tempos nativos não incluem toda a camada Python.
`allow_reasoning` mudou de true para false apenas pelo reconhecimento do pedido; template breve
suportado nas duas medições. Na repetição, seleção ficou ~2 ms e verificação de prontidão ~0,02 ms.
São amostras não pareadas por seed, sem percentis/corpus/avaliação de qualidade; não prometer esses
tempos para qualquer assunto. Evidências `e23-general-native-profile-verified-2026-10-09.json`
e `e23-general-native-profile-brief-2026-10-09.json`.

**Validação e tentativas preservadas:** 350 testes selecionados passaram antes do ajuste breve.
Primeira bateria teve 203 aprovados/1 falha: teste antigo ainda esperava 15 s, atualizado para 60 s.
Bateria breve teve 74 aprovados/1 falha no caso novo `TAREFA:`; expectativa corrigida para conservar
execução explícita, sem alterar o classificador. Primeiro coletor nativo envolvia o alias não usado
pelo ReAct: respostas concluíram, mas `model_calls` ficou vazio. Preservado o relatório inicial,
não usado como evidência de prefill; coleta corrigida envolveu `create_chat_completion` e capturou
contadores de ambas as respostas. Não foram trocados modelo, bibliotecas ou configurações globais.

Ruff check/format passou em oito arquivos alterados. 15 cenários TCP reais passaram: login/recusa,
respostas conhecidas sem modelo, ausência de `acesse`, módulo oculto, PDF do estoque real, agenda
com vírgula sem confirmação, ACL/isolamento, revogação e WebSocket. Executados durante pytest;
tempos de TCP não são nova linha-base. Fontes E23 fixadas em 86 hashes e cópias `before-*` no pacote
`.tmp/enterprise-plan/E23-responsiveness-20261009`. Somente piloto E22 encerrado pelo marcador
próprio; piloto E23 frio no mesmo runtime privado/8792, status `server-status-e23.json`, marcador
`stop-server-e23`. Memória GPU liberada no fim dos ensaios. Instalação original/pairing preservados.

**Primeiro pendente após o fechamento abaixo: E2.3.2**, avaliar
rota de pergunta geral sem ferramentas e contexto/qualidade, consultas determinísticas locais
independentes, prioridades e métricas nativas contínuas. Não expandir modo breve para raciocínio
complexo sem avaliação. Na ausência de saúde positiva, JEV pode demorar até 300 s para retomar
após falhas persistentes. Primeira tentativa falha ainda custa ~2 s; cancelamento nativo/HTTP
continua cooperativo. E2 inteira e ativação original não concluídas; Qt continua LOCAL e retenção
operacional prolongada segue pendente. Não repetir aceites físicos/snapshots sem mudança pertinente.

### Revisão adicional da suíte ampla — cache de memórias

Primeira execução ampla E23 terminou com 2.577 aprovados, 1 falha, 3 pulados e 10 desmarcados,
376,79 s de CLI. A falha `test_multiple_instances_do_not_overwrite_recent_memories` foi reproduzida
em teste determinístico congelando somente metadados do banco/WAL: os dois registros estavam
salvos no SQLite, mas a instância desktop continuava mostrando uma memória antiga. Não foi
confirmada perda dos dados persistidos. Data/tamanho do arquivo não são uma revisão confiável.
Relatórios `full-suite.xml` e `memory-repro.xml` preservados, sem declarar aprovação dessa execução.

Aplicado o mesmo padrão de revisão transacional do estoque às memórias: esquema 4 adiciona
`memory_meta` e triggers de INSERT/UPDATE/DELETE. Não apaga tabelas ou registros. Lista e revisão
são capturadas na mesma transação; assinatura de cache usa identidade do arquivo/revisão, inclusive
para alterações SQL externas. Rollback não avança revisão. Leitura em cache conserva embeddings
e índice quando não houve mudança; uma pergunta sem autorização não passou a consultar memórias.
Migração 3 -> 4, idempotência, rollback, inserção/atualização/exclusão com metadados congelados e
limites/auditoria passaram em **250 testes selecionados**, 25,16 s; há sobreposição com baterias
anteriores. Ruff check/format passou em 12 arquivos alterados. Suíte ampla final aprovada abaixo.

Fontes finais fixadas separadamente em `sources-final.json`, **88 hashes**; mantidos os 86 anteriores
e suas evidências. Piloto anterior encerrado só pelo marcador próprio; script atual `serve_final.py`,
status `server-status-e23-final.json`, encerramento `stop-server-e23-final`, mesmo endereço/ambiente
privado, modelo frio/canais externos desativados. Banco original e bundles não foram substituídos.
Perfis nativos precedem essa correção de cache e não acessavam memórias; nenhuma nova medição
de geração é atribuída à correção.

**Fechamento da revisão final:** suíte `not slow and not integration` passou com **2.581 aprovados,
3 pulados e 10 desmarcados**, 352,60 s de CLI. JUnit `full-suite-verified.xml` e log correspondente;
não substituir o `full-suite.xml` reprovado. Novo aceite TCP final também passou nos 15 cenários,
`e23-tcp-final-acceptance-2026-10-09.json`. Não somar 350/250 aos 2.581 por haver sobreposição.
88 hashes finais conferidos, piloto com fontes atuais, sem modelo carregado ou canais externos.
Consolidado `data/enterprise_baselines/e23-responsiveness-acceptance-2026-10-09.json` fechado,
incluindo medições, falhas/reprodução, migração 3 -> 4 e limites. Original/pairing/documentos
preservados; sem commit/push. As mudanças entram na próxima inicialização da instalação normal;
ativação final dos seus dados e partida completa dessa instalação não foram declaradas concluídas.

**Primeiro pacote pendente: E2.3.2 — perguntas gerais e consultas locais independentes.** Avaliar
contexto/qualidade para uma rota geral sem ferramentas; separar consultas locais determinísticas
da fila pesada e definir prioridades/espera justa; métricas nativas contínuas ainda pendentes.
Pergunta geral sem pedido breve explícito conserva raciocínio. Não ampliar essa política sem
corpus/avaliação. Primeira conexão JEV parada custa ~2 s; recuperação automática pode esperar
até 300 s sem saúde positiva. GPU reconhecida nos ensaios, sem medição de uso percentual/VRAM.
E2 inteira e produção ainda não concluídas; Qt LOCAL, retenção prolongada e cancelamento nativo
cooperativo mantêm os limites anteriores. Preservar piloto/bundles e aceites físicos já registrados.

## Checkpoint para commit e push — 09/10/2026

Usuário autorizou commit e push antes de E2.3.2. Preparado checkpoint cumulativo das fontes,
testes, documentação e limpeza registrada até E2.3.1: a entrega mais recente depende dos módulos
novos e das alterações anteriores de acesso, propriedade, persistência, interfaces e inicialização.
Não é um commit isolado de doze arquivos. Seleção explícita de 242 arquivos; 37 rascunhos da raiz
e medições JSON locais preservados fora do índice. Dados, bancos, modelos, pareamentos, credenciais
e evidências privadas de `.tmp/`/`data/` excluídos. Não houve instalação ou troca de dependências.

Cópia independente formada pelo índice, sem `.env`, dados privados ou scripts avulsos, passou em
**2.581 testes, 3 pulados e 10 desmarcados**, 369,61 s de CLI. Ruff check e format check passaram
no conteúdo Git com LF: 328 arquivos Python. Ajustados somente espaços/indentação de comentário
e quebra de linha de argumento em três arquivos; AST comparada antes/depois e permaneceu igual.
Nenhuma funcionalidade foi revertida. `git diff --cached --check` passou.

`sync_requirements --check` e `lock_requirements --check` passaram no conteúdo versionado com LF.
No diretório Windows, o verificador de lock ainda acusa diferença pelo hash de CRLF; não foi
regenerado o lock nem alteradas bibliotecas para contornar isso. Portabilidade desse verificador
permanece uma pendência operacional separada. Fontes do piloto E23 continuam conferidas e modelo
descarregado; a instalação normal e seus canais não foram reiniciados para esse checkpoint.

Destino de publicação autorizado: `origin`, branch existente `agent/consolida-web-seguranca`.
Checkpoint identificado pelo título `feat: consolida evolução empresarial e responsividade`.
Logs/manifestações locais da preparação em `.tmp/enterprise-plan/checkpoint-20261009/`.
**Primeiro pacote pendente permanece E2.3.2 — perguntas gerais e consultas locais independentes.**
Não incluir os rascunhos preservados automaticamente na próxima entrega nem repetir os testes
amplos deste checkpoint sem alteração ou falha nova que justifique.

## E2.3.2 — perguntas gerais e consultas locais independentes — 09/10/2026

Implementação incremental após o checkpoint publicado `cc11798`. Confirmado: listagens exatas
já evitavam o modelo, mas aguardavam o mesmo worker das respostas demoradas. Perguntas gerais
também preparavam o ReAct, mesmo com zero ferramentas. Não foi confirmado que esses custos
isoladamente explicassem toda a latência do modelo.

`ai/general_response.py` responde com uma chamada, usando o prompt geral, preferências de resposta,
histórico elegível, orçamento de contexto e normalização de mensagens existentes. Não seleciona
especialista/ferramentas, não consulta fontes privadas, não entra no ciclo de tarefa. Raciocínio
continua habilitado por padrão; somente pedido breve explícito usa a política breve anterior.
Pedidos com fontes/anexos/memórias fornecidas e comandos explícitos conservam o fluxo existente.
Cancelamento/prazo são conferidos em cada etapa e durante streaming; stream fecha em término,
falha, repetição e cancelamento. Tags internas divididas entre tokens e raciocínio sem fechamento
não são exibidos. Repetição e limite de saída recebem aviso explícito, sem segunda chamada oculta.

Coordenador ganhou um worker de leitura independente, exclusivo para `TurnPlan.path == read`
permitido pelo modo. Relatórios, escrita, web, navegador e recuperação de memória ficam na fila
anterior. Cada fila tem limite separado de 8 pedidos/2 por identidade e ordem FIFO; somente um
worker em cada fila. Mesma conversa continua com um pedido pendente. A fila local revalida acesso
e modo na execução; `_local_read_only` impede fallback para inferência. Cancelamento remove entradas
das duas filas, encerramento cancela ambas; leitura não substitui o identificador do modelo ativo.
Contextos de identidade, autorização, métricas e entregáveis continuam separados por turno.

Métricas acrescentam `response_prepare`, `module_read` e `lane` (quick/read/model), sem conteúdo.
Reconhecimento de continuação inclui “dele/dela/deles/delas”. Nenhum modelo, dependência ou
configuração global foi alterado. Rascunhos anteriores preservados; sem novo commit/push.

**Validação em andamento:** bateria focada final passou em 154 testes, 23,17 s; suíte ampla em
execução. Primeira bateria teve erros no import de mocks (`ai.agents`); segunda expôs falta do
pronome “deles”. Bateria ampliada depois revelou duas simulações presas ao ReAct e uma asserção
que ignorava o bloco de preferências. Mocks agora apontam à nova rota, mantendo as verificações de
privacidade/continuidade; expectativa exige a pergunta atual uma vez no bloco correto.
Relatórios reprovados preservados em `.tmp/enterprise-plan/E232-general-20261009`.

Ensaio GGUF/Vulkan com seed 42, três perguntas sintéticas e contexto crescente: resposta breve
4,234 s antes/4,146 s depois; explicação 2,007 s/3,153 s; continuação 1,140 s/1,016 s. Uma chamada,
zero ferramentas em cada caso; continuação menciona byte em ambos. Depois: prompt 3.400/3.616/3.945
caracteres, antes 3.523/3.739/4.054. Perfil depois coincidiu parcialmente com testes e não prova
ganho uniforme, percentis ou qualidade geral. Carregamento frio separado: 7,773 s/7,136 s; turnos
medidos com modelo já carregado. Primeira chamada ainda pagou ~2,06 s do JEV indisponível. Contadores
nativos nos relatórios `e232-native-before-2026-10-09.json`/`e232-native-after-2026-10-09.json`.
O primeiro script chamado `profile.py` colidiu com módulo padrão: coletou e salvou as três amostras,
mas o processo terminou com erro de import. Renomeado `measure_native.py`; execução depois terminou
com sucesso. Esse erro permanece no log, não é tratado como aprovação do coletor inicial.

**Pendente para fechar E2.3.2:** suíte ampla, leitura durante inferência nativa/cancelamento real,
aceite TCP no piloto atualizado e registro consolidado. Fontes fixadas em `sources.json`, novo
piloto preparado, ainda não ativado. A instalação normal/canais continuam preservados.

Revisão adicional: primeira suíte ampla terminou com **2.612 aprovados, 2 falhas, 3 pulados,
10 desmarcados**, 378,26 s. As falhas eram simulações do teste de histórico da janela e do teste
de ingresso/limpeza de contexto que continuavam interceptando `loop_react`. Ambas agora simulam
`answer_general`, conservando as asserções de remoção de dados privados e da pergunta duplicada;
os dois testes isolados passaram. Nenhuma asserção de autorização foi removida. Suíte ampla final
em execução; relatório reprovado `full-suite.xml` não deve ser apresentado como aprovado.

Inferência nativa e ferramenta real na cópia privada, sem simular resultados: com o lock de
inferência ocupado, “acesse agenda” concluiu em **206,47 ms** de relógio/194,998 ms no turno,
consulta 6,417 ms, fila 0,377 ms; modelo ainda em execução. Acrescentou zero chamadas ao modelo,
`model_state=not_used`. Cancelamento posterior concluiu em **82,05 ms** e liberou o lock.
Esses números são uma amostra, não percentis/SLA. Geração detalhada atingiu primeiro token em
24,587 s, ainda sem resposta visível antes da interrupção; causa interna desse tempo não foi
separada por contadores nativos nesse ensaio. Não afirmar melhoria dessa demora. O cancelamento
foi medido depois do primeiro chunk nativo, não durante prefill. GPU disponível, camadas -1,
sem fallback CPU; porcentagem de GPU/VRAM não foi medida. Relatório
`e232-native-busy-2026-10-09.json`, script `measure_busy.py`, processo encerrado/modelo liberado.

94 fontes finais fixadas em `sources-verified.json`, incluindo os testes ajustados; manifestos
anteriores preservados. Janela Qt usa a nova rota geral, mas continua com uma resposta ativa;
a fila local independente deste pacote pertence ao coordenador web/canais compartilhados.
Prioridade dentro da fila do modelo, consultas com filtros e qualidade/latência por corpus
continuam pendentes. Não repetir os aceites físicos do WhatsApp/celular já registrados.

**Fechamento E2.3.2:** suíte ampla final passou com **2.614 aprovados, 3 pulados, 10 desmarcados**,
393,95 s de CLI; `full-suite-verified.xml`/log. Ruff check/format passou em 12 arquivos alterados;
`git diff --check` passou. 15 cenários TCP reais passaram com fontes atuais: login, acessos rápidos,
ausência de `acesse`, módulo oculto, PDF, downloads, ACL, revogação e WebSocket. Agenda pela nova
fila `read`, sem autorização extra, modelo não utilizado. Não somar as baterias sobrepostas.

Somente piloto anterior encerrado pelo seu marcador e novo piloto iniciado oculto; PID pai 12616,
`serve.py`, status `server-status-e232.json`, marcador `stop-server-e232`, mesmo runtime privado/8792.
94 hashes conferidos, modelo descarregado/canais externos desativados. Consolidado
`data/enterprise_baselines/e232-responsiveness-acceptance-2026-10-09.json` fechado no escopo,
sem declarar produção pronta. As fontes da instalação normal entrarão na próxima inicialização;
não houve reinício dessa instalação, substituição de dados, pareamento ou novo commit/push.

**Primeiro pendente em E2:** prioridades/espera justa na fila pesada e avaliação de latência/qualidade
para perguntas detalhadas. Medir prefill/raciocínio/decodificação/cache/entrega separadamente,
com corpus frio/quente, antes de alterar modelo ou configurações globais. Depois: filtros/paginação
e concorrência da janela Qt. E2 inteira e ativação/retenção operacional da instalação original
continuam pendentes. Para retomar, ler este fechamento e `docs/PLANO_EVOLUCAO_EMPRESARIAL.md`.

### E2.3.3 — prioridades da fila pesada e respostas detalhadas — 09/10/2026

Pacote fechado no escopo abaixo. `core/chat_scheduling.py` escolhe somente pedidos em espera: perguntas
gerais/conversa têm prioridade interativa; depois de duas interativas, atende uma tarefa que
aguarda. Alterna identidades dentro da classe, mantém FIFO por identidade/classe e promove
o pedido mais antigo ao atingir 30 s. Não interrompe o ativo, não paraleliza inferência nem
altera limites, ordem da conversa, ACL ou autorização de escrita. `priority` e `queue_schedule`
identificam a decisão sem registrar conteúdo. Leituras determinísticas continuam na fila separada.

Perguntas gerais usam uma representação menor das preferências de estilo, mantendo os três
modos/níveis, exemplos, profundidade, continuidade e incerteza. O restante dos prompts mantém
o contrato anterior. Equipe selecionada no Work não inicia múltiplas chamadas para uma pergunta
geral; tarefas explícitas/operacionais continuam elegíveis à equipe. `response_state` distingue
conclusão do fluxo, truncamento, erro e ausência de resposta visível. Isso não certifica verdade
ou qualidade. Respostas parciais ficam marcadas `incomplete` no histórico e não alimentam
extração de fatos; erro/ausência de resposta passam a falha de job. Sem tentativas ocultas.

Corpus sintético versionado em `evals/detailed_answers.py`: representação binária, capacidade
com reserva de tempo e correção na mesma conversa. Script opt-in
`scripts/benchmark_detailed_answers.py --model --samples 2` mede carga fria, primeiro chunk,
prefill e decodificação nativos, primeiro texto público e conclusão do coordenador. Deve rodar
em processo separado, sem outro modelo residente, e usa armazenamento temporário. Nunca exporta
pergunta/resposta, credenciais, IDs de conversas ou anexos. As verificações são presença de fatos,
com fronteiras de palavras; não substituem julgamento humano nem constituem uma nota de qualidade.

203 regressões selecionadas passaram na primeira revisão. Ensaio anterior real com seis turnos
registrou uma saída truncada e uma continuação encerrada pelo prazo de 120 s. O coletor anterior
saiu com erro de assertion após salvar o sexto resultado: não considerar esse processo aprovado;
as amostras salvas permanecem válidas como evidência da falha. Coletor posterior aceita estados
terminais negativos e mede incompletude estrutural. Configuração medida: Qwen3 8B Q4_K_M/Vulkan,
RX 7600, contexto 16.384, batch 1.024, n_gpu_layers -1, saída geral limitada a 1.536 tokens;
nenhum modelo, dependência ou ajuste global foi alterado. Setup do iterador ~2–3 ms, mas prefill
inicial ~22–23 s, geração/raciocínio dominante e continuação ~44 s de prefill. Snapshot de memória
do processo nativo: ~5,70 GiB dedicada e ~1,83 GiB compartilhada; é observação pontual, não prova
de que transferência de VRAM cause a latência. Sem medição de ocupação percentual da GPU.

**Artefatos:** comparação nativa, aceite TCP e suíte ampla encerrados. Pacote privado
`.tmp/enterprise-plan/E233-priorities-20261009`; relatórios locais
`data/enterprise_baselines/e233-detailed-{before,after}-2026-10-09.json`. Fontes dos perfis são
registradas nos próprios relatórios; proteções finais de equipe/EOF/contexto foram validadas
na suíte final e não alteram os caminhos exercitados no perfil. Modelo frio é medido na carga;
os seis turnos usam modelo residente e cache variável, não representam seis inferências frias.

Comparação nativa encerrada: seis turnos antes e seis depois, mesma configuração e seed 42;
sem suíte pesada concorrente. Três casos, duas passagens, na mesma ordem. Não extrapolar para
percentis/SLA nem atribuir toda variação de geração à redução do prompt: tamanho das respostas,
cache e geração do backend variam. A carga fria foi 7,321 s antes e 7,302 s depois.

| Medida (mediana dos seis turnos) | Antes | Depois |
| --- | ---: | ---: |
| Resposta completa/estado terminal | 91,402 s | 75,819 s |
| Primeiro texto visível | 51,331 s | 38,305 s |
| Prefill nativo | 22,349 s | 14,771 s |
| Falhas por prazo | 1 de 6 | 0 de 6 |
| Saídas incompletas, incluindo falha | 2 de 6 | 1 de 6 |

Tempo por caso, passagens 0/1: binário 92,984/89,821 -> 72,291/79,346 s; capacidade
55,249/49,979 -> 49,443/53,807 s; correção 110,603/120,152 -> 105,108/112,078 s. Uma
passagem de capacidade regrediu; a melhoria não é uniforme. Primeiras perguntas sem histórico
tiveram 930/913 tokens de prefill antes, 671/654 depois; ambas reduziram 259 tokens de prompt.
As seis saídas de cada versão passaram nas checagens de presença originais, inclusive parciais;
isso não significa seis respostas corretas e completas. O corpus versionado adicional usa
fronteiras de palavras e verifica “8 bits”, evitando aceitar 215 no lugar de 15 ou um 8 isolado.
Esses critérios mais rigorosos não foram usados retroativamente na medição já salva.

Limites restantes: geração/raciocínio ainda dominam, correções chegaram a 112 s e uma saída
atingiu o limite de 1.536 tokens. Orçamento/prázo proporcional, ensaio de contexto/batch/VRAM
e avaliação humana de respostas completas devem orientar o próximo pacote E3, sem impor
mudanças globais silenciosas. Prioridades atuam só no despacho: pedido ativo continua ocupando
o modelo; pedidos envelhecidos voltam à ordem de antiguidade. Leitura independente e resposta
determinística contornam essa espera. Janela Qt mantém uma resposta ativa, sem fila concorrente
entre conversas; instalação normal, retenção prolongada e canais físicos não foram reativados.

Revisão dos testes: primeira suíte ampla abortou em processamento de eventos Qt, sem JUnit
completo; bateria de 285 em offscreen também abortou e continha falha do teste de inicialização
do benchmark. Essa falha foi reproduzida isoladamente como raiz temporária ausente na fixture
de segurança, corrigida sem ampliar permissões de produção. O bloco de 66 ainda abortou depois
de registrar widgets no qtbot; com animações não relacionadas ao contrato isoladas e streaming
encerrado, os mesmos 66 passaram. Não há diagnóstico nativo conclusivo da violação de acesso;
nenhum código produtivo de UI foi alterado para contornar a falha. Testes de links/entrega mantêm
as assertivas funcionais, registro de widget e fechamento correto.

Revisão ampla seguinte concluiu com 2.652 aprovados, 1 falha, 3 pulados, 10 excluídos,
389,58 s de CLI. Falha: whitelist do JSON de métricas anterior a `response_state`; mantida a
assertiva de campos exatos e atualizado o contrato com o estado padrão sem conteúdo. Seus
12 testes passaram isoladamente. Revisão completa final encerrada, usando Qt offscreen;
não considerar a revisão com falha como suíte aprovada. Logs/JUnits anteriores preservados
no pacote, incluindo `full-suite.log`, `targeted-final.log`, `qt-repro.log` e
`full-suite-verified.xml`. Última revisão muda somente o teste do contrato de métricas.

99 hashes fixam o piloto/TCP final; 100 fixam a suíte incluindo `test_operation_control.py`.
Todos os 99 comuns permanecem idênticos; nenhum código carregado mudou na última revisão.
Piloto final: `serve_final.py`, PID pai 15920, `server-status-e233-final.json`,
`stop-server-e233-final`, `http://localhost:8792/app`. Modelo descarregado, canais externos
desativados. 15 cenários TCP reais passaram na revisão final, mesmo código produtivo já aceito
na primeira bateria; baterias se sobrepõem e não devem ser somadas. Dados originais,
pareamento e 37 rascunhos antigos continuam preservados.

**Fechamento E2.3.3:** suíte final `full-suite-accepted.xml`/log com **2.653 aprovados,
3 pulados, 10 lentos/integração excluídos**, 385,15 s de CLI. Ruff check/format passou
em 23 arquivos Python alterados. Consolidado
`data/enterprise_baselines/e233-responsiveness-acceptance-2026-10-09.json` fechado no escopo,
sem declarar E2 inteira ou produção prontas. E2.3.2 e E2.3.3 compõem o checkpoint Git
solicitado; seleção e hashes em `.tmp/enterprise-plan/E233-priorities-20261009/git-selection.json`,
resultado Git em `git-checkpoint.json` após publicação. Dados, modelos, segredos e rascunhos
não entram na seleção. Fontes da instalação normal entram na próxima inicialização;
não houve reinício da instalação normal, alteração de configuração global ou novo aceite físico.

**Primeiro pendente:** E3.1 — perfil medido do backend/memória e orçamento/prázo proporcional
para respostas detalhadas, articulado com E2: medir contexto/batch/VRAM antes de recomendar
ajustes; comparar respostas completas com avaliação humana, sem suprimir raciocínio por padrão
ou cortar tarefas silenciosamente. E2 ainda tem consultas com filtros/paginação e concorrência
na janela Qt; retenção e ativação da instalação original continuam pendentes. Não repetir
migração ou aceites físicos já aprovados sem mudança pertinente.

## E3.1 fechada no escopo — 09/10/2026

Pacote `.tmp/enterprise-plan/E31-backend-budget-20261009`: orçamento e prazo proporcionais,
contexto efetivo/contagem do template, overrides de carga e telemetria de reserva/memória.
Ensaio padrão real já concluiu seis respostas detalhadas sem truncamento; testes direcionados
de orçamento/cancelamento/classificação passaram. Usuário pediu tratar também a demora excessiva:
foi removida a escolha semântica entre modelos desabilitados e adicionado caminho factual
sem raciocínio prolongado, preservando raciocínio em pedidos complexos.

A primeira série factual revelou que “Defina memória RAM” preparava ferramentas/embeddings;
foi interrompida somente no processo sintético próprio e a classificação foi corrigida.
Logs `simple-thinking.log/.err` são evidência negativa, não ensaio aceito. Série corrigida
serial `bench_series.ps1`, estado `native-series-phase.txt`, logs `*-fixed.log/.err`.
Consolidado: `data/enterprise_baselines/e31-responsiveness-acceptance-2026-10-09.json`.
Suíte aceita `full-suite-accepted.xml`: **2.687 aprovados, 3 pulados, 10 excluídos**,
400,89 s de CLI; cobertura **75,28%**. Ruff check/format em 25 arquivos Python passou.
108 fontes verificadas; 37 rascunhos antigos preservados. A primeira suíte completa teve
uma incompatibilidade de configuração visual antiga, corrigida e coberta na execução final.

Modelo real Qwen3 8B/Vulkan/RX 7600: controle factual versus caminho rápido, seis turnos por
versão, mesmos hashes/configuração/seed, modelo carregado: mediana completa **18,098 -> 6,989 s**
(~61% menor); primeira saída visível **7,057 -> 0,200 s**. No último ensaio, três simples:
6,868 s/0,196 s; três detalhadas: 44,564 s/17,598 s. Todos completos, checagens de presença
de fatos aprovadas. Carga fria ~7–8 s foi separada. Não são SLA ou certificado de qualidade.
O ensaio nativo final precedeu somente ajustes de compatibilidade visual e nomenclatura
diagnóstica, sem mudança na inferência geral; a suíte aceita cobre o código final.

Perfis batch 512/contexto 24k têm só três casos cada; sem vantagem clara no batch menor,
e 24k com maior espera/memória compartilhada na amostra. Nenhum ajuste global adotado.
As alocações GPU pontuais não são uso percentual/prova de causa da latência. Resumo do binding
é parcial e pode omitir Vulkan; contagem real de camadas offloaded não está disponível.
Cancelamento nativo segue cooperativo entre etapas. Dados e pareamento preservados,
instalação normal não reiniciada; ativação do código na próxima inicialização normal.

Checkpoint Git autorizado: seleção em `E31-backend-budget-20261009/git-selection.json`,
resultado em `git-checkpoint.json` após publicação. Não incluir artefatos locais ou rascunhos.
**Primeiro pendente: E3.2 — contexto/cache e orçamento de agentes/documentos por hardware**:
medir ferramentas/RAG, saídas extensas e reutilização de contexto com corpus maior e revisão
humana; confirmar microbatch/KV antes de ajustes globais. E2, E3 inteira, retenção e ativação
original continuam em andamento; não repetir aceites físicos sem mudança pertinente.

## E3.2 — contexto/cache e agentes/documentos (09/10/2026, fechada no escopo)

Pacote `.tmp/enterprise-plan/E32-context-20261009`. Limite por iteração usa contexto real,
template nativo com esquemas de ferramentas e memória de trabalho, reserva de saída e
prazo da sessão. Estimativa declarada quando o formato não permite contagem nativa. Corte
remove trocas completas, preservando chamada/resultado e as trocas recentes. Esquemas são
contados uma vez no corte, em vez de recomputar os prefixos quadraticamente.

Cache somente do template compilado, invalidado por modelo/template/tokens e descarregamento;
não guarda conteúdo ou resultados privados. Busca RAG verifica cancelamento no lock, antes/
depois de embedding e reranking; timeout não é registrado como falha no circuit breaker.
Reranker sempre local. Falha estruturada de ferramenta não vira fato confirmado. Documento
cortado pelo orçamento recebe aviso de trecho parcial no contexto e no status ao usuário.

Benchmark opt-in `scripts/benchmark_agent_context.py`: somente documento/ferramenta sintéticos,
sem executar ferramenta ou canal. Três rodadas com raciocínio, checagem do número 15 e conclusão
normal: prefixo residente 1.691/41/41 tokens de prefill; controle com reset 1.692 por rodada.
Mediana da contagem 15,6 ms recompilando versus 1,9 ms reutilizando template. Resposta completa
15,16 s no primeiro ensaio com prefixo versus 12,36 s no controle: não demonstrou ganho terminal;
decodificação varia e a amostra não representa percentis/SLA. Não afirmar aceleração geral do KV.
Primeiro controle sem raciocínio errou o cálculo (18 em vez de 15), preservado como evidência
negativa; agentes complexos continuam com raciocínio. Outra série de reset coincidiu com testes
e não é usada para comparação; controle aceito `native-reset-idle.log` sem concorrência sintética.

Diagnóstico real confirmou contexto 16.384, batch 1.024, microbatch 512 e parâmetros KV K/V = 1
(f16), sem fallback CPU. Parâmetros KV não provam localização nem bytes alocados. Nenhum perfil
global foi alterado. A última correção do diagnóstico aceita ponteiro inteiro do binding;
probe real em `native-diagnostics.json`; não modifica inferência.

107 testes direcionados e 20 de diagnóstico/CLI passaram (baterias sobrepostas não se somam).
340 fontes fixadas em `sources-final.json`, 37 rascunhos preservados. Suíte ampla/cobertura
aceita junto à E4.1: **2.747 aprovados, 3 pulados, 10 excluídos**, **75,39%** de cobertura
em 411,27 s. Tentativas reprovadas permanecem como evidência. Ruff check/format nos 18 Python.

## E4.1 — consultas empresariais com filtros seguros (09/10/2026, fechada no escopo)

Parser compartilhado de leitura reconhece estoque abaixo do mínimo (estritamente menor),
reposição (mantém regra existente incluindo igualdade), e busca textual explícita entre aspas
em clientes/fornecedores. Exemplos: `acesse estoque e liste itens abaixo do mínimo`;
`acesse clientes e busque clientes por "Marília"`; `acesse fornecedores e liste fornecedores
contendo "Aço"`. Preserva acentos do termo; não presume que busca textual seja filtro de cidade,
status ou categoria. Pedido composto, filtro não reconhecido ou termo vazio mantém o modelo.

Fonte diferente da liberada e leitura sem `acesse` permanecem bloqueadas. Texto entre aspas
é dado de busca, sem executar comandos contidos nele. Sidebar não concede nem impede o acesso.
Inventário só usa a resposta de listagem geral quando a ferramenta é `listar_estoque`; o novo
filtro não pode cair nessa resposta e perder seus argumentos. Sem agentes, embeddings, memória
ou RAG nas consultas reconhecidas. Fluxos de escrita mantêm aprovação.

217 regressões direcionadas passaram; depois, 145 de janela/política/estoque (sobrepostas) também.
Benchmark `filtered-local.json`: serviços/persistência/coordenador reais em cópia sintética,
sem modelo/transporte real, três amostras: estoque 171,231 ms; clientes 169,910 ms; fornecedores
169,183 ms de mediana até resposta completa. Corpus pequeno, não é SLA nem teste de base grande.
PDF/DOCX sintéticos e preenchimento de formulário também passaram no benchmark existente.

Primeira suíte ampla da E3.2 encontrou proteção excessiva de mensagens antigas órfãs; agora
protege grupos das duas últimas perguntas em vez de quatro mensagens arbitrárias. Tentativa
reprovada preservada. Suíte ampla conjunta E3.2/E4.1 passou com fontes fixadas.
Consolidado: `data/enterprise_baselines/e32-e41-responsiveness-acceptance-2026-10-09.json`.
Configuração global intacta e nenhuma ativação/reinício na instalação normal. Documento parcial
continua exigindo cobertura integral futura; trajetória longa de uma única pergunta pode atingir
o contexto e falhar explicitamente. Não declarar sucesso de tarefas documentais completas.
Checkpoint autorizado em `E32-context-20261009/git-selection.json` e `git-checkpoint.json`.
Próximo pacote técnico: **E4.2 — consultas paginadas e filtros estruturados**, evitando carregar
todos os registros para mostrar uma página; depois ampliar agenda e os demais módulos da matriz.


## E4.2 — páginas e períodos (09/10/2026; fechada no escopo em 10/10/2026)

Pacote `.tmp/enterprise-plan/E42-pagination-20261009`. Paginação SQL em clientes/fornecedores
com limite + 1 para identificar continuação, desserialização apenas da página e filtros exatos.
Mantidas regras de busca Unicode e campos anteriores; `%`, `_` e aspas são dados literais.
Permissões de conta/módulo verificadas no serviço, sem liberar fonte por cache/sidebar/histórico.
Formato informa parcialidade e diferencia página vazia de cadastro vazio. Não altera CRUD nem
listagens completas consumidas pelas telas e exportações. Não há alteração de esquema/modelo.

Controle verifica cancelamento na espera pelo lock e no progress handler SQL, propaga a
exceção original e limpa handler/lock em falha. Listagens completas preservadas também checam
cancelamento entre registros. Busy timeout da conexão SQLite permanece 10 s; uma espera nativa
por escritor não tem interrupção imediata demonstrada. Ordenação empresarial de datas textuais
mantém o comportamento legado; correção cronológica fora da agenda ainda pendente.

Agenda: períodos civis e intervalos inclusivos; datas inválidas/misturadas falham antes da leitura.
Referências internas continuam fora do texto ao usuário. Uma regressão nova encontrou «hoje»
levando leitura exata ao modo pesquisador; decisão agora usa a fonte comprovada para o atalho,
preservando seleção explícita e política do modo. Tentativa com três falhas preservada; rerun
aceito: 404 testes direcionados em 40,16 s. Nenhum resultado antigo foi escondido ou editado.

Benchmark de serviços com 10 mil registros, três amostras e checagem de IDs: redução de tempo
na primeira página e de alocação Python; resultado final em `benchmark-final-10000.json`.
Leitura/coordenador reais em corpus pequeno, sem transporte/modelo, em `coordinator-final.json`.
Tempos sem tracemalloc; pico Python em chamada separada. Não mede memória nativa SQLite,
base empresarial real, latência fria/quente de modelo ou SLA. Suíte ampla aceita no fechamento abaixo.


Medição final sem concorrência com testes, 10 mil registros por módulo, três amostras:

| Consulta | Algoritmo completo anterior (ms) | Página SQL (ms) |
| --- | ---: | ---: |
| Clientes: primeira página | 80,44 | 10,80 |
| Clientes: texto Unicode | 82,89 | 27,52 |
| Clientes: status exato | 80,83 | 18,13 |
| Fornecedores: primeira página | 75,44 | 11,92 |
| Fornecedores: texto Unicode | 78,73 | 35,88 |
| Fornecedores: status exato | 78,00 | 14,06 |

Pico Python da primeira página: clientes 8.043.640 -> 58.321 bytes; fornecedores
6.103.642 -> 53.495 bytes. Compara os dois algoritmos no mesmo código/ambiente, com controle
de cancelamento habilitado; não compara instalações ou releases antigas diferentes.
Coordenador/serviços/persistência reais, corpus pequeno, três amostras: clientes status
170,152 ms, fornecedores status 169,127 ms, segunda página vazia 169,908 ms, agenda hoje
171,309 ms e amanhã 172,478 ms; todos sem modelo. PDF/DOCX e formulário sintéticos preservados.

Suíte ampla conjunta concluída com 343 fontes fixadas em `sources-final.json`; 37 rascunhos
e configuração local idênticos ao checkpoint anterior. Ruff check/format em 14 arquivos Python.


A primeira suíte ampla desta etapa terminou com 2.860 aprovados e duas expectativas antigas
reprovadas: listagens para amanhã eram obrigadas a ir ao modelo. Atualizados apenas esses dois
casos para o filtro novo; compostos permanecem fora do atalho. Log/XML/cobertura em
`full-suite-initial.*` / `coverage-initial.json`; 240 testes de compatibilidade passaram.
Rerun amplo aceito no fechamento abaixo, com 343 fontes fixadas novamente. Não usar a execução inicial como
aceite. A lista de publicação inclui agora 15 Python e dois documentos.

Inspeção do próximo pacote confirmou em base isolada que datas empresariais DD/MM e ISO eram
ordenadas como texto: 30/09 aparecia antes de 01/10. Probe funcional sem medição de tempo em
`E43-consumers-20261009/date-order-probe.json`. Corrigir e medir após este checkpoint, junto aos
contratos de paginação dos consumidores; sem ativar cortes silenciosos nas telas existentes.


Fechamento em 10/10/2026: **2.862 aprovados, 3 pulados, 10 excluídos**;
cobertura **75.55%**, duração total da suíte 411,97 s (384,01 s no XML dos testes). Uma execução foi interrompida
sem XML final; log preservado em `full-suite-interrupted.log`, sem considerá-la aceita.
Execução completa em `full-suite-accepted.*` / `coverage-accepted.json`; 343 fontes verificadas,
37 rascunhos e configuração local preservados. Ruff check/format nos 15 arquivos Python.
Consolidação privada em `data/enterprise_baselines/e42-pagination-acceptance-2026-10-09.json`.
Instalação normal não reiniciada; esta etapa não comprova SLA/modelo/transporte reais.

**Primeiro pendente: E4.3.1 — ordenação cronológica e contrato HTTP paginado opcional**.
Depois E4.3.2: consumidores web/janela e agenda SQL; E5: critérios de conclusão e fontes.
E4.2 está fechada no escopo descrito, sem declarar E4 ou o piloto inteiro concluído.

## E4.3.1 — ordenação e contrato HTTP (10/10/2026, fechada no escopo)

Quatro arquivos de produção e um teste novo. Sem migração de esquema, mudança de modelo,
configuração global ou reinício. Ordenação SQL usa chave cronológica para DD/MM e ISO,
retém desconhecidos no final e desempata por rowid; lista inteira e página têm a mesma ordem.
Filtro de tipo “Outro” inclui clientes legados sem tipo, conforme o valor já mostrado.
Wrapper compartilhado de páginas formata as mesmas informações dos serviços existentes.

Paginação HTTP opcional em `/api/v1/customers` e `/api/v1/suppliers`; metadados de continuação,
count da página, filtros exatos e validação 422 anterior à leitura. Resposta sem parâmetros
continua completa com as mesmas chaves. Testes proíbem listagem completa no caminho paginado,
verificam conta 403, grant do turno, Unicode/literais, meses/anos e frações de segundo.
Inicial: 58 testes passaram; bateria ampliada: 562 passaram em 55,02 s. Revisão adicional para
frações ISO/default legado: 57 passaram em 13,85 s. Erro de comando com arquivo de teste
inexistente preservado em `targeted-command-error.*` (zero testes), sem considerá-lo validado.
Ruff check/format dos cinco Python passou. Versão final fixada em 344 fontes para suíte ampla.

Benchmark final, 10 mil registros por módulo, três amostras, mesmos IDs entre os algoritmos:

| Consulta | Materialização completa na versão atual (ms) | Página SQL (ms) |
| --- | ---: | ---: |
| Clientes: primeira página | 110,06 | 21,65 |
| Clientes: texto Unicode | 115,60 | 29,56 |
| Clientes: status exato | 112,14 | 24,36 |
| Fornecedores: primeira página | 82,82 | 13,02 |
| Fornecedores: texto Unicode | 86,10 | 38,02 |
| Fornecedores: status exato | 85,15 | 14,27 |

Ordenação correta custa SQL adicional; comparação entre E4.2 e E4.3 não é benchmark isolado
com garantia estatística. Coordenador/serviços reais em corpus pequeno: medianas clientes status
167,681 ms, fornecedores status 167,238 ms, página dois 167,609 ms, agenda hoje 168,507 ms e
amanhã 167,210 ms, todos sem modelo. Não mede inferência, transporte live, métricas web, UI com
base grande, multiusuário ou SLA. Dados privados/pareamento e 37 rascunhos mantidos.

Consumidores pendentes: web procura em valores exibidos e calcula métricas sobre coleção
completa; não substituir silenciosamente por uma página ou busca de escopo diferente. Janela
carrega lista em Qt e busca a cada tecla; precisa worker/debounce e preservar seleção ao salvar.
Agenda permanece materializada. SQL ainda examina/ordena registros, sem índice cronológico novo;
offset entre chamadas pode mudar sob gravações concorrentes. Ocupação por escritor continua
limitada a 10 s, sem cancelamento imediato demonstrado desse caminho nativo.

Fechamento: **2.885 aprovados, 3 pulados, 10 excluídos**; cobertura **75,57%**, duração
total 406,04 s (383,72 s no XML). Fontes verificadas: 344; rascunhos: 37, intactos;
configuração local mantida. Evidência `full-suite-accepted.*` / `coverage-accepted.json` e
`data/enterprise_baselines/e431-consumers-acceptance-2026-10-10.json`.
Publicação restrita a quatro fontes de produção, um teste novo e dois registros do plano.
Normalização de datas não grava/migra dados; instalações abertas precisam do próximo início.
Retomada: E4.3.2, começando por medir interpretação de datas; depois consumidores e agenda SQL.

## E4.3.2a — custo de datas da agenda (10/10/2026, fechada no escopo)

O parser fazia até oito tentativas strptime, mesmo para formas comuns. Snapshot exato da função
antes da alteração em `E432-agenda-20261010/parser_before.py`, base c87ba4a. Sem alteração de
esquema, formatos aceitos, cache global, dependências, modelo ou configuração. Dois Python e
dois registros do plano. Formatos de comprimento comum usam padrões compilados/datetime;
demais formas seguem o caminho anterior. Validação de calendário/hora continua estrita.

Compatibilidade: ano curto e regra 68/69, campos sem zero, espaços/às, data/hora ISO e brasileira,
dia atual por requisição, data inválida e rejeição de segundos em hora isolada/offset/frações.
374 testes direcionados passaram; após ajuste por comprimento para evitar custo adicional
desnecessário nos formatos antigos, 46 testes do parser passaram. Ruff check/format passou.

Medições sem concorrência com testes, três amostras de 10 mil chamadas; mesma função antiga
preservada e mesma semântica, só o parser varia:

| Caso | Parser anterior (ms) | Parser atual (ms) |
| --- | ---: | ---: |
| DD/MM, hora/minuto | 73,05 | 38,98 |
| DD/MM, apenas data | 157,52 | 32,04 |
| ISO, hora/minuto | 197,77 | 40,69 |
| ISO, apenas data | 649,27 | 33,93 |
| Ano curto legado | 138,33 | 140,78 |
| Data impossível DD/MM | 734,80 | 45,09 |

Ano curto não ganhou; três amostras não demonstram significância estatística. Experimento
anterior ao filtro de comprimento preservado em `benchmark-before-length-gate.*`; baseline
isolado em `benchmark-baseline.*`. Versão final em `benchmark-final.*`, com hash do código.

Consulta real AgendaService + SQLite, 10 mil compromissos sintéticos ISO, dia inclusivo:
medianas **892,85 -> 194,22 ms**, mesmos **357 IDs**. Inclui SQL, materialização, interpretação,
montagem/ordenação de eventos e filtro de período; não inclui modelo/canal/interface. Seeds,
configuração e banco próprios temporários; limpeza restrita ao diretório criado. SQL continua
percorrendo registros e a coleção toda é materializada. Não é SLA ou aceite em outra máquina.

Suíte ampla final com 345 fontes fixadas em `sources-final.json`; 37 rascunhos/configuração
local preservados. Não fechar E4.3.2 inteira: paginação de agenda e consumidores continua
pendente, inclusive métricas globais e busca nos campos exibidos da web; worker/debounce,
cancelamento, resultados atrasados, erros e seleção após salvar na janela.

Fechamento: **2.931 aprovados, 3 pulados, 10 excluídos**; cobertura **75,59%**;
402,46 s de suíte total. Fontes verificadas: 345; rascunhos preservados: 37; configuração
local mantida. XML/log/cobertura finais no pacote; consolidação em
`data/enterprise_baselines/e432a-agenda-acceptance-2026-10-10.json`.
Publicação limitada a core/agenda.py, teste novo e dois registros do plano. Não reiniciada
a instalação normal. Primeiro pendente: E4.3.2b, consumidores; agenda SQL e E5 na sequência.

## E4.3.2b.1 — janela paginada (10/10/2026, fechada no escopo)

Base 2880e7690d2f398d5cad52e27455f58ebf3033b6. Alterações restritas a cadastros na janela:
core/business_records.py, core/suppliers.py, ui/dialogs.py, novos workers/page_query.py, ui/paged_records.py,
tests/test_paged_dialogs.py e estes dois registros. Não incluir 37 rascunhos preexistentes.
Consulta SQL limitada a 50 registros, cancelamento cooperativo, worker único por diálogo,
fila com somente a busca mais recente, debounce 200 ms e entrega Qt com contexto autorizado.
Seleção lê cache autorizado da página, sem consulta síncrona; getter limitado por módulo para
repor seleção salva fora da página. Novo limpa o item corrente antes de salvar, evitando
sobrescrever o registro anteriormente selecionado. Escritas mantêm contexto/permissão do dono.

169 aprovados/2 pulados nos testes direcionados. Casos: identidade entre sinais, papel revogado,
acesso não concedido, viewer sem escrita, resultados atrasados, falha sem exposição de dados,
recuperação, página/busca sem leitura completa, seleção em cache, salvar fora da página, Novo,
inicialização preguiçosa fora da thread Qt e fechamento durante leitura. Falhas iniciais no
fechamento de janela oculta corrigidas; logs/XML negativos mantidos.

Revisão após o congelamento encontrou getter de fornecedor esperando RLock sem cancelamento.
Reprodução negativa em lock-deadline-before.xml: um teste falhou no lock, prazo expirado já
passou. Getter corrigido para cancellable_lock; rodada final: **174 aprovados/2 pulados**,
23,46 s, incluindo fornecedores. Suíte ampla inicial interrompida deliberadamente para incorporar
a correção, log `full-suite-before-getter-fix-interrupted.log`, sem XML/aceite. Manifesto anterior
preservado; novo congelamento inclui 348 fontes, 37 rascunhos e configuração local intactos.

Prévia SQL/Qt offscreen: 10 mil clientes sintéticos, uma amostra, construtor 12,2678 ms e
página pronta 49,4449 ms. A primeira imagem tinha fontes ausentes; script passou a carregar
Segoe UI local apenas nesse processo. Prévia final da página 2 inspecionada. Não mede modelo,
rede, GPU, canal nem instalação real; não é distribuição de latência. Suíte ampla concluída abaixo.
Benchmark antes/depois em processo isolado, mesmo banco preparado com 10 mil registros/módulo,
três amostras alternadas. Snapshot exato ui/dialogs.py da base 2880e76 em dialogs-before.py.
Clientes: construtor **425,44 -> 4,17 ms**, pronto **425,44 -> 29,03 ms**; fornecedores:
**343,83 -> 3,42 ms** e **343,84 -> 23,07 ms**. Antes renderizava 10 mil linhas; agora primeira
página de 50 e navegação testada separadamente. Medição quente de Qt/SQL offscreen, sem modelo,
p95, memória nativa, concorrência de testes ou aceite na instalação normal. Não é SLA.
Pacote `.tmp/enterprise-plan/E432b-ui-20261010`; não modificar fontes enquanto a suíte roda.
Próximos: consumidores web com métricas/busca compatíveis, agenda SQL, E5. Não afirmar cancelamento
instantâneo de espera nativa SQLite nem que todas as gravações migraram para workers.

Fechamento final: **2.951 aprovados, 3 pulados, 10 excluídos; cobertura 75,86%; 471,48 s**.
348 fontes/37 rascunhos/configuração verificados por hash. Consolidação em
`data/enterprise_baselines/e432b1-windows-pages-acceptance-2026-10-10.json`, XML/log/cobertura no
pacote. Publicação de oito arquivos; sem reiniciar instalação normal. Próximo recorte:
E4.3.2b.2, contrato HTTP opt-in de visualização com página e indicadores no mesmo snapshot,
sem materializar coleção inteira e preservando busca/status/defaults/ordem da web. Depois
consumidor web cancelável; agenda SQL/E5 na sequência. Detalhes de retomada em next-web-contract.md
do pacote, sem considerar essa nota implementação.

## E4.3.2b.2 — leitura de visualização web (10/10/2026, fechada no escopo)

Base 4098585c6651bbf22903b03cecedf31f4d98fa6c. Cinco arquivos de produção: novo
core/relationship_views.py, core/business_records.py, core/suppliers.py, core/relationships.py,
core/web_api/relationships.py; novo teste e estes dois registros. /customers/view e /suppliers/view
com SQL parametrizado, metadados globais e página no mesmo BEGIN de leitura. Até limit+1
payloads retornam do SQL; só limit registros viram DTOs. Colunas/ordem reproduzem Object.values
do DTO, sem ler outro módulo. Total de cadastro não se confunde com itens da página.

144 aprovados na rodada de regressões relacionadas; 56 testes finais de contrato após incluir
falha SQL sem sucesso vazio e recuperação do lock/transação. 2 falhas iniciais eram erro de
fixture (headers dict chamado como função), corrigido; logs/XML negativos preservados. Escopo/
permissão, HTTP 403/422 antes do serviço, fonte recusada sem factory, concorrência de writer WAL,
cancelamento após indicadores, caracteres literais e defaults/null cobertos. Ruff check/format
passou. Suíte ampla/finalização registradas no fechamento abaixo.

Bench antes da contagem opcional mostrou custo em fornecedores: busca telefone ~129,84 ->
145,34 ms. Evidência em benchmark-before-optional-count.*. Contagem de busca livre agora só
com count_matches=true; valor padrão filtered_count=null, mantendo has_more e métricas globais.
Sem busca livre, contagem simples disponível. Testes garantem mesmas linhas/indicadores nas
duas opções, sem fingir resultado vazio quando total filtrado é desconhecido.

Versão final, três amostras alternadas, 10 mil registros/módulo; lista completa + cálculo Python
equivalente à web versus novo SQL, mesmas saídas de indicadores/IDs/has_more:

| Módulo / caso | Antes (ms) | Atual (ms) |
| --- | ---: | ---: |
| Clientes inicial | 129,69 | 44,32 |
| Clientes telefone padrão | 141,18 | 80,10 |
| Clientes telefone com contagem | 149,35 | 136,66 |
| Clientes status | 125,81 | 42,15 |
| Fornecedores inicial | 111,65 | 38,55 |
| Fornecedores telefone padrão | 130,37 | 88,51 |
| Fornecedores telefone com contagem | 125,46 | 144,34 |
| Fornecedores status | 112,38 | 41,31 |

Contagem exata de busca em fornecedores continua mais lenta. Não extrapolar para todo hardware,
frontend ou resposta do modelo. Pico Python medido separadamente por tracemalloc: clientes
~14,4 MB -> 62–65 KB, fornecedores ~9,9 MB -> 63–67 KB; memória nativa SQL não medida.
Estatísticas ainda têm varredura SQL; não foi criado índice/cache global nem migração de esquema.
Pacote .tmp/enterprise-plan/E432b-web-20261010; preservar hashes/configuração/37 rascunhos.
Próximo consumidor web; cancelamento vinculado ao controle existe no serviço, desconexão HTTP
e frontend ainda pendentes. Agenda SQL e E5 na sequência. Instalação normal não reiniciada.

Fechamento: **3.007 aprovados, 3 pulados, 10 excluídos; cobertura 75,91%; 480,05 s**.
350 fontes/37 rascunhos/.env verificados; consolidação em
`data/enterprise_baselines/e432b2-web-view-acceptance-2026-10-10.json`. Oito arquivos
selecionados para publicação. Nenhuma ativação/reinício normal. Primeiro pendente:
**E4.3.2b.3a, cancelamento HTTP e prazo**; depois **b.3b, consumidor web** com preservação
da busca/indicadores/seleção e fallback para instalação ainda com backend antigo. Preparação
em next-consumer-contract.md do pacote; não é implementação. Agenda SQL e E5 na sequência.

## E4.3.2b.3a — leitura HTTP cancelável (10/10/2026, fechado no escopo)

Base 4ddc50cd0175cbae2cbe9eb0732e9f1b66039b37. Novo core/web_api/read_control.py,
core/web_api/relationships.py, core/web_api/__main__.py, novo tests/test_http_read_control.py,
estes dois registros. Endpoints de visualização viram async e usam threadpool com contexto
copiado; watcher recebe desconexão real/request cancelado, timeout 30 s inclui espera na fila,
cancel Event propaga controle às leituras. Trabalho atrasado não é entregue, futuras recuperadas
sem erro órfão e fila abandonada retirada. Não reutilizar esse mecanismo para cancelar mutações.

88 testes iniciais passaram. Após ampliar controle da fila/prazo, 150 regressões relacionadas
passaram; grant do turno e limites do lançador acrescentados depois: 14 testes finais passaram.
Ruff passou; falha transitória do formatador (arquivo mapeado no Windows) não exigiu fechar
processos nem reverter alterações; diff conferido e nova execução passou. SQL/páginas/indicadores
mantêm código validado no pacote anterior. Funções sanitizam erro e logam só classe da exceção.
GUI já tinha access_log=False; CLI em HTTP/HTTPS agora também evita URLs com busca privada.

Aceite socket-acceptance.*: servidor próprio, apenas loopback, Uvicorn e router real; leitor
sintético em loop cooperativo. Desconexão TCP encerrou worker em **69,9383 ms**, uma amostra.
Não usa dados/modelo/documentos reais nem app/autenticação normal; conta/grant verificados em
regressões separadas. Não mede SQLite busy_timeout nativo. Servidor/socket próprios encerrados.
No caso de fila ocupada, testes com pool simulado comprovam descarte sem iniciar leitura.

Suíte ampla: 3.019 aprovados, 3 pulados, 10 desmarcados; 453,99 s; cobertura 75,97%.
352 fontes/37 rascunhos/.env conferidos; consolidação privada em
data/enterprise_baselines/e432b3a-http-cancel-acceptance-2026-10-10.json. Seis arquivos
selecionados para publicação. Pacote .tmp/enterprise-plan/E432b-http-cancel-20261010.
Primeiro pendente b.3b consumidor web com
debounce, navegação, indicadores globais, seleção, erro e limpeza de dados no logout/contexto.
Prever fallback 404/405 para backend antigo: assets servidos podem atualizar antes do reinício
da instalação normal. Não ativar dependência nova nem reiniciar serviço/WhatsApp sem necessidade.
Agenda SQL/E5 ainda pendentes.

## E4.3.2b.3b — consumidor web paginado (10/10/2026, validação automatizada concluída; publicação pendente)

Base ce7c3bdd40f2809d34f799780fe802d63c8b28d9. Três assets web, novo
tests/test_relationship_frontend.py e tests/js/relationships.test.cjs, estes dois registros.
Página 50 via /view, debounce 200 ms, AbortController/sequence/contexto, cancelamento/prazo 31 s,
indicadores globais e total filtrado opcional, controles antes da tabela. Limpeza de dados e
formulário na troca de tela/conta/logout/erro; polling não cancela leitura longa. Mutações
capturam kind/ID; resposta de formulário fechado não interfere no novo. Pin do registro salvo
fora da página identificado sem inflar total. Viewer bloqueado no consumidor, backend mantém ACL.
Fallback só 404/405 preserva instalação com backend antigo; ainda lê lista inteira nesse caminho.

152 regressões relacionadas passaram antes dos últimos cenários/polling. Node final: 19 passaram.
As 2 falhas iniciais eram método toggleAttribute ausente no fake DOM, não falha de produção.
Novo teste cobre polling durante leitura/debounce; inspeção também corrigiu indicador de loading
ao descartar resposta após troca de conta/disponibilidade sem evento de navegação.
Chromium real + assets reais/API fictícia interceptada: navegação, busca, formulário/save/pin,
troca de módulo e layout 390 px sem overflow/pageerror. Screenshots inspecionados. Primeiro
lançamento não encontrou versão 1234; usou 1228 já instalada sem mudar dependências. Captura
mobile aguarda fim da transição da sidebar para não interpretar frame intermediária como defeito.

Benchmark real do DOM/layout + duas animation frames, três amostras alternadas: 1.829,40 →
41,50 ms medianos. Antigo desenha 10 mil linhas, novo primeira página de 50 com métricas globais;
navegação validada em separado. Não é SQL/rede/modelo/tempo de resposta do assistente/SLA.
Scripts/artefatos privados .tmp/enterprise-plan/E432b-frontend-20261010; nenhum serviço normal,
documento/conta real, WhatsApp, modelo/configuração global/dependência alterados.
Fechamento de testes registrado em 11/10/2026: `consolidate.py` executado com Python da `.venv`,
saída 0. `full-suite-accepted.xml`/log: **3.020 aprovados, 3 pulados, 10 excluídos, 492,22 s**;
cobertura **75,966%**. Cenários Node finais: **19 aprovados, zero falhas**. Relatório verificou
357 fontes e os 37 rascunhos preservados, além da configuração da máquina, antes destas duas
edições documentais. Relatório privado em
`data/enterprise_baselines/e432b3b-frontend-acceptance-2026-10-10.json`.
Escopo dos testes: funções reais de UI sob DOM/fetch sintéticos, Chromium com API interceptada,
contratos Python; não houve teste de integração da interface contra o backend/autenticação real,
modelo, GPU, WhatsApp ou operação do usuário. A fallback 404/405 do servidor antigo continua
transferindo a coleção completa. O arquivo da suíte registra avisos de depreciação; não afetam
a contagem de aprovados, mas precisam acompanhamento de dependências.
As duas documentações não pertencem ao manifesto das 357 fontes; hashes de fechamento
são registrados separadamente sem alterar o manifesto original de código validado. Commit/push/publicação não executados,
pois o plano exige autorização específica; instalação normal, dados, modelos, .env e canais
intactos. Primeiro pendente técnico: **E4.3.3 — paginação SQL da agenda**, preservando formatos
legados, intervalo inclusivo, isolamento/`acesse` e resultados estáveis. E5, aceite físico de E1
e validação humana continuam pendentes.

## E4.3.3a — filtragem SQL por datas da agenda (11/10/2026, validada no escopo)

**Estado:** primeiro recorte de E4.3.3 concluído e validado; E4.3.3b, E4 e aceite físico
ainda pendentes. Pacote local: `E433-agenda-sql-20261011` dentro de
`.tmp/enterprise-plan`. Ponto de partida: ce7c3bdd40f2809d34f799780fe802d63c8b28d9,
com o consumidor web E4.3.2b.3b anterior ainda sem commit. Antes da alteração,
`initialize.py` validou 357 fontes e 37 rascunhos e copiou cinco arquivos de
código/plano para `snapshots`; não executou migração nem tocou em bancos reais.

**Arquivos deste recorte:** `core/agenda.py`, `core/business_records.py` e novo
`tests/test_agenda_sql.py`. A consulta de intervalo inclusivo agora utiliza UDF
local registrada na conexão SQLite para o mesmo parser de datas da agenda,
incluindo variantes legadas/ISO, acentos e apenas HH:MM relativo ao dia atual.
A condição parametrizada limita módulo, datas e status; resulta em ordenação
por horário e desempate pelo mesmo contrato anterior. Somente linhas do período
são desserializadas como registros Python. Listagem inteira antiga fica disponível
para consumidores que ainda a exigem, sem paginação silenciosa. `acesse agenda`,
permissões da conta e cancelamento cooperativo permanecem obrigatórios.
Não houve alteração de schema, modelos, configuração global, dependências ou rede.

**Validação:** Python 3.14.4/.venv, 5 testes novos; 134 regressões de agenda/
autorização aprovadas em 20,52 s, zero falhas. Ruff check e format --check
nos três Python e `git diff --check` aprovados. Execução geral sem slow,
integration/real_model, código de saída 0: **3.025 aprovados, 3 pulados,
10 excluídos; cobertura 75,99%; 395,78 s**. 358 fontes fixadas no manifesto
final, 37 rascunhos e hash de .env intactos. Evidências em `full-suite.log`,
`full-suite.xml`, `coverage.json`, `sources-final.json` e consolidação privada
`data/enterprise_baselines/e433a-agenda-sql-acceptance-2026-10-11.json`.
A primeira execução do consolidador reprovou apenas a interpretação de
log PowerShell UTF-16 (não um teste do código); leitura de encoding corrigida
no utilitário privado e consolidação aprovada, sem repetir/alterar suíte.

**Medição isolada:** SQLite real temporário com 10 mil compromissos sintéticos
em três formatos mistos, três amostras alternadas por caminho. Mesmo conjunto
de 325 IDs e mesma ordem. Medianas anterior **255,112 ms** versus SQL
**129,189 ms**; sem modelo, UI, rede, escritor concorrente, conta real ou SLA.
Script e resultado em `benchmark.py` e `benchmark-results.json` no pacote.

**Limitações e retomada:** o parser UDF ainda é chamado sobre todas as linhas
candidatas; não existe índice cronológico persistente. A leitura de lista
completa sem intervalo, lembretes e consumidores web/Windows não estão paginados.
Primeiro pendente: **E4.3.3b — página SQL opcional e consumidores**, sem reduzir
itens ou índices globais silenciosamente; validar status, ordenação, WAL e ACL.
Roteiro em `next-scope.md` do pacote. E1 na instalação ativa e E5 permanecem
pendentes. Não houve commit, push, reinício do Celsius, carga de modelo nem
alteração de WhatsApp, configuração e bases empresariais reais.

## E4.3.3b — pagina SQL e consumidor web da agenda (11/10/2026, aceite automatizado)

**Base:** branch `agent/consolida-web-seguranca`, HEAD inicial `7d94dcaac03ed41f717b96e028a964a6534f4e91`,
depois do push confirmado de E4.3.2b.3b (`02895d3`) e E4.3.3a
(`7d94dca`). Snapshot de 8 arquivos e hashes iniciais de 358 fontes,
37 rascunhos e .env conferidos em
`.tmp/enterprise-plan/E433b-agenda-pages-20261011`.
No fechamento tecnico, conservar esse pacote e os arquivos preexistentes nao
rastreados, sem estagiar rascunhos nem evidencias privadas.

**Implementacao:** `core/agenda_pages.py` introduz consulta SQL por pagina com
parser de datas historicas (UDF local por leitura com LRU maximo 4096) e SELECT
parametrizado limitado a modulo agenda, datas civis inclusivas, status e
busca case-insensitive literal. LIMIT + 1 devolve `has_more` sem
desserializar colecao toda; pagina, indicadores globais e total filtrado
opcional sao lidos no mesmo snapshot WAL. `AgendaService.list_events_page`
reaproveita `require_sources("agenda")` do armazenamento, ACL da conta e
cancelamento cooperativo. Novo `GET /api/v1/agenda/view`: limit 1..200,
offset >= 0, filtros `search`, `status`, `start`, `end`,
`include_done` e `count_matches`; `controlled_read` com cancelamento
HTTP. `GET /api/v1/agenda` original segue retornando lista completa.

**Interface:** 50 compromissos por pagina com busca 200 ms, cancelamento,
timeout 31 s, navegacao, resumo global, atualizacao depois de escrita,
respostas tardias ignoradas, fallback unico 404/405, permissão viewer sem
mutacao e limpeza de formularios/lembretes no logout. Sequencia por dialogo
impede salvamento antigo de fechar formulario novo. A consulta de lembretes
na janela PySide6 Windows permanece completa para nao perder eventos antigos;
nao declarar esse consumidor como paginado.

**Testes:** suíte final Python 3.14.4 (sem `slow`, `integration`,
`real_model`): **3.034 aprovados, 3 pulados, 10 excluidos, zero erros**,
**76,06%** cobertura e **397,30 segundos**; processo retornou codigo 0.
28 testes Node passaram, zero falhas; regressões HTML/DOM e busca,
cancelamento, logout, fallback 404/405, 403, viewer e formulario concorrente.
Ruff, formato e `git diff --check`, `node --check` sem erros.
Chromium real/headless com HTML+CSS+JS reais, API de 10 mil compromissos
sinteticos interceptada: 5 requisicoes, capturas desktop e 390 px,
zero erros de pagina e sem rolagem horizontal. HTTP TestClient provou
paginacao, contrato legado e 422 para limites/datas invalidos;
teste WAL com escritor concorrente manteve mesma versao de indicadores/pagina.
Suíte geral gerou **571.009 avisos** (majoritariamente de bibliotecas);
monitorar dependencias sem apresentar isso como falhas.

**Benchmark reproduzivel:** `benchmark.py` e `benchmark-results.json` no
pacote, SQLite temporario 10 mil agendamentos e formatos mistos, 3
amostras alternadas. IDs e ordem iguais aos da consulta antiga;
mediana de 50 itens **260,174 ms** antes versus **52,048 ms** com
pagina SQL/cache por pedido (aprox. 80% menos); tracemalloc
**11.184.923 bytes** antes vs **165.178 bytes** depois.
Versao inicial paginada sem cache foi mais lenta:
**256,889 → 347,628 ms**, registrada separadamente. Medicao nao e SLA
de UI, LLM, rede, GPU, carga real, p95 ou concorrencia pesada.

**Checkpoint:** `full-suite-final.xml`, `full-suite-final.log`,
`coverage-final.json`, `node-final.log`, `browser-acceptance.json`,
`benchmark-results.json` e screenshots locais; consolidacao prevista em
`data/enterprise_baselines/e433b-agenda-pages-acceptance-2026-10-11.json`.
Somente apos hashes e evidencias conferidas executar commit/push seletivos.

**Pendencias:** ativacao fisica e permissao/autenticacao de usuarios reais,
scanner de lembretes Windows sem materializacao completa, fallback legado
ainda transfere colecao inteira, indices cronologicos futuros, testes de
uso pesado, E1 fisico, E4 restante e E5. Nao alterar modelos, .env,
canais, WhatsApp, bancos de usuario ou serviços ativos por este recorte.

**Publicacao verificada em 11/10/2026:** commit funcional
`8cef1be67d6a4cebce6cd12ec2b822c3a16f045c`, branch
`agent/consolida-web-seguranca`, origin
`https://github.com/celsomaia070-pixel/Celsius.git`.
O push retornou `7d94dca..8cef1be` e `ls-remote` confirmou hash idêntico
ao HEAD local. Somente 13 arquivos pertinentes ao checkpoint entraram no
commit; documentos recebem esta anotacao posterior separadamente. Nenhuma
mudanca executada na instalacao em uso, dados, .env, pareamentos ou modelos.
Proxima retomada: aceite fisico E1 e E4, e demais itens do plano na ordem.

## E4.3.3c — scanner de lembretes seletivo em SQL (11/10/2026, validação automatizada concluída)

**Base:** HEAD inicial `63c44529865b38ec95045afcbb5f133d54202814`,
branch `agent/consolida-web-seguranca`; snapshots previos de
`core/agenda.py`, `core/business_records.py` e documentos do plano.
`initialize.py` confirmou hashes das 362 fontes de E4.3.3b, .env e
37 rascunhos anteriores, sem alterar modelo, banco real ou instalacao.

**Implementacao:** `core/agenda_reminders.py` registra UDFs temporarias
para datas legadas, elegibilidade e janela temporal dos avisos na conexao
SQLite do modulo `agenda`. Usa data civil local capturada por leitura e
cache LRU local limitado a 4096 entradas, sem memoria privada compartilhada.
Predicado reproduz `status` ativo, marcador `lembrete_enviado_em` em branco,
`starts_at - lembrete_minutos <= now <= starts_at + 12h`, inclusive
extremos. Campos com espaços Unicode seguem `str.strip()`, evitando
perda de alertas de registros antigos. Nenhum LIMIT e nenhuma janela de dias
artificial; elegibilidade de antecedencias de anos preservada. SELECT ordena
por data/hora e desempate estavel; desserializa apenas alertas devidos.
`AgendaService.due_reminders` reconfere as mesmas condicoes antes de
retornar. `mark_reminded`, avisos na janela Windows e API permanecem com
o contrato anterior. `list_agenda_in_range` e `/agenda/view` inalterados.

**Integridade:** módulo/conta/escopo `acesse agenda` continuam filtrados no
servico; `controlled_query` e lock cancelavel preservados. SQLite/WAL
testado com escritor concorrente e resposta da consulta antiga comparada,
sem omitir ou duplicar aviso. Testes para datas DMY, ISO, ano curto, apenas
HH:MM, limiares inclusivos, meses, status/recibo, espaços NBSP e
lembrança marcada. A versao final passou 36 testes direcionados,
Ruff check e format; 28 testes Node sem mudanças regressivas.

**Benchmark:** `benchmark.py` e `benchmark-results.json`, 10 mil
registros de agenda ficticios, 100 devidos e formatos mistos; tres amostras
alternadas por caminho. IDs/ordem identicos ao codigo anterior.
Mediana **255,766 → 41,477 ms**; tracemalloc pico
**11.274.081 → 138.758 bytes**. Somente SQLite local; sem Qt,
canais, modelo, dados reais, percentis ou SLA.

**Etapas de fechamento:** reunir JUnit/coverage/log da suíte final,
manifests de SHA-256 e o relatório privado
`data/enterprise_baselines/e433c-reminders-acceptance-2026-10-11.json`,
consolidar evidencia e publicar apenas os quatro arquivos de
codigo/testes mais estes dois textos, preservando todos os rascunhos.
Não encerrar E1 na instalacao ativa nem E4 integralmente; proximo fluxo
proposto e orcamentos com validacao de totais e PDF, depois contratos E5.

**Resultado final (11/10/2026):** suite geral, apos ajuste de Unicode
e repeticao completa, retornou codigo 0: **3.040 testes Python
aprovados, 3 pulados, 10 excluidos, zero erros/falhas**, cobertura
**76,10%**, duracao **384,71 s**, **575.419 warnings**.
28 testes Node existentes passaram, zero falhas. `ruff check`,
`ruff format --check`, `git diff --check` aprovados.
`full-suite-final.log`, `full-suite-final.xml`, `coverage-final.json`,
`node-regression.log`, `benchmark-results.json` e relatórios
privados/manifesto permanecem no pacote; não entram no Git.
Lembretes físicos, cargas multiusuário e notificacoes externas não testados
e continuam pendentes de aceite com a instalação real.

**GitHub confirmado:** commit funcional E4.3.3c
`5b6efd0e4eebc61c576d7a153c37d7a7fa21cd9a`, branch
`agent/consolida-web-seguranca`. `git push` retornou
`63c4452..5b6efd0`, `git ls-remote` confirmou o mesmo hash local.
Publicados somente seis arquivos do escopo; 37 rascunhos e arquivos de
execução/dados seguem preservados. Este texto de publicação entra em
checkpoint documental separado. Próxima entrega de engenharia proposta
pela matriz E4: orçamentos com valores/totalização determinísticos e
reconciliação de artefato, sempre precedida de novo snapshot e testes.

## E4.4a — orçamentos tipados/Decimal e prévia de API (11/10/2026)

**Base:** branch `agent/consolida-web-seguranca`, HEAD inicial
`6117185a827cebe14f6dbb2b8da2bbd91c58d364`, pacote
`.tmp/enterprise-plan/E44a-quote-lines-20261011`. Congelados
5 arquivos de referência, manifesto inicial de 364 fontes, .env e
37 rascunhos preexistentes conferidos. Nenhum banco empresarial,
recurso de inferência, serviço ativo ou pareamento alterado.

**Problema:** `quotes.valor` e `quotes.itens` legados são texto
independente. Não havia contrato que provasse soma de uma proposta.
**Solução incremental:** `core/quote_lines.py` valida uma lista
opcional de `line_items` (descrição, quantidade, preço unitário),
calcula subtotais em Decimal com arredondamento `HALF_UP` e soma
em string exata. Não aceita dinheiro em float, NaN, Infinity, negativos
ou mais de duas casas de preço; quantidades positivas até três
casas e no máximo cem itens. Salva JSON canônico no campo novo
`itens_estruturados` e `valor` reconciliado, no mesmo registro
SQLite antigo, sem schema novo. Leitura comprova subtotais e total.
Se estrutura armazenada divergir, rejeitar prévia/listagem em vez
de emitir valor aparentemente válido. Texto livre legado não
é sobrescrito nem convertido por palpite.

**Contratos:** POST/PATCH de quotes aceitam `line_items` quando
presente; `GET /quotes/{id}/preview` expõe itens e total reconciliado
com `require_sources(quotes)`, `require_module(quotes,read)`.
Listagens antigas preservadas, com acréscimos `total_exact`,
`line_items` e `reconciled`. Aprovação e eventos usam serviços
anteriores de escrita/permissão; nenhuma ação externa antecipada.
Resumo de orçamentos aprovados soma strings exatas Decimal.
Prévia de legado sem estrutura retorna erro explicitando falta de
reconciliação, não inventa itens de texto livre.

**Testes:** 28 regressões de contratos antigos/novos passaram,
incluindo falha antes de escrever em total divergente, arredondamento
da quantidade fracionária, limites e entradas maliciosas, preservar
valor de edição de legado, persistência e atualização, corrupção de
subtotal, equivalência do relatório de vendas, API HTTP 201/400/422/404
e fonte/conta `acesse orcamentos`. Ruff check/format, diff check
sem erros. Suíte geral (sem slow/integration/real_model):
**3.063 aprovados, 3 pulados, 10 excluídos, zero falhas,
76,19% cobertura, 375,06 segundos**, processo retornou 0,
**580.322 warnings**. Node anterior: 28 aprovados, zero falhas,
UI não alterada.

**Medição isolada:** `benchmark.py` em pacote privado;
100 itens sintéticos, 100 cálculos por amostra, 5 amostras.
Mediana **57,535 ms** por 100 cálculos; total exato
`5042.01` e pico tracemalloc `34.845 bytes`.
Sem DB persistente, HTTP real, Qt, PDF, latência externa nem SLA.

**Pendente formal:** editor web/desktop para linhas, versão e
concorrência transacional (E4.4b); exportação PDF/DOCX conferida
com o mesmo snapshot e acesso a arquivo (E4.4c); E1 ativo e E4
ainda parciais. Não declarar orçamento PDF reconciliado nesta etapa.
Evidências `full-suite.log`, `full-suite.xml`, `coverage.json`,
`node-regression.log`, `benchmark-results.json`; consolidação
privada `data/enterprise_baselines/e44a-quotes-acceptance-2026-10-11.json`.

**Publicação verificada:** `git push` retornou
`6117185..550bba2`; `git ls-remote origin` confirmou HEAD
`550bba2ea32abe710cfa139b964c78b287fb11d5` em
`agent/consolida-web-seguranca`. Só seis arquivos de código,
testes e documentação do E4.4a entraram no commit funcional,
sem rascunhos ou dados locais. Esta anotação entra em commit
documental independente. Próxima retomada em `next-scope.md`
do pacote `E44a-quote-lines-20261011`, iniciando por editor
visual/versão concorrente, sem alegar PDF reconciliado agora.

## E4.4b.1 — editor web de itens e versão transacional (11/10/2026, validado em testes automatizados)

**Base:** branch `agent/consolida-web-seguranca`, HEAD inicial
`85682705f1ee999da60d277b6c72175932321361`, após a E4.4a
já publicada. Pacote local `.tmp/enterprise-plan/E44b-quote-editor-20261011`
inicializado com cópia de 10 arquivos e conferência SHA-256 de
366 fontes, configuração e 37 rascunhos anteriores.

**Contrato de concorrência:** novos orçamentos recebem campo
`versao=1` no registro empresarial; as edições incrementam a versão.
Propostas estruturadas exigem `revision` no PATCH; valor incorreto
ou omitido devolve 409 e mantém o registro intacto.
`BusinessRecordService.save_record(expected_quote_revision=...)`
compara a revisão contra a versão armazenada dentro de transação SQLite
`BEGIN IMMEDIATE`, evitando TOCTOU após o pré-check do serviço.
Registros legados sem `itens_estruturados` continuam editáveis sem
`revision`, para não quebrar clientes antigos; a nova UI envia a
revisão sempre que existe um ID. Esta exceção legado deve ser
documentada na avaliação empresarial de concorrência.

**Formulário web:** caixas de itens, adição/remoção de linhas,
quantidade e preço com cálculos `BigInt` de centavos e milésimos,
arredondamento `HALF_UP` por subtotal, limite 100 linhas e rejeição
de NaN, negativos, casas excessivas e total fora do limite.
O servidor calcula de novo em `Decimal`; o usuário não pode editar
diretamente `valor` no modo estruturado. Cotações legadas não são
convertidas automaticamente. Leitores `viewer` não podem iniciar
edições; troca de sessão/tela limpa formulários e listas, e respostas
tardias não reabrem um formulário antigo.

**Aceite focado:** pytest `test_quote_revision.py`,
`test_quote_lines.py`, `test_workflows.py`,
`test_business_records.py`, `test_resource_access.py`:
**66 aprovados**, zero falhas. Concorrência real SQLite de dois
serviços Python sincronizados por `Barrier`: exatamente uma atualização
aceita, outra conflitante, versão final única. HTTP 409 verificado.
33 testes Node aprovados, zero falhas, incluindo os cinco novos testes
de itens calculados e regressões anteriores; harnesses de logout
atualizados. Chromium/headless real: HTML/CSS/JS e tela 390px,
API fictícia interceptada, formulário de duas linhas, total
**3602.61**, atualização de tabela e reabertura de proposta estruturada,
zero erro de página. Evidências e capturas em
`browser-acceptance.json`, `desktop-editor.png`,
`mobile-editor.png`.

**Pendente para consolidação:** suíte completa no código congelado,
JUnit/cobertura/log, hashes finais, verificação da configuração, commit
e push seletivos (não incluir `.tmp`, dados, .env, rascunhos, modelos).
Não há PDF reconciliado, UI nativa Qt desta etapa, nem teste de
instalação ativa. E4.4b.2 e E4.4c continuam pendentes; não antecipar E5.

**Aceite automatizado final:** `full-suite.xml`, `full-suite.log`,
`coverage.json` do mesmo código congelado: processo 0, **3.067 testes
aprovados, 3 pulados, 10 excluídos, zero falhas, 76,21% cobertura,
391,60 s**, 582.429 warnings de dependências. `node-final.log`
confirmou 33 testes e nenhuma falha. Ruff check/format e
`git diff --check` sem erros. `browser-acceptance.json` contém
prova de interface real com API sintética e hash de três fontes.
Manifests/snapshots privados em `.tmp/enterprise-plan/E44b-quote-editor-20261011`;
nenhum deles será estagiado no Git. Aceite físico Qt, atualização
de clientes legados sem revision e PDF/DOCX continuam pendentes.

**Checkpoint publicado:** commit funcional E4.4b.1
`7ade613c488929d6cd03e2f92f439081715f3603` confirmado
no origin da branch `agent/consolida-web-seguranca`.
Todos os 13 arquivos estagiados pertencem ao escopo; artefatos
privados e 37 rascunhos permaneceram fora da publicação.
Próxima fase isolada: E4.4c, exportação PDF/DOCX reconciliada e
autorizada, sem substituir automaticamente o texto livre legado.

## E4.4c — PDFs e DOCXs reconciliados com snapshot e autorização (11/10/2026, validação automatizada concluída)

**Base local:** `agent/consolida-web-seguranca`, HEAD inicial
`2f0c2683e7a436d6e040c55141208c43c410d778` após E4.4b.1
publicada. `initialize.py` confirmou 368 hashes prévios, 37
rascunhos e configuração, e salvou cópias de 7 arquivos em
`.tmp/enterprise-plan/E44c-quote-documents-20261011/snapshots`.
Nenhum banco empresarial, arquivo de modelo, configuração, canal ou
serviço ativo foi alterado.

**Implementação:** `core/quote_exports.py` gera documento exclusivamente
do snapshot validado de `preview_quote`, com cada quantidade/preço/
subtotal e total exato armazenado (sem LLM para matemática). SHA-256
canônico em JSON ordenado identifica o snapshot; hash independente
identifica os bytes do PDF/DOCX. Gerador existente `GeradorRelatorio`
renderiza em arquivo temporário; a operação revalida revisão e digest
depois da renderização e antes da publicação atômica `os.replace`.
Conflitos deixam nenhuma exportação parcial publicada. Arquivos
ficam dentro de `settings.data_dir/quote_exports/<digest-id>/<uuid>.pdf/docx`,
e manifesto privado de mesmo UUID registra `owner_id`, revisão,
hash do snapshot, hash do arquivo e horário.
A leitura confirma a titularidade, ACL, revisão atual e integridade
de conteúdo. Legados com apenas `itens` livre não exportam valor
reconciliado; propostas alteradas exigem nova exportação.

**HTTP/UI:** POST `/api/v1/quotes/{id}/export` aceita
`{output_format, revision}`, exige autorização da proposta e
`quotes:execute`, responde 409 para versão desatualizada;
GET `/api/v1/quotes/{id}/exports/{export_id}` verifica o arquivo
e responde com MIME correto. UI web adiciona Exportar PDF/DOCX apenas
aos orçamentos com `reconciled=true`, baixa pela sessão autenticada,
restringe papel viewer e desconsidera resposta atrasada após troca de
conta ou módulo. Nenhum envio externo foi introduzido.

**Testes focados concluídos:** 42 pytest passaram em
`test_quote_exports.py`, `test_quote_revision.py`,
`test_quote_lines.py`, `test_workflows.py`, zero falhas;
Ruff e format check passam. 33 testes de interface Node continuam
passando, com `node --check` da aplicação. Real Chromium/headless,
HTML/CSS/JS reais mas API interceptada: criação de proposta de
R$ 3.602,61, exportação PDF e download disparado com nome certo,
duas screenshots e nenhum erro. PDF e DOCX sintéticos foram
gerados na pasta isolada, extraídos via `pypdf` e `python-docx`
para comparar valores e hash. PDF de 100 itens renderizado com
`pypdfium2`: após corrigir última página quase vazia e quebra
do SHA, **cinco páginas**, primeira e última inspecionadas.
Não declarar ainda aceite físico/integração real/qualidade gráfica
final sem aprovação do usuário.

**Pendente de fechamento:** suíte geral definitiva, JUnit e cobertura,
manifesto SHA-256 de fontes selecionadas, registro de aceite privado
`data/enterprise_baselines/e44c-quote-exports-acceptance-2026-10-11.json`,
commit e push seletivos; preservar os 37 rascunhos e evidências locais.

**Pendências posteriores:** E4.4b.2 editor nativo Qt, aceite humano/físico,
retenção/versionamento histórico de PDFs, tratamento de órfãos,
demais fluxos de E4 e E1 ativo. E5 apenas depois dos contratos E4.

**Integridade final ampliada:** para fazer download, exigir além do dono,
revisão e SHA-256 de bytes, a igualdade do
`snapshot_sha256` com `preview_quote` atual. Assim, mudança por
cliente legado sem incremento de revisão também invalida o arquivo.
`test_quote_exports.py` acrescentou dois cenários de recusa:
fonte divergente na mesma revisão e export_id inválido/orçamento apagado.
Bateria dirigida do código final: **42 aprovados**, zero falhas.

**Resultado da suíte definitiva E4.4c:** repetida sobre código final
com comparação do hash de snapshot no download; `full-suite-final.log`,
`full-suite-final.xml` e `coverage-final.json`: processo **0**,
**3.077 testes aprovados, 3 skipped, 10 deselected,
zero falhas, 76,28% cobertura, 399,01 s**, 587.006 avisos.
Node **33/33** e Chromium API sintética aprovado anteriormente
com mesmas fontes web; 42 testes dirigidos final aprovados.
Os testes da instalação física, renderização visual completa de DOCX,
serviços externos e cargas empresariais reais continuam pendentes.

**GitHub verificado:** E4.4c publicada em
`5cce8f95774bd81ee451f6c68ae3b8ec30b7c2d6`, branch
`agent/consolida-web-seguranca`. `git push` retornou
`2f0c268..5cce8f9`; `git ls-remote origin` confirmou o
mesmo SHA de `git rev-parse HEAD`. Somente sete arquivos
do recorte, sem dados ou artefatos privados, foram publicados.
O registro deste hash entra em checkpoint documental separado;
próxima fase é E4.4b.2 Qt e/ou E4.4d política de ciclo de vida,
sem apagar arquivos reais automaticamente.

## E4.4b.2 — editor de orçamentos PySide6 (11/10/2026, aceite automatizado concluído)

**Base protegida:** HEAD inicial `143276eaec9c56be9107c2eda567fcb22def1ceb`
na branch `agent/consolida-web-seguranca`, após E4.4c validada e
publicada. `initialize.py` comprovou hashes das 370 fontes anteriores
e 37 rascunhos/arquivos locais, incluindo .env, e preservou snapshots
de `ui/window.py`, `core/workflows.py` e dos documentos do plano.
Não estagiar artefatos da pasta `.tmp` no Git.

**Entrega nativa:** `ui/quote_dialog.py` implementa QDialog
dedicado para `quotes`, integrado somente em `ui/window.py`.
Listagem `search_page` limitada a 50 com pesquisa, paginação e
recarregamento tipado usando `BusinessWorkflowService._quote_item`;
campos número, cliente, título, validade, responsável, status, margem,
texto de itens/observações; itemização Qt por QTableWidget. Função
`calculate_lines` do backend Python Decimal é a única fonte de
subtotal e total — não há cálculo concorrente em float na janela.
Itens estruturados armazenados não podem ser convertidos
implicitamente para legado, mas orçamento antigo ainda permite
edição sem alterar seu tipo e campos. Confirmação para abandonar
alterações não salvas, feedback de erros, preview de total,
bloqueio de execução para viewer, pré-checagem do grant explícito
`acesse orcamentos` e permissões `quotes` em cada operação.

**Concorrência:** salvar proposta usa revision de E4.4b.1; a nova
exclusão Qt envia `revision` e
`BusinessRecordService.delete(expected_quote_revision)`
usa comparação transacional sob `BEGIN IMMEDIATE`. Se outra
sessão alterar o orçamento, a exclusão é recusada sem perda silenciosa.
API e demais clientes legados que não enviam revision
**continuam editando/excluindo sem CAS** por compatibilidade:
não estender a promessa de proteção além do novo editor.

**Exportação Qt:** botões PDF/DOCX para proposta estruturada e
autorizada; chamam o mesmo exportador reconciliado/validado E4.4c.
A cópia escolhida pelo usuário usa temporário na pasta destino,
`fsync`, revalidação de acesso/arquivo/revisão e `os.replace`.
Teste de falha no segundo check confirma que o destino existente
permanece intacto e o temporário é removido.

**Evidências focadas:** **89 aprovados** em
`tests/test_quote_dialog.py`, `test_quote_revision.py`,
`test_quote_lines.py`, `test_quote_exports.py`,
`test_workflows.py`, `test_business_records.py` e
`test_resource_access.py`, sem falhas; Ruff check/format aprovados.
Teste real de widgets Qt com `QT_QPA_PLATFORM=offscreen` confirmou
página 50/4, viewer sem mutação, falta de acesso explícito,
edição estruturada em R$ 3.602,61, preservação de legado,
conflito em salvamento e exclusão, geração PDF/DOCX e exportação
atômica com erro simulado. Capturas
`desktop-native-quote.png` (1080x700) e
`desktop-native-quote-compact.png` (930x690) foram conferidas;
na primeira captura sem fonte explícita, glyphs Qt ficaram como
quadrados. O script `visual_acceptance.py` passou a carregar
Arial **apenas no ambiente offscreen do teste** e a segunda captura
ficou legível. Layout de formulário usa scroll vertical, descrição
com largura flexível; não declarar isso como sessão real de usuário.

**Limites:** não executado desktop físico normal, modelos, dados
de clientes, acessos móveis, PDF em cliente real, nem carga
multiusuário humana. `get_workflow_service` é inicializado somente
quando a janela de módulo é solicitada. O código do PySide6 original
e as demais telas permanecem sem alterações. E4.4d,
E1 físico e E5 continuam pendentes.

**A fechar:** suíte Python geral sobre fontes congeladas, hash
do código, arquivos anteriores e .env, baseline de aceitação privado,
commit/push seletivo e confirmação `git ls-remote`.

**Segurança pós-revisão:** a checagem de `require_sources` e
`require_module("quotes","write")` foi movida para antes da
comparação de `expected_quote_revision` no DELETE transacional.
Teste isolado garante PermissionError de viewer mesmo passando
revisão errada (sem vazamento de estado); bateria focal final
**89 aprovações**, zero falhas.
A primeira suíte geral pré-ajuste resultou em 3.089 aprovados,
3 skipped, 10 excluded, zero falhas e 76,49% cobertura. Como o código
mudou após essa execução, o aceite final depende da segunda
suíte `full-suite-final.xml/log` e `coverage-final.json`.

**Nota de escopo do acesso Qt:** ao navegar localmente sem
`current_access` vinculado, `require_sources` usa a semântica
existente de autorização por principal, e não exige artificialmente
um novo comando `acesse`. Com `current_access` de turno ativo,
a decisão/grant são respeitados; navegação não cria grant.
Os testes cobrem permissão viewer e contextos explicitamente
negado/autorizado, mas não mudam a política global do projeto.

**Resultado final E4.4b.2:** suíte final no código congelado após
endurecimento de permissão: `full-suite-final.xml`,
`full-suite-final.log`, `coverage-final.json`.
**3.090 aprovados, 3 skipped, 10 deselected, zero falhas,
76,49% de cobertura, 395,26 s**, processo retornou zero,
593.739 avisos registrados para triagem futura.
Regressões direcionadas: **89 aprovados**; Node **33/33**.
Verificação `ruff check`, `ruff format --check` e
`git diff --check` sem erros. Evidências de imagem Qt
`desktop-native-quote.png` e
`desktop-native-quote-compact.png`, com captura offscreen
e fonte local. O teste na instalação real permanece
pendente e não faz parte da aceitação automatizada.

**Publicação GitHub E4.4b.2:** `git push` confirmou
`143276e..af705b9`. Commit completo
`af705b956e74083b1b7945ebab3feba46d960e90`,
branch `agent/consolida-web-seguranca`, verificado
remotamente com `git ls-remote`. Apenas 7 fontes/docs/testes
da etapa, com 37 rascunhos anteriores intactos e dados
de execução/modelos/configurações fora do Git.
Este registro de publicação entra em commit documental separado.
O aceite físico da UI PySide6 e a política de retenção
das exportações continuam pendentes; não declarar E4 completa.

## E4.4d.1 — histórico e retenção conservadora de exportações (11/10/2026, aceite automatizado concluído)

**Base imutável:** HEAD `b0805df822653e8eb00511939084f4e015b6da0a`,
`agent/consolida-web-seguranca`. Preflight do pacote privado
`.tmp/enterprise-plan/E44d-export-lifecycle-20261011` confirmou
372 fontes, 37 rascunhos preexistentes e hashes de configurações
(inclusive .env); snapshots de sete arquivos prévios. Nada alterado
nos dados comerciais existentes nem no catálogo real.

**Política técnica v1:** `docs/quote-export-retention-v1.md`.
`preserve_all`, expiração indefinida, sem exclusão e sem
deduplicação física automática. O histórico é somente leitura,
com UUID/hashes/dono/revisão e estados verificáveis; o inventário
administrativo inclui órfãos após excluir a proposta, manifestos
inválidos e arquivos sem pareamento. Somente documentos da própria
conta aparecem no histórico particular. `truncated` impede
afirmações de completude de inventário quando se atinge limite.
Links simbólicos não são seguidos e caminhos reais não são expostos
pela API. Versões antigas continuam retidas em disco mas indisponíveis
para download de snapshot/revisão atualizada.

**Serviços:** `BusinessWorkflowService.quote_export_history`,
`audit_quote_export_inventory`, duas rotas GET paginadas
`/api/v1/quotes/{quote_id}/exports/history` e
`/api/v1/quotes/exports/audit`; a segunda exige admin e ACL
`quotes:read`. Sem POST/DELETE nem job de retenção.
`core/quote_export_lifecycle.py` valida metadados sem migrá-los.
Usa `preview_quote` igual ao usado na exportação, após a
bateria inicial detectar divergência quando se usava `_quote_item`.
A regressão agora assegura classificação `current` correta.

**Interfaces:** `ui/quote_dialog.py` possui botão Histórico para
conta com permissão read, inclusive viewer; `app.js` possui
ícone de relógio, diálogo com `textContent` e descarte de UI ao
trocar de módulo/sessão. Sem botão de limpeza. Teste em Chromium
real com HTML/CSS/JS da aplicação e API fictícia interceptada
validou criar proposta, exportar, consultar histórico com revisão
atual e anterior, fechar e abrir no móvel 390 px, zero erros:
`browser-acceptance.json`, `history-desktop.png`,
`history-mobile.png`. Captura Qt compacta `desktop-native-quote-compact.png`
mostrou botão Histórico sem corte.

**Aceite focado inicial:** 61 testes Python aprovados, zero falhas,
33 Node JS aprovados, zero erros. Casos de contrato:
histórico preserva conteúdo, arquivo órfão mantém bytes, corrupção e
manifestos inválidos são triagem, duplicata não é apagada, limite de
varredura é declarado, principal e grant impedem exposição.
Resultado definitivo da suíte geral ainda pendente.

**Limites:** sem retenção destrutiva, SLA de varredura real,
avaliação humana da interface Qt, backup/restore físico ou revisão
jurídico-contratual dos prazos. Não marcar remoção ou deduplicação
como concluída.

**Rastreabilidade de versões:** `core.quote_exports.create_quote_export`
salva `retention_policy_version=1` em novos manifestos.
`core.quote_export_lifecycle` reconhece manifestos pré-E4.4d
sem o campo como v0 (histórico preservado), v1 como vigente e
versões futuras como `unsupported_policy` (conferência manual).
Nenhum manifesto preexistente foi regravado. Nova regressão
cobre v0, v1, 999 e garantia de arquivo intacto.
Bateria focada final: **70 testes Python**, zero falhas;
Node 33/33; Chromium real, APIs fictícias, 4 capturas, sem JS errors.

**Aceite definitivo de E4.4d.1:** suite completa sobre código congelado
`full-suite-final.xml`, `full-suite-final.log` e
`coverage-final.json`: **3.102 aprovados, 3 pulados, 10 excluídos,
zero falhas, 76,56% cobertura, 407,20 s**, processo 0,
599.391 avisos para avaliação futura. Regressões dirigidas
**70/70** e Node **33/33**, Chromium APIs fictícias validou consulta
histórico duas vezes, quatro imagens, zero erros, Qt offscreen 930 px.
`ruff check`, `ruff format --check`, `git diff --check` limpos.
As 37 fontes pessoais/rascunhos e hashes prévios permanecem
para conferência final; exportação real e política destrutiva não
foram executadas.

**GitHub publicado:** `b0805df..f829d1a`, commit E4.4d.1
`f829d1a105122154b87f5705ac4e467224293413`,
confirmado no remoto `origin/agent/consolida-web-seguranca`.
Foram estagiados somente os onze arquivos aprovados em escopo.
Artefatos de teste, modelos, bases reais, .env, screenshots e
37 rascunhos locais continuam privados. Este registro será
publicado em commit documental separado. A eventual política
de eliminação E4.4d.2 ainda não foi implementada.

## E4.4d.2 — simulador administrativo e travas de descarte (11/10/2026, aceite automatizado concluído)

**Preflight:** base local HEAD
`da950ebd9a464e839449f18fe893832bb56beacb`
na branch `agent/consolida-web-seguranca`, 374 SHA-256 de
fontes, 37 arquivos/rascunhos locais, hashes de configuração
incluindo .env preservados. Snapshots privados em
`.tmp/enterprise-plan/E44d2-retention-simulation-20261011`.
Nenhum PDF/DOCX, base real ou execução do aplicativo original
foi alterado durante o desenvolvimento.

**Módulo:** `core/quote_retention_simulation.py` calcula
simulação de revisão por idade e estado, com prazo hipotético
obrigatório, opção separada para duplicatas, casos de
integridade suspeita classificados como investigação manual,
sem `apply`. Snapshot/fingerprint não aprova descarte.
`core/workflows.py` conecta esse motor ao inventário de
`quotes` já restrito ao administrador; o schema de API
proíbe campos adicionais como `execute:true`.
Todas as respostas mantêm `execution_enabled=false`,
`can_apply=false`, `destructive_actions=[]`.

**Responsividade:** UI web recebeu botão administrativo,
modal com prazo, opção de revisar duplicatas, resumo e
paginação, carregamento com AbortController 31s e descarte
de respostas atrasadas após troca de módulo/conta. Captura
de Chromium real com APIs inteiramente sintéticas validou
1366x900, 390x844 e 320x640, três requisições simuladas,
paginação, cancelamento de chamada pendente, acesso viewer
e zero erros de página. A inspeção visual confirmou rolagem
vertical em 320 px, sem transbordamento horizontal.
O editor Qt recebeu botão de simulação e
`ui/retention_dialog.py` usa worker em thread, contexto
de autorização propagado, interface ainda utilizável em
varredura lenta; teste de tempo comprova que o click não
bloqueia, e capturas offscreen Qt com Arial local mostram
620 e 320 px e botão no editor de 930 px.

**Segurança:** nenhuma operação de exclusão/move foi criada.
Testes consideram metadados malformados, status comprometido,
idade inválida/futura, duplicatas, quantidade limitada,
permissões, auth, HTTP 422 para `execute`, 405 para
métodos não permitidos e ausência de rota `apply`.
Backup/restore ensaiado somente sobre arquivos *sintéticos*
temporários, com hashes idênticos restaurados — não equivale
à aprovação do backup de produção.
Política proposta em `docs/quote-export-retention-v2-draft.md`;
v1 `preserve_all` continua a única política executável.

**Aceite de automação ainda pendente:** suíte completa
congelada, evidência Node e Chromium, JUnit/cobertura,
integridade do pacote e commit/push seletivos.
Retenção destrutiva ficará fora deste checkpoint até
homologação das condições legais/operacionais e autorizações
que só a organização responsável pode fornecer.

**Refinamento E4.4d.2 antes do fechamento:** teste de valor
extremo Qt identificou oportunidade de bloquear `int`
gigante na janela; `QLineEdit` ganhou `QIntValidator`,
`maxLength=5` e proteção `isascii/isdecimal`.
Revisão do `preview_sha256` passou a fixar o dia UTC
(mantendo `as_of` com horário completo), para comparações
estáveis no mesmo dia se o lote/resultado não mudar.
Regressões adicionais verificaram campo enorme, digest
repetível em dois horários do mesmo dia, e digest diferente
quando os hashes ou parâmetros mudam. A primeira suíte
geral foi iniciada antes dessas correções e é tratada apenas
como pré-validação; aceite definitivo exige uma segunda suíte
sobre a fonte congelada corrigida.

**Hardening final E4.4d.2, 11/10/2026 noite:** API inicialmente
aceitava `min_age_days:true` como `1` por coerção
Pydantic, demonstrado por teste que falhou (HTTP 200 em vez
de 422). Corrigido em `core/web_api/workflows.py` com validação
estrita em prazo, limite, offset e duplicatas; 422 confirmado
para boolean, string ou decimal inadequado. Motor
`quote_retention_simulation` passou a mandar estados futuros
desconhecidos para `manual_investigation` e incluir
metadados completos no `preview_sha256` para detectar
mudança intradiária de timestamp sem alteração de idade/decisão.
**67 testes direcionados passaram** após correção, Ruff limpo.
Os logs da suíte anterior 3.131 aprovados estão guardados
como pré-validação; aceite final requer suíte geral
`full-suite-verified.xml/.log` e `coverage-verified.json`
geradas sobre o código corrigido e congelado.
Nenhuma regra destrutiva foi acrescentada ou autorizada.

**Aceite definitivo E4.4d.2 (código corrigido e congelado):**
`full-suite-verified.xml`, `full-suite-verified.log`,
`coverage-verified.json`: **3.134 passed, 3 skipped,
10 deselected, zero falhas, 76,61% coverage, 414,92 s**,
processo retornou zero; 607.177 avisos de dependências.
Regressões direcionadas **67/67**, Node JS **33/33**.
Chromium real com interceptação de API fictícia: três
viewports (1366, 390 e 320), três requisições, paginação,
abort/cancel na mudança de tela, viewer, zero page errors.
Qt offscreen com worker responsivo e fontes Arial:
janelas 930, 620, 320 px; usuário real/instalação física
continuam sem aceite e exigem verificação dedicada.
Ruff check/format, sintaxe JS e `git diff --check` sem erro.
Alterações documentadas no rascunho v2 sem aprovação
de prazo de retenção. **Nenhum PDF/DOCX real excluído**;
simulação e backup/restauração comprovados somente
em ambiente sintético.

**GitHub confirmado — E4.4d.2:** `git push` retornou
`da950eb..355edba`; HEAD local e
`git ls-remote origin/agent/consolida-web-seguranca`
coincidiram no SHA
`355edbab6bb167e2f90bb9caf8c8bdeeaf1e85bc`.
Apenas 13 fontes/docs/testes desta fase foram estagiados,
sem documentos reais nem configurações ou arquivos pessoais.
O registro de publicação entra em commit documental separado.
A política produtiva permanece v1 `preserve_all` e a
proposta v2 somente simulável. Não confundir a validação
de responsividade sintética com homologação física do cliente.

## E5.1 — evidências e páginas dos documentos (11/10/2026, aceite automatizado concluído)

**Ponto inicial:** branch `agent/consolida-web-seguranca`,
HEAD `24314e32001f00938ee07d56d760f0a9d90c0810`.
`.tmp/enterprise-plan/E51-document-provenance-20261011/initialize.py`
verificou hashes **377 arquivos-fonte, 37 rascunhos e configurações
privadas** do checkpoint anterior; snapshots de código/docs
selecionados foram realizados antes da edição. E1–E4
ainda aguardam os aceites físicos registrados; não declarados prontos.

**Recorte E5.1:** `core/document_intake.py` devolve hash SHA-256
validado, UTC modified_at, extraction_status; `evidence[]` de
PDF com página 1-based e localização de linha extraída,
de DOCX com localização existente + hash de origem,
e texto simples com número de linha/hash. Conferência de hash
antes e após parsing detecta mudança concorrente. O novo
`core/document_pipeline.py` propaga source_sha256/modificação
e status em cada `sources[]` e evidência em `mapping[]`,
sem alterar escrita existente. Conflitos ou ausência de
valores rotulados não geram informação inventada.

**Validação focal:** **43 testes** em
`test_document_evidence_provenance.py`,
`test_document_pipeline.py` e
`test_document_fill_reliability.py`: dez fatos fictícios em PDF
distribuídos pelas páginas 1 e 2, preenchimento DOCX com
fontes verificáveis, divergências entre páginas, documento sem
texto, mudança de arquivo no meio da extração e localização
em arquivos TXT. Todos passaram, sem modelos externos.
Ruff check e formatação aprovados.
**Não equivalem a avaliação do modelo real** ou OCR de PDFs
digitalizados. Fonte XLSX ainda sem localizador de célula.
Contrato: `docs/E5-document-evidence-contract.md`.
**Faltam para fechamento:** suíte ampla/JUnit/cobertura, hashes
e publicação seletiva; aceites humanos E1/E2/E4/E5 pendentes.

**E5.1 — resultado final da suíte congelada:**
`full-suite-final.xml`, `full-suite-final.log`,
`coverage-final.json`: **3.140 passed, 3 skipped,
10 deselected, 0 failed/errors, 76,70% coverage**,
449,34 s, código de saída zero; 609.798 avisos,
majoritariamente externos. **43/43 testes direcionados**
e Node JS **33/33** passaram; `ruff check`,
`ruff format --check`, `git diff --check` limpos.
Fontes, rascunhos e configuração só serão considerados
preservados após consolidação independente de SHA-256.
Não marcar E5 global, E1/E2/E4 físico ou E6-E9 como concluídos.

## E5.2 — rastreabilidade de valores XLSX (11/10/2026, aceite automatizado concluído)

Base prévia: `0c8694da46a58b36c7425d2923ac21f116b6df69`,
sem mudanças tracked após E5.1. Preflight do
`.tmp/enterprise-plan/E52-spreadsheet-evidence-20261011`
conferiu 378 fontes, 37 rascunhos locais e configurações;
snapshots protegidos de arquivo-fonte e documentos selecionados.
Nenhum banco, .env, modelo ou arquivo real XLSX foi alterado.

O extrator XLSX passou a informar localização
`sheet:<nome>/cell:<A1>` nos pares de valores,
tanto nas tabelas verticais de duas colunas quanto
nas tabelas largas cabeçalho+linhas de dados. Fórmulas
não são executadas; modo `data_only=True`. Coleta
streaming reduz uso de RAM; rejeita abas acima de
50.000 linhas/256 colunas com solicitação de recorte.
Mais de uma pessoa/aba com valor contraditório provoca
conflito bloqueante. Arquivos sem linhas de dados não
viram fatos inventados.

Os testes descobriram que a comparação binária de
`1.0 - 0.9 < .10` no mapeamento marcava `Idade/Cidade`
como empate. Corrigido no `core.document_mapping`
com arredondamento do delta para 3 decimais, com
regressão específica e preservação dos candidatos
descartados no relatório (não mascarar ambiguidades).

**Primeiro aceite direcionado:** **51 aprovados**,
zero falhas, em `test_spreadsheet_evidence_provenance.py`
e regressões documentais anteriores; Ruff limpo.
Testes de evidência/contrato: XLSX com duas colunas,
XLSX com três colunas e registro único, conflitos
de duas pessoas, abas contraditórias, apenas cabeçalho,
fórmula sem cache, limite de colunas, diferença
exata de 0,10 nos scores. Nenhum modelo real ou
cliente humano foi incluído. **Pendente:** suíte ampla,
SHA-256, JUnit, cobertura e commit/push seletivo.

**E5.2 — validação geral final no código congelado:**
`full-suite-final.xml`, `full-suite-final.log`,
`coverage-final.json` comprovam **3.148 passed,
3 skipped, 10 deselected, zero failures/errors,
76,80% coverage, 429,08 s**, processo retornou
zero; 613.666 avisos de dependências para triagem.
Focused **51/51** e Node **33/33** aprovados.
Ruff/format/diff-check limpos. A funcionalidade
é apenas extração local e evidência de XLSX,
não avaliação real de múltiplos usuários/LLM,
nem autorização nova para documentos.
Consolidação SHA-256 final, commit e push
ainda dependem do checkpoint.

## E5.3 — continuidade e proteção do histórico entre turnos (11/10/2026, recorte automatizado)

Checkpoint incremental após `8d4286b`; arquivos pessoais, anexos reais, modelo e
configurações da instalação não foram abertos ou modificados. Os testes usam apenas
mensagens sintéticas e entrada já autorizada por `filter_access_history`.

**Implementação:** `core/conversation_context.py` passa a recuperar uma correção
explícita do usuário ainda que antiga, inclusive quando a via de resposta breve
permite somente oito mensagens. Prioriza a correção no aviso de continuidade,
sem transformar falas do assistente em fatos confirmados. Uma mudança explícita
de assunto rompe essa cadeia. Continua existindo limite de contexto; não se
criou autorização, memória permanente nem inferência sobre intenção implícita.

**Controle de permissão:** `core/module_access_context.filter_access_history`
não permite recuperar mensagens de anexos enviados em turnos anteriores apenas
porque `acesse documentos` foi digitado no novo turno. Aplica o mesmo bloqueio
conservador ao legado marcado com anexo e ignora metadados de histórico inválidos.
A liberação continua restrita à mensagem atual e revalidada nas ferramentas.

**Limites e aceites pendentes:** correções são detectadas por padrões textuais,
não por verificação semântica de LLM; casos com ambiguidade devem perguntar ao
usuário. Ainda falta estado persistente revisável (objetivos, pendências e exclusão
de memórias), avaliação com GGUF real, corpus de respostas fundamentadas no PDF
correto e aceites humanos E1–E4. Não marcar E5 completo ou E6–E9 como concluídos.

**Validação:** testes direcionados em `tests/test_conversation_state_e53.py`,
`test_conversation_continuity.py`, `test_module_access_ingress.py` e
`test_module_access_resume.py`; registro final de regressão geral, cobertura e
publicação ficará em complemento após a execução.

**E5.3 — fechamento do recorte automatizado (11/10/2026):** regressões
focadas **114/114 aprovadas**; `ruff check` e formatação aprovados.
Suíte ampla final na fonte corrigida e congelada:
**3.155 passed, 3 skipped, 10 deselected, zero falhas, 76,81% de cobertura,
414,43 s e código de saída zero**. Artefatos JUnit, log e cobertura em
`.tmp/enterprise-plan/E53-continuity-20261011/full-suite-final.xml`,
`full-suite-final.log` e `coverage-final.json`. O log da execução anterior
interrompida para correção de limite de histórico foi mantido apenas como
pré-validação e não integra o aceite final. Os 616.335 avisos reportados pelo
pytest exigem triagem separada, não equivalendo a falhas aprovadas.
Este resultado comprova somente o recorte automatizado E5.3: avaliação com
GGUF real, memória revisável/persistente, geração de questões fundamentadas no
PDF correto, aceite físico E1–E4 e etapas E6–E9 continuam pendentes.

## E5.4 — revisão de memórias manuais locais (11/10/2026, recorte automatizado)

**Base:** branch `agent/consolida-web-seguranca`, commit `fdc6082`; arquivos
não rastreados, banco real de memórias, configurações e documentos do operador
permanecem fora do escopo. Os testes usam instâncias temporárias com
`memorias_file` explicitamente isolado e conteúdo inteiramente sintético.

**Implementação:** `MemoryService` agora informa o `id` persistente de cada
registro, sem alterar o esquema SQLite. A gravação legada preserva IDs já
existentes e gera novos identificadores apenas para novos registros. Operações
`correct_memory` e `delete_memory` atualizam/removem uma única memória manual,
em transação SQLite e lock de escrita, exigindo `id` + texto original para
rejeitar alterações concorrentes. Embeddings em cache são invalidados
quando o conteúdo muda. Uma edição não altera outra memória.

**Autorização e escopo:** `@protect_service("memory")` exige leitura/escrita
conforme principal; a API passa a exigir a permissão `memory` nas contas
autenticadas. Registros automáticos com `origem=conversa` são bloqueados
nessas operações e não aparecem na lista de revisão manual. O armazenamento
legado ainda é compartilhado pela instalação; **não há isolamento individual
de memórias por conta** nesta entrega. Não inferir a aprovação de políticas
de privacidade/compartilhamento deste resultado.

**Interface web:** GET lista IDs e textos; PATCH/DELETE exigem o texto esperado,
retornam conflito HTTP 409 se o registro mudou ou sumiu, e mantêm proteção
HTTP 403 para operações sem permissão. Editar abre campo acessível inline,
Excluir exige confirmação; a listagem é atualizada após sucesso. Não há HTML
injetado por memórias porque os valores usam `textContent`. Layout usa
quebra responsiva e foco visível. A janela Qt continua com o diálogo legado
de inclusão; revisão Qt fica fora do recorte.

**Evidência parcial:** 7/7 testes novos em
`tests/test_memory_review_e54.py`; 149/149 regressões de memória,
API, SQLite, persistência e módulos; 4/4 testes Node sobre a interação
real do `app.js`. Inspeção Chrome com HTML sintético e CSS real:
1366×900, 390×844 e 320×640, zero overflow horizontal/erros de página.
Ruff e sintaxe JS aprovados. Evidências privadas em
`.tmp/enterprise-plan/E54-memory-review-20261011`.
A suíte ampla, cobertura, integridade e push devem ser registrados
em complemento, sem confundir esta entrega com aceite de usuários/LLM.

**Pendente E5:** revisão do aprendizado automático e memória por conta,
estado de objetivos e pendências com proveniência/escopo, resposta
fundamentada no PDF correto (dez questões), validação de modelo real,
além dos aceites físicos e etapas E6–E9.

**E5.4 — validação final no código congelado:** suíte geral
`-m "not slow and not integration and not real_model"`: **3.162 passed,
3 skipped, 10 deselected, 0 failed/errors; cobertura 76,84%;
435,15 segundos; código de saída zero**. Artefatos
`full-suite-final.log`, `full-suite-final.xml`,
`coverage-final.json` no diretório privado E5.4. Os 620.595 avisos
do pytest exigem triagem em E8, não representam testes reprovados.
**Node: 37/37 aprovados**, Ruff/format e sintaxe JS aprovados,
Chrome real sintético 1366/390/320 px aprovado. Nenhum teste de
modelo GGUF real, isolamento por usuário de memórias ou aceite físico
foi realizado. O estado E5 global permanece parcial; E6–E9 pendentes.

## E5.5 — verificador de prova em PDF com fonte registrada (12/10/2026, recorte automatizado)

**Base:** commit `fa96f8c`, branch `agent/consolida-web-seguranca`.
Sem acesso a documentos particulares ou banco do usuário. A fonte dos testes
é gerada temporariamente por `pypdf`; as provas em DOCX são temporárias.

**Lacuna anterior:** `verify_task` validava arquivos existentes e JSON, mas
uma prova gerada com 0 ou 9 questões e sem leitura do PDF poderia ser
declarada concluída. Isso não comprova o uso do documento correto.

**Implementação:** `core.document_task_evidence.requests_pdf_exam` identifica
somente pedidos explícitos para criar/gerar **prova de 10 questões com PDF**.
A validação na conclusão de `TaskSession.finish` exige (a) uma única fonte PDF
com leitura bem-sucedida por `ler_arquivo` ou `processar_arquivo`; (b) caminho
autorizado e arquivo com texto extraível, até 64 MiB/150 páginas; (c) SHA-256
estável antes/depois da extração, confrontado com o registro autorizado quando
presente; (d) documento final PDF/DOCX produzido por
`gerar_documento_local` e pertencente ao inventário de artefatos verificáveis;
(e) hash de saída estável antes/depois da leitura; (f) dez questões únicas
numeradas de 1 a 10; (g) pelo menos dois termos relevantes em comum, incluindo
um não genérico, entre fonte e entrega. Se o caminho de leitura foi reparado
a partir de um nome de arquivo pedido pelo modelo, este nome também precisa
combinar com os termos do objetivo.

**Falha fechada:** sem leitura; dois PDFs distintos; PDF sem texto/imagem
dependente de OCR; PDF modificado; autorização de fonte inválida; output
fictício/alterado; 0/8/9/11 questões; itens numerados em duplicidade; arquivo
de tema diferente -> tarefa `failed`, sem rodapé de conclusão nem sucesso
aparente. `task.verification.pdf_exam` registra caminho/hash/páginas, contagem,
termos compartilhados, limitações e problemas; `verification.passed=False`
quando a etapa falha. Não modificar documento de entrada para tentar corrigir.

**Limites importantes:** coincidência lexical **não** comprova correção,
qualidade pedagógica, origem semântica de cada questão ou correspondência
infalível com o documento correto quando os assuntos coincidem. Não há
citação obrigatória de cada questão por página e a revisão com GGUF real
continua pendente. Este contrato cobre somente o pedido explícito de prova
de dez questões baseada em PDF, não todas as tarefas de pesquisa ou relatórios.
Não há OCR de PDF digitalizado, nem liberação de permissões implícitas.

**Testes:** `tests/test_document_task_e55.py` usa 19 casos sintéticos
e a bateria focada com `test_local_source_reasoning.py`,
`test_agent_platform.py`, `test_module_access_resume.py` e
`test_document_fill_reliability.py` aprovou **118/118** antes da
verificação final. O aceite não comprova inferência com um LLM real.

**Aceites pendentes:** prova de dez questões com GGUF real e verificação
humana de evidência por página, formulação pedagógica, seleção correta
entre PDFs similares, estado incremental de objetivos/pendências,
revisão de memória automática por conta, aceites físicos E1–E4, E6–E9.

**E5.5 — fechamento automatizado em fonte congelada (12/10/2026):**
**3.181 passed, 3 skipped, 10 deselected, 0 failures/errors,
76,90% coverage, 389,42 s**, processo retornou código zero.
A execução produziu JUnit `full-suite-final.xml`, log
`full-suite-final.log` e cobertura `coverage-final.json` em
`.tmp/enterprise-plan/E55-document-gate-20261012/`.
Verificação dirigida: **118/118**; Node: **37/37**; Ruff limpo.
Os **626.520 avisos** do pytest precisam de triagem futura de
dependências/ruído; não devem ser apresentados como falhas.
Nenhum modelo GGUF real ou documento privado foi carregado. A
qualidade semântica de cada questão não recebeu aceite físico.

## H1 — correções após homologação humana (12/10/2026)

**Origem das evidências:** inspeção somente leitura das conversas e tarefas do
próprio Celsius salvas em `data/conversations` e `data/agent_tasks.db`,
a pedido do operador. Os registros originais, anexos, bancos de clientes,
modelos e preferências não foram modificados. A verificação humana anterior
marcou prova e memórias aprovadas, continuidade parcial, consulta ao PDF com
falha e responsividade/estoque parciais.

**Falha real da prova:** tarefa `ef3cbfd9c66f`, fonte de matemática discreta
com 139 páginas, criou de fato um PDF com dez questões enumeradas como
`1.` a `10.`. A validação E5.5 aceitava apenas o prefixo `Questão` ou
`Pergunta` e registrou `failed` mesmo após a criação. O regex agora reconhece
ambas as numerações; a própria tarefa histórica, examinada sem alterar seu
estado, retorna `passed=True`, `question_count=10`. **O checkpoint antigo
continua marcado como falho:** não se reescreve histórico operacional para
simular êxito retroativo. O novo fluxo é para execuções seguintes.

**Resultado no chat:** após conclusão validada, o texto da cópia efetivamente
produzida em PDF ou DOCX é extraído, comparado por SHA-256 com o inventário e
acrescentado à resposta final em seção de prévia, com limite de 16 mil
caracteres e truncamento declarado. Não regenera perguntas com a LLM e não
exibe caminhos/arquivo inexistentes como prova. Entradas não validadas não
geram prévia.

**PDF extenso:** tarefa histórica `e0e750a2d8c5` com PDF da Bíblia de
3.364 páginas falhou por contexto insuficiente, não por evidência de vazamento
de permissão. Para PDFs acima de 500 páginas, as ferramentas de leitura
devolvem um aviso curto em vez de amostra arbitrária de muitas páginas; o
agente pode solicitar `ler_arquivo(termo_busca="...", inicio=N)`.
A busca local limitada retorna página física, trecho, hash, status de
cobertura, `next_page` para continuar e indicação explícita de busca parcial.
A pesquisa real por expressão literal examinou inicialmente 440 páginas
no orçamento de 10 s e retornou `partial_no_match`; isto **não** comprova
que o capítulo esteja ausente ou que o relato tenha sido completado.
O sucesso semântico sobre esse PDF e OCR continuam pendentes de teste físico.

**Duas conversas:** o backend existente enfileira pedidos de conversas
distintas, mas o app.js bloqueava nova conversa ao manter `state.busy`.
Agora a interface web estaciona somente a observação do trabalho anterior,
continua monitorando seu ID sem repetir a ferramenta, libera a nova conversa
e retoma o acompanhamento ao voltar. Não executa dois modelos GGUF em
paralelo. Resultados atrasados de jobs não ativos são ignorados, monitoramentos
locais são limpos no logout e um pedido ainda não aceito no servidor não é
abandonado. A exclusão de conversa com job ativo continua bloqueada.

**Entrada/saída por voz:** a transcrição local existente envia o comando de
estoque pelo fluxo normal do chat. No modo Work, um pedido de confirmação
de movimento pendente pode ser aceito ou recusado por fala explícita
(`Autorizo a saída do estoque`, `Recuso a entrada do estoque`), se houver
**exatamente uma** aprovação identificada na conversa com código e etapa
`entrada_estoque`/`saida_estoque` correspondente. O comando segue para
o mecanismo prévio de autorização no backend: prazo, escopo, código,
assinatura da ação e privilégios permanecem obrigatórios. Fala genérica
`confirmo` não libera efeitos. **Não existe reconhecimento biométrico da voz**:
a confirmação depende da sessão autenticada e do uso manual do microfone;
não equivale a autenticação da identidade do locutor nem dispensa autenticação
forte quando exigida.

**Aceite:** testes unitários/regressivos sintéticos, não substituem homologação
humana de dois navegadores, modelo GGUF real, recuperação do Sermão do Monte,
operações reais de entrada/saída por voz com microfone em sessão autenticada,
provas longas e execução simultânea com condições reais de memória/CPU.
Não iniciar E6–E9 antes do diagnóstico e dos aceites ainda abertos. Nenhum
PDF, dado privado ou tarefa histórica foi regravado.

**H1 — fechamento automatizado (12/10/2026):** Python completo (excluindo slow/integration/real_model): 3.190 aprovados, 3 ignorados, 10 excluídos, zero falhas, cobertura 76,93% (25.060/32.574 linhas), 398,58 s, código 0. Node: 47/47, zero falhas. Ruff e sintaxe JS aprovados. Evidências: `.tmp/enterprise-plan/H1-human-followup-20261012/`. Os 629.891 avisos do pytest necessitam triagem separada. E6–E9 não liberadas: falta homologação com GGUF real, microfone e múltiplas conversas no navegador.

**H1 — smoke adicional com navegador e GGUF (12/10/2026):**
`scripts/smoke_h1_chat_ui.py` abriu Edge/Chromium headless com os HTML,
JS e CSS reais do Celsius, mas somente HTTP simulado. Enviou duas
conversas com tarefas pendentes, navegou entre elas e confirmou que os
resultados não se misturam nem interrompem os trabalhos em fila. Verificou
um mapeamento fictício de aprovação de saída por voz, tela a 390 e 320 px,
limpeza no logout e ausência de erros de página. Resultado: **passed**,
zero chamadas a banco real/modelo/estoque/terceiros. Capturas em pasta
temporária do teste, fora do Git. O teste existente
`scripts/smoke_module_access_ui.py` também retornou **passed** no Edge
com API sintética e controles reais.

**Teste de GGUF real (uma amostra, sem ferramentas):** modelo local
Qwen3 8B Q4_K_M (~4,68 GiB), RX 7600 usando backend Vulkan. No
benchmark sintético `scripts/benchmark_agent_context.py` o modo
`brief=True` carregou em ~8,4 s e respondeu em ~3,1 s, sem solicitar
ferramentas, **mas não apresentou o cálculo esperado**; esta amostra
não recebe aceite de qualidade. Repetição com raciocínio habilitado
(`brief=False`) concluiu com `finish_reason=stop`, **resultado
esperado identificado**, sem chamada de ferramenta indevida, geração
~17,6 s. São amostras pontuais de inferência, não equivalem à
homologação completa do produto/voz/documentos ou metas de latência
p95. O avaliador não armazena texto privado ou execução de ferramenta.
Evidências internas em
`.tmp/enterprise-plan/H1-human-followup-20261012/`.

**Decisão de gate:** H1 automatizada e o smoke Chrome/Edge aprovados,
mas **não liberar E6** até verificar com o aplicativo em uso o resumo do
PDF longo com fonte/páginas e entrada/saída por microfone com aprovação
de fato, auditoria, rollback/ausência de duplicidade e duas conversas
reais sobre o mesmo modelo sem travar. E5 global permanece parcial.

## H2 — Comandos de estoque por voz: nomes variáveis e autorização curta (12/10/2026)

**Evidência recebida na homologação:** áudio "dê baixa em 3 unidades
do item Marreta do Thor" apareceu na transcrição como "ID baixa em
3 unidades do item. Marreta do Tor"; o parser procurava indevidamente
"do item. marreta do tor". Outro turno gerou autorização para saída de
8 unidades de "Arame em pó" mas rejeitou a resposta curta "Autorizar."
porque, sem prefixo "acesse", o novo turno não conservava a autorização
de consulta. Isso não é falta de cadastro necessariamente: são falhas
distintas de interpretação da fala e roteamento da aprovação.

**Correção genérica, não por produto:** o novo
`core/stock_name_resolution.py` remove apenas estruturas do comando
("do item", pontuação, preposições iniciais), normaliza Unicode e
compara o nome com o catálogo REAL, com prioridade a correspondência
exata, parcial única e variação ortográfica pequena/inequívoca. Conserva
números/SKUs, evita selecionar homônimos, recusa empates. O mesmo
resolvedor atende ao atalho de estoque (`ai/react.py`) e à ferramenta
`buscar_item_estoque` usada pelo modelo (`ai/tools.py`).
Não há dicionário de nomes específicos nem dependência de nuvem.
"ID baixa" só equivale a "dê baixa" se existir contexto de estoque
literal ou **acesso confiável a ESTOQUE já autorizado no turno**.
Nome canônico e quantidade são mostrados antes da aprovação, inclusive
quando a correspondência é aproximada; nenhuma busca altera quantidade.

**Confirmação confiável de múltiplos turnos:** a função
`pending_for_scope` consulta exclusivamente operações ainda válidas no
`ToolApprovalStore` com hash da proposta intacto. Mensagens curtas como
"Autorizar", "Autorizo", "Confirmo" ou "Recuso", e expressões específicas
"Autorizo a saída do estoque" ou "Recuso a entrada do estoque", podem
identificar **uma única movimentação** previamente proposta na
**mesma conversa e identidade autenticada**. Havendo dois candidatos
compatíveis, exige código; ausência, expiração, revogação ou troca de
conta resulta em recusa. A autorização original é usada apenas para
retomar a ação específica, revalidando o módulo e as permissões no
`restore_access`; não reabre consultas antigas nem libera outros
módulos. Os códigos de tarefas Work fora desta loja permanecem tratados
pelo seu fluxo anterior. A transcrição por voz NÃO comprova identidade;
a sessão e as permissões continuam obrigatórias.

**Aceite técnico limitado:** testes isolados usam nomes e estoques
sintéticos e verificam quantidade, nome canônico, aprovação uma vez,
tentativa duplicada, expiração, contexto/conta distintos, autorização
revogada, ambiguidade, modo Work e regressões. Nenhuma saída real foi
efetuada nos bancos do usuário. O teste físico com microfone real e
qualidade acústica de vários locutores ainda precisa de homologação.
Esta frente H2 não representa avanço para E6 sem o aceite humano H1.

**H2 — regressão final:** `ruff format/check` sem erros, suíte Python
`-m "not slow and not integration and not real_model"`: **3.228
aprovados, 3 ignorados, 10 excluídos, zero falhas, saída 0 em 398,64 s**.
Suíte JavaScript completa: **47/47 aprovados**. Evidências e JUnit:
`.tmp/enterprise-plan/H2-voice-inventory-20261012/final.log` e
`final.xml`. O primeiro ciclo de regressão descobriu incompatibilidade
com `CANCELAR` do WhatsApp; o controle global foi preservado e todos
os testes específicos e a suíte completa passaram na nova execução.
Foram emitidos 639.887 warnings pelo pytest, pendentes de triagem.
**Aceite humano ainda necessário:** repetir em sessão web autenticada,
com estoque de teste e microfone, ambas as falas reportadas, confirmar
item/quantidade apresentados e verificar que só uma movimentação
autorizada aparece no extrato, com saldo correto. O áudio real e
a concorrência da instalação não foram exercitados nesta bateria.

## H3 — Consulta pontual de quantidade em estoque pelo Celsius Web (12/10/2026)

**Aceite humano H2 recebido:** o usuário confirmou funcionamento aceitável dos dois
comandos por voz — baixa de 3 unidades da Marreta do Thor e de 8 unidades do
Arame em pó — com autorizações por fala (`autorizar`/`confirmar`). Trata-se de
homologação de movimentação real na interface Web relatada pelo operador,
não de inspeção independente dos saldos e auditorias.

**Nova falha reportada:** ao perguntar o saldo específico de "esticador de
parafuso", o Celsius retornava a lista completa de itens. Solução H3:
`stock_quantity_read_arguments` analisa perguntas completas de saldo
individual de forma genérica, incluindo variações faladas de
`acesse estoque e veja quantas unidades eu tenho do [produto]`.
Uma rota `read` escolhe a ferramenta existente `buscar_item_estoque`
com o novo argumento opcional `apenas_quantidade=True`, sem iniciar o GGUF
e sem solicitar ou executar baixas. A ferramenta usa exclusivamente os
nomes cadastrados no módulo ESTOQUE, reutilizando
`resolve_spoken_stock_name` da H2 para reconhecer pequenas variações.
O resultado mostra SOMENTE nome canônico e saldo do produto encontrado,
sem listar outros itens ou expor os IDs do catálogo. Nomes ausentes
recebem resposta de ausência, e ambiguidades exigem esclarecimento; não
inventa quantidade. Perguntas genéricas de listagem continuam com
`listar_estoque` e pedidos com segunda ação não são desviados.

O parser de autorização de fonte foi ampliado para os preâmbulos falados
`acessa estoque` e `entra, acessa o estoque`, mantendo a liberação
explícita do módulo, vínculo à identidade e separação de fontes privadas.
Nenhum dado real de estoque é utilizado pelos testes sintéticos.
A preferência de interface principal segue Celsius Web; este ajuste
é no backend servido ao navegador. Teste de voz físico e verificação
humana do saldo individual ainda serão necessários, sem retirar a
homologação já recebida das baixas H2.

**H3 — validação automatizada final (12/10/2026):** teste de leitura pontual
de produto em fluxo completo de conversa web autenticada com dados sintéticos
passou, comprovando rota `read` que não carrega GGUF, preserva módulo/conta e
retorna apenas nome/quantidade do item consultado, sem alterar saldo. Bateria
direcionada de roteamento/acesso/estoque: **336 aprovados**, zero falhas;
Ruff aprovado. Suíte JavaScript do Celsius Web: **47/47**. Suíte completa
Python `-m "not slow and not integration and not real_model"`:
**3.249 aprovados, 3 ignorados, 10 excluídos e zero falhas**, código
de saída 0, 529,16 segundos. Relatórios JUnit e logs em
`.tmp/enterprise-plan/H3-stock-quantity-20261012/`.
Os 643.412 warnings exigem triagem separada. O comportamento de áudio
real com o novo pedido de saldo individual ainda depende da homologação
física pelo operador; não se deve considerar homologado sem ela.


## Retomada do plano — aceitações reais do Chat normal e recorte E6.1 (12/10/2026)

**Escopo confirmado pelo operador:** todas as homologações H2/H3 recentes ocorreram no
**chat normal do Celsius Web**, não no modo Work. A navegação entre **duas conversas**
em uso real foi aceita pelo operador ("funcionou"). Isto demonstra alternância
da interface e preservação percebida do trabalho, mas não prova dois GGUF
residentes nem paralelismo de inferência, reversão, ausência de duplicidades
de efeitos ou p95 da carga. H2: duas baixas por voz, aprovações "autorizar"/
"confirmar", aceitas. H3: leitura pontual de saldo via voz, aceita.

**Falha humana H1 documentada, não resolvida por solicitação explícita:**
em chat normal, "acesse documentos e faça um resumo de JOÃO 4:12–33",
com `Biblia.pdf` indexado (PDF extenso), produziu alegação de que o
trecho não estava disponível, citações/associações desconexas e resumo
"baseado no conhecimento geral (não nos documentos)" sem páginas ou
evidência extraída. **Resultado: REPROVADO** para recuperação fundamentada,
apesar de o modelo responder. O usuário pediu EXPRESSAMENTE para adiar a
correção da Bíblia, mas continuar o plano. O PDF e a base real não foram
alterados. Esse aceite H1 e o gate de E5 documental continuam **abertos**,
sem declarar E5 encerrada ou E6 apta a produção.

**E6.1, fatia independente autorizada:** aprimorar comunicação de falhas
em `core/web_research.search_news`, apenas para pesquisa pública, sem PDF
e sem envio WhatsApp. Antes, quando DuckDuckGo e RSS Google Notícias
falhavam simultaneamente, devolvia "Nenhuma notícia com data verificável"
como se a busca houvesse sido concluída. A resposta agora distingue
falha de conexão/provedores de ausência comprovável de resultados na
janela pedida, sem expor detalhes técnicos de erro nem inventar fatos.
Cobertura parcial é rotulada explicitamente quando um provedor falha e
outro devolve registros verificáveis. Títulos/datas/URLs continuam
atribuídos às fontes e a indicação de que o artigo completo não foi
lido permanece. A rota de notícias simples preserva ausência de GGUF
mesmo na falha, como testado em conversa simulada do canal web.

**Limites deste recorte:** não implementa cache com validade, controle
offline central de todas as ferramentas web, pesquisa de páginas completas,
classificação aprofundada de credibilidade, garantia de entrega externa ou
ativação da E6 como etapa final. Não houve navegação na internet real nos
testes. E6–E9 continuam parciais/bloqueadas para produção pelo gate do PDF
e demais homologações.


**E6.1 — fechamento automatizado (12/10/2026):** testes focados
`tests/test_web_research.py`, `tests/test_direct_browser.py` e
`tests/test_browser_research.py`: **50 aprovados**, sem internet real.
Suíte JavaScript completa: **47/47 aprovados**. Python completo
`pytest -q -m "not slow and not integration and not real_model"`:
**3.254 aprovados, 3 ignorados, 10 excluídos, zero falhas**, processo
com código 0, 427,95 segundos. Os 646.046 warnings de bibliotecas
e testes são pendência de triagem, não equivalem a reprovação.
Ruff e diff-check aprovados. Evidência local isolada em
`.tmp/enterprise-plan/E61-news-reliability-20261012/full.xml`,
`full.log` e `node.log`. Teste humano dos provedores reais
permanece pendente; não foi alterada a preferência offline, nenhuma
mensagem a terceiros foi enviada e nenhum documento de usuário
foi lido ou modificado neste pacote.

## E6.2 — Preferência offline como bloqueio de pesquisa externa (12/10/2026)

**Objetivo:** dar efeito verificável ao ajuste já existente
`customer.local_offline_required`, respeitando o Chat normal do Celsius Web
e a arquitetura local-first, sem alterar o ajuste persistido no equipamento
do usuário nem expandir o acesso a módulos privados.

**Fatia implementada:** módulo `core/research_network_policy.py`
estabelece gate fail-closed para pesquisa pública. Com modo local/offline
**obrigatório** ativo, os caminhos `search_news`, `pesquisar_web`,
`_weather_forecast`, `_bing_search`, `fetch_public`,
`ai.browser.navegar_web`, `_tool_pesquisar_google` e o fallback
de feeds de notícias param *antes de conexão/DNS/browser*.
As respostas de alto nível são explícitas: nenhuma fonte externa foi
consultada. A função `fetch_public` e o fallback direto do Bing
lançam exceção tipada `ResearchOfflineError` quando bloqueados,
sem fallback silencioso para um resumo supostamente atualizado pelo GGUF.
Com `local_offline_required=False`, o fluxo explícito de pesquisa
pública continua disponível; esta opção NÃO autoriza o envio de
dados privados de estoque, clientes ou documentos a provedores públicos.
Permissões, URLs seguras e políticas de ações externas permanecem
independentes.

**Falhas sanitizadas:** exceções técnicas de provedor na pesquisa web,
geocodificação meteorológica e navegação por navegador deixam de ser
exibidas diretamente em mensagens ao usuário, evitando vazar detalhes
como tokens, endereços internos ou parâmetros de serviço.
Sem fonte verificável não se fornece um carimbo falso de pesquisa
concluída. Testes online foram adaptados para conceder explicitamente
permissão de pesquisa, em vez de depender do padrão (offline=True).

**Limite deliberado:** esse gate cobre somente as ferramentas de
**pesquisa pública** mapeadas; não certifica ausência de toda rede
do programa (autenticação, mensagens externas, downloads, provedores
de voz, telemetria e integrações seguem as próprias políticas).
Ainda faltam o cache temporal de evidências, pesquisa cruzada em
fontes completas, timeout consolidado e aceite físico da busca online
com fontes reais; não declarar E6 completa. O problema do
`Biblia.pdf` (João 4:12–33) permanece documentado como reprovado e
adiado por decisão do usuário, e a E5 não foi declarada pronta.
Bateria dirigida: **62 aprovados**, Ruff aprovado, dados e conexões
de teste sintéticos, sem chamadas externas reais.


**E6.2 — fechamento automatizado definitivo (12/10/2026):**
bateria dirigida de pesquisa, offline, browser e roteamento: **62 aprovados**.
Regressão JavaScript do Celsius Web: **47/47 aprovados**. Suíte Python
`-m "not slow and not integration and not real_model"`: **3.266 aprovados,
3 ignorados, 10 excluídos, zero falhas, código de saída 0** em
432,98 segundos. Os 652.141 warnings emitidos pela suíte não
constituem falhas; permanecem para triagem posterior.
Ruff e formatação nos arquivos modificados aprovados.
JUnit e logs de execução (não versionados) em
`.tmp/enterprise-plan/E62-offline-research-20261012/full.xml`,
`full.log` e `node.log`.
Foram preservados os bancos, configurações do usuário, documentos,
modelos e dados pessoais. Nenhuma chamada real aos provedores foi
executada no recorte. A verificação manual de uma sessão Web no modo
offline e outra com opção de pesquisa online liberada ainda deve
ser concluída no produto; E5 documental e E6 completa permanecem
pendentes.

## E6.3 — Proveniência e frescor limitado de fontes públicas (12/10/2026)

**Motivo:** pesquisas públicas distinguiam notícias pela data de publicação
(E6.1) e respeitavam a preferência offline (E6.2), mas a resposta não
identificava sempre o horário da consulta nem diferenciava dados reutilizados
de uma nova pesquisa. Isso poderia fazer uma notícia antiga parecer atual.

**Escopo implementado, sem alterar dados privados:**
- Notícias `search_news` agora distinguem **publicação** (`Publicada em`)
  de **consulta** (timestamp UTC da obtenção); não afirmam que a matéria
  inteira foi lida nem que publicação continua atual.
- `core/research_evidence_cache.py`: cache **apenas em memória**,
  TTL de **120 segundos** medido por relógio monotônico, até **64**
  entradas com remoção da menos recentemente usada. Chaves incluem
  identidade da conta, pergunta normalizada, tópico e janela de datas.
  Nunca armazena arquivos, memória privada, estoque ou documentos.
- Somente resultados de notícias com evidências `[FONTE_WEB]`,
  fontes com data na janela pedida e pesquisa sem falha/ausência
  de provedor podem ser armazenados. Pesquisa com erro, cobertura
  parcial ou zero fonte não é guardada. Após a expiração, **não**
  reapresenta dado antigo como pesquisa atual. A resposta de cache
  avisa que **não houve nova consulta**, informa origem temporal e
  prazo de reutilização; TTL não comprova atualidade da notícia.
- A preferência local/offline obrigatória continua bloqueando a
  pesquisa **antes de examinar o cache**. Pedidos explícitos sobre
  `meus documentos`, `meu estoque` ou `minhas memórias` não seguem
  para os provedores externos, nem são elegíveis a cache.
- Busca web genérica e clima continuam **sem cache** neste recorte.
  Agora identificam horário da consulta e alertam que snippets de
  buscador não são prova de leitura integral nem de atualidade.
  Previsão do tempo igualmente informa que os dados podem mudar.

**Limites:** não há cache permanente/disk, coordenação multiprocesso,
HTTP conditional requests, refresh em background, garantia de verdade
do conteúdo, detecção semântica de notícia antiga republicada ou
prova de leitura integral das fontes. A validade de 120 s vale
**somente para reutilização da pesquisa**, não para o fato noticiado.
Não houve consulta a sites reais nesta validação; o operador deverá
homologar acesso aos provedores no Celsius Web quando oportuno.
Não modifica os modelos GGUF nem a falha previamente documentada
do `Biblia.pdf` (João 4:12–33), que permanece adiada.
E5 documental e E6 geral continuam incompletas; E6.3 é
recorte independente, não autorização de avanço irrestrito a E7–E9.

**Teste dirigido:** 79 casos aprovados sem falhas em cache, busca de
notícias, offline, navegador e roteamento, com fontes sintéticas;
inclui duas consultas pelo Chat normal sem carregar o GGUF,
separação por contas, expiração na fronteira do TTL e bloqueio
de fontes privadas. Ruff aprovado.


**E6.3 — fechamento automatizado final (12/10/2026):**
bateria dirigida **79 aprovados e zero falhas**, incluindo consulta
duplicada no chat normal, cache, segregação de contas, expiração
monotônica, janela de datas, pesquisa privada bloqueada e modo
offline antes do cache. JavaScript do Celsius Web: **47/47 aprovados**.
Python completo `pytest -q -m "not slow and not integration and not real_model"`:
**3.283 aprovados, 3 ignorados, 10 excluídos, zero falhas**,
processo retornou **código 0** após 406,33 s. Avisos de
dependências/testes: 660.088, para triagem posterior; não equivalem
a reprovação. Ruff e formatação aprovados.
JUnit/logs em
`.tmp/enterprise-plan/E63-news-freshness-20261012/full.xml`,
`full.log` e `node.log`, não versionados.
**Pendente:** ensaio manual no chat Web com provedores reais
e relógio local, avaliação factual dos resultados. E5 documental,
E6 global, comunicação externa com garantia de entrega e demais
etapas não liberadas por esta validação.


## E6.4 — Qualidade mínima das fontes de pesquisa pública (12/10/2026)

**Motivo:** a validação anterior do agente para tarefas de pesquisa aceitava
qualquer URL presente no texto devolvido por uma ferramenta. Assim, uma URL
solta em uma mensagem de erro poderia parecer evidência. Além disso,
resultados com uma única origem poderiam ser resumidos como consenso.

**Implementação de escopo restrito:**
- `core/web_evidence_quality.py` inspeciona apenas blocos dedicados
  `[FONTE_WEB]` com conteúdo descritivo e uma linha `URL:` válida.
  Não realiza DNS nem acesso a páginas. Links HTTP(S) inválidos,
  locais/privados, com credenciais, porta não padrão ou variantes
  numéricas de loopback são rejeitados. A URL de fonte é **referência
  candidata**, não prova da verdade do artigo nem de sua leitura integral.
- `ai.task_runtime._has_verifiable_web_evidence` passa a exigir essa
  estrutura em lugar da presença de uma URL arbitrária. O ramo de
  pesquisa em `ai.react` avisa o modelo quando há apenas uma origem
  e orienta a não apresentar confirmação independente inexistente.
- `core.web_research._dated_news` rejeita entradas com URLs
  inadequadas antes de compor evidências. `news_digest` não renderiza
  links inválidos; respostas com fontes legítimas de uma só origem
  incluem **cobertura limitada / ausência de confirmação independente**.
  Múltiplas origens de links tampouco são classificadas automaticamente
  como fatos provados.
- `core.commands.pesquisar_web` filtra referências públicas antes
  da exibição, inclusive no fallback do Bing, e inclui ressalva de
  qualidade da evidência nas respostas de pesquisa genérica.
- Mantidos E6.1 (indisponibilidade de provedores), E6.2 (gate offline),
  E6.3 (cache curto temporal e por conta). Nenhuma modificação nos
  arquivos de usuários, no GGUF, no estoque e no índice de PDFs.

**Limites explícitos:** avaliação sintática/estrutural de referências,
não verificação de conteúdo completo, reputação da editora, confirmação
factual automatizada, independência editorial real nem leitura de
artigos. Uma origem de domínio diferente pode republicar a mesma notícia.
Os testes usam URLs e resultados sintéticos; aceite humano com buscas
reais no chat normal continua pendente. A falha anterior com
`Biblia.pdf`, João 4:12–33, permanece adiada e **reprovada**;
E5 e E6 globais não estão concluídas.

**Bateria dirigida:** 105 casos aprovados sem falhas. Inclui teste
integrado do chat normal: uma manchete com endereço inválido foi
descartada e não chegou à resposta, sem carregar GGUF. Ruff aprovado.


**E6.4 — fechamento da regressão automática (12/10/2026):**
teste dirigido de pesquisa/E6.1–E6.4, navegador e Chat normal:
**105 aprovados, nenhuma falha**, com fixtures sintéticas,
sem rede externa. JavaScript do Celsius Web: **47/47 aprovados**.
Python geral `-m "not slow and not integration and not real_model"`:
**3.309 aprovados, 3 ignorados, 10 excluídos, nenhuma falha**,
código de saída **0**, 392,89 s. Foram emitidos 667.163 warnings
de testes/dependências, para triagem separada; não equivalem a
reprovação. Ruff passou nos arquivos modificados.
Logs/JUnit privados em
`.tmp/enterprise-plan/E64-source-quality-20261012/full.log`,
`full.xml` e `node.log`, fora do Git.
O usuário ainda não homologou este recorte com notícias e páginas
reais no chat Web. Nenhum conteúdo de usuário foi consultado
ou alterado, e os arquivos privados fora do Git foram preservados.

## E6.5 — Reserva de entrega e idempotência de ingresso Web (12/10/2026)

**Escopo executado:** confiabilidade de *resultados* enviados pelo WhatsApp
e prevenção de reenvio acidental do *mesmo POST* no chat normal Web;
não altera o GGUF, o estoque nem os registros de clientes.

**Outbox WhatsApp:** `WhatsAppOutbox.claim(id,jid)` usa um
`UPDATE ... WHERE state='queued' AND jid=?` atômico em SQLite. Duas
rotinas/processos que lerem o mesmo snapshot da fila não reservam
simultaneamente a mesma entrega. A transição de `sending` para
`queued` (somente indisponibilidade *antes* da tentativa), `sent`
(confirmação da ponte), `uncertain` (sem confirmação) ou `failed`
(arquivo/permissão/registro inválidos) usa comparação de estado.
Itens `sending` encontrados na inicialização são classificados como
incertos, **não** reenviados automaticamente. `REENVIAR RESULTADO`
reabre apenas entregas `uncertain` do **último grupo de resultado**
daquele JID, sem reexecutar a tarefa original. `failed` por autorização
revogada, anexo ausente ou corrupção de registro não é reaberto pelo
atalho. Um novo pedido com autorização válida continua sendo o caminho
para uma nova operação. O status `sent` significa apenas que o
adaptador do WhatsApp confirmou a aceitação da solicitação, **não**
que o destinatário recebeu ou leu; mensagem para envio a contatos foi
ajustada para não prometer leitura/recebimento.

**Ingresso HTTP do Chat normal:** o navegador manda um `request_id`
opaco gerado uma vez por tentativa de envio; o backend valida
sintaxe, guarda por conta e fingerprint dos parâmetros do turno em
`ChatCoordinator`, sob a mesma trava da criação do trabalho.
O mesmo POST repetido retorna **o job original**, sem adicionar
mensagem ao histórico nem executar novamente uma possível operação.
Reutilizar a chave com outro conteúdo é erro 400; clientes antigos sem
`request_id` permanecem compatíveis e cada pedido intencional gera
uma nova chave. O frontend tem fallback de geração para browsers onde
`crypto.randomUUID` não está disponível.

**Limitações importantes:** a tabela de idempotência HTTP é **em
memória**; não certifica replay seguro após reinicialização do
servidor/processo nem operações independentes com chaves diferentes.
Nenhum sistema consegue comprovar entrega exatamente uma vez em rede
externa sem cooperação/identificadores do transporte. Também não
altera a semântica de comandos de confirmação repetidos em outros
módulos ou `_reply` para avisos de controle WhatsApp. O outbox
SQLite protege concorrência de retirada com `claim`, mas pressupõe
uma instância principal do serviço WhatsApp para recuperação de
`sending` em reinicializações. E6 permanece parcial. PDF Bíblia,
João 4:12–33, segue reprovado/adiado.

**Validação direcionada inicial:** 138 testes Python aprovados,
nenhuma falha, incluindo testes sintéticos de POST HTTP repetido e
concorrência de claim, resultados incertos, falhas de autorização,
segregação por conta e preservação dos cenários anteriores.
Nenhuma mensagem real foi enviada a terceiros, nenhum estoque
ou arquivo do usuário foi modificado.


**E6.5 — fechamento da regressão automatizada (12/10/2026):**
bateria de WhatsApp, concorrência, ingressos Web e filas **138
aprovados, zero falhas**. Suíte JavaScript completa: **47/47
aprovados**. Regressão Python `-m "not slow and not integration and
not real_model"`: **3.320 aprovados, 3 ignorados, 10 excluídos,
zero falhas** em 419,98 s, conforme relatório JUnit e log integral.
672.475 avisos de bibliotecas/testes continuam para triagem
futura, sem reprovação. Ruff aprovado no recorte.
Logs em
`.tmp/enterprise-plan/E65-delivery-idempotency-20261012/full.log`,
`full.xml` e `node.log` (não versionados).
Homologação humana com reconexão real do WhatsApp e repetição do
POST por uma conexão instável permanece pendente. O recorte
não garante exatamente uma execução depois de reiniciar o
servidor Web nem entrega final a um destinatário.

## E6.6 — Parsing defensivo de RSS e limites de coleta pública (12/10/2026)

**Escopo:** completar recorte independente de robustez de pesquisa web, sem
modificar documentos locais, módulos privados, WhatsApp ou modelos GGUF.

- `core/web_rss_safety.py` impõe limite de **512 KB** por feed de notícias
  público (Google RSS), **30 itens** de saída, **6.000 elementos** e
  profundidade XML de **24**. A análise só aceita estrutura `rss/channel`.
  Rejeita `DOCTYPE` e `ENTITY` (inclusive maiúsculas/mistas) antes do
  parser XML; não busca entidades externas nem segue URLs de fontes
  retornadas pelo XML.
- `core.web_research._google_news` aplica timeout explícito de **8 s**,
  leitura máxima de 512 KB e parser defensivo com checagem de
  cancelamento. `fetch_public` exige timeout entre **1–30 s** e
  tamanho de leitura entre **1 byte e 2 MB** antes do DNS.
  Mantidos URL pública validada e redirecionamentos validados.
- Feeds inválidos, com declarações proibidas, profundidade/elementos
  excessivos ou erro de conexão são tratados como falha do provedor,
  **não** como notícia verificada; quando todos os provedores falham,
  o chat normal informa a indisponibilidade sem acionar GGUF para
  inventar notícias. A política offline E6.2 permanece na entrada,
  o cache E6.3 só guarda evidência adequada, e E6.4 continua a
  validar as referências.

**Limites:** essa proteção não representa certificação genérica para
todo XML do produto, nem assegura integridade de TLS/DNS em ambiente
hostil, independência de editoras, correção factual, leitura integral
de páginas ou entrega de documentos PDF. A consulta falha
conservadoramente em feeds que não obedecem ao perfil RSS aceito.
Aceite com fontes online reais e recuperação documental E5
permanecem pendentes. O PDF `Biblia.pdf` (João 4:12–33) continua
marcado como falha e adiado.

**Testes dirigidos:** **75 aprovados, 0 falhas**, incluindo payloads
XML malformados, `DOCTYPE`/`ENTITY`, feed grande, árvore profunda,
limites e consulta pelo Chat normal sem carregar GGUF, com mocks e
nenhuma chamada externa real. Ruff aprovado.


**E6.6 — fechamento automatizado definitivo (12/10/2026):**
bateria dirigida: **75 aprovados, 0 falhas**. Regressão JS completa:
**47/47 aprovados**. Python com filtro `-m "not slow and not integration
and not real_model"`: **3.336 aprovados, 3 ignorados, 10 excluídos,
0 falhas**, processo retornou **código 0** em 417,76 s.
677.829 avisos de dependências/testes permanecem em triagem,
não são falhas. Ruff e formato aprovados.
Logs/JUnit, mantidos fora do versionamento:
`.tmp/enterprise-plan/E66-rss-boundaries-20261012/full.log`,
`full.xml`, `node.log`. Não foram feitos envios reais, alterações
de estoque ou consulta a documentos privados. Ainda pendem testes
de navegação com fontes reais e de desempenho em hardware de produção.


**E6.6 — reforço de codificação XML (12/10/2026):** teste adicional
reproduziu um desvio real: `DOCTYPE` em UTF-16 escapava à inspeção de
bytes ASCII e era interpretado pelo parser. A entrada RSS agora exige
UTF-8 (BOM UTF-8 permitido) e recusa bytes NUL ou codificação inválida
antes de criar a árvore XML. Regressões de UTF-16/LE/BE, UTF-32 e BOM
UTF-8 foram acrescentadas. **63 testes dirigidos aprovados, zero falhas**
(RSS, pesquisa, modo offline, navegação com simulações). Nenhuma fonte
externa foi consultada; o aceite online real e o gate documental E5
continuam pendentes. Não há mudança de dados empresariais nem de modelos.


## E6.7 — aceitação online isolada e recuperação de provedores (12/10/2026)

**Escopo:** validar a coleta pública real, preservar o modo offline da
instalação e fechar falhas observadas com entradas malformadas do provedor.
Sem alterar credenciais, bases pessoais, PDF, GGUF ou transporte WhatsApp.

- `core/web_research.py` consome no máximo 12 registros do iterador DDGS,
  mesmo que o provedor ignore `max_results`. Registros não dicionário fazem
  esse provedor falhar de forma conservadora; o fallback Google RSS continua
  disponível, e uma falha não pode se passar por resultado vazio confirmado.
- `tests/test_research_recovery_e67.py` reproduziu duas falhas antes da
  correção (resposta `None` derrubando o fluxo e iterador com mil entradas
  consumidas), além de recuperação após timeout e cache apenas de sucesso.
- `scripts/smoke_public_research_e67.py --online` executa três sondagens
  exclusivamente públicas com configuração e armazenamento **temporários**:
  HTTPS estático, RSS Google e Chat normal; não exige GGUF nem envia mensagens.
  A opção `--online` é obrigatória; não modifica a preferência offline real.
- Na execução local com rede real: `example.com` **577 bytes / 0,12 s**;
  Google Notícias RSS **30 itens, 30 datados / 0,63 s**; Chat normal
  **completed, 8 links de fonte, GGUF não usado / 1,37 s**, sem erro
  de pesquisa. O DuckDuckGo devolveu **HTTP 403** no endpoint de notícias;
  o fallback RSS funcionou. São amostras locais não garantias de latência.

**Limites do aceite:** fontes distintas de links não comprovam leitura do artigo
ou correção factual. Não houve aprovação de entrega real WhatsApp,
reconexão física, nem aceitação do PDF da Bíblia João 4:12–33 (E5).
A E6 global continua pendente desses gates e de homologação operacional.
O smoke faz acesso real apenas quando invocado manualmente com `--online`.


## E6.8 — falhas de transporte WhatsApp e recuperação sem repetição (12/10/2026)

**Escopo independente:** distinguir recusa antes de qualquer envio de uma confirmação
que se perdeu durante/depois da tentativa; destravar leitores RPC quando o
subprocesso de WhatsApp encerra. Sem tocar estoque real, credenciais ou enviar
mensagens reais. Preservadas as proteções E6.5 contra reaplicar operações.

- `core/whatsapp.py` associa cada chamada pendente ao subprocesso que a recebeu.
  Ao fechar a saída, libera imediatamente apenas os seus waiters com erro de
  confirmação desconhecida, em vez de aguardar até 30 segundos. Fechar processo
  antigo não interfere em chamadas do subprocesso atual; respostas duplicadas
  não derrubam o leitor quando a fila do waiter já está preenchida.
- `integrations/whatsapp/bridge.mjs` devolve o código estável `NOT_CONNECTED`
  somente quando a requisição é recusada **antes** de `sendMessage`.
  `WhatsAppService._rpc` traduz esse sinal em `DeliveryUnavailableError` e o
  outbox conserva a saída em `queued`, pronta para nova tentativa **após** a
  reconexão. Ausência de confirmação após uma tentativa continua `uncertain`,
  nunca repetida automaticamente. Não interpretar o retorno da biblioteca como
  prova de leitura do destinatário ou garantia de entrega exatamente uma vez.
- Novos casos em `tests/test_whatsapp_recovery_e68.py`: EOF e desbloqueio,
  entrega incerta mantida após reinicialização, isolamento por processo,
  resposta repetida, rejeição pré-envio e recuperação pela fila. Testes usam
  transporte falso, armazenamento SQLite temporário e identidades fictícias.

**Limitações do gate:** nenhuma queda foi provocada no WhatsApp emparelhado do
usuário; nenhum envio real foi realizado, nem confirmação de destinatário
verificada. O arquivo diagnóstico local registrava `connected`, porém seu
carimbo de atualização tinha mais de três horas e não comprova estado atual.
A biblioteca Baileys é não oficial e não garante recibo final exatamente uma
vez. Operação/recepção física, reconexão real, PDFs E5 e aceite final E6
continuam pendentes de homologação com sessão e canal de teste autorizados.

**Validação E6.8 (12/10/2026):** 6/6 novos cenários aprovados.
Bateria direcionada com WhatsApp, autorização por módulo, E6.5,
entrega móvel e APIs Web: **148 aprovados, zero falhas**, em 53,48 s.
Suíte JavaScript existente: **47/47 aprovados**, sem falhas.
`node --check` do bridge, Ruff (lint/formato), e `git diff --check`
passaram. Os 6.242 avisos no pytest são de bibliotecas/deprecações e
não representam falha de teste. Não houve envio real a terceiro,
reconexão física, alteração em estoque nem uso de GGUF. A suíte Python
completa não foi executada e não deve ser considerada aprovada por esta bateria.

**E6.8 — proteção de estado após EOF (12/10/2026):** o encerramento
inesperado do subprocesso publica `error` para a interface e atualiza
`data/whatsapp/status.json` de forma atômica, sem QR, telefone ou texto.
Um `logged_out` voluntário continua `disconnected`, sem falso erro.
O teste adicional cobre esse caso: **7/7 cenários E6.8 aprovados**.
A bateria ampliada precedente de 148 testes passou antes desse teste
extra; a contagem final é registrada separadamente após nova execução.

**Fechamento automatizado definitivo E6.8:** suíte dirigida atualizada
**149 aprovados, 0 falhas** em 54,32 s, incluindo os sete casos E6.8,
WhatsApp, autorização, ingresso Web, entrega móvel e API. **47 testes
JavaScript aprovados**, sintaxe Node, Ruff e `git diff --check` sem erro.
Houve 6.295 avisos de bibliotecas/deprecações; não são reprovações.
Nenhum dado privado foi alterado e a suíte integral do projeto não foi
reexecutada. As novas regras só passam a valer no serviço ativo após
uma reinicialização operacional controlada, não executada neste pacote.


## E6.9 — idempotência durável de requisições HTTP Web (12/10/2026)

**Falha anterior:** a E6.5 guardava somente na memória do processo a
identidade `request_id`. Um navegador que repetisse o mesmo POST após
reiniciar o servidor poderia criar outro turno e executar novamente uma ação
externa ou alteração empresarial, mesmo com o mesmo identificador.

**Correção:** `core/chat_request_ledger.py` reserva atomicamente, em SQLite
WAL privado dentro de `data/`, a combinação `(principal_id, request_id)`
antes de criar conversa, mensagem ou executar ferramenta. A chave fica
associada a SHA-256 do conteúdo/escopo de entrada calculado pelo coordenador;
nenhuma pergunta, anexo ou resultado é armazenado na tabela de reservas.
Uma nova instância/processo consulta a mesma reserva.

- Mesmo processo, mesma chave/carga: mantém a resposta antiga com o mesmo
  ID de trabalho, compatível com E6.5.
- Após reinício/processo concorrente, mesma chave/carga: recusa com HTTP
  **409** e pede conferir histórico. **Não** abre novo trabalho, não promete
  reconstruir estado transitório da tarefa e não repete seus efeitos.
- Mesma chave e conteúdo distinto, mesma conta: **400**, colisão recusada.
  Contas diferentes têm namespace de chaves independente.
- Falha do SQLite/commit: **409**, sem iniciar nova tarefa (fail-closed).
  Chave nova e intencional continua criando outro pedido, como antes.
- Reservas não são removidas por expiração automática: descartar um registro
  pode permitir replay de uma operação externa antiga. Rotação/arquivamento
  requer política explícita e conferência de efeitos. Reservar uma chave e
  falhar/crash antes de escrever o turno pode bloquear uma tentativa legítima;
  é uma escolha conservadora para evitar repetir operações.

**Limites:** não é execução exatamente uma vez em todos os serviços. A
garantia é para requisições com `request_id` e a mesma instalação SQLite;
clientes antigos sem chave e instalações isoladas/migradas sem transferir esse
banco não recebem a proteção. O estado do job após reinício não é reidratado,
então o usuário deve conferir o histórico e só então enviar um novo comando
se a execução não ocorreu. A reserva cobre a API Web, não mensagens enviadas
a destinatários nem transporte móvel externo. E6 global, E5 documentais e
homologação física WhatsApp continuam pendentes.

**Testes isolados:** `tests/test_chat_request_ledger_e69.py` cobre
persistência, namespaces de contas, concorrência, novo processo Python,
POST HTTP repetido após reconstruir servidor, falha do SQLite e interrupção
entre reserva e gravação. Dados e servidor em pastas temporárias; sem mensagens
externas, alteração real de estoque, GGUF ou mudança de configuração da máquina.


**Fechamento E6.9 — concorrência de bootstrap e regressão final (12/10/2026).**
A primeira suíte geral detectou corrida no primeiro acesso ao SQLite:
duas threads inicializavam `PRAGMA journal_mode=WAL` simultaneamente;
uma recebeu `sqlite3.OperationalError: database is locked`. O resultado
intermediário foi **3.356 aprovados, 1 falha, 3 ignorados, 10 excluídos**;
esse resultado **não** foi declarado aprovado.

Correção em `core/chat_request_ledger.py`: usar
`locked_path(self.path)` (trava cooperativa entre threads e processos
Windows) ao redor de toda a abertura, criação da tabela, reserva e
commit SQLite. Assim o primeiro bootstrap e as reservas são
serializados. A trava só cobre requisições com `request_id`; erros
ou indisponibilidade do lock continuam bloqueando o envio antes
de executar qualquer trabalho.

`tests/test_chat_request_ledger_e69.py` passou a incluir 12 variações
de concorrência em bancos novos e competição simultânea de **dois
processos Python** no primeiro bootstrap. Bateria focada final:
**18 aprovados, 0 falhas**. A reserva só protege novas requisições
aceitas depois de carregar essa versão; não existe migração de
chaves históricas da memória de processos antigos.

**Regressão Python final**, código congelado após o ajuste de
concorrência: `pytest -q -m "not slow and not integration and not real_model"
--disable-warnings` — **3.369 aprovados, 3 ignorados, 10 excluídos,
zero falhas; código de saída 0**, em 482,03 s. Permanecem 687.822
avisos de bibliotecas/testes para triagem futura, não equivalem a falhas.
JavaScript: **47/47 aprovados**, Ruff (lint/formato) e
`git diff --check` sem erros.

Evidência temporária local:
`.tmp/enterprise-plan/E69-durable-http-20261012/full-final.log`,
`full-final.xml`; o primeiro ensaio reprovado está em `full.log`
e `full.xml`. Testes utilizaram isolamento temporário, não enviaram
WhatsApp real, não modificaram estoque, modelos ou as configurações
persistentes do operador. Serviços ativos **não foram reiniciados**;
a ativação desta versão exige janela operacional controlada.
Aceite global E6 ainda depende de homologação humana/transportes
e dos gates documentais anteriores, explicitamente adiados.


## E7.1 — escala sintética de consultas locais e linha de base (12/10/2026)

**Objetivo:** iniciar E7 com dados inteiramente fictícios e carga medida,
sem reconfigurar CPU/GPU, carregar GGUF ou acessar bancos/canais reais.
Novo utilitário `scripts/benchmark_e71_scale.py` executa consultas dos
serviços reais `BusinessRecordService.search_page` e
`SupplierService.search_page` em SQLite temporário dentro de `.tmp/`,
com limites fixos de **1k/10k/100k registros por módulo**, inserção em
lotes, primeira/segunda página, filtro por status, busca Unicode
(`MARÍLIA`) e 16 consultas de leitura com quatro workers. Testa contagens,
ausência de duplicidades, limites e resultados correspondentes aos filtros.
Arquivos temporários são eliminados ao sair. A saída JSON é restrita à
pasta `.tmp`; parâmetros não seguros são rejeitados.

**Amostra local reproduzível:** `python scripts/benchmark_e71_scale.py
--rows 1000 10000 100000 --samples 20 --output
.tmp/enterprise-plan/E71-full-20-samples.json`. P50/P95 em ms
(20 amostras, método nearest-rank; primeira página até 50 registros):

| Registros por módulo | Clientes p50/p95 | Fornecedores p50/p95 | Busca texto cliente p95 | Busca texto fornecedor p95 | Leituras concorrentes/s |
| --- | --- | --- | --- | --- | --- |
| 1.000 | 3,836 / 4,031 | 2,808 / 3,208 | 4,521 | 5,622 | 461,97 |
| 10.000 | 21,053 / 21,556 | 16,290 / 16,843 | 50,271 | 54,240 | 58,59 |
| 100.000 | 251,534 / 290,087 | 138,797 / 194,695 | 439,750 | 594,153 | 6,14 |

As amostras RSS do **processo Python** (não pico global, via `psutil`
se disponível) ficaram aproximadamente em 67–70 MiB nas três faixas.
`tracemalloc` registra exclusivamente alocação Python da consulta de
primeira página; a memória nativa do SQLite, cache do sistema operacional
e **VRAM/GPU não foram medidos**. Não há comparação CPU versus GPU pois
não houve inferência. Os ensaios refletem este PC, suas condições e
a carga da ocasião; não representam SLA, p95 de usuário, nem
garantia de desempenho em máquinas de clientes.

**Diagnóstico:** páginas simples exibiram custo crescente, em especial
ordenação por expressões JSON/data no cadastro e nome Unicode nos
fornecedores. Busca livre por substring exige varredura e é mais lenta.
O fluxo mantém apenas até 50 itens desserializados por página; não
houve alteração de SQL/indexes, migração ou gravação em base operacional.
Uma etapa E7.2 poderá comparar índices/estratégias de ordenação e
busca seletiva, exigindo preservar Unicode, ordenação legada,
autorização, cancelamento e histórico.

**Regressão:** `tests/test_scale_benchmark_e71.py` testa percentil,
warmup, conjunto fictício, consulta em SQLite temporário e parâmetros
CLI proibidos. A bateria conjunta com `test_relationship_pages.py`,
`test_relationship_views.py`, `test_independent_reads.py` resultou
em **106 aprovados, zero falhas**, com 2.051 avisos de bibliotecas.
Ruff lint/format aprovados. Não foi rodada a suíte Python inteira
neste pacote, pois não houve modificação de código de produção.
A E7 **global** segue aberta: benchmark vetorial, qualidade de RAG,
orçamento de memória, CPU/GPU/VRAM e cenários de concorrência real.
A E6 e o aceite documental E5 continuam com os gates físicos já
registrados, sem atualização das bases do usuário.


## E7.2 — comparação de índices e ordenação em SQLite isolado (12/10/2026)

**Escopo:** linha de base E7.1 com 100 mil clientes e 100 mil fornecedores
fictícios; comparação real de uma proposta de índice de expressão na
consulta `BusinessRecordService.search_page` com a implementação legada.
A consulta/ordenação de produção, as ACLs, os dados e os serviços ativos
não foram alterados. O novo `RECORD_SORT_EXPRESSION` apenas reutiliza
literalmente a expressão anterior de `RECORD_ORDER_SQL` na medição.

Executar manualmente:
`python scripts/benchmark_e72_indexes.py --rows 100000 --samples 12
--output .tmp/enterprise-plan/E72-index-comparison-100k.json`.

**Resultado exploratório no PC de teste, p95 nearest-rank/12 amostras:**

| Consulta clientes 100 mil | Antes ms | Índice candidato ms | Aceleração |
| --- | ---: | ---: | ---: |
| Primeira página de 50 | 231,128 | 2,333 | 99,07x |
| Segunda página de 50 | 217,818 | 2,217 | 98,25x |
| Filtro por status | 290,083 | 2,487 | 116,64x |
| Busca textual `MARÍLIA` | 444,167 | 28,223 | 15,74x |

O `EXPLAIN QUERY PLAN` passou de
`SEARCH ... USING INDEX business_records_module` +
`USE TEMP B-TREE FOR ORDER BY` para
`SEARCH ... USING INDEX business_records_module_date_e72`,
sem ordenação temporária para esta consulta. O índice temporário
acrescentou estimados **2.686.976 bytes** ao arquivo SQLite e levou
**297,492 ms** para construir na base sintética. O aumento de disco é
aproximado (diferença em `PRAGMA page_count`), não uma medição de
memória de processo nem uma cota para a instalação real.

**Candidato NÃO ativado:** uma primeira tentativa de criar o índice
no carregamento normal do serviço falhou no teste existente
`test_sql_failure_releases_transaction_and_lock_without_reporting_empty_success[customers]`:
a atualização de um registro com JSON inválido, antes permitida para
testar recuperação/falha na leitura, passou a falhar antecipadamente
com `sqlite3.OperationalError: malformed JSON` durante a escrita.
A alteração foi **revertida antes do pacote final**; o serviço normal
continua criando somente os índices anteriores. Na próxima proposta
de aplicação real, exigir migração/índice que preserve a recuperação
de dados históricos e o protocolo de auditoria, com testes de
corrupção, rollback e impacto em escritas.

**Fornecedor:** índice `COLLATE NOCASE` com `json_extract(nome)`
foi **rejeitado** em fixture de nomes Unicode porque muda a ordem
estável em relação a `celsius_lower` (Python `str.lower`), especialmente
em maiúsculas acentuadas e desempates pelo `rowid`. Não será instalado
sem estratégia de chave normalizada segura e sincronizada entre
processos e escritores externos.

A medição compara apenas cenários sintéticos quentes e páginas
limitadas; não representa SLA, inferência CPU/GPU, VRAM, p95 da
interface real, concorrência entre várias máquinas ou garantia
de ganho em bases verdadeiras. O índice candidato existe **apenas
nos bancos temporários que são descartados ao terminar o script**.

O cabeçalho e a tabela de estágios em
`docs/PLANO_EVOLUCAO_EMPRESARIAL.md` foram reconciliados com os
recortes E5.1–E5.5, E6.1–E6.9, E7.1–E7.2 e seus gates pendentes.
A inspeção histórica de 07/10 foi preservada como marco inicial;
o estado atualizado é de 12/10. E5 PDF João 4 permanece
explicitamente reprovado/adiado, sem representar E5–E7 como
homologadas integralmente.

**Evidência de saída (não versionada):**
`.tmp/enterprise-plan/E72-index-comparison-100k.json`.
Testes focados adicionais em `tests/test_index_comparison_e72.py`
protegem índice experimental não instalado, semântica de erro do
JSON inválido, ordenação Unicode, plano de consulta/identidade de
registros, limites de CLI e preservação da ordenação legada.


**Validação e decisão E7.2 — 12/10/2026:** a tentativa de
instalação automática do índice foi inteiramente revertida após
detectar a regressão de JSON inválido (1 falha em 90 testes no
primeiro ensaio). A bateria repetida sem esse índice na produção:
**90/90 aprovados**. A bateria final com casos novos, legado,
relacionamentos, escala E7.1 e SQLite: **114/114 aprovados**, sem
falhas, 2.715 avisos de bibliotecas. JavaScript **47/47 aprovados**;
Ruff lint/formato e `git diff --check` sem falhas. Os oito testes
E7.2 conferem que nenhum índice experimental é instalado pelo
`BusinessRecordService`, que JSON inválido conserva sua semântica
de erro na leitura, e que a alternativa Unicode incorreta é
rejeitada. A suíte Python integral não foi reexecutada neste
pacote: não houve mudança comportamental no serviço. Não houve
push de dados privados, alterações em bancos reais ou reinício
de serviços durante os ensaios.


## E7.3 — estratégia segura de índices parciais (12/10/2026)

**Objetivo:** manter a redução de custo de paginação observada na
E7.2 sem antecipar falhas de JSON inválido para o caminho de escrita,
sem esconder corrupção de leitura nem alterar a ordenação Unicode.
Código novo `core/record_query_indexes.py` define dois índices
**opt-in**, instaláveis apenas por chamada explícita a
`create_staged_indexes(connection)` em base previamente autorizada:

1. `business_records_valid_sort_e73` na expressão exata
   `RECORD_SORT_EXPRESSION` por módulo, `WHERE json_valid(payload)`.
   Ignora payloads inválidos durante a manutenção do índice; preserva
   a ordenação legada `DESC, rowid ASC` para registros válidos.
2. `business_records_invalid_json_e73` por módulo,
   `WHERE NOT json_valid(payload)`, para detectar registros inválidos
   com consulta específica e barata.

Os dois `CREATE INDEX` usam um savepoint de SQLite. Se o segundo
falhar, o primeiro é revertido, sem deixar instalação parcialmente
ativa. `BusinessRecordService.search_page` checa os dois nomes no
catálogo; **somente se ambos estiverem presentes** realiza preflight
`require_valid_records`, e caso não haja JSON inválido no módulo
consultado restringe o SQL a `json_valid(payload)` para permitir o
índice parcial. Se houver qualquer payload inválido no módulo, lança
`sqlite3.OperationalError("malformed JSON")`, como o legado,
antes de retornar página parcial. Se os índices não existirem, o SQL
anterior continua intacto, sem alteração dos dados ou inicialização.

**Importante:** a nova versão de `_load()` **não cria esses índices**.
Nenhum banco real foi migrado, reiniciado, indexado nem modificado.
Não há comando CLI para aplicar isso em bases reais: a ativação depende
de checklist específico de backup, restauração, carga de escritas,
dados históricos, concorrência e aceite humano posterior.

**Medição em SQLite temporário descartável, 100 mil clientes fictícios,
12 amostras e cache aquecido:** script
`scripts/benchmark_e73_safe_indexes.py --rows 100000 --samples 12
--output .tmp/enterprise-plan/E73-100k-safe-index.json`.

| Consulta | p95 legado (ms) | p95 dois índices (ms) | Ganho |
| --- | ---: | ---: | ---: |
| Primeira página | 207,941 | 2,616 | 79,49x |
| Segunda página | 215,505 | 2,635 | 81,79x |
| Filtro por status | 352,965 | 2,997 | 117,77x |
| Busca `MARÍLIA` | 440,988 | 28,801 | 15,31x |

Construção dos dois índices no teste: **330,912 ms**; crescimento
estimado de **2.691.072 bytes** no arquivo SQLite; não mede VRAM nem
impacto de escrita/backup. `EXPLAIN QUERY PLAN` confirmou que o
índice válido atende a ordenação e que o índice inválido atende ao
preflight. Inserir JSON inválido foi permitido após a instalação,
mas a leitura recusou o resultado e a exclusão/reparo permitiu
voltar ao estado saudável. Índices e dados foram criados em
`TemporaryDirectory`, sem envio de dados/contato nem execução GGUF.

**Limites:** compatibilidade testada em SQLite e em registros
sintéticos. A política de ativação em produção, migração sob tráfego,
rebuild/rollback operacional, custo de atualizações de grandes bases,
garantia de velocidade em máquinas de clientes e observabilidade
do erro de corrupção continuam pendentes. Nem a E7 total nem os
aceites reais de E5/E6 foram encerrados.


**Revisão de segurança adicional da E7.3, em 12/10/2026:** duas
regressões sintéticas novas confirmaram que índices parciais podem
ser preparados *depois* de um JSON inválido já existir, sem deixar
esse erro oculto, e que um conflito no segundo `CREATE INDEX`
causa rollback do primeiro via savepoint. Os dez testes específicos
de `tests/test_safe_index_strategy_e73.py` passaram, incluindo
sinalização de corrupção, reordenação após UPDATE, exclusão,
recorte de módulo, cancelamento, índice ausente, unicode e índices
ausentes por padrão. Bateria dirigida de relacionamentos, SQLite,
segurança e E7.1–E7.3 (antes dos dois últimos casos): **164/164
aprovados**, 4.641 warnings. JavaScript **47/47** aprovado; Ruff
lint/formato sem problemas.

**Escala pequena:** execução exploratória separada com 1.000
registros mostrou ganho de ~2x para primeira/segunda página, mas
busca Unicode teve 0,98x, praticamente sem ganho. Reforça que o
índice não deve ser ativado indiscriminadamente e que o custo de
escrita e a qualidade precisam de aceite próprio.

A suíte Python ampla final ainda está sendo registrada separadamente
em `.tmp/enterprise-plan/E73-safe-index-20261012/full.log` e
`full.xml`, sem modificar os dados ativos da máquina.


**Fechamento automatizado E7.3, 12/10/2026:** após a inclusão dos
dois testes de migração (JSON já inválido e reversão parcial de
índice), `tests/test_safe_index_strategy_e73.py` concluiu com
**10/10 aprovados**. A suíte Python geral
`pytest -q -m "not slow and not integration and not real_model"
--disable-warnings` encerrou com **3.395 aprovados, 3 ignorados,
10 excluídos, zero falhas e código de saída 0**, em **556,57 s**.
Houve **698.707 avisos** de bibliotecas/testes, triagem futura.
JavaScript: **47/47 aprovados**. Ruff lint/formato passaram.

Relatórios locais não versionados em
`.tmp/enterprise-plan/E73-safe-index-20261012/full.xml` e
`full.log`. A medição 100k permanece em
`.tmp/enterprise-plan/E73-100k-safe-index.json`;
smoke 1k em
`.tmp/enterprise-plan/E73-safe-index-20261012/smoke-1000.json`.
Nenhum documento, arquivo pessoal, banco operacional,
configuração GGUF, serviço ou sessão WhatsApp foi alterado pelos
ensaios. Índices E7.3 só foram criados em bancos descartáveis.
**Próxima fatia:** custo de UPDATE/INSERT e restauração em cópia,
procedimento de rollback e critérios de rollout com aceite humano,
antes de permitir ativação na instalação operacional.


## E7.4 — custo de escrita, backup, restauração e rollback em bases sintéticas (12/10/2026)

**Entregas:** `scripts/benchmark_e74_write_restore.py`, testes em
`tests/test_index_write_restore_e74.py`,
`core/record_query_indexes.drop_staged_indexes` (desinstala o par de índices E7.3
com SAVEPOINT transacional) e [checklist de gates E7.4](E74_INDEX_ROLLOUT_CHECKLIST.md).
Nenhum serviço ou banco operacional foi alterado, e **não existe CLI de ativação em produção**.

As comparações utilizam o mesmo corpus, hash SHA-256 determinístico dos bytes de
`id`, `module_id` e `payload`, e 30 transações individuais duráveis por operação
INSERT, UPDATE e DELETE, cada uma com seu `COMMIT`. A origem e o backup são bancos
SQLite descartáveis e isolados em `.tmp`; a cópia é feita pelo método oficial
`sqlite3.Connection.backup` em modo WAL, e a restauração é aplicada em um
**terceiro banco novo**. Cada cenário exige `PRAGMA integrity_check=ok`,
mesmo hash de dados e esquema de índices restaurado corretamente.
A rotina também simula corrupção de JSON **apenas na cópia restaurada**:
a leitura recusa a resposta até o reparo, e o rollback remove os índices
mantendo conteúdo e primeira página de resultados. Testes extra cobrem
transação sem commit (não aparece no backup), backup existente (não
sobrescrever), rollback transacional do primeiro DROP caso o segundo falhe,
JSON inválido restaurado e parâmetros CLI restritos.

**Amostra local, cache do SO não controlado, p95 em milissegundos:**

| Registros | INSERT sem/com índice (ms) | UPDATE sem/com (ms) | DELETE sem/com (ms) | Crescimento lógico SQLite |
| --- | --- | --- | --- | --- |
| 1.000 | 4,344 / 4,245 | 4,840 / 4,057 | 4,157 / 3,975 | +36.864 bytes |
| 10.000 | 4,073 / 5,814 | 4,094 / 5,957 | 3,678 / 4,572 | +270.336 bytes |
| 100.000 | 3,970 / 4,063 | 3,530 / 3,837 | 3,807 / 3,935 | +2.691.072 bytes |

São **30 amostras de cada operação e por cenário**, medidas incluindo abertura
de conexão e confirmação da transação. Uma rodada anterior independente de
100 mil registros teve p95 INSERT 3,983/4,543 ms, UPDATE 3,723/4,250 ms,
DELETE 3,964/6,169 ms; a diferença evidencia sensibilidade a cache,
interferência e escalonamento. Nenhuma rodada isolada demonstra o SLA ou
justifica ativação física.

**Artefatos locais gerados (não versionados):**
`.tmp/enterprise-plan/E74-write-1k.json`,
`.tmp/enterprise-plan/E74-write-10k.json`,
`.tmp/enterprise-plan/E74-write-100k.json`,
além de `E74-100k-write-restore.json` da primeira medição.

**Decisão:** gates de integridade/backup/rollback passaram em dados sintéticos.
G4 (escritores concorrentes/queda), G6 (cópia restaurada de dados realmente
operacionais) e G7 (aprovação e janela) seguem PENDENTES. G5 exige várias
rodadas de leitura/escrita em hardware piloto; o limite provisório
`p95 write <= 2x baseline e <= +5ms` consta apenas como critério proposto
no checklist. **Não há implantação automática** nem mudança de índices
em arquivos do usuário. E7 global (GGUF CPU/GPU, RAG, VRAM) permanece aberta.


**Validação final E7.4:** a bateria dirigida
`tests/test_index_write_restore_e74.py`,
`test_safe_index_strategy_e73.py`, `test_index_comparison_e72.py`,
`test_scale_benchmark_e71.py`, `test_relationship_pages.py`,
`test_relationship_views.py`, `test_business_records.py` e
`test_sqlite_store.py` terminou com **135 aprovados, 0 falhas,
3.813 warnings** (código de saída 0). Testes JavaScript da interface e
fluxos operacionais: **47/47 aprovados**. Ruff lint/format aprovados.
A suíte Python integral (3.395 aprovados na E7.3) **não foi repetida**
neste pacote porque a única mudança no core é um helper explícito de
reversão; não houve alteração de produção no fluxo de escrita ou
criação automática de índices. Os 11 novos casos da E7.4 verificam
backup sem sobrescrita, WAL confirmado versus não confirmado, rollback
transacional e dados sintéticos, inclusive JSON inválido. A E7 continua
aberta para homologação operacional e carga real.


## E7.5 — WAL multiprocessos, leitura consistente e recuperação de queda (12/10/2026)

**Objetivo:** fechar a lacuna de concorrência no laboratório, sem ativar os
índices em bancos operacionais. Durante a análise, descobrimos que a
consulta `BusinessRecordService.search_page` verificava prontidão de
índices e JSON inválido em um SQL, mas executava a paginação em outro
SQL sem fixar o mesmo snapshot. Um escritor externo podia confirmar
um JSON inválido nesse intervalo e a paginação filtrada por
`json_valid(payload)` retornar resultados de um instante diferente.
A E7.5 adiciona **`BEGIN` de leitura deferida** dentro de
`controlled_query`, antes da primeira consulta ao esquema; o SQLite
WAL fixa uma visão comprometida única, sem impedir que outro
processo confirme a sua escrita. Um teste reproduz explicitamente o
interleaving: escritor grava JSON inválido *depois* do preflight,
página em andamento mantém o snapshot anterior e a consulta
seguinte recusa o JSON inválido. Outro teste remove o par de índices
durante a leitura e verifica a página consistente.

**Ensaio multiprocessos:** novo
`scripts/benchmark_e75_multiprocess.py` aceita apenas tamanhos
sintéticos de 1 mil ou 10 mil registros, 2–4 escritores, 1–4 leitores,
5–60 ciclos. Cria exclusivamente banco temporário em
`.tmp/celsius-e75-*` e não oferece CLI para banco operacional.
Subprocessos Python com spawn em Windows fazem `INSERT`, `UPDATE`
e `DELETE` individualmente confirmados; leitores consultam páginas
e busca Unicode `MARÍLIA`. O processo controlador instala/remove
o par E7.3 três vezes (savepoint), executa checkpoint WAL passivo e
cria backup por API SQLite durante o tráfego. Depois confirma
integridade, total por escritor, contagem de registros e o fim dos
processos sem erro. Outros dois subprocessos são terminados
deliberadamente **apenas no banco fictício**: um após `INSERT` sem
`COMMIT`, outro após o primeiro `CREATE INDEX` dentro de savepoint;
as duas mudanças incompletas devem ser desfeitas automaticamente
ao reabrir o banco. Por fim, nova instalação/reversão dos índices
mantém o hash completo dos dados.

**Resultados exploratórios nesta máquina:**
- Ensaio 10k, três escritores, dois leitores, 20 ciclos/escritor:
  **10.045 registros finais previstos e observados**, integridade
  `ok`, zero perda de commits, sem índices parciais remanescentes.
- Ensaio 10k, quatro escritores, três leitores, 40 ciclos/escritor:
  **10.120 registros finais previstos e observados**, integridade
  `ok`, rollback pós-queda e dados preservados. Repetido **três**
  vezes adicionais, todas com o mesmo resultado.
- Bateria dirigida após corrigir a asserção do próprio teste:
  **194/194 aprovados**, sem falhas, com 6.330 avisos. Um primeiro
  ensaio apresentou 1 falha **de teste**: a validação exigia que
  o backup feito durante o tráfego tivesse no máximo a quantidade
  final de linhas, ignorando que um backup consistente pode captar
  registros antes da exclusão posterior. A condição foi corrigida
  para respeitar o intervalo possível de linhas *confirmadas no
  instante do snapshot*, sem relaxar a verificação da contagem final.

**Evidência local:** `.tmp/enterprise-plan/E75-multiprocess-10k.json`,
`E75-multiprocess-10k-stress.json`, `E75-stress-1.json` até
`E75-stress-3.json`. As bases usadas são descartadas. Testes em
`tests/test_multiprocess_recovery_e75.py` cobrem snapshot contra
gravação/corrupção concorrente, troca de esquema durante a leitura,
subprocessos e crash, tamanhos máximos e caminhos de saída proibidos.

**Limites:** G4 ficou **coberto em laboratório com processos Python
independentes e WAL**, mas **não homologado** entre instâncias reais
de desktop, web ou serviços em funcionamento. Não testa longas
quedas de energia, hardware variável, redes, restore de base real
ou falhas de armazenamento físico. G6 e G7 continuam bloqueando
a ativação. Não houve modificação de dados, serviços ou sessão
WhatsApp do usuário. O teste de documento E5 permanece adiado
por decisão anterior.


**Fechamento automatizado E7.5:** a suíte Python ampla
`pytest -q -m "not slow and not integration and not real_model" --disable-warnings`
terminou em 452,26s com **3.418 testes aprovados, 3 ignorados,
10 excluídos, zero falhas, código 0**, e 704.586 avisos existentes
de bibliotecas/testes (não tratados neste pacote).
Logs/JUnit locais em
`.tmp/enterprise-plan/E75-multiprocess-20261012/full.log` e
`full.xml`. A bateria dirigida final teve **194/194 aprovados**,
6.330 avisos; JS **47/47**; Ruff lint/formato e verificação de
diff sem problemas. Confirmados três relatórios adicionais
`E75-stress-{1,2,3}.json` com contagem final 10.120,
zero commits perdidos e rollback das duas quedas. Os relatórios
de estresse guardam apenas totais e métricas, não cadastros.
O resultado não substitui aceite em instalações de clientes.


## E7.6 — RAG real com dados sintéticos e inferência GGUF CPU/GPU (12/10/2026)

**Entregas:** `scripts/benchmark_e76_rag.py`,
`scripts/benchmark_e76_inference.py`,
`tests/test_benchmark_e76_rag_inference.py` e
[relatório técnico E7.6](E76_BENCHMARK_RAG_CPU_GPU.md).
**Nenhum código de produção foi alterado** nesta etapa. Nenhum modelo
foi baixado, dados de cliente abertos, solicitações externas enviadas,
configurações alteradas ou serviços reiniciados.

**RAG:** ensaio de `RAGService` com chunking, vetores no SQLite,
BM25 e fusão/reordenação; encoders foram substituídos por proxies
determinísticos para não baixar/carregar modelos reais nem usar
documentos pessoais. Em 32/128/512 trechos sintéticos, p95 da
busca híbrida 2,220 / 3,484 / 8,999 ms, respectivamente.
O marcador de fonte esperada foi recuperado em todas as consultas
de teste (proxy recall@3=100%); **não é escore de relevância semântica
real**. Indexação: 159 / 558 / 2.559 ms, respectivamente.
RSS ao fim da execução de cada corpus 554 / 635 / 932 MiB,
incluindo o processo completo, suas bibliotecas e caches.

**GGUF já instalado:** `qwen3-8b-q4km`, no Windows com CPU
6 núcleos / 12 threads, 32 GiB RAM, GPU AMD RX 7600 8 GiB,
llama.cpp Vulkan com suporte informado ao offload. Dois processos
isolados e sequenciais, configuração de CPU `n_gpu_layers=0`
e GPU `n_gpu_layers=-1`, `n_ctx=2048`, 32 tokens máximos,
prompt sintético sem texto persistido. Rodada de duas amostras:
p95 total GPU 1.401,866 ms / CPU 3.231,551 ms.
Rodada de **três amostras**: p95 total GPU **565,298 ms** / CPU
**3.695,351 ms**; TTFC p95 GPU **163,270 ms** / CPU
**2.703,659 ms**; taxa nativa média de geração GPU
**46,76 tokens/s** / CPU **5,94 tokens/s**. Pico RSS amostrado:
GPU ~5.184 MiB, CPU ~5.085 MiB. O modo GPU não caiu
em fallback de CPU segundo a interface do gerenciador.

**Ressalva comparativa:** GPU gerou 18/19/19 tokens; CPU gerou
6/7/7. Assim, latências totais **não são de saídas equivalentes**;
a taxa de tokens indica ~7,9× de diferença na geração para
este ensaio, mas o comportamento real precisa de maior amostra.
A telemetria disponível não informa a quantidade de camadas
efetivamente alocadas ou o pico de VRAM por processo, logo
`gpu_vram_peak_bytes=null` consta do relatório e **nenhum
valor de VRAM consumida foi inventado**. Não se avaliou a
correção ou qualidade das respostas do modelo.

**Validação:** bateria dirigida RAG/embeddings/hardware/model router
+ novos testes: **194/194 Python aprovados**, 14.921 warnings,
zero falhas; **47/47 JavaScript aprovados**; Ruff lint/format
sem erros. Suíte Python integral **não reexecutada**, pois
os artefatos não alteram o caminho de produção.

**Relatórios locais, não comitados:**
`.tmp/enterprise-plan/E76-rag-{32,128,512}.json`,
`.tmp/enterprise-plan/E76-inference-{cpu,gpu}.json`,
`.tmp/enterprise-plan/E76-inference-{cpu,gpu}-3.json`.
Os bancos sintéticos foram descartados; uma pasta do ensaio
inicial com falha de limpeza do Windows foi removida depois.
Logs/modelo e dados sensíveis não foram incluídos no commit.

**Estado:** E7.6 baseline concluída no escopo reportado;
E7 global continua em andamento. Sugestão E7.7: corpus
com gabarito, embedding/reranker local real **offline**
somente se modelo já disponível, VRAM confiável ou campo
indisponível, tamanho de resposta controlado e amostragem
repetida; além dos gates operacionais E7.4/E7.5 pendentes.

## Celsius ML Intelligence — incorporação do plano (13/10/2026, planejamento)

Plano recebido analisado e adaptado em `docs/PLANO_ML_INTELLIGENCE.md`, ligado ao plano
E0–E9. Estado ML.0–ML.11: pendente; primeiro pacote é inventário/reprodução ML.0.1/ML.0.2.
Regras, caminhos rápidos, encoder/cache, retrieval, modos, runtime, ACL e métricas existentes
serão reaproveitados. Classificador TF-IDF/linear em CPU é candidato de experimento, não
tecnologia instalada/selecionada. Vulkan GGUF continua candidato já ensaiado; ROCm/HIP/DirectML
dependem da combinação efetiva de GPU/OS/Python/framework, sem suporte presumido.

ML.8/ML.9 passam a ser medição e segurança transversais, com fechamento posterior. Exemplos
revisados, partição sem vazamento, artefatos versionados, reversão e invalidação por exclusão
precedem aprendizado personalizado. Política "acesse <módulo>" preservada: ML não concede
acesso, fontes privadas não alimentam treinamento implicitamente e memória não libera módulo.
Extensão opcional de previsões empresariais exige dados E4 suficientes e teste temporal.

E7.6 e rascunhos E7.7/E8.1 anteriores preservados, sem reapresentá-los como medições novas.
Falhas/percentuais históricos do CI não reproduzidos nesta rodada; referência GitHub não foi
consultável pelo navegador. Consulta CIM restrita indisponível; hardware informado/registrado
não foi revalidado, drivers/VRAM livre seguem pendentes. Fontes oficiais AMD/scikit-learn/llama.cpp
consultadas para critérios do plano. Nenhuma alteração de código operacional, modelo, serviço,
dependência, banco ou configuração; esta entrega é documental, não execução da ML.0.

## ML.0 — inventário, reprodução e correções locais (13/10/2026)

Executado primeiro pacote do plano ML, sobre HEAD `45d8cb538031d186461cf4b8a23c161cd0a190f4`.
Relatório: `docs/ML0_DIAGNOSTICO_DECISAO.md`. Hardware consultado sem identificadores:
Ryzen 5 5500/6C12T, RX 7600, Windows 11 Pro, dois módulos de 16 GiB, ~480 GB livres em E:.
Encoder local Qwen3-Embedding-0.6B confirmado em CPU; nenhum pacote instalado/modelo trocado.

Novo medidor `scripts/benchmark_ml0_decision.py`: opt-in, configuração temporária,
rede bloqueada, exemplos sintéticos, somente decisão e IDs/tempos no relatório.
Mede planejamento rápido, seleção e modo; encoder ausente e timeout não viram sucesso.
Saída gerenciada em `.tmp`, gravação atômica, sem sobrescrever medição anterior.
Baseline real: 115 casos/104 expectativas; lexical 52/104, híbrido 89/104; modos 18/19,
12/15 paráfrases, 11/11 gerais sem ferramentas. Encoder frio 26,08 s; primeira seleção
~109,73 s; p95 após primeiro pedido 2,82 s. Sob carga parcial de desenvolvimento,
não SLA nem sucesso de tarefa. Ranking/precisão e catálogo frio exigem melhoria avaliada.

Corrigido falso lock desatualizado por CRLF; regressão mantém rejeição de dependência
alterada. Teste real Golden Set não recarrega classes/settings nem usa configuração
pessoal/rede, e a prova de metadados reutiliza avaliação. CI histórico confirmado via
API: falta de disco Linux e encoder indisponível no Windows em commit antigo. Preparado
CI com torch CPU/no-cache e avaliações `real_model` separadas, sem retirar cobertura
de UI/documentos/smoke/segurança. Matriz GitHub desta mudança ainda não executada.

Fases sem conteúdo adicionadas aos pontos existentes de carga de encoder, consulta,
catálogo de ferramentas e catálogo de modos. Não alteram parâmetros/cache/chamadas
ao modelo; métricas inclusivas não devem ser somadas duas vezes. Medidor recebe RSS
amostrado/encoding estático versus consulta/hashes para a próxima medição real; a
baseline inicial não contém esses campos. 160 regressões relevantes passaram após
instrumentação, incluindo carga fria/quente, consulta compartilhada, privacidade e locks.

Validação: 465 selecionados passaram; 10 testes do medidor/manifesto passaram; 17
Golden Set/configuração com encoder real passaram (592,90 s). Suíte ampliada sob carga:
3.489 passaram/3 falharam/3 ignorados/10 reais excluídos; três falhas reavaliadas sem
encoder concorrente e temporários fora do projeto passaram. Nova suíte serial concluída:
3.493 passaram/3 ignorados/10 reais excluídos, sem falhas, em 462,04 s. Modelo real
validado em execução separada. Nenhum ensaio permanece executando ao final do pacote.
Lint dos versionados/novos e manifests/lock passaram. Lint geral tem 104 ocorrências em
scripts pessoais anteriores, preservados. Inventário/hashes em `.tmp/enterprise-plan/ML0-20261013`.
Sem reiniciar serviço normal, trocar configuração, escrever módulos pessoais, commit ou push.

Retomada: ML.0 em validação; fechar medições separadas de catálogo/RAM/CPU,
LLM/primeiro conteúdo e CI (ML.0.3/ML.0.4); depois ML.1, contratos/cache/orçamento frio.
Não repetir baseline inteira nem declarar testes reais ignorados como aprovação.

### ML.0.3 / recorte ML.1 — catálogos e medidas locais (13/10/2026)

Novo pacote `.tmp/enterprise-plan/ML03-20261013`, com snapshot anterior e relatórios
separados. Medição serial confirmou: encoder frio 21,10 s; primeira decisão 69,58 s,
68,92 s no catálogo de ferramentas. Query mediana 694,65 ms; RSS pico amostrado
1,99 GB decimais, torch em CPU/6 threads. Isso não mede resposta completa/canais.

Cache limitado e descartável de descrições públicas integrado aos catálogos de
ferramentas e modos. Identidade: revisão/configuração/tipos conhecidos/dimensão,
prompts/device/dtype/versões; descrições por hash; JSON finito/limitado/integridade,
paths gerenciados, escrita atômica. Cache inválido/sem permissão vira recomputação;
encoder sem identidade conhecida segue o comportamento anterior. Sem conversas,
documentos, dados de negócio ou novas concessões de acesso. Cancelamento antes/depois,
sem publicar codificação incompleta. Nenhuma dependência/configuração normal alterada.

Primeiros ensaios revelaram diferenças de estrutura/API de sentence-transformers
5.7.0; fallback seguro foi preservado e tipos conhecidos ajustados pelo código local.
Regressão de inteiro enorme detectou OverflowError no cache: corrigido com limites
por dtype. 25 testes específicos e 587 regressões dirigidas passaram.

Reuso real entre dois processos: primeira decisão após carregar encoder de 67,53 s
para 0,85 s; catálogo de 66,80 s para 50,8 ms; chamadas estáticas de 13 para zero.
Todas as 115 decisões, incluindo candidatos/ordem/modo, idênticas. 89/104 capacidades,
18/19 modos, 12/15 paráfrases e 11/11 gerais sem candidatos, sem mudança de limiares.
CPU acumulada do processo de 1.146,28 para 430,59 s; ensaio de 214,72 para 95,33 s.
Query p95 de 860,5 para 1.024,8 ms: **não houve ganho de forward quente**. Cache precisa
ser construído uma vez e encoder continua levando ~21 s para carregar.

GGUF instalado ensaiado offline com configuração temporária, n_ctx=2048, max_tokens=32,
três amostras por CPU/Vulkan e aquecimento de fundo desligado apenas no ensaio.
CPU serial ~6,5 tokens/s; GPU ~47 tokens/s nas repetições, sem fallback CPU reportado;
tokens nativos 18/19/19 em ambos. Primeiro conteúdo após carga 3,14/3,25 s, acima da meta
exploratória de 2 s. Prefixo repetido fica rápido (CPU 152/162 ms; GPU 22,6/22,4 ms),
o que não equivale a perguntas novas. RSS não é VRAM; camadas/pico VRAM não mensurados.
Nenhuma resposta real salva/avaliada, usuário/documento/canal externo consultado.

Suíte ampliada serial em fechamento; matriz CI/ML.0.4 ainda sem execução publicada.
ML.0 e ML.1 globais não concluídas. Primeiro pendente: CI e contratos de disponibilidade/
fallback/contexto novo em ML.1. Treino ML.2–ML.5 permanece gated. Não houve reinício
do Celsius normal ou declaração de ativação, commit/push nesta rodada.

### ML.0 — regressão isolada final (27/10/2026)

`scripts/validate_ml_regression.py` foi endurecido para registrar commit/branch/estado
sujo, ambiente, manifesto do snapshot, contagens de coleta e resultado JUnit, lista de
ignorados e opção `--maxfail`. A execução única final, com `--maxfail 0`, passou
**4.652 testes, 6 ignorados e 59 desmarcados**, sem falhas, após coletar 4.717 e
selecionar 4.658; pytest levou 18 min 05 s. HEAD `be12d0b`, árvore suja, Python 3.14.4,
Windows 11. Recibo em `.tmp/ml0-regression-20261027/isolated-final/receipt.json`.

Os dois módulos não-`integration` ausentes no recorte anterior passaram **27 testes**
em snapshot isolado. O pacote dirigido de caminhos rápidos passou **173 testes**.
O runner e o parser de recibo passaram **7 testes** e mypy com
`--explicit-package-bases`. CI hospedado, testes reais, homologação física, VRAM efetiva,
incidente nativo Qt e aceites E1–E9 continuam pendentes; a execução não aprova o plano
inteiro. Detalhes em [ML0_ISOLATED_REGRESSION.md](ML0_ISOLATED_REGRESSION.md).

### V0 — inventário do fluxo documental (28/10/2026)

O inventário V0 foi atualizado sobre o mesmo HEAD: 113 caminhos rastreados
modificados, nenhum preparado e 2.354 arquivos não rastreados (2.467 caminhos
únicos), com +5.164/-1.175 linhas rastreadas. Desses caminhos, 2.149 são
artefatos locais/gerados e 318 foram separados para triagem em sete grupos, com
mapa estático de dependências. O fluxo documental depende de controles de
segurança/identidade, que devem ser revisados primeiro. A revisão inicial
executou 320 testes dirigidos de segurança e 178 de fluxo documental, todos
aprovados; não houve soma com a suíte completa. O checkpoint seletivo df2f2c3 de
28/10/2026 inclui os 318 caminhos triados, sem artefatos locais/gerados; a
revisão humana independente e os gates de qualidade seguem pendentes. Detalhes em
[ML_CONTINUIDADE_20261028.md](ML_CONTINUIDADE_20261028.md).

### V1 — ensaio de recuperação documental (28/10/2026)

O rascunho sintético de reembolso foi reexecutado com o encoder local real. A
decomposição de perguntas com cláusulas interrogativas explícitas passou a
fundir resultados por ID e elevou o recall@3 para 100% nos dois splits, com
2/2 fontes no pedido composto e zero fonte de outra conta. São oito casos em
`draft`, sem revisão independente; o resultado não aprova qualidade nem libera
o fluxo para o chat. Detalhes em
[ML_V0_V1_REEMBOLSO_RASCUNHO.md](ML_V0_V1_REEMBOLSO_RASCUNHO.md).

### V2 — baseline extrativo com citações (28/10/2026)

`scripts/evaluate_document_flow_answer.py` passou a responder ao corpus V1 com
citações literais e abstenção conservadora, usando o ledger real, autoridade
temporária e encoder local offline; não há LLM nem integração ao chat. A
execução real respondeu aos 5 casos respondíveis, absteve-se nos 3 negativos,
não entregou fonte de outra conta e manteve 0 citação inválida; mediana de
734,29 ms por consulta. O caso composto citou duas fontes. O corpus continua
`draft`, sem revisão independente, e a suficiência semântica não foi verificada;
`quality_gate_approved=false`. Recibo em `.tmp/ml-v2/flow-answer.json`.

O V2.1 acrescentou o corpus adversarial `draft`
`evals/corpora/reembolso_adversarial_v1.json` (6 documentos, 9 casos), a
verificação de fidelidade literal das citações e a revalidação de linhas de
fonte revogadas, alteradas ou ausentes. A execução real respondeu aos 4 casos
respondíveis, absteve-se nos 5 negativos, manteve 0 resposta sem fonte, 0
citação inválida/de outra conta e 0 falha de fidelidade; mediana de 709,79 ms por consulta.
A busca normal já filtra fontes inválidas antes da resposta; os testes de
regressão capturam a linha antes da mudança e conferem os motivos de rejeição.
Os recibos reais mantêm `source_lifecycle_tested=false`; a cobertura é de
regressão. Testes dirigidos de RAG, corpus, evidência, fluxo, V2 e isolamento
passaram **139 testes**. Recibo adversarial em
`.tmp/ml-v2/flow-answer-adversarial.json`; detalhes em
[ML_V0_V1_REEMBOLSO_RASCUNHO.md](ML_V0_V1_REEMBOLSO_RASCUNHO.md).

### V3 — auditoria literal e revogação real (28/10/2026)

`evals/rag_answer_verification.py` audita a resposta extrativa contra o snapshot
autorizado atual: conta/dono, citação literal, cobertura de tokens, nomes e
números da pergunta, e instrução maliciosa. A falha vira abstenção
`verification_failed`; não é NLI e mantém `semantic_entailment_verified=false`.
A execução real do V1 respondeu 5/5, absteve-se em 3/3 negativos, teve 0 falha de
auditoria, mediana de 764,10 ms e auditoria de 29,67 ms. O adversarial respondeu
4/4, absteve-se em 5/5, teve 0 falha, 665,78 ms e 26,18 ms. Recibos em
`.tmp/ml-v3/flow-answer.json` e `.tmp/ml-v3/flow-answer-adversarial.json`.

A revogação real `--revoke prazo-a` marcou `source_lifecycle_tested=true`,
converteu `test-05` em abstenção `verification_failed` e registrou
`answer_text_verified=false`, sem fonte estrangeira ou citação inválida; mediana
de 714,65 ms. Recibo em `.tmp/ml-v3/flow-answer-revoked.json`. O CLI expõe
`--revoke`, `--mutate`, `--delete`, `--mutate-after-retrieval` e
`--delete-after-retrieval`; a revogação e as corridas pós-recuperação foram
executadas com encoder real.

As corridas `--mutate-after-retrieval transporte` e
`--delete-after-retrieval transporte` alteraram/removeram a fonte já selecionada
para `cal-02` antes da verificação. Em ambas, o caso virou abstenção
`verification_failed` com `source_not_current`, `answer_text_verified=false`,
1 falha de auditoria, 0 fonte estrangeira e 0 citação inválida; medianas de
716,90 ms/26,22 ms (alteração) e 671,35 ms/27,89 ms (exclusão). A recall de
calibração caiu para 0,5 porque o caso é respondível; o split de teste ficou em
1,0. Recibos em `.tmp/ml-v3/flow-answer-mutated-after-retrieval.json` e
`.tmp/ml-v3/flow-answer-deleted-after-retrieval.json`. Com
`.venv\Scripts\python.exe`, a suíte ampliada de 12 arquivos de RAG, corpus,
evidência, fluxo, V2, V3 e isolamento passou **167 testes**, e o arquivo do fluxo
passou **22**; o benchmark ML.3.10 passou. Ruff check/format e mypy passaram nos
arquivos alterados. Os corpora continuam `draft`, sem revisão independente, e
`quality_gate_approved=false`.

### V4 — custo por etapa no canal CLI (28/10/2026)

O avaliador passou a registrar `cli_offline`, carga do encoder, indexação e, por
caso, recuperação, predição, verificação e resposta completa. No V1, a carga do
encoder foi 2.422,84 ms; a indexação, 13.423,63 ms (1.677,95 ms/documento); a
recuperação mediana, 907,40 ms; a predição, 0,26 ms; a verificação respondida,
35,79 ms; a resposta completa, 925,79 ms. No adversarial: 2.404,86 ms;
13.126,41 ms (2.187,74 ms/documento); 931,28 ms; 0,20 ms; 39,96 ms; 931,53 ms.
A recuperação inclui a codificação da consulta e a indexação inclui a dos
documentos. Ambos mantiveram recall 1,0, 0 fonte estrangeira, 0 falha de citação
e 0 falha de verificação. Não há VRAM (CPU); a RAM registrada é a livre do gate,
não o pico do processo. Com 8–9 casos não foram calculados percentis. Em
28/10/2026 foram aprovados limites apenas para `cli_offline`/V1: resposta
completa ≤ 2.000 ms e verificação ≤ 100 ms; `run()` e o CLI usam esses valores
por padrão.

O recibo `.tmp/ml-v4/flow-answer-cost-budget-approved.json` (8 casos,
`code_version=5aef6b5`, `worktree_dirty=false`) ficou `within_budget=true`, com
resposta mediana de 916,77 ms e máximo de 1.702,92 ms. Não é SLA e não cobre
chat, GPU ou outros canais. Os recibos anteriores foram gerados antes do
checkpoint local `9236d83` e registram `code_version=b539bed`,
`worktree_dirty=true`, o hash do avaliador e as limitações. Recibos em
`.tmp/ml-v4/flow-answer-cost.json`,
`.tmp/ml-v4/flow-answer-cost-adversarial.json`,
`.tmp/ml-v4/flow-answer-cost-budget.json` e
`.tmp/ml-v4/flow-answer-cost-budget-approved.json`. O checkpoint local `9236d83`
contém a instrumentação inicial; `5aef6b5` aplica o orçamento aprovado.

O CI hospedado foi acionado no PR #16 para `b539bed` (execução
`40636051134`), mas todos os jobs falharam antes dos passos por pagamento
recente com falha ou limite de gastos do Actions, não por erro de código; as
execuções `40635888632` e `40635832678` tiveram o mesmo bloqueio. Os commits
locais a partir de `9236d83` não foram enviados, e o aceite de uso local
continua pendente.

### Prioridade — respostas cortadas (15/10/2026)

Atendida antes de continuar a classificação do Celsius como agente: orçamento
detalhado de análise no ReAct e recuperação limitada de redação truncada, sem
reexecutar ferramentas, ampliar contexto global ou descartar evidências.
251 regressões passaram; ajuste final de perguntas gerais teve 78 testes
posteriores aprovados. Ensaio GGUF isolado encerrado por demora, sem resultado
conclusivo de desempenho. Sem reinício do Celsius normal ou commit/push.
Retomada em [RESPOSTAS_LONGAS_20261015.md](RESPOSTAS_LONGAS_20261015.md): ativação
da versão correta e aceite real do estoque até o fim; depois avaliação agêntica
e pendências de WebSocket/ML.3.20. Preservadas alterações de outros trabalhos.
