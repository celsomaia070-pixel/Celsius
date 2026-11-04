# Prioridade atual — fluxo documental completo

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
