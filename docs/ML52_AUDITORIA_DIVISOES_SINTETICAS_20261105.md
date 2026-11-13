# Celsius ML Intelligence — ML.5.2: auditoria estrutural de divisões sintéticas (05/11/2026)

## Objetivo

A ML.5.2 prevê criar exemplos sintéticos *revisados* e dividir treino, validação e teste sem vazamento entre famílias semânticas, templates, conversas e usuários, quando aplicável. Nesta entrega foi implementada **apenas a etapa automatizável de auditoria de metadados**, sem criar rótulos aprovados, autor ou revisor independente.

O módulo puro `core/ml_dataset_partition_audit.py` valida um conjunto sintético de metadados: exemplo único, intenção entre as cinco classes da ML.2, divisão train/val/test, identificador de família obrigatório, hashes declarados de família, template, conversa, pessoa fictícia e frase normalizada. Rejeita campos adicionais de conteúdo bruto, origem real/consentida, identificadores inválidos, classes/divisões faltantes, IDs duplicados, repetição da mesma frase normalizada **entre** divisões e sobreposição de qualquer identificador de grupo declarado entre divisões.

**Limitações deliberadas:** hashes e IDs são apenas declarações não autenticadas; podem estar incorretos ou diferentes para conteúdos equivalentes. Esta auditoria não detecta todas as paráfrases semanticamente similares, não cruza outras fontes externas, não garante independência de autor/revisor e não valida consentimentos ou dados reais. Somente conjuntos `origin=synthetic` são aceitos. O relatório não retorna textos, identificadores individuais nem hashes de frases.

## Replay de desenvolvimento

`scripts/benchmark_ml52_split_audit.py` executa a auditoria sobre os **100 exemplos sintéticos preexistentes** em `evals/ml2_intent_cases.py`. O script calcula hashes de frases normalizadas somente em memória; deriva grupos virtuais de template/conversa/pessoa fictícia da família existente, e **não afirma que essas entidades representam fontes independentes reais**. O conjunto ML.2 já foi observado no desenvolvimento — o replay serve apenas como verificação estrutural, não como holdout independente.

Execução opcional:

```powershell
cd E:\PythonProjectCELSIUS
python -m scripts.benchmark_ml52_split_audit --run-offline
```

Sem `--run-offline`, o script não executa o replay. A execução retorna apenas JSON de contagens:

| Indicador | Medição |
| --- | ---: |
| Exemplos existentes | 100 |
| Treino | 60 |
| Validação | 20 |
| Teste | 20 |
| Famílias declaradas | 50 |
| Exemplos por classe: treino / validação / teste | 12 / 4 / 4 |
| Sobreposição exata detectada entre divisões | 0 |
| Modelos treinados, dados escritos, permissões emitidas | 0 |

**Não foi criado novo corpus de treino ou de teste.** Os resultados não aprovam ML.5.2 como um todo, nem permitem treinar na ML.5.3.

## Implementação e verificações

- `core/ml_dataset_partition_audit.py` — função pura de auditoria, sem I/O.
- `scripts/benchmark_ml52_split_audit.py` — adaptador offline que não persiste os prompts.
- `tests/test_ml52_partition_audit.py` — testes de vazamento cruzado por família, template, conversa, pessoa sintética e texto normalizado; duplicidade de ID; origem indevida; raw text; classes/divisões ausentes; CLI opt-in e ausência de inferência.
- **33/33 testes dirigidos aprovados**. Três inputs adversariais (rótulos em lista/objeto) inicialmente causavam `TypeError`, reproduzidos por testes vermelhos e corrigidos com validação explícita dos tipos. Ruff aprovado.

## Gates preservados e próximos passos

Para cumprir ML.5.2 faltam geração e revisão *independentes* dos rótulos sintéticos, registro confiável da origem de cada grupo e conjunto realmente não observado para teste final. Treino ML.5.3 fica bloqueado até autorização apropriada, separação auditada, métricas e possibilidade de rollback. A ML.4.3 continua não ativada. Nenhum dado empresarial, memória, modelo, rede ou produção foi utilizado.

## Fechamento de validação

As 11 suítes de ML.2–ML.5, recuperação, política e acesso foram executadas em conjunto com **399/399 testes aprovados**, incluindo os **33 testes específicos novos** (contidos no total de 399, sem soma). Ruff de lint e formatação aprovado nos três arquivos Python da ML.5.2. Foram emitidos avisos de depreciação de `pytest-asyncio` sob Python 3.14, sem falhas funcionais. O ensaio não leu registros de clientes, não abriu ferramentas do agente e não executou treinamento. Nenhuma autorização de revisão humana foi simulada.
