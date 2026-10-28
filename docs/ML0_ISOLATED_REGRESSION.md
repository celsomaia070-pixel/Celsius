# ML.0 — regressão em cópia isolada

Em 27/10/2026 foi preparado `scripts/validate_ml_regression.py` para executar
os testes a partir de um snapshot local de código, preservando os diretórios
de dados, configurações privadas e pesos da instalação. O snapshot tem recibo
de hashes; não copia histórico Git, bancos, `.env` ou arquivos GGUF.

O processo usa modo Qt offscreen, flags offline de Hugging Face e prioridade
reduzida no Windows. Ele seleciona os testes que não têm marcadores `slow`,
`integration` ou `real_model`, para não carregar pesos intencionalmente.
Testes que precisem de dados excluídos ou histórico Git devem ser avaliados
separadamente; o snapshot não substitui a matriz de CI.

## Resultado final

A execução única de 27/10/2026 (horário local; 28/10/2026 UTC no recibo)
concluiu sem falhas:

- **4.717 coletados; 59 desmarcados; 4.658 selecionados**;
- **4.652 aprovados, 6 ignorados, 0 falhas e 0 erros**;
- pytest em **18 min 05 s**; runner com snapshot em **18 min 48 s**;
- Python **3.14.4**, pytest **9.1.1**, Windows 11 **10.0.26200**;
- HEAD **`be12d0b9f11a943007980094ba975d1a91dd516b`**, árvore suja;
- snapshot com **2.782 arquivos** e manifesto
  **`2fb74c7ef2b92ccb65134b527ed27219cef4393f830e6483ce55a47456d184a6`**.

Recibo: `.tmp/ml0-regression-20261027/isolated-final/receipt.json`.
Log: `.tmp/ml0-regression-20261027/isolated-final/pytest.log`.

```powershell
.venv\Scripts\python.exe -m scripts.validate_ml_regression --run `
  --workdir .tmp/ml0-regression-20261027/isolated-final --maxfail 0
```

Isso fecha a lacuna de suíte única para os testes selecionados. Não aprova CI
hospedado, testes reais de modelos, homologação física ou o plano inteiro.

## Cobertura complementar

- Os módulos que faltavam no recorte anterior,
  `test_web_document_completion.py` e `test_web_homologation.py`, passaram
  **27 testes (17 + 10)** em snapshot isolado:
  `.tmp/ml0-regression-20261027/omitted-check-2/receipt.json`.
- O pacote dirigido de caminhos rápidos passou **173 testes**, cobrindo
  `test_document_students.py`, `test_message_intent.py`,
  `test_document_module_context.py`, `test_inventory_report_context.py` e
  `test_local_source_reasoning.py`:
  `.tmp/ml0-regression-20261027/fast-paths/receipt.json`.
- O próprio runner foi endurecido e validado com **7 testes** e mypy
  (`--explicit-package-bases`):
  `.tmp/ml0-regression-20261027/runner-hardening-check/receipt.json`.

O runner agora registra commit/branch/estado sujo, ambiente, contagem de
coletados/selecionados/aprovados/falhas/erros/ignorados, duração, lista de
skips e manifesto do snapshot. `--maxfail` permite encerrar no primeiro erro
(padrão) ou registrar todas as falhas (`0`).

## Histórico das execuções parciais

A primeira coleta selecionou 4.605 testes. A primeira regressão isolada teve
**1.532 aprovados e uma falha**, quando parou no primeiro erro. O teste
esperava recuperar uma memória antiga sem proprietário. A fixture foi adaptada
para criar uma memória atribuída por meio do serviço e ganhou um caso separado
que exige que a memória antiga sem proprietário permaneça oculta. Os **32
testes do módulo** passaram na instalação de desenvolvimento.

A execução inicializada diretamente na árvore de desenvolvimento foi
interrompida antes da conclusão para prosseguir na cópia isolada; não é
considerada resultado de regressão global. Os quatro registros legados da
instalação continuam pendentes de revisão humana.

O runner foi endurecido para não descobrir o repositório Git pai, evitar
sobrescrever snapshots e permitir selecionar testes dentro de `tests/`.
A segunda regressão parou após 691 aprovados porque o snapshot não incluía
`requirements-web.in`; o copiador foi corrigido. A terceira parou após 1.795
aprovados em um contrato de CI que exigia Python 3.10, enquanto o manifesto e
o workflow já usavam 3.11 como mínimo; o verificador foi alinhado à matriz
3.11/3.12/3.14. A quarta parou após **4.395 aprovados e seis ignorados** em um
teste de temporização WebSocket; o temporizador foi ajustado e o módulo passou
em execução separada. O `tail` de 233 aprovados foi executado em outro
snapshot e **não incluía** os dois módulos não-`integration` citados acima;
por isso não equivalia à suíte completa.

Recibos históricos:
`.tmp/ml0-regression-20261027/isolated-fourth-pass/receipt.json`,
`isolated-tail/receipt.json`,
`isolated-target/receipt.json`,
`ci-contract-isolated/receipt.json`,
`manifest-isolated/receipt.json` e
`.tmp/ml0-regression-20261027/omitted-check-2/receipt.json`.
Os resultados parciais não devem ser somados; a execução final acima os
substitui para os testes selecionados.

## Ignorados

Os seis ignorados da execução final são:

- `test_real_baseline_expansion_is_shadow_only_and_tracks_p04`: relatório
  local de evidência ML.3.3 não versionado;
- `test_piper_runtime_discovered_when_models_exist`: modelos Piper ausentes;
- `test_sandbox.TestSandboxedExecutorTimeout::test_timeout`: timeout
  cooperativo no Windows, sem interrupção de `exec()`;
- `test_wsola_stays_available_for_supertonic`: runtime Supertonic ausente;
- dois testes de `test_ui.TestModernChatWindow`: exigem a pilha completa de
  inventário/kanban, mascarada no ambiente de teste.

Os 59 desmarcados são os testes com marcadores `slow`, `integration` ou
`real_model`. Eles não foram executados nesta rodada e não devem ser
apresentados como aprovados.

## Limitações

A execução parte da árvore de trabalho suja, não de um commit limpo. O snapshot
foi criado antes da atualização deste relatório; a diferença é documental e os
testes selecionados não leem estes documentos. Os hashes de código e testes
usados estão no recibo. O CI hospedado não foi executado na matriz
3.11/3.12/3.14; os interpretadores locais existem, mas a matriz continua aberta.
Testes reais de modelo, homologação física, WhatsApp/reconexão, VRAM efetiva e
aceites globais E1–E9 permanecem pendentes. O incidente nativo Qt continua
aberto até haver evidência de fechamento no ambiente e na matriz relevantes.

## Continuidade

O inventário V0, o mapa de dependências, o estado do corpus V1 e as pendências
de retomada estão em [ML_CONTINUIDADE_20261028.md](ML_CONTINUIDADE_20261028.md).
Nenhum checkpoint foi criado.
