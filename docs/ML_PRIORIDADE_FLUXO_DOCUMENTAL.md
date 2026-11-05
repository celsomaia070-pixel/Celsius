# Prioridade atual — fluxo documental completo

**05/11/2026 — preparação paralela de ML.4.1 sem efeito:** a fase seguinte do plano foi iniciada com replay offline de decisão em modo sombra sobre 115 exemplos sintéticos já observados. A estratégia lexical atual propôs pelo menos uma ferramenta rotulada correta em 52/104 casos positivos (50%) e não propôs ferramentas nos 11 casos de negação. **160/160 testes dirigidos de intenção/recuperação passaram.** Ver [ML41_DECISAO_SOMBRA_REPLAY_20261105.md](ML41_DECISAO_SOMBRA_REPLAY_20261105.md). Nenhum gate documental foi aprovado por esses números; ML.3/V1–V4 seguem em avaliação humana independente. Não habilitar ML.4 no produto com esse ensaio.

**05/11/2026 — consistência entre leituras do pré-teste:** corrigida em `scripts/preflight_document_review_bundle.py` uma condição de corrida que permitia conferir o pacote contra uma versão do corpus e analisar reutilização literal em outra. Um teste alterou o corpus entre as duas leituras e reproduziu o defeito antes da correção; o SHA-256 das duas etapas agora deve coincidir, ou o pré-teste recusa o resultado. **65/65 testes dirigidos e 254/254 na regressão ampliada passaram (execuções sobrepostas)**, Ruff aprovado. Detalhes em [ML_CORRECAO_SNAPSHOT_PREFLIGHT_20261105.md](ML_CORRECAO_SNAPSHOT_PREFLIGHT_20261105.md). Sem alteração em produção, sem inferência ou aprovação independente.

**05/11/2026 — folha de revisão com publicação exclusiva:** reproduzida e corrigida em `scripts/prepare_document_review.py` a mesma condição de corrida de sobrescrita identificada nos recibos: publicação com `os.replace` substituída por `os.link` no mesmo diretório, após `fsync`, recusando arquivo concorrente e removendo temporários. **253/253 testes documentais passaram**, Ruff aprovado. Ver [ML_CORRECAO_FOLHA_REVISAO_ATOMICA_20261105.md](ML_CORRECAO_FOLHA_REVISAO_ATOMICA_20261105.md). O exportador avulso ainda exige `--blind-labels` para ocultar gabarito. Gate humano segue bloqueado; sem produção ou inferência.

**05/11/2026 — publicação não sobrescrevível dos recibos:** corrigida a condição de corrida de `scripts/document_review_receipt.py`, que poderia substituir arquivo criado por outro processo entre `exists` e `os.replace`. Um teste reproduziu a falha antes; publicação passou a usar criação atômica exclusiva por hard link, recusando sobrescritas e falhando fechada se o filesystem não suportar. Testes: **250/250 na regressão documental** e Ruff aprovado. Ver [ML_CORRECAO_PUBLICACAO_ATOMICA_RECIBO_20261105.md](ML_CORRECAO_PUBLICACAO_ATOMICA_RECIBO_20261105.md). Nenhuma inferência, aprovação humana ou ativação em produção.

**05/11/2026 — correção real de segurança no recebimento:** `scripts/document_review_receipt.py` agora sinaliza citações de outras contas e fontes revogadas, alteradas ou excluídas **também em pareceres negativos**; antes, só os positivos eram verificados. O defeito foi reproduzido por teste que falhou antes da correção; depois, **99/99 testes dirigidos e 246/246 na regressão ampliada passaram (execuções sobrepostas)**. Citação válida de mesma conta em parecer negativo não é bloqueada sem motivo. Ver [correção de parecer negativo](ML_CORRECAO_RECEBIMENTO_NEGATIVO_20261105.md). Sem inferência, sem congelamento, sem liberação; avaliação humana continua obrigatória.

**05/11/2026 — pré-teste automático de revisão externa:** o pacote cego passou a ter verificação byte a byte contra o corpus original, detectando também alterações acompanhadas por recálculo do manifesto. Novo `scripts/preflight_document_review_bundle.py` valida a cadeia com um a vinte corpora observados selecionados e sinaliza reuso literal entre perguntas, documentos e divisões. **91/91 testes dirigidos e 238/238 na regressão ampliada aprovados (execuções sobrepostas); Ruff aprovado.** Uma demonstração estática no Ateliê Aurora já observado confirmou integridade do pacote e ausência de reuso literal frente a dois corpora históricos selecionados, sem alterar o status de reprovação desse conjunto. Detalhes: [pré-teste de revisão](ML_GATE_PREFLIGHT_REVISAO_20261105.md). Não autentica autoria, não prova novidade semântica, não congela nem executa holdout; V1–V4 permanecem sem homologação.

**Continuação de 05/11/2026 — pacote para revisor externo:** ferramenta `scripts/prepare_document_review_bundle.py` agora gera em uma operação folha cega, formulário JSON vazio e manifesto SHA-256, todos vinculados ao mesmo corpus sintético ainda `draft`, sem incluir o gabarito e sem sobrescrever saída. Ver [gate do pacote de revisão](ML_GATE_PACOTE_REVISAO_20261105.md). Testes: **14/14 específicos**, **82/82 conjuntos** e **229/229 na regressão documental ampliada** (execuções sobrepostas), Ruff aprovado. Nenhum revisor externo ou corpus novo foi criado; **V1–V4 continuam sem homologação**.

**Continuação de 05/11/2026 — integridade da revisão:** acrescentado o verificador local e somente leitura da cadeia corpus → parecer → recibo, em `scripts/verify_document_review_chain.py`. Detecta recibos divergentes sem inferência, sem congelamento e sem autenticação de independência. Os testes dirigidos de revisão e corpus passaram **68/68**; a regressão documental ampliada, que também contém esses testes, passou **215/215**; Ruff aprovado. Ver [gate de integridade de parecer](ML_GATE_INTEGRIDADE_PARECER_20261105.md). O corpus novo e o julgamento por pessoa externa permanecem pendentes; **V1–V4 não homologadas**.

**Andamento adicional de 04/11/2026:** [validação do recebimento de pareceres humanos](ML_GATE_RECEBIMENTO_PARECER_20261104.md) implementada sem ativar modelo ou sistema de produção. São gerados formulários vazios vinculados ao hash do corpus; pareceres preenchidos devem conter todos os casos, fontes e justificativas; a ferramenta registra divergências e rejeita entradas incompletas. **61 testes passaram** nas suítes de revisão/validador. Um formulário de demonstração do Condomínio v1 já observado foi recusado por estar vazio; **não há novo parecer independente, congelamento ou aceite de qualidade.**

**Próximo gate preparado em 04/11/2026:** [folha com rótulos ocultos e procedimento de revisão externa](ML_GATE_REVISAO_CEGA_20261104.md). A regressão documental ampliada passou em 186 testes e o exportador de revisão em 41, em execuções distintas; nenhuma validação independente nem ensaio novo congelado ocorreu. O novo formato reduz exposição do gabarito, mas a revisão humana externa, a autoria realmente independente, o custo de produção e a autorização de uso permanecem pendentes.

**Atualização de 04/11/2026:** as anotações históricas abaixo foram superadas por novas execuções. O [Condomínio v1](ML_PROTOCOLO_CONDOMINIO_V1.md) foi reconfirmado e executado uma vez, com 13/13 resultados automáticos coerentes, porém sem independência comprovada. O [Ateliê Aurora v1](ML_REVISAO_ATELIER_AURORA_V1.md) também foi executado e reprovou qualidade e custo. Uma [correção de desenvolvimento para valores em graus Celsius](ML_CORRECAO_GRAUS_CELSIUS_DEV_20261104.md) passou em regressões dirigidas e em cinco casos de desenvolvimento, sem aprovação semântica ou empresarial. O próximo gate exige novo conjunto independente, revisão humana e execução única após congelamento. O observador no chat permanece desligado por padrão.

**Preparação posterior (04/11/2026):** novo candidato Ateliê Aurora v1, 18 documentos e 14 casos, preflight estrutural e do avaliador sem inferência concluídos. Falta revisão humana independente e execução única. Ver [protocolo pré-registrado](ML_PROTOCOLO_ATELIER_AURORA_V1.md). O candidato não está homologado, e não modifica a conclusão de reprovação do laboratório v2.

**Última retomada (04/11/2026):** o ensaio independente do laboratório v2 reprovou qualidade. Três falhas foram corrigidas em corpus de desenvolvimento separado, com 2/2 respostas completas, 2/2 abstenções e custo da composta acima de 2.000 ms. Ver [correção dirigida e recibos](ML_CORRECAO_LAB_DEV_20261104.md). O conjunto laboratório v2 permanece observado; **novo holdout independente** e chat real ainda estão pendentes. Os registros mais antigos abaixo preservam seu contexto histórico.

Para retomar com o OpenCode ou outro agente, consulte primeiro o
[handoff de 28/10/2026](HANDOFF_OPENCODE_ML_20261028.md), que identifica as
alterações locais, os testes e as pendências desta continuação.

Definida em 27/10/2026 como primeiro marco do plano ML Intelligence. O objetivo
é demonstrar uma experiência útil, local e verificável em um domínio pequeno:
**indexar → recuperar → citar → reconhecer ausência ou conflito → entregar**.
O trabalho aproveita os componentes existentes e mantém os controles P0.

Atualização de continuidade em 30/10: o candidato de patrimônio v3 foi revisado
pelo usuário e executado em ensaio exploratório, passando a ser observado. A
primeira execução teve uma resposta indevida a instrução maliciosa e uma recusa
indevida de pergunta composta. Ajustes experimentais reduziram essas falhas na
regressão do mesmo conjunto, mas essa reexecução não é teste independente nem
autoriza uso no chat. O histórico e os recibos estão no handoff; um novo conjunto
com revisão independente, critérios de aceite e validação ponta a ponta seguem
necessários.

## Ordem de execução

| Ordem | Entrega | Resultado esperado |
| --- | --- | --- |
| V0 | Inventário, baseline e organização do trabalho | Relação dos arquivos, dependências, alterações preexistentes e testes; preservar mudanças do usuário e separar pacotes revisáveis antes de versionar |
| V1 | Corpus e critérios de avaliação | Um domínio documental pequeno, fontes permitidas, perguntas e evidências revisadas, com teste separado e congelado |
| V2 | Caminho ponta a ponta | Ingestão, indexação, busca autorizada, resposta com citações e comportamento explícito quando não houver suporte ou houver conflito |
| V3 | Validação e custo | Casos normais e adversariais, revisão das respostas, medições por etapa e canal e regressões de segurança |
| V4 | Entrega controlada | Pacote revisável, resultados reproduzíveis, registro do CI e decisão sobre uso local limitado; ampliar escopo somente após os aceites |

V0 está em andamento: o inventário foi atualizado em 28/10/2026 com 2.467
caminhos únicos, classificação por grupo, mapa estático de dependências e
revisão inicial dos diffs; o checkpoint seletivo de 28/10/2026 (df2f2c3) foi publicado e a
validação independente segue pendente.
Consulte o [handoff de continuidade](ML_CONTINUIDADE_20261028.md). V1 tem um [rascunho de
reembolso e primeiro ensaio](ML_V0_V1_REEMBOLSO_RASCUNHO.md), sem revisão
independente; em 28/10/2026 foi preparado um candidato de holdout local em
`.tmp/ml329/holdout-candidate-20261028-v4.json` (11 documentos e 9 casos, dois
compostos e uma revogação). Posteriormente discutido com o usuário e executado,
é observado, sem revisão independente ou aceite; o v3 foi substituído antes de qualquer execução por reutilizar
um fato de calibração no teste, e os v1/v2 foram aposentados após a sondagem dev
reutilizar seus documentos e perguntas. Em 30/10/2026 foi preparado um candidato
novo no domínio de frota (`.tmp/ml329/holdout-candidate-frota-v1c.json`, 15
documentos e 14 casos, com revogação, alteração e exclusão declaradas), validado
só estruturalmente e ainda não executado; ele aguarda revisão independente e
congelamento. A v1b foi preservada, mas usava proprietários que o avaliador
rejeita; a v1c normaliza apenas os proprietários. O preflight
`.tmp/ml329/preflight-frota-v1c.json` valida corpus, hash e lifecycle sem carregar
o encoder. V2 tem um baseline extrativo medido, com
citações literais, abstenção, corpus adversarial, fidelidade de citação e ciclo
de vida de fonte cobertos por regressão; ainda sem integração ao chat e sem
aprovação de qualidade. V3 tem auditoria literal de suporte, revogação real antes
da resposta e corridas reais de alteração/exclusão após a recuperação. V4 está em
andamento: o custo por etapa foi medido no canal CLI, com orçamento aprovado de
2.000/100 ms para `cli_offline`/V1 e metadados de reprodutibilidade no checkpoint
local `9236d83`/`5aef6b5`; um ensaio de desenvolvimento separado mediu perguntas
compostas (custo aproximadamente aditivo por subconsulta, 2,0–2,3 s por caso com
duas subconsultas) sem adotar lote de codificação nem cache experimental. O CI
foi tentado e bloqueado externamente por faturamento do GitHub, e a decisão de
uso local continua pendente. Em 30/10, a lacuna de conflito literal foi coberta
por regressão e o corpus observado foi reexecutado com 2, 4 e 8 threads; três
execuções com 8 threads ficaram dentro do orçamento operacional. Sondas locais
posteriores, com geração contínua do LLM (teste de estresse), não observaram
starvation do event loop do Qt até 8 threads e a vazão do LLM 9B caiu cerca de
1,4% (38,71 para 38,18 tokens/s) durante a execução do avaliador, que ficou em
708,99/1.708,10 ms de mediana/máximo. No fallback CPU, a vazão caiu ~14,1%
(5,68 para 4,88 tokens/s) e dois casos excederam 2.000/100 ms (máximo
2.738,92 ms); com 6 threads o avaliador também falhou (máximo 3.095,14 ms). Um
probe separado mediu a VRAM do LLM na GPU: 5.444,16 MiB dedicados + 866,84 MiB
compartilhados (6.311,0 MiB simultâneos) e delta de 5.458,89 MiB no adaptador.
Ainda são execuções únicas, sem pintura real ou controle de carga; a VRAM foi
medida à parte, não no fluxo completo; o ajuste global de threads não foi
ativado no produto e a amostra não é aceite nem SLA. A leitura operacional é que
8 threads só é candidato com o LLM em GPU; no fallback CPU, 6 e 8 threads
estouraram o orçamento. As opções, a evidência e a recomendação estão em
`docs/ML_CUSTO_COMPOSTO_OPCOES.md`; nenhuma configuração foi alterada. O
diagnóstico das abstenções da regressão guiada está em
`docs/ML_DIAGNOSTICO_ABSTENCOES.md`; o motivo final conservador não deve ser
lido como causa única. Entailment semântico/NLI e revisão independente também
permanecem pendentes.

Atualização de 04/11/2026: a recusa indevida de `fleet-cal-01` foi reproduzida
em corpus de desenvolvimento separado (`biblioteca_conflito_escopo_dev_v1`) e
corrigida no detector literal de conflito; o frota v1c permanece observado e não
é teste independente. Foi preparado o candidato `condomínio v1` em
`.tmp/ml329/holdout-candidate-condominio-v1.json` (13 documentos, 13 casos, hash
canônico
`21f59a2e9b9c7d04286319bcca5c1c5800744c2da8b42f879c668f9abdb0abdf`), com
validação estrutural contra 15 corpora anteriores, preflight sem encoder e folha
de revisão. A revisão humana de 04/11/2026 julgou 12 casos adequados e deixou
`cond-test-09` inconclusivo; o caso foi redesenhado como respondível pela versão
vigente, com texto posterior à alteração, vigência e alcance explícitos, e
aguarda reconfirmação. O conjunto continua `draft` e não foi congelado ou
executado. O próximo gate é a reconfirmação do caso alterado, seguida de
congelamento e execução única. A correção do conflito é literal e não cobre
contradições semânticas gerais.

V1 deve usar um domínio administrativo pequeno,
usando documentos fictícios ou previamente autorizados. O domínio final e as
fontes devem ser registrados antes de avaliar. Dados reais não entram em treino,
exportação ou revisão externa sem a autorização e os controles correspondentes.

## Critérios de aceite do fluxo

Os indicadores abaixo são **critérios iniciais propostos**, a fechar antes de
rodar o teste independente. Nenhum resultado passado os aprova automaticamente.

1. **Autorização:** nenhuma entrega de fonte de outra conta, revogada ou sem
   permissão nos casos críticos. Validar novamente na fronteira de entrega e
   incluir revogação e alteração concorrente. A execução legítima continua
   disponível quando houver autorização.
2. **Citações:** cada afirmação factual avaliada deve apontar para uma passagem
   acessível que a sustente; revisar também a fidelidade do texto da resposta,
   pois encontrar ou copiar uma passagem não prova sua suficiência semântica.
3. **Ausência e conflito:** perguntas sem evidência não recebem resposta factual
   apresentada como comprovada. Diante de fontes incompatíveis, indicar a
   divergência ou pedir esclarecimento, sem escolher uma versão por semelhança.
4. **Qualidade:** no conjunto de teste congelado, medir separadamente recuperação,
   citações corretas, respostas sem suporte, identificação de ausência/conflito
   e recusas indevidas. Proposta inicial para recuperação: recall@3 de pelo menos
   90% das fontes rotuladas; apresentar denominadores e resultados por categoria.
   Falhas críticas de acesso ou respostas factuais sem suporte impedem o aceite
   do recorte, mesmo com média elevada.
5. **Custo:** medir carga fria e quente do encoder/modelo, busca, verificação,
   primeiro conteúdo e resposta completa, além de RAM e VRAM observadas. Definir
   limites por canal e cenário **antes** do teste; reportar tempo excedido e
   fallback. Percentis exigem amostras suficientes e não são SLA automático.
6. **Operação:** testar cancelamento, falha do verificador, fonte indisponível
   e modo offline. O fluxo deve retornar estado inteligível e não afirmar sucesso
   quando a evidência ou o processamento falhar.
7. **Reprodução:** registrar versão do código, configuração, hashes do conjunto,
   comandos, testes e limitações. A revisão de evidências não publica dados
   privados, tokens, bancos, backups ou pesos de modelos.

O corpus precisa conter perguntas respondíveis, sem resposta, de múltiplas
fontes, com conflito, fonte alterada ou revogada, outra conta e instruções
maliciosas no documento. Separar famílias semânticas entre calibração e teste,
impedir duplicatas e congelar o teste antes de ajustar o método. Revisão humana
independente deve avaliar rótulos e respostas; anotação declarada não prova
automaticamente independência nem correção.

## CI, versão e implementação

O inventário deve distinguir alterações deste trabalho de alterações anteriores
do usuário; dependências devem ser agrupadas antes de qualquer commit. Não usar
limpeza ou reset para preparar o pacote. Um checkpoint deve ser reproduzível e
revisável, com informações suficientes para restaurar o estado, sem incluir dados
privados. Publicação ou mudança de serviço segue o escopo autorizado da tarefa.

Executar testes dirigidos no código final e registrar uma regressão local em
ambiente isolado. CI hospedado nas versões suportadas e aceite ponta a ponta
continuam necessários para homologação empresarial; caso indisponíveis, registrar
a causa e manter o aceite correspondente aberto. Resultados de execuções
separadas não devem ser somados como se fossem uma suíte única aprovada.

Enquanto V1–V4 não tiverem resultado de aceite, **congelar novas frentes ML.3.36+**.
São permitidas correções necessárias de segurança, regressão, instrumentação e
implementação diretamente exigida pelo fluxo, sempre com escopo e teste claros.
O classificador de intenção e o cache experimental continuam sujeitos aos
gates já registrados; nenhuma previsão do modelo concede permissão.

Não se exige fechar toda a ML.2 para construir e avaliar este recorte com o
roteamento existente. As etapas ML.4–ML.11, integração com provedores externos,
multiempresa e treinamento permanecem no plano como trabalhos posteriores,
com suas próprias dependências e aceites. Um sucesso em V4 não os homologa.

## Ponto de partida conhecido

- Qwen3.5 9B está definido como principal; 4B e Gemma estão disponíveis.
- Seleção de trechos autorizados e revalidação têm regressões dirigidas; os
  componentes ML.3.33–3.35 seguem experimentais e fora do chat.
- A abstenção apenas por similaridade falhou em três de oito negativos de um
  piloto pequeno. Isso não é uma taxa geral, mas impede promover aquele corte.
- A regressão isolada foi concluída em execução única com 4.652 aprovados,
  seis ignorados e 59 desmarcados, sem falhas; 27 testes dos módulos omitidos
  e 173 de caminhos rápidos passaram em recortes separados. CI hospedado está
  bloqueado por faturamento do GitHub; testes reais e homologação física
  continuam pendentes.
- Quatro memórias legadas sem proprietário permanecem preservadas para revisão;
  não atribuir proprietários por inferência.

## Retomada

> Continue a revisão dos arquivos e dependências de V0 sem expor dados privados;
> o ponto de retomada está em `docs/ML_CONTINUIDADE_20261028.md`.
> O custo de perguntas compostas foi medido em corpus de desenvolvimento
> separado e o candidato local v4 (11 documentos e 9 casos, dois compostos e uma
> revogação) já foi discutido e executado, sendo observado. O candidato
> `condomínio v1` está preparado, validado e com preflight; a revisão humana
> julgou 12/13 casos e deixou `cond-test-09` inconclusivo. O caso foi redesenhado
> como respondível pela versão vigente e precisa de reconfirmação; atualize os
> rótulos e congele o conjunto antes do teste. A
> auditoria literal, a revogação real e as corridas de alteração/exclusão do V3
> já foram exercitadas; antes do chat, meça entailment
> se houver NLI local autorizado. Complete V4 mantendo identidade, permissão e
> revogação, o processamento local e os critérios de qualidade e custo. Preserve
> alterações anteriores.
