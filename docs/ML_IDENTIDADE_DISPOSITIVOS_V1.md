# ML.9 / E1 — identidade e revogação por dispositivo v1

Aplicado localmente em **26/10/2026**, preservando Qwen3.5 9B, permissões v1 e o
[escopo de memória/notificações](ML_MEMORIA_NOTIFICACOES_ESCOPO_V1.md).

## Comportamento

Cada login cria uma identidade de sessão, conservada nas renovações. Cada troca
de código de pareamento cria uma credencial individual, vinculada à conta e à
finalidade `browser` ou `companion`. O cadastro SQLite usa formato versionado,
expiração UTC e revogações persistentes; não grava bearer, senha ou código de QR
em texto puro. A identidade representa uma credencial de sessão/pareamento, não
atestado físico de hardware: cópias do mesmo cookie compartilham a identidade.

- Códigos são de uso único, consumidos em transação entre processos. Código de
  uma finalidade/conta não autoriza outra. Cadastro com versão futura é recusado.
- A renovação mantém o dispositivo e troca o refresh por comparação atômica;
  duas instâncias não podem consumir a mesma renovação. A validade absoluta do
  dispositivo de login não é prorrogada indefinidamente a cada refresh.
- Revogar um dispositivo bloqueia seu acesso e refresh, preservando os demais.
  Conta removida/inativa, troca de senha e mudança de versão de autenticação
  invalidam os vínculos. Dispositivos de bootstrap não viram a primeira conta.
- HTTP, cookies e WebSocket usam a mesma resolução de credenciais. Bearer vazio
  não cai no cookie com principal local; a grafia `bearer` também é reconhecida.
- Jobs capturam o validador do dispositivo e o verificam nas fronteiras de
  acesso/execução e nos checkpoints cooperativos. Revogação não recolhe bytes
  já entregues nem garante interrupção instantânea de chamada nativa.
  Agendamentos persistentes da conta continuam exigindo cancelamento próprio.
- Companion usa credencial individual; o bearer global deixa de autorizar suas
  rotas nos pontos de entrada reais da aplicação. Antes da primeira conta, o
  segredo local continua restrito ao bootstrap web. Com contas cadastradas,
  o pareamento administrativo exige login e mantém fontes/modos/permissões.
- Bridges e respostas do companion ficam separados por conta. O QR de outra
  conta não troca silenciosamente uma sessão web autenticada existente.

## Interface e API

Em **Meu perfil → Seus dispositivos**, a conta pode listar, renomear e revogar
seus acessos. O dispositivo atual é identificado; revogá-lo encerra a sessão e
limpa os cookies. A interface usa texto literal para nomes e confirma a revogação.

```http
GET /api/v1/auth/devices
PATCH /api/v1/auth/devices/ID
{"label":"Meu celular"}
DELETE /api/v1/auth/devices/ID
```

Outro usuário não pode administrar esses IDs. Administrador pode consultar
`GET /api/v1/auth/devices?all_accounts=true` e revogar acessos de outras contas.
Listagens não devolvem tokens nem hashes de credenciais. O cadastro conserva
tombstones e eventos; política de retenção e escala ainda não está homologada.

## Migração e aplicação

`scripts/migrate_device_identity.py` gera um plano somente de leitura. Aplicar
exige escritores parados e digest do plano revisado. Somente famílias com ID de
sessão válido, conta existente/ativa, versão de autenticação consistente e um
refresh válido podem ser inscritas. Não se infere proprietário ou dispositivo
pela primeira conta, IP, ordem ou nome. Sessões insuficientes exigem novo login.

Cadastro já revogado não é recriado; um escritor antigo que omita a versão não
recebe aceitação automática em runtime. Backup privado de `auth_tokens.json` e do
cadastro existente precede qualquer alteração. Repetir a conversão não reinscreve
famílias atuais. A preparação empresarial de uma cópia também revoga seus vínculos
e códigos, sem alterar a instalação de origem.
Cookies do companion anterior, que só existiam em memória e não tinham vínculo
durável verificável, precisam de um novo QR nesta transição. Os novos pareamentos
passam a sobreviver aos reinícios, respeitando expiração e revogação.

Instalação verificada: **81 famílias anteriores inscritas; uma já v1 preservada**.
Os 164 registros conservaram hashes de tokens, proprietário, versão de autenticação,
IDs e expiração, com a marca de formato adicionada. Após aplicação, 82 famílias v1
registradas e nenhuma pendente de login no inventário. Perfis/preferências,
conteúdo/escopo das quatro memórias não atribuídas e modelo principal preservados.
Servidor reiniciado nos mesmos parâmetros: saúde HTTPS 200; dispositivos,
configurações e revisão de memória sem autenticação 401.

## Evidências e limites

Pasta de trabalho: `.tmp/ml-device-identity-20261024/` (nome preservado da retomada).

- Rodada de compatibilidade/recuperação: **221 aprovados**.
- Rodada principal final: **231 aprovados**; bordas finais: **53 aprovados**;
  revogação observada por processo Windows independente: **1 aprovado**.
  Há sobreposições; não somar como testes únicos.
- **117 JavaScript aprovados**, incluindo quatro verificações dos controles de
  dispositivo. Mypy sem erros nos nove arquivos avaliados; Ruff aprovado.
- A investigação encontrou e corrigiu a perda do validador ao entregar o job
  ao worker. O teste executa uma tarefa, revoga seu dispositivo antes do efeito,
  verifica o bloqueio e comprova que outro dispositivo ainda conclui uma tarefa.
- Testes de TCP/HTTP reais verificam que o global bearer é recusado no companion,
  um dispositivo revogado perde acesso e o outro continua enviando comandos.

Não equivale a homologação física de todos os celulares, isolamento multiempresa,
escala, suíte geral ou CI. Incidente nativo Qt anterior permanece aberto. Não
habilita provedor externo, treino com conversas nem o classificador experimental.

Reversão exige parar escritores e compatibilizar código/cadastro. **Não restaurar
simplesmente um JSON anterior às revogações em código antigo:** ele desconhece o
novo cadastro e pode reativar credenciais. Preservar revogações; um downgrade que
não as compreenda deve invalidar os acessos e exigir novos logins/pareamentos.
Backups privados e dados de instalação não integram o pacote de evidências.

Próximo recorte do plano: fechar o contrato de backfill/top-5 de ML.3.23, com
dados sintéticos, mantendo cache RAG e classificador sem ativação automática.
