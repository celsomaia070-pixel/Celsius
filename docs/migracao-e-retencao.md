# E1.4 — migração controlada, recuperação e retenção

Decisão do usuário em 07/10/2026: **dados antigos continuam no operador local**.
Nenhum dado sem dono é atribuído à primeira conta. Conversas que já têm dono conservam esse dono.
A janela Windows continua como operador local confiável; login multiusuário dessa janela é futuro.

## Ferramenta e conjunto protegido

`scripts/enterprise_migration.py` é uma ferramenta administrativa offline, fora do registro de
ferramentas do agente. Não importa o modelo nem embeddings. `plan` é o padrão e não inicializa
a aplicação: lê as raízes configuradas no ambiente/`.env`, sem mudar configurações globais.

Inclui a pasta `data/`, exceto `cache/` e `enterprise_baselines/`, e arquivos configurados de
estoque, memórias, preferências, perfil, histórico legado e `.env` fora dela, com bancos irmãos.
Anexos, documentos,
conversas, versões, tarefas, contas e sessão do WhatsApp dentro de `data/` ficam no mesmo conjunto.
Caches derivados/modelos dentro de `data/cache/` e relatórios de testes não são dados empresariais;
essas exclusões são registradas no plano/manifesto. Nenhum cache original é apagado. Preservar os
recursos dos modelos separadamente para continuar offline ao usar outra instalação.
Modelos GGUF, ambiente Python, código e arquivos externos não declarados não são uma instalação
recuperável completa: manter também a versão do código, configuração e recursos usados no piloto.

O destino deve ser novo e separado das origens. Symlinks/junctions são recusados. Todos os caminhos
do manifesto são relativos e passam pela validação de arquivos; travessias e destinos sobrepostos
são bloqueados. O conjunto contém dados pessoais e pode conter credenciais de sessão: fica local,
com permissões privadas. Não publicar, anexar ao Git nem entregar a um agente/conta sem privilégio.

`prepare` exige a declaração `--writers-stopped`, faz um catálogo antes/depois e falha se a origem
mudar. A declaração não detecta todos os processos: encerrar desktop, web, companion e ponte
WhatsApp é requisito do operador. Não existe transação SQLite global entre bancos independentes;
a consistência do conjunto depende dessa janela sem escritores.

Cada SQLite é copiado pela API de backup, incluindo transações confirmadas no WAL; WAL não é
reaplicado como arquivo na cópia. A cópia tem prazo por banco e valida integridade. Tamanho,
SHA-256, contagem por tabela e hash lógico das linhas permitem verificar valores, além das
contagens. Locks/SHM não são dados de negócio e não entram no inventário. Com WAL existente,
uma conexão SQLite somente de leitura ainda pode criar/atualizar o SHM auxiliar.

## Backup, candidato e recuperação

O diretório gerado tem:

- `manifest.json`: estado, política, raízes, catálogo de integridade e revisão de vínculos.
- `backup/`: cópia consistente dos dados originais, antes da migração.
- `candidate/`: cópia preparada para revisão; **não substitui a instalação ativa**.

No candidato, conversas, versões e saídas antigas recebem `owner_id=local` quando faltava.
As fontes empresariais legadas são preparadas antes das consultas seletivas do chat, preservando
seus JSONs. Memórias conservam origem e conversa; registros do modelo não viram fatos do usuário.

Tarefas/supervisor não terminados ficam cancelados com autorização encerrada; resultados
terminados permanecem. Aprovações expiram, agendamentos são desabilitados, sessões de login
precisam autenticar novamente. Comandos e entregas pendentes do WhatsApp são suspensos, sem
reexecutar efeitos nem reenviar mensagens automaticamente. Entregas já enviadas são preservadas.
A configuração da conexão fica desabilitada e a sessão de pareamento é preservada. Bancos de
backups históricos são preservados, sem transformá-los em tarefas ativas da migração.

Se a conversa antiga do WhatsApp pertence ao operador local, o candidato remove somente o
vínculo dessa conversa na conexão. Após reativar, a conta do pareamento cria uma conversa própria;
o histórico antigo permanece local. Vínculos que já correspondem ao dono são preservados.
O relatório de revisão contém contagens de donos desconhecidos, versões incompatíveis e scopes
de tarefas/agendamentos sem conversa correspondente. Um conjunto íntegro pode ainda exigir resolver esses
vínculos. Não inferir dono pelo título/email; manter local ou decidir transferência explícita depois.

`verify` recusa corrupção, arquivos extras e manifesto inválido. Os hashes detectam alterações
acidentais; não são assinatura contra um administrador que possa alterar arquivos e manifesto.
`restore` recupera **todo o backup** em outra pasta nova. Não sobrescreve a instalação nem reativa
o conjunto recuperado. O backup original pode conter aprovações/agendamentos ativos: a marca
`recovery.json` proíbe sua ativação automática. Reinício do produto não interpreta essa marca;
a recuperação é administrativa, exige revisão e preparação antes de executar a versão antiga.

Por padrão, `restore` continua exigindo backup e candidato íntegros. Se o candidato for
danificado depois de um preparo bem-sucedido, `restore --backup-only-recovery` permite recuperar
somente os originais: valida integralmente o inventário e a integridade do backup antes da cópia
e confere os arquivos recuperados. Mantém manifesto preparado, pasta nova, caminhos seguros e
proteção privada obrigatórios. Registra `verification_scope=backup_only` e `activation=forbidden`;
não certifica o candidato nem concede autorização para ativar os dados recuperados. Um backup
corrompido, acrescido de arquivos ou com manifesto inseguro continua sendo recusado. A flag só
é aceita na operação administrativa `restore`, indisponível ao LLM.

Uma falha conserva os originais e os artefatos parciais com estado `failed`/`preparing`. Não tentar
ativar esses diretórios. Criar outro conjunto após corrigir o problema. Não há limpeza automática.

## Comandos e ativação posterior

```powershell
.\.venv\Scripts\python.exe scripts\enterprise_migration.py plan
# Executar os próximos comandos somente com todos os escritores encerrados.
.\.venv\Scripts\python.exe scripts\enterprise_migration.py prepare --writers-stopped --bundle .tmp/e14-pilot-001
.\.venv\Scripts\python.exe scripts\enterprise_migration.py verify --bundle .tmp/e14-pilot-001
.\.venv\Scripts\python.exe scripts\enterprise_migration.py restore --bundle .tmp/e14-pilot-001 --destination .tmp/e14-recovery-001
```

Antes da ativação real: revisar o manifesto e vínculos, conferir saldos/quantidades/documentos,
demonstrar recuperação, confirmar configurações e raízes do runtime. Campos históricos podem
conter caminhos absolutos da instalação original; o candidato não realiza uma substituição global
dessas strings. Revisar caminhos usados pelos fluxos atuais antes de apontar serviços à cópia.
Revalidar concessões mínimas, login, `acesse`, downloads e canais com cada dono esperado. Somente
depois reabilitar explicitamente agendamentos/WhatsApp. Registrar o resultado dessa janela.

Revisão administrativa de runtime, sem substituir dados nem iniciar serviços:

```powershell
.\.venv\Scripts\python.exe scripts\enterprise_migration.py review --bundle .tmp/e14-pilot-001 --output data/enterprise_baselines/e14-runtime-001.json
# Acrescentar --check-sources --writers-stopped somente com escritores encerrados.
```

`review` verifica integralmente backup/candidato e relaciona as fontes configuradas aos arquivos
da cópia, incluindo estoque/memórias fora de `data`. O JSON privado mostra o campo de configuração
e caminho relativo de cada fonte; a saída do terminal conserva apenas estado/contagens. Não lê
conteúdo de documentos para apresentar o mapa, não carrega LLM e não reutiliza automaticamente
o `.env` copiado. O inventário de integridade lê os bytes para hashes, incluindo arquivos sensíveis,
sem registrá-los. O relatório exige destino novo. Perfis e preferências são propriedades calculadas
das configurações: seus caminhos externos não podem ser ativados só por atribuir um novo `data_dir`.
O mapa é uma revisão, não um arquivo de configuração pronto para iniciar a aplicação.

Com `--check-sources --writers-stopped`, compara hashes, metadados, catálogo e conteúdo lógico SQLite
com `source_before`. Alteração, arquivo acrescentado/removido ou mudança das raízes sinaliza
`needs_review` e exit code diferente de zero. Metadados/representação SQLite diferentes também
podem exigir novo snapshot, mesmo com saldos iguais. Sem essas flags, a atualização das origens
fica `not_checked`. Mesmo um relatório `reviewed` conserva `production_ready=false`: falta
o aceite funcional da instalação ativa. Conferência vale para o instante da revisão; não bloquear
escritores ou impedir mudanças posteriores sozinho. Repetir antes da troca se a origem foi usada.

## Auditoria e limites

Gravações diretas protegidas de estoque/fornecedores/memórias, cadastros/agenda/relatórios e
alterações administrativas de contas produzem eventos locais. Há lock entre processos e `fsync`.
Ator/recurso são identificadores derivados; versão é hash do registro retornado quando disponível.
O JSONL é uma projeção operacional: `returned` significa que a chamada retornou; `committed`
marca retorno após a transação dos cadastros. Nenhum deles prova conclusão verificada da tarefa.
`raised` não promete rollback de transações anteriores já confirmadas por uma operação composta.

Argumentos e erros textuais de ferramentas são omitidos na auditoria, preservando diagnóstico de
classe/decisão; documento, senha, email e conteúdo não são copiados para os eventos novos. Logs
antigos podem conter conteúdo: não são apagados nem retroativamente anonimizados. Hashes são
pseudônimos, não garantia de anonimato. Eventos HTTP existentes ainda podem conter IP/caminho.

As gravações protegidas de estoque, fornecedores, memórias e cadastros (incluindo agenda e
relatórios derivados) agora incluem `audit_events` no mesmo commit SQLite. Uma falha do diário,
cancelamento ou revogação detectada antes do commit reverte dados e evento juntos. Cada evento
tem revisão monotônica **por banco**, ator derivado, origem, operação e contagem de alterações
SQLite (inclui triggers). Exclusão/clear também recebem revisão, mesmo sem registro retornado.
Esta revisão identifica a transação; não é diff/reconstrução histórica de cada linha. Leituras,
operações sem alteração e rollbacks não criam revisão. Commits explícitos pelo helper são auditados;
scripts com commit implícito e SQL COMMIT/ROLLBACK são recusados nas conexões auditadas.
Ao vincular a origem de auditoria depois de uma leitura, a conexão invalida statements
preparados anteriormente: a autorização SQLite acontece na compilação do SQL. Isso impede
um COMMIT antes permitido de escapar ao diário por reutilização do cache de statements.

Contas usam `_audit` no mesmo JSON atômico da alteração, com revisão por conta. Exclusão conserva
somente ID, marcador de exclusão e diário; remove perfil e credenciais. Esse marcador impede
restauração por cache antigo e mantém fechado o cadastro automático de primeiro administrador.
Se todas as contas forem removidas, a recuperação administrativa é necessária. `auth_version`
invalida tokens na mesma gravação da senha/desativação; limpeza separada de tokens é auxiliar.
Leitores de versões antigas não conhecem `_audit`: atualizar/reiniciar todos os serviços de contas
juntos antes de autorizar novas gravações com esta versão.

O append JSONL continua separado, sem desfazer/repetir um efeito se a projeção falhar. O diário
autoritativo acompanha o banco/conta nos backups e na restauração. SQL externo e persistências
fora desses serviços (arquivos de documentos, conversas, tarefas/canais) não recebem automaticamente
esta garantia. Não é auditoria universal nem proteção contra administrador do sistema operacional.

Exportação administrativa paginada, sem modelo/rede e sem purga:

```powershell
.\.venv\Scripts\python.exe scripts/enterprise_audit.py data/estoque.db data/audit_exports/estoque-pagina-1.json --data-root data --limit 1000
```

Use o caminho configurado do banco, ou `data/users/<id>.json` para o diário de uma conta; o nome
do exemplo não fixa o banco da instalação. O destino precisa ser novo, dentro da raiz autorizada.
A saída contém contagem, última revisão e SHA-256 dos eventos; o arquivo privado conserva os
eventos. Prossiga com `--after <última revisão>`, até uma página vazia. Limite máximo de 10.000
eventos por página. Não apagar o diário após exportar: manter a fonte e suas revisões até definir
retenção com recuperação validada. A exportação não é ferramenta disponível ao LLM. O CLI é
administrativo local, não substitui autenticação multiusuário do sistema operacional.

Rotação **manual** da projeção (não apaga nem rotaciona o diário transacional):

```powershell
.\.venv\Scripts\python.exe scripts/enterprise_audit.py data/audit.log data/audit_exports/audit-2026-10-07.log --data-root data --rotate-projection
```

Arquiva todos os bytes com `fsync` e proteção privada antes de substituir a projeção por arquivo
privado vazio. Usa o mesmo lock entre processos do gravador. Recusa histórico existente e origem
que não seja `audit.log`/`agent_audit.jsonl`. Interrupção entre as substituições pode deixar cópia
duplicada, preservando o original; não repetir automaticamente nem apagar o arquivo histórico.
Validar o SHA-256 informado e incluir o histórico no backup antes de definir qualquer expiração.

## Política por classe de dados do piloto

| Classe | Comportamento atual / decisão | Exportação e recuperação |
| --- | --- | --- |
| Estoque e movimentações | Sem corte automático do histórico; saldos e movimentos transacionais | Backup SQLite e conjunto completo; relatório não substitui histórico |
| Cadastros, agenda, fornecedores e memórias | Sem expiração automática; exclusão somente pela ação permitida | Bancos + JSONs legados no conjunto; conferir vínculos e origens |
| Conversas pessoais | Sem expiração automática; proprietário e exclusão no serviço | Exportação já filtra dono; conjunto administrativo inclui todas as contas |
| Versões de conversa | Cinco versões mantidas pelo serviço atual | Versões remanescentes incluídas no conjunto; não recuperar as já removidas sem backup |
| Documentos da biblioteca | Sem expiração automática; biblioteca empresarial compartilhada | Arquivos e metadados juntos; exportação administrativa local |
| Saídas baixáveis | Limpeza padrão de 30 dias ao abrir o store; `max_age_days<=0` desliga | Exportar/salvar antes da expiração; backup conserva arquivos ainda existentes |
| Uploads de turno | Temporários, removidos pelo ciclo do coordenador | Não prometer recuperação depois da limpeza; anexos persistidos entram no conjunto |
| Backups SQLite individuais | Dez por banco no helper atual; não é backup global | Backup administrativo conjunto é independente desses dez arquivos |
| Conjuntos de migração/recuperação | Sem limpeza automática nesta etapa | Manter até validar piloto e recuperação; remoção administrativa revisada |
| Contas/tokens/pareamento | Tokens têm expiração/revogação; candidato invalida logins e suspende canal | Dados privados; reautenticar e conferir dono; sessão WhatsApp não é autorização para executar |
| Tarefas, agendamentos, inbox/outbox | Sem purga automática; estados pendentes suspensos na cópia | Preservar evidência de efeitos; criar novo pedido revisado, sem replay automático |
| Diário transacional | Sem purga automática; revisões permanecem no banco/JSON da conta | Backup conjunto + exportação privada paginada com SHA-256; exclusões não apagam revisões |
| Projeção JSONL e logs históricos | Sem purga automática; rotação administrativa conserva todos os bytes | CLI privada com SHA-256; definir periodicidade/expiração antes do piloto prolongado |

Não alterar retroativamente retenção para apagar documentos ou logs do usuário. Esta matriz define
o contrato atual e as decisões do piloto; não implementa uma rotina universal de purga nem
certifica conformidade legal. Antes de distribuição, medir volume, escolher prazos por instalação
e testar rotação/exportação com restauração.
