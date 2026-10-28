# Prioridade atual — fluxo documental completo

Definida em 27/10/2026 como primeiro marco do plano ML Intelligence. O objetivo
é demonstrar uma experiência útil, local e verificável em um domínio pequeno:
**indexar → recuperar → citar → reconhecer ausência ou conflito → entregar**.
O trabalho aproveita os componentes existentes e mantém os controles P0.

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
independente. V2 tem um baseline extrativo medido, com citações literais,
abstenção, corpus adversarial, fidelidade de citação e ciclo de vida de fonte
cobertos por regressão; ainda sem integração ao chat e sem aprovação de
qualidade. V3 tem auditoria literal de suporte, revogação real antes da
resposta e corridas reais de alteração/exclusão após a recuperação. V4 está em
andamento: o custo por etapa foi medido no canal CLI, com orçamento aprovado de
2.000/100 ms para `cli_offline`/V1 e metadados de reprodutibilidade no checkpoint
local `9236d83`/`5aef6b5`; o CI foi tentado e bloqueado externamente por
faturamento do GitHub, e a decisão de uso local continua pendente. Entailment
semântico/NLI e revisão independente também permanecem pendentes.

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
> Revise o corpus V1 e prepare um teste independente. A auditoria literal, a
> revogação real e as corridas de alteração/exclusão do V3 já foram exercitadas;
> antes do chat, obtenha revisão humana e meça entailment se houver NLI local
> autorizado. Complete V4 mantendo identidade, permissão e revogação, o
> processamento local e os critérios de qualidade e custo. Preserve alterações
> anteriores.
