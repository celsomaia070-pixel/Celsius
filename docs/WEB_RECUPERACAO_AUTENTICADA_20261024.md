# P0.W19.3 — recuperação documental autenticada na web

Data: 24/10/2026. A recuperação continua **experimental e desativada por padrão**. O servidor comercial não foi reconfigurado nem reiniciado nesta etapa.

## Comportamento implementado

A biblioteca informa `recovery_enabled` apenas quando seu serviço foi criado com o opt-in anterior e a conta tem escrita em `knowledge`. No comportamento padrão, a capacidade é falsa e as duas rotas de recuperação retornam 404. Não foi criado parâmetro de configuração pública que habilite esse modo.

No laboratório habilitado, documentos de situação não confirmada oferecem **Revisar processamento**. O navegador consulta o checkpoint atual, pede confirmação e envia seus identificadores exatos. Recusar a confirmação não inicia trabalho. O resultado HTTP 202 anuncia a solicitação; somente o catálogo e o job posterior confirmam conclusão.

Contratos novos:

- `GET /api/v1/documents/{id}/recovery`: revisão pelo proprietário, com leitura e escrita atuais no módulo; não assume posse nem enfileira.
- `POST /api/v1/documents/{id}/recovery`: exige hashes/IDs válidos, booleano estrito de confirmação e o mesmo serviço de recuperação já existente. Identidade, ACL, origem, locks de SO, ledger e auditoria continuam revalidados pelo serviço.

Uma conta alheia não obtém o checkpoint; um leitor não revisa nem inicia recuperação. Tarefas ativas, checkpoints trocados e perda da permissão de escrita recusam despacho. Repetir a solicitação após concluir não repete a indexação. Operações síncronas ficam no threadpool do FastAPI, preservando disponibilidade HTTP durante inspeção lenta.

A interface limita a revisão a uma por vez, usa o helper JSON existente e impede continuação após troca de conta/logout. O limite de espera é 30 segundos; aborto de leitura do corpo não é interpretado como confirmação. Esse limite é de cliente: **não mata um job que o servidor já tenha aceitado**. O usuário deve atualizar a lista antes de repetir uma operação de resultado incerto.

## Validação

[Resultados e hashes](../output/platform_web_document_recovery_20261024/P0.W19.3_results.json), [patch isolado](../output/platform_web_document_recovery_20261024/P0.W19.3.patch), [ensaio reproduzível](../scripts/benchmark_web_document_recovery.py).

- Base atual: **86 testes Python e 102 JavaScript aprovados** antes deste incremento.
- Novas rotas: **12 casos falharam antes**, por ausência dos contratos; os **12 passaram depois**, incluindo autenticação, proprietário, confirmação estrita, revogação, modo desativado e concorrência HTTP.
- Regressão dirigida ampliada: **142 Python aprovados**, incluindo recuperação, crash, commit conjunto, posse, API, permissões e operação offline. Foram emitidos 7.848 avisos não auditados; isso não é uma aprovação de dependências.
- JavaScript: **112 aprovados**, dez a mais que a base, incluindo o helper HTTP real, troca de conta, cliques repetidos e corpos abortados. O primeiro replay Chrome encontrou falta de media type JSON no envio; foi corrigida usando a opção `json` do helper e acrescentado teste de integração. O replay rejeitado foi preservado.
- Chrome real: **19/19 verificações** tanto com encoder determinístico quanto com **Qwen3-Embedding-0.6B real**, offline, do cache local. O processo encerrado foi exclusivamente o filho fictício criado pelo ensaio. Usuários, arquivo e bancos são descartáveis.

| Medida do ensaio | Encoder determinístico | Qwen3 real, CPU com quatro threads |
| --- | ---: | ---: |
| Revisão/clique até observar HTTP 202 | 355,360 ms | 373,107 ms |
| Revisão/clique até catálogo Indexado | 828,968 ms | 4.507,163 ms |
| Vetores persistidos | 1 | 1 |
| Saúde HTTP da outra conta após o fluxo | 6,2 ms | 6,1 ms |

O tempo até 202 inclui a consulta de revisão e a confirmação automática do laboratório. Não mede latência humana nem só o POST. São amostras únicas, sem percentis ou SLA. O original permaneceu idêntico e todos os trechos persistidos passaram na validação de origem. O evento do job chegou ao proprietário e não à outra conta. O teste cobre um TXT curto, não ingestão de milhares de PDFs.

As capturas [antes](../output/platform_web_document_recovery_20261024/browser_real_encoder/review_before.png) e [depois](../output/platform_web_document_recovery_20261024/browser_real_encoder/indexed_after.png) foram inspecionadas. O ensaio de viewport **390 × 844** passou em **20/20 verificações**, incluindo fechamento do menu antes da interação; as capturas estáveis também foram inspecionadas. Os primeiros replays móveis e suas capturas durante a transição foram preservados, sem atribuir a eles aprovação visual.

## Gates ainda abertos

Não há ativação comercial nem homologação global W19/P0. O commit conjunto de vetores/ledger da W19.2 continua separado do catálogo e da auditoria externa. Escritores legados não participantes, migração operacional, arquivos em rede, falhas físicas de armazenamento e CI remoto continuam fora deste aceite. A falha nativa intermitente Qt em processo único também permanece pendente.

A regressão geral consolidada passou com **4.394 aprovados/3 ignorados/59 desmarcados**, cobertura combinada **78,97%**. [Resultado](../output/platform_full_20261024_final/results.json): união exata dos 4.397 selecionados, sem omissões ou duplicações, XMLs e saídas zero. A primeira execução encontrou dois testes incompatíveis com permissões v1; as correções de fixtures passaram em 44 casos. Apenas os dois grupos afetados foram repetidos. Seis grupos aprovados foram reaproveitados após provar que produção, fixtures compartilhadas e seus testes não mudaram; a proveniência está registrada por grupo. Essa consolidação não demonstra resolução do incidente Qt em processo único.

Reversão: verificar `git apply --reverse --check output/platform_web_document_recovery_20261024/P0.W19.3.patch` e retirar somente este incremento, preservando W19.2, acesso por conta e alterações anteriores. A verificação reversa passou, sem aplicar a reversão.
