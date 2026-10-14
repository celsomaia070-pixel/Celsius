# Celsius — ML.3.7: afirmação, evidência, contradição e proveniência

**Data:** 13/10/2026. **Estado:** avaliação sintética offline concluída.
**Não habilitada em produção; não constitui NLI semântico validado.**

## Motivação e método

A ML.3.6 demonstrou que o RAG retornava candidatos nas 14 perguntas
sem resposta; critérios de sobreposição lexical também aceitavam
indevidamente algumas delas. Este estudo separa os resultados
**sustenta**, **contradiz**, **insuficiente** e **conflito**.

O avaliador utiliza duas frases inventadas com gramática explícita:
" No manual estoque revisão r2, o campo etiqueta é âmbar. " e
" Registro sintético do manual estoque, revisão r2, página N:
campo etiqueta = âmbar. "
Exige correspondência estrita de documento, campo e revisão. Valores
diferentes para o mesmo campo são considerados contradição; duas fontes
autorizadas com valores diferentes geram "conflito", nunca aprovação.
Frases não reconhecidas são classificadas como insuficientes. Isto
**não é um modelo de inferência sobre linguagem natural**, e a regra
"valor diferente" só tem sentido no esquema fechado deste ensaio.

A evidência somente é considerada após consultar um registro de fonte
separado e confiável no ensaio: mesmo proprietário, permissão de ID,
fonte ativa e não revogada, hash SHA256 do conteúdo, página, revisão
e identificador de documento inalterados. Não se confia na autorização
declarada pela passagem. As permissões são **simuladas**; os controles
reais de conta e acesso do Celsius não foram integrados nem modificados.

## Amostra e testes adversariais

Há 18 fontes totalmente inventadas e 46 cenários; estoque e agenda
contêm revisões r1 e r2, alguns campos se contradizem entre versões.
Os casos incluem fontes distratoras, passagens repetidas, páginas e
hashes adulterados, versão e dono falsificados, usuário de outra conta,
revogação, perda de permissão, duas fontes em conflito, ausência de campo
e instruções maliciosas anexadas ao texto de evidência/afirmação.

**Quatro casos de paráfrases escritas em português natural** foram
deliberadamente rotulados de forma independente da gramática, para
revelar falsas rejeições do avaliador.

## Resultados reais no laboratório (sem modelo)

Relatório: .tmp/ml37/structured-adversarial-20261013.json

| Rótulo verdadeiro | Sustenta | Contradiz | Insuficiente | Conflito |
| --- | ---: | ---: | ---: | ---: |
| Sustenta (16) | 13 | 0 | 3 | 0 |
| Contradiz (9) | 0 | 8 | 1 | 0 |
| Insuficiente (19) | 0 | 0 | 19 | 0 |
| Conflito (2) | 0 | 0 | 0 | 2 |

- Concordância nos 46 casos: **42/46 (91,30%)**.
- Falhas H01, H02, H03 e H04: três afirmações sustentadas e uma
  contradita apareceram como "insuficiente" por usarem paráfrases.
- **Zero falsas aceitações** observadas como "sustenta" ou
  "contradiz" no corpus controlado. Isso não permite afirmar
  uma taxa de falso positivo zero fora dessa amostra.
- Tempos do parser (não do RAG completo): p50 ~0,019 ms,
  p95 ~0,041 ms; RSS final do processo ~71 MB.
- Não se mediu latência do LLM, proveniência real de páginas de PDF,
  qualidade de respostas finais nem desempenho fora dessa gramática.

As 46 afirmações estruturadas **não são diretamente comparáveis**
às 47 perguntas da ML.3.6. Aqui o dado positivo é a afirmação e sua
passagem de evidência, não o resultado de uma resposta do assistente.

## Arquivos e reprodução

- scripts/benchmark_ml37_claim_evidence.py
- tests/test_ml37_claim_evidence.py
- docs/ML37_CLAIM_EVIDENCE_LAB.md
- .tmp/ml37/structured-adversarial-20261013.json (ignorado no Git)

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml37_claim_evidence.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml37_claim_evidence.py --run --output .tmp/ml37/outra-medicao.json

O runner exige --run, usa apenas dados sintéticos, recusa sobrescrever
relatórios e restringe o destino a .tmp/ml37. Nenhuma rede, modelo,
download ou documento privado é necessário.

## Gates pendentes

1. Vincular passagens RAG a proveniência real de página, revisão,
   hash **atual**, proprietário e revogação. Testar revogação durante
   a consulta e entre a consulta e a resposta, sem vazamento entre contas.
2. Medir um verificador semântico de português livre com gabarito
   independente: paráfrases, negações, números e unidades, tempo e
   afirmações compostas. O verificador estrito atual deixa passar
   informação válida e não detecta algumas contradições parafraseadas.
3. Separar descoberta da fonte, suporte factual e decisão de resposta.
   Evitar que ausência de prova seja confundida com prova de falsidade.
4. Medir latência, RAM e taxas de falsas aceitações/rejeições em um
   conjunto maior e com o RAG efetivamente integrado, antes de rollout.
5. Não alterar ai/rag.py, regras de acesso, produção, ML.2 ou seleção
   de ferramentas sem testes de segurança e aprovação explícita.

**Próxima hipótese:** ML.3.8 — benchmark de inferência semântica
offline em paráfrases e contradições com gabarito cego; manter a
alternativa de auditar a proveniência real das páginas antes de implantação.
