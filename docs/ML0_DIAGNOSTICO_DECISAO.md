# Celsius ML.0 — diagnóstico da decisão local

13/10/2026. Base `45d8cb538031d186461cf4b8a23c161cd0a190f4`.
**Estado: diagnóstico local validado; ML.0.3/ML.0.4 ainda parciais.**

## Proteção e método

Inventário e hashes dos arquivos anteriores registrados em
`.tmp/enterprise-plan/ML0-20261013/before.json`. Nenhum banco, conversa, documento,
pareamento, configuração normal ou arquivo de modelo foi alterado. Os rascunhos
E7.7/E8.1 e os scripts pessoais anteriores foram preservados.

O novo `scripts/benchmark_ml0_decision.py` exige `--run`, usa configuração
isolada, exemplos sintéticos do Golden Set, encoder já instalado e bloqueia
`socket.connect`/`connect_ex`. Não chama ferramentas nem LLM. Resultados são
gravados atomicamente somente em `.tmp/ml0-decision`, sem sobrescrever arquivo
anterior. Relatórios contêm IDs/medidas, não perguntas ou documentos. Timeout e
cancelamento cooperativos não podem ser tratados como sucesso ou falta de modelo.

O ensaio inicial ocorreu durante trabalho de desenvolvimento, parcialmente junto
da suíte de testes. Seus tempos são **exploratórios sob carga**, não um SLA da
instalação normal. O catálogo e o encoder foram carregados pela primeira vez neste
processo; a segunda passagem reutiliza vetores estáticos em RAM. Não é comparação
antes/depois de uma otimização: lexical e híbrido usam o mesmo código atual.

## Inventário local

- Ryzen 5 5500, 6 núcleos/12 threads; RX 7600, driver `32.0.31041.1004`.
- Dois módulos de RAM de 16 GiB, velocidade informada 3200, SMBIOS tipo 26.
  Memória física utilizável informada pelo Windows: 34.218.614.784 bytes.
- Windows 11 Pro `10.0.26200`; unidade E: 1.000.186.310.656 bytes,
  aproximadamente 479.791.267.840 bytes livres no momento da consulta.
- Python 3.14.4; PySide6 6.11.2; torch 2.14.0; sentence-transformers 5.7.0;
  llama-cpp-python 0.3.35; scikit-learn 1.9.1 já disponível. Nada instalado nesta etapa.
- Seis GGUF de linguagem/visão e um projetor multimodal presentes em `resources`.
  Existência de arquivos não comprova que todos funcionem ou estejam carregados.
- Encoder usado: `qwen3-embedding-0.6b`, resolvido para
  `Qwen/Qwen3-Embedding-0.6B`, **CPU**. Não mede o backend do LLM normal.
- VRAM livre/pico e atividade GPU do LLM não medidos nesta rodada.

## Resultados do encoder real

Relatório local: `.tmp/ml0-decision/baseline-20261013.json`.
115 pedidos sintéticos, 104 com expectativa de ferramenta, 19 com modo rotulado,
11 perguntas sem ferramenta. A qualidade usa os 115 casos únicos; repetir não
aumenta diversidade. Híbrido: duas passagens, 230 observações de tempo.

| Indicador | Palavras-chave | Híbrido com encoder real |
| --- | ---: | ---: |
| Ao menos uma ferramenta capaz oferecida | 52/104 (50,00%) | 89/104 (85,58%) |
| Ferramenta capaz na primeira posição | 42,31% | 32,69% |
| Ferramenta capaz entre as três primeiras | 48,08% | 51,92% |
| Precisão das ferramentas oferecidas | 57,80% | 25,60% |
| Pedidos operacionais sem ferramenta | 39/104 (37,50%) | 4/104 (3,85%) |
| Modo correto | 17/19 (89,47%) | 18/19 (94,74%) |
| Paráfrases com ferramenta capaz | 4/15 | 12/15 |
| Perguntas gerais sem ferramenta | 10/11 | 11/11 |
| Média de ferramentas por pedido operacional | 1,05 | 4,77 |

Acerto de capacidade não mede execução, conclusão da tarefa ou qualidade do texto.
Os percentuais históricos do plano não são usados como baseline atual.
O Golden Set avalia seleção de candidatos, sem um turno de acesso privado vinculado.
Ele não testa nem concede autorização: o fluxo real exige “acesse <módulo>” e passa
pelas políticas existentes. Regressões de acesso/duas identidades são executadas
separadamente. Uma proposta de ferramenta não comprova que ela possa ser executada.

- Carregar encoder: **26.079,344 ms**, incluindo importação/preparação.
- Primeira decisão híbrida: **109.749,581 ms**; seleção de ferramentas representa
  109.734,468 ms. O custo inclui preparação inicial dos vetores e consulta;
  esta amostra ainda não separa essas duas partes internamente.
- Após o primeiro pedido: 229 observações, p50 **1.405,414 ms**, p95 **2.822,062 ms**.
  Inclui consultas gerais e operacionais; não é um p95 exclusivo do encoder.
- Planejamento rápido: 400 observações/4 frases, 400 encaminhamentos corretos,
  p50 0,012 ms, p95 0,017 ms. Mede somente plano/modo, sem resposta, fila ou canal.
  Inclui “quem é voce?”, “olá me diga as suas capacidades”, acentos e `TAREFA:`.

## Causas confirmadas e correções

1. O encoder funciona neste computador; sua ausência no CI não demonstra falha
   permanente da instalação local. O híbrido melhora cobertura, mas oferece
   candidatos menos precisos. A lista final segue ordem do registro e perde a
   ordem de similaridade; revisar ranking exige ensaio antes de ativação.
2. A preparação fria da seleção é cara. `core.app_context` já tem pré-carregamento,
   condicionado a `features.multi_agent`; não adicionamos outro aquecimento.
   Medir catálogo separadamente, orçamento de CPU e cache persistente seguro em ML.1/ML.3.
3. `tools/lock_requirements.py` usava hash dos bytes crus. CRLF do checkout Windows
   causava falso “desatualizado”: hash cru divergente, hash com LF igual ao existente.
   Corrigido para normalizar quebras de linha; mudanças reais continuam rejeitadas.
4. O teste real do Golden Set recarregava `core.settings`, substituindo classes
   referenciadas por outros testes e reabrindo configurações. Removidas recargas;
   avaliação real usa configuração temporária e bloqueio de rede. A verificação
   de metadados reutiliza a mesma avaliação, evitando outra passagem inteira.
5. O [CI histórico citado](https://github.com/celsomaia070-pixel/Celsius/actions/runs/38290844913)
   foi confirmado pela API: SHA `808f49fd99455d26dbee98c2d7a23512deab3aed`.
   Jobs Linux falharam ao instalar dependências por falta de espaço. Windows 3.14
   executou testes sem encoder e falhou nos seis testes citados e em feature flags.
   É um commit anterior, não o resultado desta árvore.

Instrumentação acrescentada aos componentes existentes: fases `embedding_load`,
`embedding_query`, `tool_catalog_embedding` e `mode_catalog_embedding`, sem conteúdo.
Carga fria só é registrada quando o encoder é criado; acerto no cache não vira nova
carga. Consulta reutilizada no mesmo turno continua sem segunda chamada ao encoder.
Os tempos das fases são inclusivos e não devem ser somados com seleção/lock como se
fossem etapas exclusivas. A instrumentação não muda parâmetros, ranking ou permissões.
O medidor também separa chamadas estáticas/consulta, amostra RSS a cada 100 ms e registra
hashes dos componentes; esses campos foram acrescentados após a baseline inicial e
aguardam a próxima medição real serial, sem inventar valores retroativos.

Preparada correção de CI: PyTorch CPU antes das dependências nos quatro jobs de
runtime, sem duplicação do cache de wheels; suíte hospedada exclui apenas
`real_model`. Mantém testes lentos normais, UI/documentos, smoke nativo e segurança.
Avaliação real permanece separada e não é declarada aprovada por sua exclusão no CI.
Instalação CPU segue a [orientação oficial PyTorch](https://pytorch.org/get-started/locally/).
Nenhum pacote ou backend da máquina do usuário foi trocado.

## Verificações e retomada

- 465 testes selecionados passaram; 10 avaliações reais excluídas **nessa execução**.
- 10 testes do contrato de medição/manifesto passaram, incluindo isolamento,
  rede bloqueada, ausência de conteúdo privado, caminhos rápidos sem recursos
  pesados, erro de encoder, timeout/cancelamento, paths e proteção de relatórios.
  A instrumentação de chamadas estáticas/consulta e RSS também foi testada com
  um encoder simulado; o relatório real inicial não contém essas novas medidas.
- 17 testes do Golden Set/configuração passaram em processo separado, **com encoder
  real**, em 592,90 s. Os seis testes semânticos citados no plano foram executados;
  não foram simulados, ignorados nem tiveram seus pisos reduzidos.
- 160 testes relevantes passaram após acrescentar as fases, verificando que carga
  quente não é contada como fria, consulta por turno continua compartilhada, conteúdo
  privado não entra nas medidas e locks/cancelamento/cache continuam funcionando.
- Suíte ampliada: 3.489 passaram, 3 falharam, 3 ignorados e 10 avaliações reais
  excluídas, em 742,74 s. Duas falhas envolveram barreiras de teste de 3 s durante
  carga concorrente; a terceira usava um “arquivo externo” dentro do próprio
  projeto por causa do `--basetemp`. Os três casos passaram em nova execução sem
  encoder concorrente e com temporários normais fora do projeto (7,49 s).
  Isso não transforma retroativamente a primeira execução em uma suíte verde;
  a repetição serial ficou registrada separadamente.
- Reexecução serial, sem encoder concorrente e com temporários normais:
  **3.493 passaram, 3 ignorados, 10 reais excluídos**, em 462,04 s, sem falhas.
  Uma nova regressão do contrato de encoding, adicionada após a coleta, passou
  na execução direcionada de 10 testes. As fases foram validadas pelos 160 testes
  direcionados posteriores; o encoder real permanece evidência anterior às fases.
- No sandbox, a criação do socket interno do loop asyncio Windows ficou em
  `socketpair/accept`, antes da requisição HTTP. A execução ampliada precisou
  do ambiente que permite esse socket local. Não houve alteração do servidor real.
- Lint do código versionado e dos novos arquivos passou. Lint da pasta inteira
  encontra 104 problemas nos rascunhos pessoais preexistentes; eles não foram editados.
- Manifestos sincronizados; validação do lock passou depois da correção CRLF,
  sem regenerar lock nem resolver/instalar dependências.
- YAML do CI analisado localmente; nova execução GitHub/matriz ainda pendente.

Primeiro fechamento pendente: medir RAM/normalização/catalogação separados,
LLM/primeiro conteúdo em cenário controlado e validar CI nas versões suportadas.
ML.0 permanece em validação; ML.1 começa pelos contratos de disponibilidade e pelo
custo do catálogo frio, sem treinar classificador ou trocar modelos antes das medições.

Reprodução (processos separados; não executar encoder junto da suíte):

```powershell
python -m pytest -q -m "not real_model and not slow and not integration"
python -m pytest tests/test_golden_set.py tests/test_settings.py::TestSettingsMain::test_get_feature_flags -q
python scripts/benchmark_ml0_decision.py --run --output .tmp/ml0-decision/novo-ensaio.json --repetitions 2
python tools/sync_requirements.py --check
python tools/lock_requirements.py --check
```

Usar temporários fora da raiz do projeto em testes que verificam arquivos externos.
O medidor completo pode levar minutos em CPU; seu limite cooperativo é 900 s.
Ao parar: nenhum processo de ensaio desta rodada foi deixado em execução.
Não houve commit/push; validar publicação seletiva sem incorporar os rascunhos alheios.

## Continuação ML.0.3 / primeiro recorte ML.1 — 13/10/2026

Ensaio serial `phase-baseline-20261013.json`, sem pytest/LLM concorrente:
encoder frio 21,10 s; primeira decisão 69,58 s, com 68,92 s no catálogo de
ferramentas. As 82 consultas ao encoder tiveram mediana 694,65 ms/p95 884,63 ms;
após o primeiro turno, a decisão teve p50 668,23 ms/p95 921,75 ms em 114 casos.
RSS do processo chegou a 1,99 GB decimais amostrados, com 6 threads PyTorch em
12 CPUs lógicas. Esses números medem decisão, não a resposta completa do Celsius.
Qualidade permaneceu 89/104 capacidades, 18/19 modos, 12/15 paráfrases e nenhum
candidato em 11 perguntas gerais. O catálogo estático é um gargalo confirmado.

Implementado recorte de cache em `core/static_embedding_cache.py`, integrado aos
catálogos existentes de ferramentas/modos, sem novos modelos nem alteração dos
limiares. Guarda somente hashes das descrições públicas e vetores, nunca perguntas,
conversas, documentos ou registros de negócio. A identidade depende da revisão
carregada, configuração, módulos conhecidos, dimensão, prompts, device/dtype e
versões das bibliotecas. Modelo desconhecido continua calculando normalmente.
Arquivo inválido, grande, sem integridade ou fora da raiz permitida vira cache miss;
pasta sem escrita não impede consulta. JSON limitado, sem pickle; escrita atômica.
Subset/ordem são preservados, as regras “acesse”/ACL continuam sendo aplicadas antes
de propor ferramentas. O checksum detecta corrupção, não autentica contra alguém
que já possa alterar os arquivos locais do próprio aplicativo.

Cancelamento é verificado antes/depois das etapas; nenhum vetor parcial é persistido
se a codificação for cancelada. Cache não representa tarefa concluída. Concorrência
entre processos pode perder acertos reutilizáveis, resultando em recomputação;
não altera registros de negócio. Cache antigo de outra revisão não é reutilizado
e não é removido automaticamente nesta etapa. O encoder ainda precisa ser carregado;
a primeira geração desse cache ainda tem o custo estático original.

Os primeiros testes reais identificaram incompatibilidade com a reorganização dos
módulos em sentence-transformers 5.7.0: cache conservador foi ignorado, preservando
o comportamento anterior. A lista de tipos conhecidos foi ajustada a partir do
código instalado; API antiga/nova de dimensão são cobertas separadamente. Não houve
troca de dependências. A segunda versão identificou o encoder corretamente e
gerou dois arquivos estáticos (1.233.454 bytes somados), no ambiente sintético.

### Reuso entre processos — resultados reais

Comparação `catalog-seed-v2-20261013.json` versus `catalog-warm-20261013.json`,
115 pedidos sintéticos por execução, sem LLM/pytest concorrente:

| Medida | Primeira construção | Novo processo com cache |
| --- | --- | --- |
| Carga do encoder | 20,95 s | 20,80 s |
| Primeira decisão, após carregar encoder | 67.526 ms | 846 ms |
| Fase do catálogo no primeiro pedido (inclusiva) | 66.804 ms | 50,8 ms |
| Chamadas estáticas ao encoder | 13 | 0 |
| Consultas ao encoder | 82 | 82 |
| Query p50 / p95 | 688,7 / 860,5 ms | 820,2 / 1.024,8 ms |
| Tempo observado do ensaio | 214,72 s | 95,33 s |
| CPU do processo (user + system, soma dos núcleos) | 1.146,28 s | 430,59 s |
| RSS máximo amostrado, GB decimais | 1,99 | 1,83 |

As decisões (intenção, candidatos e ordem, acertos, modo) foram idênticas em
**todos os 115 casos**, além dos indicadores agregados. A redução da primeira
decisão foi 98,75% neste caso, condicionado ao cache já gerado. Não é redução de
98,75% da resposta completa, do carregamento do modelo ou de todas as perguntas.
O tempo individual de query **não melhorou**; o p95 observado foi maior no segundo
ensaio. Reuso elimina a codificação estática e evita trabalho de CPU repetido;
não acelera o forward do encoder. Não há p99 nem SLA inferido destas amostras.
O contador de CPU é cumulativo entre núcleos e pode exceder o tempo de relógio;
não representa percentagem de CPU do sistema nem consumo elétrico.

### Inferência GGUF instalada — ensaio separado

Reutilizado `benchmark_e76_inference.py`, em configuração temporária, rede
bloqueada, Qwen3-8B-Q4_K_M instalado, n_ctx=2048, n_batch=128, 6 threads,
max_tokens=32, seed=42, temperatura=0; aquecimento de fundo desativado só no
ensaio. Uma primeira medição CPU coincidiu parcialmente com o fim das regressões
dirigidas; foi preservada separadamente e não usada na comparação serial abaixo.

| Medida | CPU serial | GPU Vulkan serial |
| --- | --- | --- |
| Carga do modelo/integridade | 4,20 s | 6,61 s |
| Primeiro conteúdo, primeiro pedido após carga | 3.140 ms | 3.250 ms |
| Duração completa, primeiro pedido | 5.888 ms | 3.712 ms |
| Primeiro conteúdo, duas repetições com prefixo em cache | 152 / 162 ms | 22,6 / 22,4 ms |
| Duração completa, mesmas repetições | 2.935 / 2.920 ms | 417 / 416 ms |
| Geração nativa nas três amostras, tokens/s | 6,58 / 6,51 / 6,54 | 39,97 / 47,01 / 47,20 |
| Tokens de geração nativa por amostra | 18 / 19 / 19 | 18 / 19 / 19 |
| RSS máximo amostrado, GB decimais | 5,36 | 5,48 |

GPU aceitou n_gpu_layers=-1, backend disponível, sem fallback reportado para CPU.
Camadas realmente alocadas e pico de VRAM continuam indisponíveis neste binding;
RSS não é VRAM. Os 48 tokens de prompt da primeira amostra caem para 1 nas
repetições; esses tempos rápidos de prefixo repetido **não são desempenho de
perguntas novas**. Só três amostras por perfil: não usar o “p95” do script como
estimativa populacional. Saídas não foram guardadas nem tiveram qualidade avaliada.
O primeiro conteúdo acima de 3 s mantém a meta exploratória de 2 s em aberto.

25 testes novos do cache e 587 regressões dirigidas passaram, abrangendo acesso
explícito, offline, cancelamento/timeout, corrupção e APIs antiga/nova. Um caso
de inteiro enorme no cache revelou OverflowError; foi corrigido com limites por
dtype e confirmado na regressão. Suíte ampliada serial concluída no estado de
13/10/2026: **3.519 aprovados, 3 ignorados, 10 avaliações reais excluídas**, em
434,12 s, sem falhas/erros. Resultado recuperado do XML em 14/10/2026; não
representa teste dos commits posteriores ML.3.19/piloto Web.
Nenhuma configuração da instalação normal
foi alterada e nenhum serviço foi reiniciado. Reuso na instalação normal ocorre
após carregar este código e construir o cache inicial; não se declarou ativação.


## ML.0.4 — contrato local do CI e retomada da ML.1 (13/10/2026)

Continuação após os benchmarks do Codex, mantendo suas mudanças não commitadas
e os rascunhos E7.7/E8.1 anteriores. Nenhum processo do aplicativo (PID
7952, `python -u main.py`) foi encerrado; não houve instalação
de dependências nem modificação de dados empresariais.

**Correção do disparo:** o GitHub Actions existente aceitava push somente
em `main` e `dev`. A branch de desenvolvimento
`agent/consolida-web-seguranca` foi incluída, com cancelamento de
execuções antigas na mesma revisão de branch e timeout de 60 min
para o job de testes. Preservadas as modificações do Codex:
`PIP_NO_CACHE_DIR=1`, wheels CPU de PyTorch antes da resolução de
requirements nos jobs de runtime, e exclusão **somente** do marcador
`real_model` nos testes hospedados (que não têm cache de pesos).
Jobs de segurança, interface e cobertura não foram descartados.

Novo `tools/check_ml04_ci.py` analisa YAML e exige os 6 cenários
Linux/Windows com Python 3.10, 3.12 e 3.14, instalação CPU antes de
requirements, lint, tipagem, segurança, smoke nativo, cobertura com
limiar, workflow_dispatch e push na branch. Novo
`tests/test_ml04_ci_contract.py` prova que remoção de cada gate
crítico reprova a validação: **9/9 testes aprovados**. O cheque
estático mostrou 6 jobs e 6 combinações da matriz; isso **não**
significa GitHub Actions executado com sucesso.

**Regressão dirigida atual:** 163 testes aprovados; 10 com
marcador `real_model` propositalmente deselegíveis nesse comando.
O Codex confirmou separadamente 17 testes reais e a suíte serial
com 3.493 aprovados/3 ignorados, mantidos como evidência anterior.
Ruff lint/formato dos arquivos de ML alterados passou.
Manifests e lock com normalização CRLF validados.

**Bloqueio de tipagem:** o comando real do job
`python -m mypy core/ workers/ ai/ --ignore-missing-imports
--no-error-summary` retornou 1 com **66 mensagens de erro**
localmente, sem supressão de categorias. Abrange `ai/react.py`,
`core/whatsapp.py`, `core/llama_cpp.py`,
`core/chat_service.py`, `workers/page_query.py`,
`core/module_access_context.py`, entre outros.
Registro de diagnóstico sem dados privados em
`.tmp/ml04-ci/mypy-local.txt`. Não se declarou CI verde
e os erros não foram silenciados.

**Próximo gate:** execução GitHub da branch com o commit publicado,
análise de falhas de instalação de dependências/Type Check
por ambiente, e correção incremental sem relaxar os contratos.
No plano ML.1, o cache de descrições estáticas funciona offline
quando existe cache validado, mas encoder ainda leva ~21 s para
carregar; não treinar classificador/acionar serviços antes de
homologar.


## ML.0.4 — estabilização da tipagem, smoke e matriz CI (13/10/2026)

Continuação após o commit do cache `0199742` e as revisões remotas
`a8b4b39` e `5b126cc`. A branch local foi atualizada
exclusivamente por *fast-forward* depois de preservar, em um stash e
um patch sob `.tmp/ml04-ci`, a edição preexistente do CI.
Os rascunhos E7.7/E8.1 e scripts pessoais continuam fora do commit,
e o aplicativo Celsius que estava executando não foi encerrado.

**Tipagem:** revisão conservadora em `core/`, `ai/` e `workers/`
reduziu **62 erros restantes a 0**, com o comando original, sem
`--disable-error-code` e sem excluir diretórios:

```powershell
.\.venv\Scripts\python.exe -m mypy core/ workers/ ai/ --ignore-missing-imports --no-error-summary
```

Os ajustes estabelecem as anotações de filas/retornos e conexões
SQLite concretas, verificam estado nulo antes de operações que
exigem autorização, preservam o snapshot WAL, evitam confundir
as variáveis de template/pesquisa e impedem a reutilização acidental
de nomes de resultados. Os acessos sem contexto requerido passam
a falhar explicitamente; **nenhuma permissão foi concedida**.
Uma regressão no preenchimento de documento foi detectada na
primeira suíte, reproduzida isoladamente, corrigida (referências
`template_arguments` e `allowed_template_tools`) e revalidada.

**Native Smoke:** o caso `llama.lifecycle` foi ajustado para
reutilizar apenas modelo com o mesmo pedido de configuração,
e para aceitar inicialização diretamente em CPU em runners sem
offload Vulkan; continua exigindo a tentativa GPU→CPU quando
o backend informa suporte a GPU. Na máquina Windows:
**19 testes aprovados, 1 ignorado, 0 falhas**, sem carregar
modelo GGUF real.

**Compatibilidade Linux/Python 3.10:**
- `datetime.UTC` (introduzido em Python 3.11) substituído por
  `timezone.utc` em documentos e simulação de retenção;
- verificações reais de `icacls` continuam no Windows e
  só esses dois testes de ACL são ignorados no Linux;
- no Linux a verificação de allowlist da sandbox carrega os
  executores multiplataforma sem importar `ctypes.WinDLL`,
  mas o módulo específico Windows continua validado no runner
  Windows.

**Auditoria de dependências:** o CI passou a gerar um manifesto
temporário de todas as distribuições de terceiros instaladas,
retirando apenas a distribuição interna `celsius` que não é
publicada no PyPI. Somente o sufixo local PyTorch `+cpu` é
normalizado para versão pública na consulta de avisos; qualquer
outro build local desconhecido interrompe a auditoria. O
`pip-audit` permanece **estrito**, com avisos/regras sem alteração
e incluindo PyTorch. O comando usa `--no-deps --disable-pip` e
o manifesto com versões fixas para não tentar resolver ou baixar
wheels durante a verificação. Testes novos verificam proteção de
paths, ausência de falsos resultados e que desativar a auditoria
fará o contrato de CI falhar.

**Importante — risco de segurança ainda aberto:** a consulta local
à base pública de advisories, sobre 267 distribuições no ambiente
de desenvolvimento, apontou **75 vulnerabilidades em 11 pacotes**,
após exceções já existentes. Essa lista não representa
automaticamente a instalação do CI; o resultado do novo job
hospedado precisa ser conferido. Esses achados não foram
silenciados, nem se declarou Security verde.

**Verificações locais já concluídas:** mypy 0 erros, tests dirigidos
de funções autorizadas, memória, migração e agenda **375 aprovados**;
testes de compatibilidade **232 aprovados/1 ignorado**;
testes de chat/arquivos e contexto **94 aprovados**;
inventário e contrato de CI **20 aprovados**; 47 testes JavaScript
aprovados; e smoke nativo **19 aprovados/1 ignorado**.
A primeira suíte ampla registrou 3538 aprovados, 3 ignorados,
10 excluídos, 1 falha real no preenchimento de documentos;
a correção passou 94 testes dirigidos. O resultado da **nova
suíte ampla pós-correção** é registrado separadamente ao terminar.

**Gates que permanecem externos:** Windows/Linux com Python
3.10/3.12/3.14 no GitHub, resultados integrais de vulnerabilidades,
eventual instabilidade em testes longos do runner e
qualidade/velocidade do encoder real sob contexto novo.
Não foi instalado modelo, atualizado banco, pareado serviço,
reiniciado o app ou treinado classificador neste pacote.

**Fechamento da validação local em 13/10/2026:** a suíte Python completa foi repetida após corrigir a regressão de preenchimento e terminou com **3.539 testes aprovados, 3 ignorados, 10 não selecionados, zero falhas, exit 0** em **438,96 s**. Log e JUnit: `.tmp/ml04-ci/final/full-postfix.log` e `.tmp/ml04-ci/final/full-postfix.xml`. Ruff lint/format passou nos módulos alterados, mypy manteve **0 erros**, a matriz de 47 testes JavaScript passou e o smoke nativo Windows teve **19 aprovados e um ignorado**. Esses resultados não substituem o CI hospedado, a auditoria de vulnerabilidades nem avaliação com encoder real.


## ML.0.4 — segunda rodada de portabilidade + ML.1.1 (13/10/2026)

A execução hospedada `38423265397` do commit `5e799cc`
foi inspecionada pelos logs de cada job, sem inferir aprovação
dos jobs que falharam. **Lint aprovado e Windows Python 3.14 aprovado**
(3490 testes, 3 ignorados, 10 não selecionados, cobertura medida).
Linux 3.12/3.14 executaram 3489 testes aprovados cada e produziram
cobertura de 77%, **mas encerraram com exit 139 após a suíte**
(`QObject: shared QObject was deleted directly`). Linux 3.10
falhou antes de concluir porque dois testes alteravam `os.name`
para `nt` no processo Linux, envenenando `pathlib.WindowsPath`.
O Type Check Linux relatou 14 erros de tipos de APIs Win32 e
de normalização NumPy. O Native Smoke Linux esperava ajuste
`flash_attn=False` mesmo quando o backend sem GPU não acionava
segundo construtor de fallback. Os testes Windows 3.10/3.12
detectaram, respectivamente, autorizer SQLite cacheado após
rollback (teste E7.4) e espera curta de thread sob runner
saturado (fila de consultas). Build Wheel ficou ignorado pelos
gates anteriores. **Não foi declarado CI verde.**

**Correções sem redução de qualidade ou cobertura:**
- APIs de `ctypes` Win32 e `subprocess` têm supressões
  **somente de atributo de plataforma** em `workers/windows_sandbox.py`;
  módulos multiplataforma usam import dinâmico de `msvcrt`
  somente no Windows, proteção de `CREATE_NO_WINDOW` e
  normalização explícita NumPy. Verificação local
  `mypy --platform linux core/ workers/ ai/` passou com 0 erros.
- Testes que exigem executar `icacls` têm marcador específico
  para Windows; no Windows permanecem ativos.
- Native Smoke mantém validação de fallback real; confirma
  `flash_attn` e `offload_kqv` desativados somente quando
  o segundo carregamento em CPU efetivamente acontece.
- Teste de rollback E7.4 confirma os índices restaurados
  em **nova conexão SQLite**, evitando plano SQL autorizado
  previamente cacheado no Python 3.10.
- Teste de fila de consultas permanece com limite e cancelamento,
  com prazo finito ajustado para contensão de runner.
- Fixture Qt UI fecha janelas e processa `DeferredDelete`
  na liberação da sessão. **A correção do segfault Linux ainda
  requer verificação hospedada**, não é declarada conclusiva.
- O job Security agora instala a versão corrigida do
  `setuptools>=83,<85` **antes** do inventário e executa
  `pip check`; os alertas `PYSEC-2025-49` e
  `PYSEC-2026-3447` não são ignorados. O contrato do CI
  exige esse gate.

**Evidência local das correções recentes:** suíte dirigida
de Linux-portabilidade/Qt/arquivos/agentes 116 aprovados,
2 ignorados; Native Smoke 19 aprovados/1 ignorado;
mypy Linux 0 erros; Ruff aprovado; revisão CI, concorrência
de leituras, rollback e inventário ML.1.1 **50 testes aprovados**.
Testes completos Windows permanecem validados no commit anterior,
com 3539 aprovados; uma nova suíte completa do commit atual não
foi ainda executada. Arquivos pessoais/rabiscos E7.7/E8.1
permanecem excluídos.

**ML.1.1 iniciado sem modelos residentes:** script
`scripts/inventory_ml11_models.py`, testes
`tests/test_ml11_model_inventory.py` e
[relatório de inventário e limites](ML11_INVENTARIO_MODELOS.md).
Presença de GGUF, existência de metadados HF em cache,
estimativa de recursos, licença não verificada e ausência de
telemetria têm estados distintos. Sem downloads, serviços,
alteração de bancos ou acesso a perguntas privadas.
