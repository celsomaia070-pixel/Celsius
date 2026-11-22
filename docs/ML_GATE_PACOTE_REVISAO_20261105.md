# ML V1–V4 — pacote de revisão cega versionado (05/11/2026)

## Objetivo e estado

Foi acrescentado `scripts/prepare_document_review_bundle.py` para gerar **em uma única operação** a folha HTML de revisão cega, o formulário JSON vazio e um manifesto com hashes. Cada pacote ocupa um diretório novo sob `.tmp/ml-review`; a criação recusa sobrescrever versões anteriores. O corpus original e suas respostas propostas **não** são incluídos no pacote.

O pacote é somente material preparatório. Ele **não** cria corpus novo, não seleciona revisor, não autentica ninguém, não certifica imparcialidade, não executa encoder/LLM, não altera produção, não aprova qualidade e **não permite congelamento automático**. Documentos sintéticos ainda podem conter texto instrucional malicioso; são exibidos como dados escapados, não como instruções para execução.

## Composição exata do pacote

- `review-blind.html`: documentos sintéticos, perguntas e contexto de acesso/ciclo de vida; oculta rótulos propostos, divisão, famílias, fontes esperadas e justificativas do autor. HTML sem scripts, com escape e CSP restritiva.
- `review-template.json`: campos **vazios** por caso, ID do conjunto e SHA-256 canônico do corpus; nenhum parecer é preenchido em nome de terceiros.
- `manifest.json`: ID, hash do corpus, contagem de documentos/casos e SHA-256 dos dois artefatos; todos os sinais de autenticação, aprovação, congelamento e execução seguem `false`.

O script exige `origin="synthetic"`, `review_state="draft"`, `reviewers=[]` e corpus estruturalmente válido. A checagem `--verify-dir` exige exatamente esses três arquivos e verifica seus hashes, integridade básica do formulário, correspondência dos identificadores e ausência de aprovações declaradas. Os hashes detectam mudanças **relativas ao manifesto**, não fornecem assinatura independente ou proteção contra alguém que falsifique simultaneamente manifesto e arquivos. Um verificador pode confirmar consistência interna e ainda assim o conteúdo não ser novo ou correto.

## Uso — somente depois de receber corpus realmente novo

No diretório `E:\PythonProjectCELSIUS`:

```powershell
python -m scripts.prepare_document_review_bundle --corpus .tmp/ml329/NOVO-CORPUS.json --output-dir .tmp/ml-review/pacote-novo-v1
python -m scripts.prepare_document_review_bundle --verify-dir .tmp/ml-review/pacote-novo-v1
```

`NOVO-CORPUS` e `pacote-novo-v1` são **nomes ilustrativos**; não foram criados nesta execução. **Não entregar o corpus JSON original ao revisor cego**, porque ele contém rótulos propostos e justificativas. Compartilhar a folha e o formulário somente por um canal escolhido e autorizado pelo responsável. O manifesto é referência para conferência, não atestado de veracidade. Usar apenas materiais fictícios: não encaminhar documentos pessoais, clientes ou segredos.

A pessoa responsável pela autoria do novo corpus deve ser distinta da pessoa revisora. O revisor preenche o formulário sem consultar os rótulos, com declarações explícitas de participação/autoria, data, decisões, fontes, trechos literais e justificativas. Ao recebê-lo, preservar original; executar `scripts.document_review_receipt` e `scripts.verify_document_review_chain` nos termos de `ML_GATE_RECEBIMENTO_PARECER_20261104.md` e `ML_GATE_INTEGRIDADE_PARECER_20261105.md`. Divergências e casos inconclusivos exigem reconciliação e, se necessário, nova versão e nova revisão. O recibo não comprova semântica nem independência por si só.

## Testes e limites desta retomada

- `tests/test_document_review_bundle.py`: **14/14 aprovados**, incluindo ausência de gabarito nos artefatos preparatórios, não sobrescrita, limitação de caminhos, adulteração de arquivo/manifesto, formulário preenchido indevidamente, corpus já revisado e execução de CLI sem inferência.
- `tests/test_document_review_bundle.py`, `tests/test_document_review_receipt.py`, `tests/test_rag_corpus.py` em conjunto: **82/82 aprovados**. Regressão documental ampliada com mais quatro arquivos: **229/229 aprovados**; execuções sobrepostas, não somar os totais. `ruff format`/`ruff check` aprovados nos dois arquivos novos.
- Alertas de depreciação do pytest/asyncio no Python 3.14 permanecem; não são falhas nesta execução.
- Nenhum corpus novo de autoria independente foi entregue; nenhum conjunto histórico foi reexecutado como holdout. **Gate humano, pré-registro de execução única, CI e aprovação real continuam abertos.** Sem commit/push nem mudanças de configuração de produção nesta etapa.
