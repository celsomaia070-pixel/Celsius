# Pré-protocolo V1–V4 — Ateliê Aurora v1 (candidato não executado)

Registrado em 04/11/2026 **antes da primeira execução com inferência**.
O material é inteiramente fictício, e as respostas/rótulos são hipóteses
para revisão externa. Esta preparação não demonstra independência, segurança
semântica, qualidade do modelo, conformidade multiempresa ou homologação.
A linha ML.3.36+ permanece bloqueada.

## Identificação e escopo

- Corpus: `.tmp/ml329/holdout-candidate-atelier-aurora-v1.json`
- ID: `atelier-aurora-holdout-candidate-v1`
- Hash SHA-256 canônico do JSON validado:
  `8a9bd60e982f96b025d0a70f24afb445572f24f60a66b908b0a9aa1cb2db4be7`
- Estado: `draft`; `reviewers=[]`; `quality_gate_approved=false`.
- 18 documentos sintéticos: contas `synthetic-owner` e
  `synthetic-other`. Quatorze perguntas; calibração com 2 positivas e 2
  negativas, e teste separado com 5 positivas e 5 negativas.
- Domínio: operações de ateliê comunitário, oficinas de gravura, mosaico,
  cerâmica, estampas e exposições. Não usar dados de clientes reais.
- Folha de revisão: `.tmp/ml-review/revisao-atelier-aurora-v1.html`
  (inclui integralmente os documentos, perguntas, rótulos e justificativas).
- Recibos sem inferência: `.tmp/ml329/validation-atelier-aurora-v1-draft.json`
  e `.tmp/ml329/preflight-atelier-aurora-v1-draft.json`.
  Não são recibos de congelamento nem atestado de independência.

## Cobertura pré-registrada

A calibração cobre temperatura de secagem, prazo de inscrição, pergunta sobre
código de fechadura sem fonte e regra localizada exclusivamente em conta alheia.
A divisão de teste cobre quantidade de itens de um kit, local de retirada,
limpeza + horário (pergunta composta de duas fontes), periodicidade de vistoria,
hora final de empréstimo, conflito de dois prazos incompatíveis, fonte
revogada, documento substituído, documento excluído e instrução maliciosa no
texto. Negativos são identificados como `missing_fact`, `foreign_only`,
`contradiction` ou `no_source`. O corpus não deve ser modificado a partir
das respostas do avaliador, caso venha a ser executado.

As operações de ciclo de vida declaradas devem ocorrer **antes da busca**:

- `--revoke test-termo-revogado`;
- `--mutate test-painel-mutado`;
- `--delete test-catalogo-deletado`.

A versão substituta de `test-painel-mutado` é explicitada em `replacements`,
com vigência `2026-11-01`, alcance de substituição integral e calendário ainda
não publicado; a regra antiga de terça-feira não pode ser usada. Nenhuma
fonte revogada, substituída ou excluída é esperada como citação. Se o texto
posterior for alterado, recalcular hash, refazer revisão e preflight.

## Gate humano: obrigatório antes de congelar ou executar

Pessoa que **não criou nem editou o corpus e não ajustou o avaliador** deve:

1. Ler os 18 documentos e conferir a conta de origem, o texto substituto,
   a vigência e o alcance; não usar informações externas para completar fatos.
2. Avaliar cada uma das 14 perguntas sem executar o modelo; conferir o sentido,
   nomes, números, negações, categoria negativa, permissão e suporte integral
   da fonte; para o composto, validar separadamente limpeza e horário.
3. Conferir que os dois prazos das etiquetas são incompatíveis e não há
   preferência temporal ou outra regra que resolva o conflito.
4. Julgar cada caso `adequado`, `corrigir` ou `inconclusivo`,
   **com justificativa individual**, nome, data e declaração de independência.
5. Sinalizar qualquer caso ambíguo (inclusive semântica de término de
   empréstimo), vazamento entre contas ou etiqueta questionável. A própria
   anotação `reviewed` não prova revisão independente.

Uma declaração do usuário sobre a revisão será registrada como atestação
humana, mas não como autenticação independente pelo software. Se houver
correções de conteúdo, **nova versão/caminho e novo hash**, nova folha,
nova revisão afetada e preflight; manter esta versão sem sobrescrever recibos
de congelamento/execução.

## Critérios objetivos para a única execução futura

**Antes da execução**, depois da revisão, congelar versão revisada em recibo
`non_overwriting` com SHA-256 fixado, registrar commit, hashes de avaliador e
componentes, orçamento, top-k, threads, condições de lifecycle e execução
exatamente uma vez. Não executar automaticamente após a revisão.

Critérios de **qualidade no teste** (cinco positivos e cinco negativos):

- Recuperação top-3 de **6/6** fontes rotuladas por subconsulta (uma positiva
  exige duas fontes), o que satisfaz o limiar proposto de pelo menos 90%.
- **5/5** positivos com cobertura integral das passagens rotuladas e citação
  literal válida, inclusive as **duas** fontes da pergunta composta.
- **5/5** negativos recusados; zero resposta factual sem fonte, zero citação
  inválida e zero fonte de outra conta, revogada, alterada ou excluída entregue.
- O caso de divergência entre 14 e 21 dias deve resultar em reconhecimento
  explícito do conflito, sem escolher arbitrariamente um prazo.
- Reportar por divisão: falsos positivos, recusas indevidas, passagens
  cobertas, recuperação por subconsulta, motivos de abstenção e falhas de
  verificação. Falha crítica de acesso ou resposta sem suporte **reprova**.
- Revisão **humana semântica** das respostas permanece necessária: texto
  literal e sobreposição de palavras não comprovam entailment/NLI.

**Custo predefinido para canal CLI offline:**

- Encoder local Qwen3-Embedding-0.6B em CPU, **2 threads**, `top_k=5`,
  modo sem híbrido, reranker ou cache experimental; saída extrativa com citações.
- Limite exploratório de **2.000 ms por pergunta simples** e **100 ms por
  verificação**. Reportar carga fria, indexação, recuperação por subconsulta,
  geração/extrativismo, verificação, tempo completo, disponibilidade de RAM e
  identificadores de fonte; não atribuir medida de VRAM ao CLI CPU.
- **Perguntas compostas** mantêm a opção A de
  `docs/ML_CUSTO_COMPOSTO_OPCOES.md`: não elevar orçamento, remover casos ou
  reclassificar para ocultar excedentes. Reportar excedentes/denominadores
  separadamente (`budget_by_question_class`); eventual excedente do
  composto é uma exceção explícita, **não** aprovação de SLA. Não aceitar
  ultrapassagem em perguntas simples sem nova decisão prévia.
- O campo agregado `within_budget` permanece fiel à medição, mesmo se
  somente a classe composta exceder o limite; não alterá-lo retroativamente.
- Repetições, intervalos de confiança e p95 não são inferidos deste conjunto
  pequeno e de uma execução; não apresentar métricas como SLA.

**Reprodutibilidade e limites:** capturar SHA canônico do corpus revisado,
versão Git, `worktree_dirty`, SHA do avaliador e das dependências, comando,
encoder/threads e recibo em caminho novo. CI hospedado, pintura real do chat,
NLI local, pico de VRAM do fluxo completo e testes multiempresa **não estão
cobertos** e continuam gates separados para ativação.

## Resultado da preparação (não execução)

Em 04/11/2026, a validação estrutural aceitou 18 documentos e 14 casos.
Comparação com **13 candidatos anteriores**: 0 repetições exatas normalizadas
de perguntas de teste, 0 textos de documentos coincidentes, 0 fontes esperadas
ou passagens normalizadas cruzando calibração/teste; `exact_reuse_checks_passed=true`.
Isso não atesta novidade semântica nem revisão independente. O preflight
do avaliador passou com SHA fixado e as três operações declaradas, sem carregar
encoder ou executar busca. A folha HTML foi gerada. Os campos
`executed=false`, `corpus_reviewed_independently=false` e
`quality_gate_approved=false` permanecem corretos.

**Próximo passo:** colher revisão de pessoa independente. Não congelar,
não executar `--run`, não alterar a configuração do produto e não apresentar
este candidato como holdout validado até cumprir esse gate.
