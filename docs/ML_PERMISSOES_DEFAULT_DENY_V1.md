# E1/E2 e ML.9 — permissões explícitas v1

Data: 23/10/2026. Continuidade do gate de segurança do
[plano ML](PLANO_ML_INTELLIGENCE.md) e do
[plano de plataforma](PLANO_EVOLUCAO_CELSIUS_PLATFORM.md).

## Contrato

`Principal.allows` nega módulo ausente, desconhecido e ação desconhecida.
Nem o papel `admin` nem o texto “acesse” criam permissão de dados. O menu continua
independente da autorização. O contexto confiável do desktop e os serviços de
sistema possuem uma lista explícita e congelada dos módulos conhecidos na v1.
Adicionar um módulo ao catálogo não o concede automaticamente às contas existentes.

Contas persistidas usam `module_permissions_version=1`. O primeiro administrador
recebe permissões explícitas dos módulos conhecidos. Novas contas comuns, gerentes
e leitores começam sem permissões de dados, salvo concessão explícita no cadastro
administrativo. O limite do papel `viewer` continua impedindo escrita/execução,
mesmo que a lista contenha essas ações. Promover um papel não preenche módulos
ausentes automaticamente.

Perfil antigo sem versão ou com versão zero não recebe fallback permissivo no
runtime. Login e controles administrativos podem continuar disponíveis, mas os
módulos exigem migração ou concessão explícita. Versões desconhecidas e listas
inválidas não autenticam a conta. Salvar perfil, fazer login ou mudar preferências
não converte permissões antigas em autorização nova.

## Compatibilidade e migração

A conversão é uma operação local e offline, separada do caminho de login. Ela
reaproveita `locked_path`, `atomic_write_json`, validação de caminhos gerenciados e
o diário transacional existente. Não inicia encoder/LLM, não reindexa documentos e
não modifica modelos, configurações de voz, dados de negócio ou tokens de login.

Para os 12 módulos conhecidos na versão inicial, o conversor torna explícitos os
direitos efetivos anteriores: mantém negações, restrições de ações e o limite de
leitor. A migração **preserva a amplitude dos acessos legados**; não substitui uma
revisão administrativa de privilégio mínimo por conta. Ela elimina a autorização
por ausência de regra e o ganho automático de módulos futuros.

Procedimento, a partir da raiz do projeto:

```powershell
.\.venv\Scripts\python.exe -m scripts.migrate_account_permissions --data-dir E:\PythonProjectCELSIUS\data
# Parar todos os processos Celsius que gravam contas; revisar novo plano sem escritores.
.\.venv\Scripts\python.exe -m scripts.migrate_account_permissions --data-dir E:\PythonProjectCELSIUS\data --apply --writers-stopped --expected-plan-digest DIGEST_DO_PLANO_REVISADO
```

O modo padrão somente inspeciona. O plano mostra contagens, erros e um digest,
sem email, senha, salt, tokens ou conteúdo de negócio. Aplicar exige declaração de
escritores parados e o digest do inventário revisado. Alteração de perfil após o
plano interrompe a conversão sem sobrescrever a alteração concorrente.

Antes de alterar cada conta, o conversor grava uma cópia privada em
`data/account_permissions_v1_backups/`. O perfil e seu evento de auditoria são
confirmados no mesmo replace atômico. Contas v1 não são regravadas na repetição.
Se um escritor antigo remover a versão, a conta perde acesso aos módulos e um
backup anterior impede reimportação automática dos privilégios legados.

Uma falha entre backup e commit conserva o perfil antigo e deixa acesso de dados
negado. O próximo plano sinaliza a conta bloqueada. **Não apagar o backup para
forçar a execução.** O administrador deve revisar e conceder a lista explícita
pela API existente, ou recuperar o conjunto com o código e o backup compatíveis,
com escritores parados. O lote usa commits por conta; em falha no meio do lote,
contas já convertidas permanecem v1 e as demais não ganham acesso implícito.

Concessão administrativa pelo endpoint já existente:

```http
PUT /api/v1/auth/users/ID_DA_CONTA
Content-Type: application/json

{"module_permissions":{"inventory":["read","write"],"knowledge":["read"]}}
```

Somente administrador autenticado pode conceder ou remover esses direitos.
`module_permissions` substitui a lista da conta: módulos omitidos são negados.
Executar ferramentas ainda depende do modo, das fontes autorizadas no pedido,
das raízes de arquivos e das confirmações existentes. Leitura de estoque pode ser
liberada sem permitir alteração nem acesso a documentos. Chat geral não exige
concessão aos módulos empresariais.

## Retomada de tarefas legítimas

A verificação ampliada encontrou um bloqueio indevido após `AUTORIZAR` em tarefas
locais legadas: a resposta curta herdava o modo da mensagem atual. A retomada
agora vincula o modo salvo da tarefa também no fluxo local, preservando as
verificações de escopo, validade e consumo único da aprovação. O teste com conta
autenticada, permissão explícita e efeito simulado verifica que a execução aprovada
ocorre uma vez e que repetir o código não repete o efeito.

## Evidências e limites

As regressões novas cobrem negação por padrão, novos módulos, restrições de leitor,
versões inválidas, migração sem alteração de direitos efetivos, backup e auditoria,
falha de gravação, reimportação recusada, perfil alterado após o plano, revogação em
outro processo Windows, concessão HTTP, bloqueio de autoescalada e chat geral.
Os testes de agenda/documentos usados para medir propriedade agora declaram os
grants necessários, para que continuem verificando isolamento com acesso ao módulo.

Consolidação em **24/10/2026**, com evidências em
`.tmp/ml-security-default-deny-20261023/`:

- Contrato inicial: 96 aprovados; documentos: 100 aprovados.
- Compatibilidade de permissões e fluxos legítimos: **323 aprovados**, incluindo
  31 casos do novo contrato. Existem sobreposições entre as rodadas; não somar.
- Regressão final em processos separados: **766 aprovados/2 ignorados/2 desmarcados**
  e **286 aprovados/19 desmarcados**. Há sobreposição de 21 casos de estoque.
- JavaScript atual: **112 aprovados**; sintaxe do `app.js` e Ruff dos arquivos
  centrais do incremento aprovados.
- A primeira execução ampliada interrompeu após 40 falhas de contrato/fixtures;
  as regressões afetadas foram corrigidas e verificadas nas rodadas dirigidas.
  A tentativa seguinte conjunta sofreu access violation no processamento Qt;
  o processo separado passou, mas a causa do incidente nativo permanece aberta.
  Essas evidências não são uma nova homologação global da suíte/CI.
- Reprodução sintética: módulo omitido deixa de autorizar; aprovação continua
  exigida antes do efeito. Memória visível entre contas e leitura de notificações
  compartilhada continuam reproduzíveis e abertas.

**Aplicação local:** escritores Celsius verificados como parados; plano fresco
sem contas inválidas; **duas contas convertidas** com backup privado. Comparação
dos direitos efetivos e dos demais campos dos perfis aprovada; ambas carregam na
nova versão. Tokens de login e arquivo de preferências permaneceram byte a byte
iguais. Qwen3.5 9B permanece principal. O servidor foi iniciado com os mesmos
parâmetros anteriores; saúde HTTPS 200 e configurações sem autenticação 401.

Reversão exige parar escritores e recuperar o código compatível junto dos perfis
privados correspondentes. Não remover apenas o campo de versão, nem apagar backups
para permitir reimportação: isso não é reversão válida e reabriria direitos legados.

Este recorte não fecha isolamento de memória/notificações entre contas/empresas,
cadastro durável de dispositivos nem a homologação empresarial global. Não habilita
provedores externos ou treinamento com conversas reais.
