# ML V1–V4 — conferência contra corpus original e pré-teste de revisão (05/11/2026)

## Entrega técnica

Foram acrescentadas verificações **somente leitura**, restritas aos corpora sintéticos e a materiais de revisão locais. Elas não executam modelo, não reclassificam corpus, não certificam independência de autoria, não aprovam qualidade e não congelam o teste.

**1. Verificação do pacote contra sua fonte original.** O módulo `scripts/prepare_document_review_bundle.py` agora permite `--verify-dir ... --corpus ...` para reconstruir os três arquivos a partir do JSON original, compará-los **byte a byte** e recusar divergências. Isto detecta inclusive o caso em que alguém altera o HTML e **recalcula também** o SHA no manifesto. O verificador tradicional `--verify-dir` sem corpus permanece útil apenas como conferência dos hashes incluídos no próprio pacote. Nenhum dos dois constitui assinatura ou prova de confiança na autoria.

**2. Pré-teste estrutural sem inferência.** Criado `scripts/preflight_document_review_bundle.py` para, em uma operação, conferir a cadeia pacote/corpus e comparar o candidato com **1 a 20 corpora observados explicitamente fornecidos** em `.tmp/ml329`. Aponta:
- reutilização literal normalizada das perguntas da divisão de teste;
- reutilização literal normalizada de textos dos documentos;
- sobreposição das fontes esperadas entre calibração e teste;
- reuso de textos esperados em divisões diferentes.

Não executa o encoder, não faz NLI, não interpreta semanticamente paráfrases, nem garante que o histórico fornecido seja completo. **Se uma colisão estrutural aparece, a ferramenta sinaliza pendência e retorna código 2**; se os controles literais passam, retorna código 0 **somente para essa verificação técnica**, mantendo `semantic_novelty_verified=false`, `independent_human_review_verified=false`, `ready_for_freeze=false`, `quality_gate_approved=false` e `executed=false`. Um resultado técnico sem colisões não autoriza congelamento nem execução.

## Uso futuro quando houver corpus sintético verdadeiramente novo

Os nomes abaixo são **apenas exemplos de comandos**, não arquivos já disponíveis:

```powershell
# Gerar pacote cego sem gabarito; recusa sobrescrever pacote existente:
python -m scripts.prepare_document_review_bundle --corpus .tmp/ml329/NOVO.json --output-dir .tmp/ml-review/novo_v1

# Verificar o pacote contra a mesma versão do corpus, incluindo conteúdo:
python -m scripts.prepare_document_review_bundle --verify-dir .tmp/ml-review/novo_v1 --corpus .tmp/ml329/NOVO.json

# Conferir colisões estruturais com conjuntos anteriores explicitamente selecionados:
python -m scripts.preflight_document_review_bundle --corpus .tmp/ml329/NOVO.json --packet-dir .tmp/ml-review/novo_v1 --prior .tmp/ml329/ANTERIOR_1.json --prior .tmp/ml329/ANTERIOR_2.json
```

O corpus original não deve ser enviado ao **revisor cego**, pois contém os rótulos propostos. O comando com `--corpus` é exclusivo do operador responsável pela preparação. Um autor externo e um revisor diferente continuam obrigatórios para testar realmente novo; identidade, ausência de participação, rótulos, suficiência das evidências e respostas produzidas devem receber **julgamento humano separado**. O registro humano e a pré-inscrição de parâmetros e orçamento continuam antes de qualquer execução única.

## Verificações

- `tests/test_document_review_bundle.py`: **18/18** testes, incluindo pacote com manifesto adulterado e re-hasheado, alteração posterior do corpus, CLI restrita e nenhuma autorização automática.
- `tests/test_document_review_preflight.py`: **5/5** testes novos, cobrindo colisões, ausência de colisões, alteração de corpus, paths proibidos, duplicação e códigos de retorno.
- Testes dirigidos de revisão, recibo e corpus em conjunto: **91/91 aprovados**. Ruff format/check aprovados nos arquivos alterados. Avisos de depreciação do pytest/asyncio em Python 3.14 permanecem, sem falhas.
- A avaliação de qualidade com encoder/modelo em holdout novo **não** foi realizada. Nenhum conjunto observado foi recaracterizado como independente. Nenhuma configuração de produção foi alterada; modo sombra continua opt-in/desligado por padrão.

## Regressão ampliada e demonstração estática em corpus observado

A regressão de oito arquivos de testes de fluxo documental, segurança de fonte gerenciada, revisão e pré-teste passou **238/238**, em uma execução conjunta. O total de 91 testes dirigidos é parte dela; não somar as duas contagens. Houve somente avisos de depreciação do `pytest-asyncio` no Python 3.14.

Foi feita demonstração **sem inferência** no Ateliê Aurora v1, explicitamente **já observado**. O pacote foi gerado sob `.tmp/ml-review/DEMO-OBSERVADO-ATELIER-AURORA-20261105`, com 14 casos e SHA canônico `8a9bd60e982f96b025d0a70f24afb445572f24f60a66b908b0a9aa1cb2db4be7`. A checagem contra o corpus original confirmou correspondência byte a byte. O pré-teste com os corpora históricos Condomínio v1 e Posto Serra v1 não encontrou reutilização literal ou cruzamento de fontes esperadas nesse subconjunto **selecionado** (0 perguntas de teste repetidas, 0 documentos normalizados repetidos). O resultado automatizado manteve `semantic_novelty_verified=false`, `independent_human_review_verified=false`, `ready_for_freeze=false`, `quality_gate_approved=false` e `executed=false`.

Este experimento de preparação **não** constitui novo holdout, revisão externa, aprovação do Ateliê Aurora ou reexecução de qualidade; o histórico de reprovação do conjunto continua íntegro. Não foi gerada resposta de modelo, não houve congelamento, não se alterou o produto e não foi feita publicação ou push.
