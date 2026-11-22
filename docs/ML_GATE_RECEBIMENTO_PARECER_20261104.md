# ML V1-V4 — recebimento verificável de parecer humano (04/11/2026)

## Escopo

Passo posterior à folha HTML com rótulos ocultos, descrita em [ML_GATE_REVISAO_CEGA_20261104.md](ML_GATE_REVISAO_CEGA_20261104.md). Foi criado o **validador local e inerte** `scripts/document_review_receipt.py`. Ele não chama modelo, não altera corpus, não modifica configurações, não congela teste, não assina documento e **não certifica independência**. Somente material declarado sintético é aceito.

### Operação prevista para um novo corpus genuinamente independente

1. O autor externo fornece o novo corpus no formato de `evals/rag_corpus.py`, ainda como `draft`, antes de qualquer avaliação do Celsius. Registrar quem o criou e seu conhecimento prévio de falhas do modelo. Não reaproveitar perguntas ou fontes de conjuntos observados.
2. Gerar a folha HTML sem gabarito: `python -m scripts.prepare_document_review --input .tmp/ml329/NOVO.json --output .tmp/ml-review/NOVO-cego.html --blind-labels`.
3. Gerar o **formulário JSON vazio**, vinculado ao SHA-256 canônico do mesmo corpus: `python -m scripts.document_review_receipt --corpus .tmp/ml329/NOVO.json --template --output .tmp/ml-review/NOVO-formulario.json`. Esse formulário **não** contém fontes esperadas, justificativas originais, rótulos propostos ou trechos de gabarito.
4. Uma pessoa de fato independente recebe somente os materiais apropriados. Ela preenche identificação e data, declara explicitamente participação no desenvolvimento, autoria/ajuste dos casos e conhecimento dos rótulos propostos; responde todos os IDs com `answerable`, `unanswerable` ou `inconclusive`. Para `answerable`, indica `source_ids` e `evidence` literal por fonte; para `unanswerable`, indica `negative_kind` dentre `missing_fact`, `foreign_only`, `no_source`, `contradiction`; cada decisão requer `rationale`. Não preencher pelo revisor nem inventar declaração em nome dele.
5. Após receber o formulário preenchido e preservar sua versão original, gerar um **recibo** sem sobrescrever arquivo anterior: `python -m scripts.document_review_receipt --corpus .tmp/ml329/NOVO.json --review .tmp/ml-review/NOVO-formulario-preenchido.json --output .tmp/ml-review/NOVO-recibo.json`.
6. Conferir divergências, casos inconclusivos, declarações, citações e fontes indisponíveis. Resolver ambiguidades antes de congelar o conjunto, preservando histórico e hashes. A autenticação do revisor e o parecer semântico continuam **manuais** e devem ser atestados fora do software. Não emitir autorização de produção a partir do recibo.

Os nomes `NOVO*` são **exemplos**, não arquivos existentes. Todos os comandos operam somente em `.tmp/ml329` (corpus) e `.tmp/ml-review` (formulários e recibos) e exigem nome de saída ainda inexistente.

## Verificações implementadas

- Correspondência exata de `dataset_id`, SHA-256 canônico e `schema_version`; data em formato ISO; declaração explícita de autoria/participação e visibilidade de gabarito. Identidade **declarada**, não autenticada.
- Um parecer por ID, todos os IDs presentes, sem duplicatas. Proíbe decisões vazias e exige justificativas; para resposta positiva, exige fonte e trecho literal por documento; para negativa, categoria explícita; para inconclusivo, explicação e nenhum suporte afirmado.
- Reporta diferenças de decisão/categoria, divergência das fontes esperadas, casos inconclusivos e resposta baseada em fonte de outra conta ou fonte do ciclo de vida revogada/mutada/excluída. Não interpreta semântica ou conflito automaticamente.
- Saída persistente contém IDs, contagens, estado, hashes e data, mas **não replica nome do revisor, documentos, perguntas ou citações**. O formulário original, que pode conter dados pessoais declarados pelo revisor, deve ficar em armazenamento local restrito. Escrita não sobrescrevível, `locked_path`, arquivo temporário privado, limites de 2 MB, diretórios permitidos.
- Independentemente do conteúdo submetido, `identity_authenticated=false`, `independent_review_verified=false`, `semantic_sufficiency_verified=false`, `quality_gate_approved=false` e `executed=false`. Declarações claras são relatadas apenas como **autodeclarações**. Alterar os campos de aprovação no formulário não pode elevar esses estados.

## Demonstração sem avaliação externa

Foi gerado `.tmp/ml-review/DEMO-OBSERVADO-condominio-v1-formulario-pendente-20261104.json` vinculado ao hash `7b9837ee51e3405c2c76f946742e67e7ff21a3af6d779c6c5e4b80cfdee88115` do **Condomínio v1 já observado**. O formulário possui 13 IDs e campos vazios. Ao tentar recebê-lo como parecer, a ferramenta **recusou**, retornando código 1 e **não** criando recibo. A demonstração testa apenas o mecanismo de entrada e sua recusa segura. Não há parecer humano novo, independência constatada ou novo holdout nesta etapa.

## Validação da implementação

- `tests/test_document_review_receipt.py`: **20/20** testes, incluindo hash e ID do corpus, decisão por caso, fonte literal, duplicatas, campos ausentes, autodeclarações, conta estrangeira, revogação e tentativa de afirmar aprovação por campo controlado pelo usuário.
- `tests/test_rag_corpus.py`: **41/41** testes; execução conjunta **61/61**, sem falhas. Os avisos observados foram de depreciação; Ruff e formatação passaram nos quatro arquivos do fluxo de revisão. As 186 regressões mais amplas passaram na retomada anterior, antes deste componente, e não devem ser somadas como um único teste.
- A demonstração com Condomínio v1 já observado produziu apenas o formulário vazio com 13 IDs. A validação desse formulário falhou, com `ValidationExitCode=1` e `ReceiptExists=False`. Nenhum parecer real foi recebido ou aprovado.

## Critérios para avançar

A verdadeira avaliação independente V1–V4 continua condicionada à entrega de corpus novo com autoria e revisão externa, checagem da suficiência das evidências, fixação do protocolo antes do teste, execução única com orçamento/canal explícitos e julgamento humano das respostas. Os conjuntos históricos reprovados não foram reexecutados nem tiveram resultados alterados. As alterações permanecem locais; **sem commit, push ou liberação** nesta etapa.
