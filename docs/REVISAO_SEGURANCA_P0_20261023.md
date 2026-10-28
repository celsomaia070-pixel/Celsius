# Revisão dos quatro P0 — 23/10/2026

## Conclusão e alcance

O resumo OpenCode/DeepSeek contém riscos confirmados, mas também omite controles
existentes. A nota 6,5/10 não foi reproduzida como métrica. Este trabalho é uma
investigação do código local e um incremento de correção; **não fecha os quatro P0
nem homologa operação empresarial multiempresa**.

Reproduções usaram contas, textos, chamadas e arquivos fictícios em diretórios
temporários, sem inferência, downloads, envio a provedores ou acesso ao conteúdo de
clientes. Os modelos Qwen3.5 9B, Qwen3.5 4B e Gemma 4 E4B não foram alterados.

As correções deste incremento foram aplicadas ao serviço local em 23/10/2026.
O serviço HTTPS na porta 8790 foi reiniciado e respondeu **200** no health check;
configurações sem autenticação retornaram **401**. A credencial mobile persistida
anterior foi substituída, com backup privado e preservação dos demais campos de
configuração. O principal continua `qwen3.5-9b-q4km`. Dispositivos precisam de novo
pareamento; essa aplicação não valida nem altera outras instalações/processos.

## Evidências e correções

| P0 | Evidência do código/reprodução | Resultado deste incremento |
| --- | --- | --- |
| Credencial mobile | `settings_api.get_settings_endpoint` serializava `pairing_token`. Uma conta comum recebia o segredo e podia solicitar QR, reinício e rotação. `/mobile` também redirecionava a conta comum. `require_access` já impedia o token de pareamento de substituir login após criação de contas; não era uma API inteiramente pública. | GET devolve campo vazio; salvar configurações preserva segredo oculto e rejeita sua injeção. Pareamento, redirecionamento, reinício e rotação exigem administrador quando há contas; bootstrap pareado anterior ao cadastro é preservado. A criação efetiva do companion também verifica papel. |
| Default-allow | `Principal.allows` usa `("read", "write", "execute")` quando falta o módulo. Reprodução confirmou acesso até para identificador de módulo desconhecido. Viewer já restringe escrita e permissões explícitas negativas já funcionam. | **Aberto.** Não se mudou silenciosamente a interpretação de perfis existentes: isso pode retirar acesso legítimo sem migração. É necessário substituir o fallback por grants explícitos, versionar a migração e testar conta nova, legada, módulo novo, ação desconhecida e revogação em outro processo. |
| Memória/notificações | `MemoryService` tem proteção de módulo, mas persiste `id/texto/data/origem/conversation_id` sem owner/tenant. Uma memória `origem=conversa` criada na conta A foi lida por B autorizada ao módulo. Negar o módulo bloqueou uma instância já obtida. Notificações filtram fonte/ACL; o estado `read` é compartilhado entre contas autorizadas. | **Aberto.** Dados empresariais compartilhados são parte do contrato monoempresa atual; isso não autoriza compartilhar automaticamente fatos de conversas pessoais. Não se inventou proprietário para dados antigos. Migração e filtros de listagem, busca lexical/vetorial, exportação, cache, correção e exclusão precisam do mesmo escopo. |
| Executor/política | `TaskSession.drain` já verificava modo quando existia checkpoint de autorização. `executar_ferramenta` revalidava módulo/fonte, porém não o modo e tinha `require_approval=False` como default. Chamada sintética fora do modo chegou ao callback; chamada sensível no fluxo local legado podia dispensar confirmação por omissão. | A barreira efetiva revalida os modos selecionados, inclusive união autorizada de agentes. Confirmação é exigida por padrão. Só os dois consumidores internos de aprovação já validada a dispensam explicitamente; controles de modo/fonte/conta continuam. Escritas legítimas e consultas têm regressões positivas. Auditoria completa de todos os canais permanece gate E1/E2/E6. |

### Rotação e revogação mobile

O endpoint de regeneração antes usava rotação por idade e podia manter um token
recente. Agora força um segredo novo, persiste antes de trocar o estado ativo e
invalida sessões/códigos pendentes do navegador e do companion daquele processo.
Se a persistência falha, os valores em memória são restaurados. A resposta de
rotação não devolve o novo bearer. Um novo QR usa um código de uso único.

Sessões de login das contas são independentes das sessões de dispositivo e não
são removidas pela rotação mobile. Não há prova de incidente/exfiltração em dados
reais. A rotação testada em fixtures não é evidência de revogação em todos os
processos/instalações existentes. A arquitetura ainda conserva compatibilidade
com bearer legado e um companion vinculado a uma conta; cadastro/listagem/revogação
individual durável de dispositivos continua pendente.

### Localização das evidências no código

Referências desta revisão (linhas podem mudar em incrementos posteriores):

| Controle ou lacuna | Arquivo e linha |
| --- | --- |
| Token ocultado na resposta | `core/web_api/settings_api.py:243` |
| Rotação administrativa | `core/web_api/settings_api.py:424` |
| Gate de pareamento | `core/web_api/mobile.py:16` |
| Revogação de sessão/código mobile | `core/mobile_access.py:320` |
| Revogação de sessões/códigos web | `core/web_api/auth.py:69` |
| Fallback default-allow ainda aberto | `core/resource_access.py:15` |
| Memórias sem owner/tenant na consulta | `core/memory.py:149` |
| Leitura de todas as memórias do módulo | `core/memory.py:240` e `core/memory.py:268` |
| ACL de fonte em notificações | `core/proactive_notifications.py:20` |
| Estado de leitura compartilhado | `core/proactive_notifications.py:181` |
| Revalidação na execução efetiva | `core/module_tool_access.py:213` |
| Confirmação por padrão | `ai/tools.py:2600` |
| Consumo confiável após validação | `ai/engine.py:457` e `ai/task_runtime.py:498` |

### Aprovações e funcionamento legítimo

`ai/engine.py` consome a aprovação de uso único, restaura o escopo, verifica modo,
proposta e validade antes de executar. `ai/task_runtime.py` valida o checkpoint,
permissões e aprovação humana ou automática restrita antes do efeito. Esses dois
consumidores passam `require_approval=False` explicitamente para não solicitar a
mesma confirmação outra vez. A API de ferramenta disponível ao LLM contém apenas
argumentos de negócio; o modelo não recebe esse parâmetro interno de execução.
Chamadas internas futuras devem usar o default seguro, nunca copiar a exceção sem
comprovar aprovação e autorização. Isso não cria isolamento de código arbitrário
rodando no próprio processo confiável.

## Validação

- Baseline: os nove primeiros casos de `tests/test_security_review_p0.py` tiveram
  **7 falhas e 2 aprovações** antes da correção; os mesmos nove passaram depois.
- Regressão inicial: **469 aprovados**, incluindo API, contas, mobile, memória,
  notificações, tarefas, módulos, retomada, políticas, configurações e offline.
- A confirmação segura por padrão recebeu 374 regressões intermediárias
  aprovadas. A rodada final consolidada teve **581 aprovados, zero falhas/erros**,
  incluindo os testes de atualização/ativação de LLMs e 16 novas regressões P0.
  Essas contagens se sobrepõem; não devem ser somadas. Uma rodada intermediária
  havia falhado no mock do teste de erro de persistência (atribuição de método em
  instância Pydantic); o mock foi corrigido na classe e a rodada inteira repetida.
  Ruff passou nos arquivos Python deste incremento. Não houve nova inferência GPU
  nem homologação física de navegador/celular nesta revisão.
- Provas sintéticas adicionais confirmam default-allow, compartilhamento de memória
  de conversa e estado de leitura comum; também confirmam bloqueio por revogação
  de módulo e filtragem de notificação por fonte. Não são uma simulação de tenants
  reais nem um teste de invasão completo.

Reprodução das observações de escopo, a partir da raiz do repositório:

```powershell
.\.venv\Scripts\python.exe -m scripts.audit_security_scopes --output .tmp/security-audit-20261023/observations_after.json
.\.venv\Scripts\python.exe -m pytest tests/test_security_review_p0.py -q
```

O script descreve o estado encontrado; campos de vulnerabilidade com valor `true`
são pendências confirmadas, não critérios de aprovação.

Evidências locais: `.tmp/security-audit-20261023/` contém snapshots privados,
JUnit e logs. O snapshot não deve ser distribuído: o repositório tinha trabalho
anterior não versionado. O pacote público do incremento deve conter somente patch,
relatório e dados sintéticos de teste, nunca preferências, credenciais ou bancos.

## Continuidade no plano existente

| Entrega | Responsabilidade existente | Critério para fechar |
| --- | --- | --- |
| Identidade/permissões | E1/E2, ML.9 | Default-deny para conta/módulo/ação ausentes; grants legados explícitos; administrador e desktop local mantêm operações autorizadas; revogação entre processos demonstrada. |
| Memória e notificações | E1/E5, ML.6/ML.9 | Contrato pessoal/empresa/tenant; migração sem atribuição presumida; duas contas, tenants distintos, serviço já aberto, busca/cache/exportação e mutações não retornam nem alteram conteúdo alheio. Leitura de notificações pessoal quando aplicável. |
| Ferramentas | E1/E2/E6, ML.9 | Todas as entradas e recuperações de chamadas passam pelo executor; zero efeito em modo/fonte/conta negados ou aprovação expirada/alterada/reutilizada; efeito legítimo ocorre uma única vez. |
| Dispositivos | E1/E2, ML.9 | Identidade/owner, expiração e revogação por dispositivo persistentes; segredo legado revogado; QR administrativo, reinício e processos distintos testados. |

O [plano de plataforma](PLANO_EVOLUCAO_CELSIUS_PLATFORM.md) promove o recorte de
segurança da matriz de escopos a P0. O [plano ML](PLANO_ML_INTELLIGENCE.md) registra
os mesmos gates em E1/E2/E5 e ML.6/ML.9, sem duplicar a linha de desenvolvimento.
Privacidade da memória começa antes do treinamento/personalização, mesmo que o
restante de ML.6 dependa de etapas posteriores.

Ordem de entrega: fechar os P0; tornar recuperação/memória/offline previsíveis;
habilitar inteligência híbrida somente com consentimento e escopos validados;
depois homologar escala, recuperação, observabilidade e operação multiempresa.
TTS offline, revogação de derivados documentais e ANN permanecem P1 a investigar:
esta revisão não refez esses benchmarks nem substituiu o índice exato.
