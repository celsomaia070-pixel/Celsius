# Propriedade e permissões no Celsius — E1.3

Implementação local, validada com dados sintéticos. A ativação sobre a base existente é uma etapa
separada; os serviços abertos e os dados reais não foram alterados por esta entrega.

## Três decisões independentes

1. **Conta:** quem enviou o pedido? A identidade vem da sessão autenticada ou do pareamento,
   nunca de um texto enviado pelo usuário ou pelo modelo.
2. **Permissão:** a conta pode ler, gravar ou executar operações nesse módulo?
3. **Escopo do pedido:** o usuário disse `acesse` e o nome do módulo nesta mensagem?

O comando `acesse` libera o escopo daquela solicitação dentro das permissões existentes.
Não cria privilégios nem exige outra confirmação para uma consulta. Operações que alteram dados,
apagam arquivos ou enviam mensagens continuam sujeitas à política de confirmação das ferramentas.
Sidebar oculta ou neutra não revoga nem concede permissão. Um recurso desativado na instalação
continua indisponível, mesmo com o comando.

Contas autenticadas sempre usam essa política no chat, mesmo se a flag de rollout local estiver
desligada. Os caminhos locais antigos conservam a flag existente, que não foi modificada.
As páginas dos módulos continuam funcionando por suas rotas próprias, com os privilégios da conta;
o comando é o controle de fontes do agente na conversa.

## O que é pessoal e o que pertence à empresa

| Recurso | Proteção implementada |
|---|---|
| Conversa e versões | Dono persistido e imutável; consulta, busca, exportação e exclusão filtradas |
| Anexo enviado | Somente o dono pode usar ou descartar o upload |
| Arquivo produzido | Dono persistido no registro do download, inclusive após reiniciar o store |
| Job de chat/documento | Somente o dono pode consultar; cancelamento de chat também verifica o dono |
| Tarefa e execução do supervisor | Escopo da conta persistido; outro dono não pode assumir seu ID |
| Agendamento | Dono persistido; reserva sem duplicação e execução com as permissões atuais dele |
| Evento de conversa | Entregue somente aos clientes da mesma conta |
| Aviso de agenda/notificação empresarial | Leitura depende da fonte permitida à conta |
| Estoque, fornecedores, agenda, biblioteca de documentos e demais fontes empresariais | Compartilhados pela instalação monoempresa; acesso controlado por módulo/ação |

Publicar um documento na biblioteca empresarial é diferente de enviá-lo como anexo pessoal.
Memórias persistidas no módulo também continuam sendo uma fonte compartilhada da instalação;
E1.3 não introduz bancos pessoais de memória ou isolamento de empresas distintas.
Compartilhamentos de histórico criados voluntariamente pelo dono continuam acessíveis por seu
link, respeitando expiração, revogação e limite de visualizações.

## Papéis e permissões

`module_permissions` pertence à conta e só pode ser alterado na API administrativa por um
administrador. As chaves são os identificadores internos dos módulos; as ações aceitas são
`read`, `write` e `execute`. Exemplo:

```json
{"inventory": ["read"], "suppliers": [], "knowledge": ["read"]}
```

Esse exemplo permite consulta ao estoque e aos documentos e bloqueia fornecedores.
**Uma chave omitida herda o papel; não significa bloqueio.** Por compatibilidade, `admin`, `manager`
e `user` herdam leitura, escrita e execução, dentro das políticas das ferramentas. `viewer`
permite somente leitura e não pode ganhar escrita por uma concessão individual. Configurar
privilégios mínimos para cada participante é obrigatório antes de um piloto com várias contas.

As ferramentas e os serviços verificam permissões mesmo quando a instância já está em cache.
Perfil, login e preferências antigos não podem restaurar senha ou permissões revogadas por outro
processo. A gravação de alterações administrativas é serializada; falha de persistência não
altera os privilégios efetivos. Sessões encerradas e contas desativadas deixam de ser aceitas.
Trabalhos em andamento revalidam conta e fontes nas etapas e callbacks do coordenador; uma
resposta já entregue antes da revogação não pode ser recolhida.

## Canais e execução em segundo plano

HTTP e WebSocket usam a conta autenticada. Workers mantêm a identidade de quem iniciou o job.
WhatsApp usa o dono do pareamento, incluindo controles, resultados e arquivos. O companion do
celular iniciado pela web fica vinculado à conta que o pareou; outra conta não pode reutilizar
essa sessão. É necessário autenticar o pareamento quando já existem contas. Um companion antigo
sem dono não pode continuar enviando novos comandos privilegiados depois do cadastro de contas.

O encaminhador interno de respostas do celular tem uma assinatura global reservada ao sistema;
ele encaminha apenas IDs de jobs registrados pelo bridge daquele celular. Clientes WebSocket
comuns não podem solicitar essa assinatura. Agenda revalida as concessões antes de emitir avisos.

A janela Windows e o companion criado diretamente por ela conservam o operador local confiável,
`local`. Não representam várias contas independentes do Windows. Integração de login da janela
e migração dos vínculos antigos pertencem ao fechamento e à ativação de E1.

## Dados antigos e ativação

Registros sem dono permanecem no espaço `local`. Não são entregues à primeira pessoa que entrar
no sistema. Isso preserva os arquivos e evita uma transferência involuntária; uma conta autenticada
pode deixar de ver o histórico antigo até a migração revisada.

Antes de ativar nos serviços existentes:

1. Encerrar escritores e jobs, preservar banco/JSON/anexos e configurações de pareamento juntos.
2. Inventariar IDs e escolher explicitamente o dono de cada conjunto antigo. Não inferir pelo título,
   email, sidebar ou ordem de cadastro. Não mesclar dados de donos diferentes.
3. Na cópia isolada, migrar conversa e suas versões, registros de saída, scopes de tarefas/supervisor
   e agendamentos como um conjunto. Não reativar aprovações ou agendamentos automaticamente.
4. Conferir contagens, vínculos e isolamento por conta; demonstrar restauração desse conjunto.
5. Configurar as concessões do piloto, autenticar os canais, iniciar a versão nova e validar cada
   fluxo com a conta esperada. Retornar à cópia consistente se a validação falhar.

E1.4 acrescenta a ferramenta administrativa de preparação/verificação/recuperação em diretórios
isolados, mantendo o legado local por decisão explícita do usuário. Consultar
[migração e retenção](migracao-e-retencao.md). Não existe substituição automática da instalação;
caminhos e vínculos ainda exigem revisão antes da ativação. Nenhuma base real foi migrada em E1.3.

## Limites da entrega

As verificações são da aplicação. Não foi certificado isolamento entre contas do sistema
operacional, acesso por administrador da máquina, sandbox hostil ou multiempresa. Alertas e
regras empresariais continuam compartilhados; o estado de leitura desses alertas ainda não é
individual por usuário. E1.4 registra gravações diretas e define retenção por classe, com recuperação
conjunta testada em fixtures. Auditoria transacional universal, rotação/purga completa e recuperação
na base real precisam ser avaliadas conforme o progresso mais recente; não certificar esses limites
como universais. Em 08/10/2026, backup/restauração real foram demonstrados e o diário acompanha as
gravações protegidas de bancos/contas; rotação manual privada disponível. SQL externo, documentos,
conversas e canais não recebem automaticamente a garantia transacional. Aceite na instalação ativa
e retenção periódica continuam pendentes; detalhes em `enterprise-progress.md`.

Os testes usam stores e SQLite reais temporários, duas contas, dois processos, HTTP e WebSocket
locais. Inferência, transporte WhatsApp e servidor companion são simulados nos cenários de canal.
Isso não mede latência do modelo, GPU, rede externa ou entrega real no telefone.

O fechamento E1.4 também testa login HTTP, concessão de leitura do estoque, acesso por `acesse`,
PDF baixável privado, revogação e preservação do original depois de preparar e copiar um candidato
sintético para outro runtime. Esse fluxo conserva o bundle íntegro e não transfere histórico local
à conta de teste. Usa aplicação ASGI real dentro do processo de testes; não comprova interface,
servidor TCP em produção, inferência nativa ou transporte real de WhatsApp/celular.

Em 08/10/2026, o aceite avançou para Uvicorn/TCP/WebSocket reais numa cópia privada do candidato
com dados reais, três contas sintéticas e login observado com a conta original copiada. A interface
gerou e baixou PDF com dono/bytes conferidos; isolamento, revogação e fonte oculta por `acesse`
foram demonstrados. Permissão `reports/write` agora é conferida antes da exportação; nomes únicos
evitam substituir saídas de pedidos no mesmo segundo. Inferência nativa/GPU e cancelamento real
também foram medidos, sem certificar transporte WhatsApp/telefone ou janela Windows.
Consultar os resultados e os limites mais recentes em `enterprise-progress.md`.

No pacote seguinte de 08/10/2026, o usuário aceitou visualmente o PDF da janela Windows; a janela
continua operando como LOCAL, portanto não foi certificado login de conta na Qt. O abridor de
relatórios revalida permissões e registro em worker antes de abrir caminho gerenciado.

O companion iniciado pela web entrega somente anexos registrados do dono e publicados para
essa sessão móvel. O identificador não permite pesquisar pastas ou baixar o acervo inteiro da
conta. Conta é revalidada nos pedidos, inclusive para resposta/áudio já em cache e downloads;
desativação bloqueia o acesso. Guardam-se até 100 IDs por sessão, sem credenciais ou caminhos no
payload de resposta. O aceite usou TCP/TLS/cookie reais em fixture, certificado local verificado.
Ainda falta teste físico; transporte WhatsApp e o companion legado da Qt não foram certificados
por esse resultado. Não declarar isolamento de sistema operacional ou ativação da base original.

Continuação de 08/10/2026: a entrega de arquivos do companion legado Qt foi implementada com guarda
separada, IDs publicados por sessão e principal capturado no worker. Download confere dono e
caminho em storage gerenciado; falhas/cancelamento não publicam saídas parciais. Bootstrap e sink
da janela usam o mesmo callback. Percurso real Qt offscreen/TLS/PDF passou na cópia privada.
O usuário confirmou resposta e PDF abertos pelo WhatsApp normal. São escopos distintos: a janela
e seu QR seguem o operador LOCAL, enquanto o companion web usa a conta autenticada. Não foi
introduzido login na Qt nem demonstrada sessão multiusuário nativa ou áudio/telefone via browser.
