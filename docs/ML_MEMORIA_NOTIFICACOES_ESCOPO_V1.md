# ML.6 / ML.9 — escopo de memória e notificações v1

Entrega local de 24/10/2026, vinculada a E1/E5 e ao
[plano ML](PLANO_ML_INTELLIGENCE.md). Este incremento fecha o compartilhamento
automático de novas memórias pessoais e do estado de leitura no recorte testado;
não declara isolamento multiempresa universal nem homologação comercial.

## Contrato de dados

- Memória manual ou extraída de conversa nasce **pessoal**, com proprietário
  obtido da identidade confiável da execução, inclusive nas threads de extração.
  O administrador de outra conta também não a recebe nas consultas normais.
- Memória empresarial exige publicação explícita por administrador. É compartilhada
  na instalação monoempresa, somente com contas autorizadas ao módulo memória.
  Fatos automáticos de conversa não podem ser publicados como empresariais.
- Listagem, exportação pelas funções de compatibilidade, busca lexical/semântica,
  deduplicação, revisão, exclusão por conversa, limpeza e importação usam o escopo.
  Importar uma lista não permite escolher outro proprietário nem apagar dados alheios.
- Busca semântica recebe somente os textos visíveis e revalida permissão/conteúdo
  antes da entrega. O cache `.npy` antigo não identifica escopo/revisão e não é
  carregado. Foi invalidado na instalação; embeddings ficam em RAM até existir um
  contrato seguro de persistência. Isso pode aumentar o custo de buscas frias.
- O esquema SQLite 5 adiciona versão/escopo/proprietário com migração transacional.
  Escritor antigo que omitir esses campos cria registros não atribuídos, sem
  conceder leitura automaticamente. O marcador de importação evita ressuscitar
  memórias removidas a partir do JSON legado.

## Registros antigos e revisão explícita

Nenhum proprietário é inferido por ordem de cadastro, papel, texto ou ID de conversa.
Registros sem atribuição continuam no banco, mas não entram em consultas normais,
inclusive no desktop local. Administrador com permissão de memória pode revisá-los
deliberadamente; a revisão é uma operação de manutenção, separada do chat.

```http
GET /api/v1/memories/legacy
Authorization: Bearer TOKEN_DA_CONTA_ADMINISTRADORA
```

Após conferir o proprietário, a classificação exige o texto esperado e só aceita
registro ainda não classificado; uma revisão concorrente ou repetida é recusada:

```http
POST /api/v1/memories/ID/classify
Content-Type: application/json
Authorization: Bearer TOKEN_DA_CONTA_ADMINISTRADORA

{"expected_text":"TEXTO_REVISADO","scope":"personal","owner_id":"ID_DA_CONTA"}
```

O proprietário precisa existir; `local` representa o perfil do desktop. Para
conteúdo manual empresarial revisado, usar `scope=company` e proprietário vazio.
Não há botão de classificação na interface nesta entrega; o fluxo administrativo
é pela API. A interface comum deixa de oferecer edição/exclusão quando a resposta
informa que a memória não é editável pela conta.

## Notificações e regras

Notificações e regras novas são pessoais por padrão; publicação empresarial é
explícita e administrativa. Os produtores internos de estoque e prazos podem
publicar alertas empresariais porque suas fontes já são dados monoempresa com ACL.
A fonte continua verificada na leitura e na mutação.

Leitura e descarte de alerta empresarial ficam em recibos próprios de cada conta,
fora do registro compartilhado. Excluir esse alerta o descarta apenas para quem
solicitou; excluir uma notificação pessoal remove apenas a da própria conta.
Recibos e registros são relidos sob lock entre processos; resultados retornados
são cópias, evitando alteração por referência. IDs e caminhos são validados.
Regras pessoais não podem ter proprietário/ID alterados por campos adicionais;
regras empresariais exigem administrador para alteração e remoção.

Notificações/regras legadas sem escopo são preservadas, mas ficam fora das consultas.
O antigo booleano compartilhado `read` não é atribuído a uma pessoa. Não havia
arquivos legados de notificações/regras na instalação inspecionada; um procedimento
de classificação de tais arquivos, se surgirem de backup antigo, ainda exige revisão.

## Validação e aplicação

Evidências de execução: `.tmp/ml-memory-scopes-20261024/`.

- Rodada inicial: 135 aprovados e uma falha de auditoria na importação legada;
  corrigida a criação do marcador, com rollback e persistência revalidados.
- Rodada de segurança intermediária: 164 aprovados.
- Compatibilidade ampliada: 461 aprovados e uma incompatibilidade com o serviço
  injetado no teste da API; preservada a chamada anterior para memória pessoal.
- **Rodada final: 194 aprovados**, incluindo todos os 29 contratos da API web,
  as regressões de segurança/persistência e 29 casos novos de escopo/migração.
  Grupos se sobrepõem; não somar contagens como casos únicos.
- **113 JavaScript aprovados**, Ruff/formatação dos nove arquivos centrais e testes
  novos aprovados; Mypy sem erros nos cinco arquivos de produção avaliados.
- Casos novos incluem duas contas, administrador de outra conta, busca semântica,
  revogação durante encode/gravação de recibo, importação sem impersonação,
  classificação HTTP, recibos observados por processo Windows independente,
  falha de backup e rollback integral de migração de schema.
- A reprodução sintética anterior passou a registrar
  `conversation_memory_visible_to_second_allowed_account=false` e
  `notification_read_state_shared=false`, mantendo os controles de fonte e aprovação.

**Aplicado na instalação local:** escritores parados; plano revisado com quatro
memórias legadas; backup privado SQLite criado antes do upgrade. Conteúdo, IDs,
origem e referência de conversa preservados. As quatro permanecem não atribuídas,
disponíveis para revisão administrativa. Perfis, tokens, preferências e JSON original
permaneceram byte a byte iguais. Qwen3.5 9B segue principal. Serviço reiniciado nos
mesmos parâmetros, saúde HTTPS 200; configurações, revisão e notificações sem login 401.

## Limites e reversão

Permanecem pendentes: classificação humana dos quatro registros antigos, identidade
durável por dispositivo, isolamento de empresas/tenants em todos os stores, CI e
aceites globais. A falha nativa Qt anteriormente registrada não foi resolvida por
este incremento. Não foi habilitado provedor externo, cache RAG ou treinamento.

Para reverter, parar os escritores e recuperar o código e o banco compatíveis a
partir do backup privado. Rever também alterações realizadas após o backup antes
de restaurá-lo; não misturar escritor antigo com schema novo nem simplesmente
remover os campos de proprietário. O backup contém dados privados e não integra
o pacote público de evidências. Próxima etapa de segurança: identidade/revogação
individual e persistente por dispositivo, preservando os dois contratos v1.
