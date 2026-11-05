# ML V1–V4 — verificação de integridade da cadeia de revisão (05/11/2026)

## Situação e limite

Este incremento verifica, **sem executar o modelo**, se o recibo gerado pelo módulo de entrada de pareceres ainda corresponde ao **mesmo corpus e à mesma anotação humana fornecida**. A finalidade é reduzir risco de recibos desatualizados, divergentes ou editados entre o recebimento e a reconciliação. **Não é autenticação, assinatura digital, prova de autoria, prova de independência, aprovação semântica nem autorização para congelar/executar o holdout.**

O programa novo é `scripts/verify_document_review_chain.py`. Ele:
- lê somente arquivos locais nas raízes aprovadas `.tmp/ml329` (corpus) e `.tmp/ml-review` (parecer e recibo), com limite de 2 MB por arquivo;
- reavalia a estrutura e recalcula o recibo canônico por `assess_review`, incluindo dataset, SHA do corpus, SHA do parecer, decisões, fontes, divergências e declarações;
- rejeita qualquer diferença entre o recibo informado e o recalculado; recusa usar o mesmo arquivo como parecer e recibo;
- não escreve arquivos nem imprime nome do revisor, documentos, perguntas ou trechos;
- sempre comunica `ready_for_freeze=false`, `quality_gate_approved=false`, `independent_review_verified=false`, `semantic_sufficiency_verified=false` e `executed=false`, mesmo que as três entradas coincidam perfeitamente.

Exemplo **apenas após receber os três artefatos reais**, preservados com nomes distintos:

```powershell
python -m scripts.verify_document_review_chain --corpus .tmp/ml329/NOVO.json --review .tmp/ml-review/NOVO-formulario-preenchido.json --receipt .tmp/ml-review/NOVO-recibo.json
```

`NOVO` representa um corpus futuro externo; os nomes acima **não** indicam arquivos criados nesta retomada. Um resultado `integrity_consistent_manual_gates_pending` significa somente consistência interna. Não significa que a pessoa é quem declara ser ou que a revisão é correta. Uma pessoa com controle de todos os arquivos poderia adulterar o conjunto e gerar novo recibo; este verificador não substitui assinatura confiável e retenção independente dos originais. **Não executar `--run` por causa de exit code 0 desta ferramenta.**

## Próxima dependência externa obrigatória

1. Autor externo não envolvido no ajuste recente dos métodos nem dos conjuntos já observados cria um corpus **genuinamente novo, sintético**, com casos separados e origem/autoria declarada. Não reciclar Condomínio, Ateliê Aurora, Estação Cedro, Posto Serra, Viveiro Vale ou outros casos observados; evitar paráfrases e famílias semânticas repetidas.
2. O responsável técnico faz somente validação estrutural e comparação de reuso literal sem inferência. Antes de revelar o gabarito, prepara a folha HTML cega e o formulário JSON vazio vinculados ao mesmo SHA, conforme `ML_GATE_REVISAO_CEGA_20261104.md` e `ML_GATE_RECEBIMENTO_PARECER_20261104.md`.
3. **Pessoa revisora distinta do autor**, que não ajustou o método nem participou da criação dos casos, declara identificação, data, conflitos de participação e exposição a rótulos. Analisa suporte integral por pergunta, conta, citações, conflitos e documentos indisponíveis. Registrar ressalvas e preservar o parecer original sem adulteração.
4. Gerar o recibo, executar este verificador, comparar divergências com o autor e o revisor; toda correção requer **nova versão, novo hash e revisão correspondente**. Mesmo com cadeia coerente, manter registro humano de identidade, independência, semântica e aprovação fora do software.
5. Somente depois estabelecer e registrar previamente regras de aceite, hash do corpus congelado, código/ambiente, parâmetros, orçamento e comando **de execução única**. Revisão humana das próprias respostas do sistema e segurança/custo no canal real seguem obrigatórias. O CLI deste incremento não congela nem roda ensaios.

## Execução de desenvolvimento nesta retomada

- Antes de alterar código, `tests/test_document_review_receipt.py` + `tests/test_rag_corpus.py`: **61/61 aprovados**.
- Depois da implementação, as mesmas suítes: **68/68 aprovados** (27 testes de recibo/cadeia, 41 de corpus); sete testes novos cobrem igualdade, alteração do parecer, corpus divergente, recibo adulterado, campo forjado, pendência de reconciliação, CLI read-only, isolamento do diretório e sigilo.
- Além das 68 verificações dirigidas, a regressão documental conjunta de seis arquivos de teste passou **215/215** (a suíte de 68 está parcialmente contida nessa execução, e não deve ser somada).
- `python -m ruff format` e `python -m ruff check` aprovados para os dois arquivos alterados; avisos de depreciação de `pytest_asyncio` no Python 3.14, sem falhas.
- **Nenhum novo conjunto externo foi entregue ou avaliado; nenhum modelo foi carregado; nenhum holdout foi congelado/executado.** Alterações somente locais, sem commit, push ou ativação em produção.
