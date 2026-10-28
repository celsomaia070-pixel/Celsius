# Continuidade — 27/10/2026

Prioridade comercial: Celsius Web. Homologação executada; **liberação comercial não aprovada**. Ver [dossiê atual](HOMOLOGACAO_COMERCIAL_WEB_20261027.md) e `output/homologacao_web_20261027/verdict_final.json`.

W19.5 incorporado: revisão e confirmação autenticadas da conclusão já indexada, sem nova análise, com fonte/índice/catálogo preservados. Opt-in continua desligado por padrão. 46 testes dirigidos; 129 JS; Chrome desktop 18/18 e viewport móvel com encoder real 19/19. Memória/notificações v1 e dispositivos v1 anteriores foram preservados; não voltar a tratá-los como inexistentes.

Regressão geral final: **4629 passaram/6 ignorados/59 desmarcados; cobertura 79,24%**, oito grupos novos, escopo exato e hashes verificados. 66 dirigidos de memória/avaliador e sete de concorrência aprovados, com sobreposição. Rodada inicial com quatro falhas preservada, corrigida e integralmente repetida. Incidente nativo Qt em processo único não resolvido; slow/integration/CI globais não aprovados por estes números.

Ensaio real: Qwen3.5 9B, 5/5 casos curtos, estoque 133 após 120+20−7; PDF curto factual. Cancelamento efetivo 10.233s reprovou a meta proposta. Backup/restauração SQLite de componente aprovado, sem restaurar instalação real.

Segurança: auditoria instalada afetou 19 pacotes. Candidata em ambiente independente aplicou atualizações e alinhou a família OpenTelemetry; 118 regressões e Chrome 16/16 passaram, pip check aprovado. Auditoria final da candidata ainda aponta diskcache/js2py sem versão corrigida no catálogo consultado. Não confundir candidata com instalação atual nem com instalação limpa.

Continuação de empacotamento: lock atual da distribuição auditado separadamente, com seis pacotes afetados; js2py não está nele. Novos manifestos e lock foram gerados na cópia isolada, com pisos de segurança revistos. A auditoria dessa candidata mantém apenas diskcache. Patch revisável em `package_candidate/candidate_manifests.patch`; não aplicado nem aprovado como distribuição.
Pillow 13 exige Python ≥3.11: compatibilizar o perfil comercial e a matriz do projeto (atualmente ≥3.10) antes de aplicar a candidata. Os ensaios desta máquina são Python 3.14.4.

Próximo trabalho: pacote/runtime web mínimo, decisão verificável sobre essas duas dependências e atualização compatível de manifestos/lock; depois preparação fria/cancelamento e instalação/recuperação integral. Não ativar cache/classificador ou pipeline experimental por estes resultados. Manter os gates ML de qualidade e corpus independente anteriores.

Patches e snapshots em `output/homologacao_web_20261027`. Sem reset/clean, commit, exposição externa, migração de dados reais, mudança de modelo ou upgrade da `.venv` instalada. O ambiente `.tmp/homologacao_security_overlay_20261027` é somente candidato de laboratório.
