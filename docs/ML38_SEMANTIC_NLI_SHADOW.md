# Celsius — ML.3.8: similaridade semântica versus verificação de afirmações

**Data:** 13/10/2026. **Estado:** benchmark sintético offline e sombra,
não autorizado para responder ou recusar respostas na aplicação.

## Problema e hipótese

Na ML.3.7, o avaliador estrutural distinguiu quatro resultados de
46 exemplos controlados, acertou 42/46 e falhou em quatro paráfrases
com linguagem natural. Na ML.3.6, mera sobreposição lexical aceitou
indevidamente negativos com conteúdo tematicamente parecido.

A ML.3.8 testa se usar o **encoder Qwen3-Embedding-0.6B já em cache**
resolve essas falhas sem criar o problema inverso de **aceitar uma
afirmação falsa porque ela soa semanticamente parecida com o fato
verdadeiro**. A hipótese não pressupõe que o encoder possua inferência
de implicação (NLI). O benchmark **não gera respostas**.

## Checagem de modelos offline

Foram verificados config e pesos em cache dos modelos:
MoritzLaurer/mDeBERTa-v3-base-mnli-xnli,
joeddav/xlm-roberta-large-xnli,
facebook/bart-large-mnli e cross-encoder/nli-deberta-v3-base.
**Nenhum** tinha config/pesos locais. Não se fez download nem
inferência com eles. O Qwen3-Embedding-0.6B, usado pelo Celsius, tinha
config, tokenizer e pesos em cache; logo somente embeddings podem ser
testados de forma real nesta etapa.

## Experimento

- Dados sintéticos de ML.3.7: 18 passagens verificáveis, 46 casos,
  incluindo 4 paráfrases difíceis, contradições, falta de prova,
  documentos de outras contas, páginas falsas e revogação.
- Conjunto adicional separado, **20 casos novos** em português
  incluindo paráfrases verdadeiras, negação, trocas de números/unidades,
  conflitos, campo ausente e fatos semelhantes mas não sustentados.
- Cada passagem candidata é verificada primeiro usando o contrato
  de acesso/integridade **simulado** da ML.3.7: SHA-256, dono,
  permissão do ID, revogação, página, revisão e conteúdo original.
  Textos sem autorização **não são codificados como evidência candidata**.
- O encoder gera embeddings de afirmações e de versões estruturadas
  das passagens autorizadas. Mede similaridade de cosseno.
  **Similaridade nunca é considerada uma prova factual**.
- Teste de cinco limiares predefinidos: 0,50; 0,65; 0,75; 0,85;
  0,92. Cada limiar classifica apenas 'parece sustentar' versus
  'insuficiente'; **não tem como identificar contradição
  epistemicamente**. Medir falsas aceitações e falsas rejeições
  contra rótulos separados por conjunto original e adicional.
- O baseline estruturado da ML.3.7 é reportado lado a lado; não
  somar as avaliações nem calibrar um limiar com o holdout.
- Uma afirmação inválida ou sem fonte autorizada não chega ao
  cálculo de similaridade, mesmo que a frase pareça perfeita.

Implementação:

- scripts/benchmark_ml38_semantic_claims.py
- tests/test_ml38_semantic_claims.py
- docs/ML38_SEMANTIC_NLI_SHADOW.md
- relatórios apenas sob .tmp/ml38, ignorados pelo Git

## Limitações e regras de segurança

**Embedding textual não é NLI**: a similaridade com uma frase
afirmativa pode continuar alta se o usuário trocar 'dois' por
'quatro', dias por meses, r1 por r2 ou acrescentar 'não'.
Assim, uma alta pontuação de cosseno não autoriza 'suportado',
e um limiar alto pode perder paráfrases válidas.

Proveniência e autorização são dados totalmente simulados. O
mecanismo de verificação da ML.3.8 não está conectado ao RAG, ao
serviço real de usuários ou a documentos PDF com páginas físicas.
Textos/afirmações não são incluídos no relatório; apenas IDs dos
casos e pontuações de cenário sintético. Não existem dados
privados e não se usa rede.

A execução padrão (sem --run) não carrega modelos:

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml38_semantic_claims.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml38_semantic_claims.py --run --output .tmp/ml38/outro-teste.json

A saída precisa ser um novo JSON dentro de .tmp/ml38 e não
sobrescreve arquivos. Não modificar ML.2, ai/rag.py, políticas de
acesso, configuração de produção, branch main ou bases de clientes.

**Gate antes de rollout:** modelo NLI compatível com português
disponibilizado/validado offline mediante autorização explícita;
teste cego independente abrangente sobre paráfrases, negações,
números/unidades e conflitos; custo p50/p95 e RAM; revogação
e validação de proveniência real em ingestão e resposta; zero
aceitações indevidas nos casos críticos e limites de erro
explicitamente definidos. Nenhum threshold será aprovado
a partir de um corpus pequeno de autoria do avaliador.

## Resultados da medição real

Apenas anexar métricas observadas do relatório gerado com modelo
efetivamente executado; não converter simulações em resultados NLI.


## Resultados reais da ML.3.8 (Qwen3 local, CPU)

Relatório: .tmp/ml38/semantic-qwen-20261013.json
Estado medido: measured_real_cached_embedding_not_nli
São **46 casos originais** mais **20 novos**, total de **66**.
A comparação reutilizou 18 fontes totalmente inventadas da ML.3.7;
58 textos distintos foram codificados em lote. **Nenhum NLI real foi
carregado ou avaliado**. Os quatro modelos NLI testados estavam ausentes
do cache; o Qwen3 Embedding 0.6B estava disponível.

Na ML.3.7, o verificador estrutural acertou 42/46 (91,30%) no conjunto
original, falhando nas quatro paráfrases H01–H04. No conjunto adicional,
ele acertou somente 7/20 (35%): é limitado pela gramática, não por
dados ou hardware. Esse baseline estrutural aceita classe de
contradição e conflito, mas não generaliza a português livre.

A hipótese semântica foi **binária**: similaridade máxima de cosseno
da afirmação com um fato **autorizado** maior que o limiar significa
"parece sustentar", caso contrário "insuficiente".
Não existe saída "contradiz" ou "conflito" nessa hipótese. Rótulos
de contradição e conflito contam como **aceitação indevida** se
o classificador disser "sustenta".

| Limiar | Originais: suporta certo /16 | Originais: suporte indevido /30 | Novos: suporta certo /7 | Novos: suporte indevido /13 |
| --- | ---: | ---: | ---: | ---: |
| 0,50 | 16 | 18 | 6 | 7 |
| 0,65 | 14 | 17 | 4 | 4 |
| 0,75 | 14 | 15 | 1 | 0 |
| 0,85 | 13 | 13 | 0 | 0 |
| 0,92 | 13 | 12 | 0 | 0 |

O limiar 0,65 aceita indevidamente, entre outros, Q07 (mudança
do dia da contagem), Q11 (negação falsa), Q16 (revisão inexistente)
e Q17 (duas fontes conflitantes). Por exemplo, Q07 recebeu similaridade
~0,724 com sua fonte **contraditória** e Q11 ~0,691.
No limiar 0,75, o risco observado entre os novos desaparece apenas
à custa de rejeitar **seis das sete afirmações verdadeiras**. No
conjunto original, ainda ocorreram 15 falsas aceitações nesse mesmo
limiar. A pontuação sozinha não resolve verdade, negação, versão
ou conflitos.

A verificação **prévia** de proveniência/ACL simulada excluiu as
passagens dos casos Q18 (outra conta), Q19 (revogação) e Q20
(conteúdo realmente adulterado); sua pontuação semântica é nula
(None). O corpus original também contém outros casos sem acesso.
Isso protege o **ensaio**, não estabelece integração com a
autorização real da aplicação.

Custo observado: 58 embeddings em CPU em ~25.675 ms,
carregamento de modelo com runtime já aquecido ~1.219 ms,
comparações vetoriais ~1,02 ms no total; pico de RSS amostrado
~1.830.101.000 bytes (~1.745 MiB). Tempos não incluem resposta
gerada por LLM, pipeline completo RAG ou PDF real.

### Decisão

**A ML.3.8 está concluída como medição de um substituto barato,
não como avaliação de NLI real.** Nenhum dos cinco limiares foi
selecionado ou aprovado. Um encoder de embeddings não deve
autorizar resposta nem marcar contradições automaticamente.

Próxima etapa sugerida: gate de modelo NLI *real* (ou verificador
simbólico de domínio explicitamente limitado), com disponibilização
offline autorizada, calibração e holdout independentes, avaliação
de negações/quantidades/revisões conflituosas, autorização real
e limites rígidos de falsas aceitações antes de implantação.
