# Plano ML — ML.5.3: gate de versão e rollback somente em metadados (05/11/2026)

## Escopo desenvolvido sem revisão humana

A ML.5.3 prevê treino offline, validação independente, versionamento, reversão e aceite. **Nenhum classificador foi treinado, carregado ou ativado nesta etapa**: como a ML.5.2 ainda não dispõe de novo corpus com revisão e proveniência independentes, apenas os **controles técnicos prévios** foram preparados.

`core/ml_classifier_release_gate.py` implementa funções puras:

- `audit_ml53_release_candidate(candidate, baseline, ...)` valida estritamente um par de **manifestos sintéticos declarados**, com SHA-256 de artefato e divisões train/validation/test, versão do classificador, versão da rotina de treinamento, semente reproduzível, licença *declarada*, métricas por classe (support/recall), macro-F1, total de exemplos e erros críticos.
- Rejeita candidato que compartilha versão/artefato com o baseline; candidatos avaliados em holdout declarado diferente; IDs de dataset revogados, artefatos em quarentena, métricas inválidas, desbalanceamento de tamanho/suporte, menos de 20 casos por classe, algum erro crítico, macro-F1 sem melhoria ou queda de recall em qualquer classe.
- Mesmo quando todas as verificações de **metadados declarados** são satisfeitas, retorna `metadata_candidate_for_external_review`, mantendo sempre `candidate_promotion_permitted=false`, `independent_holdout_verified=false`, `provenance_authenticated=false`, `rollback_integrity_verified=false`, `model_trained=false` e `files_written=false`.
- `plan_ml53_rollback(current_version, target_version, last_verified_baseline, ...)` requer versão de destino igual à versão fixada no manifesto do baseline e hash não listado em quarentena. Devolve apenas uma indicação de **pré-teste manual obrigatório**; nunca altera ponteiro ativo, modelos, arquivos ou configurações de produção. A existência e integridade física do artefato **não** são verificadas por esse plano.

O módulo **não trata as alegações do manifesto como autenticação**. Não valida licença, autoria, consentimento, assinatura, tamanho real do arquivo, histograma de famílias entre bases ou independência semântica dos dados. Os testes preparam um par de manifestos sintéticos com números fictícios e verificam recusa de versões incompatíveis, regressões de macro-F1/recall, erros críticos, entradas desconhecidas, métricas NaN/inf, campos sensíveis, falta de suporte e quarentena. O módulo não integra o dispatcher e não pode promover um artefato.

## Replay reproduzível

`scripts/benchmark_ml53_release_gate.py` possui CLI inerte por padrão:

```powershell
cd E:\PythonProjectCELSIUS
python -m scripts.benchmark_ml53_release_gate --run-offline
```

Com o sinalizador explícito, compara três propostas **inteiramente fictícias**: metadados de candidato melhor que o baseline (1 encaminhado apenas para revisão externa), erro crítico (1 bloqueado) e hash de artefato em quarentena (1 bloqueado). O exemplo de rollback fica em `manual_rollback_preflight_required`; **nenhum rollback ocorreu**. Saída somente com contagens agregadas, sem texto de exemplos, nomes de pessoas ou pesos.

## Bloqueios que permanecem

1. Registrar evidências confiáveis de consentimento e origem; revisão humana dos rótulos com novo dataset independente, separação real por família, modelo e avaliação pré-registrados.
2. Validar integridade de artefato real e manifesto vinculado a um armazenamento de confiança; impedir carregar pesos não confiáveis, e verificar rollback de verdade em ambiente isolado antes de habilitar.
3. Reexecutar testes contra holdout independente sem contaminação, falhas críticas, distribuição e hardware-alvo. Não usar os dados sintéticos observados deste ensaio como evidência externa.
4. Criar sistema seguro para ativação só após os gates; enquanto isso, **ML.5.3 está apenas preparada** e ML.4.3 e publicação real permanecem bloqueadas.

Testes dirigidos iniciais: **32/32 aprovados**; Ruff aprovado. Nenhum push nesta fase.

## Fechamento de regressão

As **32 verificações específicas** de ML.5.3 passaram. A regressão conjunta de doze suítes (ML.2–ML.5, recuperação de ferramentas, política e acesso por módulo) concluiu com **431/431 testes aprovados**, incluindo os 32 novos (contagens sobrepostas). Ruff de lint e formatação passou nos três arquivos Python novos. Python 3.14 e `pytest-asyncio` exibiram apenas avisos de depreciação. O replay permanece exclusivamente fictício, não verifica pesos reais e não executa rollback.
