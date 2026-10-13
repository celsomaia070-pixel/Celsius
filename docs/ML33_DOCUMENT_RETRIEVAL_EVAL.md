# Celsius ML.3.3 — fontes, páginas e distratores sintéticos

Data: 13/10/2026. **Estado: ensaio local em validação; sem mudança no RAG de produção.**

## Objetivo

Medir a precisão por passagem e página sobre o RAG original (ai.rag.RAGService),
com SQLite local, embeddings e BM25, mas **apenas manuais fictícios temporários**.

- Dez manuais inventados, quatro páginas sintéticas em cada um, 40 páginas no total.
- Vários trechos por página, conforme o particionamento semântico existente.
- Revisões conflitantes de estoque e agenda; perguntas de página exata,
  paráfrase, revisão divergente, distratores semelhantes e perguntas sem suporte.
- Recuperação densa e híbrida na mesma coleção; reranking real só em ML.3.4.

## Interpretação

Hit@1, Hit@3 e MRR@3 conferem o **identificador exato da página de origem**.
Perguntas sem resposta existente têm denominador separado: o benchmark mede
quantas ainda recebem alguma passagem, sem declarar relevância automaticamente.

O benchmark representa páginas sintéticas por nomes de fonte explícitos,
no formato ml33_<manual>_pNN. O fluxo habitual do Celsius apresenta fonte e
número de trecho, mas **não comprova página original de PDFs reais**.
É necessário trabalho específico de ingestão e proveniência antes de oferecer
citação de páginas reais. Resultados sobre texto inventado não equivalem a
qualidade acadêmica, sucesso da resposta final ou segurança universal.

## Isolamento e reprodução

O ensaio exige --run, usa diretório e configurações temporárias, bloqueia
conexões de rede, não executa ações nem lê documentos reais, desliga o
classificador ML.2 e a decisão automática no ensaio. Para evitar quarenta
chamadas de codificação independentes, a medição principal gera trechos com o
**particionador original do Celsius** e os grava no **mesmo SQLite vetorial**,
mas codifica os trechos sintéticos em lote. Portanto, a medição de preparação
é experimental e **não equivale ao tempo da API de indexação de produção**. O relatório é JSON
somente sob .tmp/ml33, exige novo nome para evitar sobrescrita e inclui
apenas IDs sintéticos, contagens, latências, memória e hashes.

Arquivos:
- scripts/benchmark_ml33_document_retrieval.py
- tests/test_ml33_document_retrieval.py
- .tmp/ml33/ml33-batched-20261013.json (relatório local, não versionar).

Comandos para reprodução:

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml33_document_retrieval.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml33_document_retrieval.py --run --output .tmp/ml33/ml33-repeticao.json

Evitar benchmarks simultâneos de embeddings. Medições são isoladas e não são
SLA de uma resposta completa do aplicativo.

## Pendências e critérios

1. Completar baseline de recuperação real: número de trechos, qualidade por
   grupo, p50/p95 e custo de indexação.
2. Registrar falhas como falhas; não reduzir o corpus para inflar as métricas.
3. Futuro: documentar revisão, página real e autorização de fonte (inclusive
   revogação e dados alterados após indexação) antes de mudar a produção.
4. ML.3.4 só avalia reranker offline se já disponível em cache e com custo
   justificável. ML.2 fica sem ativação automática, e os rascunhos de outras
   frentes seguem preservados.

## Resultados reais — corpus ML.3.3 (13/10/2026)

Relatório existente em .tmp/ml33/ml33-batched-20261013.json, com
estado lógico **measured**, 10 manuais fictícios, 40 páginas, 120 trechos e
24 consultas por cenário (21 rotuladas com página correta e 3 negativas).
Embeddings Qwen3-Embedding-0.6B em CPU; nenhuma fonte privada aberta.

| Métrica | Denso | Híbrido BM25 + denso |
| --- | ---: | ---: |
| Hit@1 (página exata) | 17/21 = 80,95% | 18/21 = 85,71% |
| Hit@3 (página exata) | 20/21 = 95,24% | 20/21 = 95,24% |
| MRR@3 | 0,8810 | 0,8968 |
| Latência p50 consulta | 418,466 ms | 434,319 ms |
| Latência p95 consulta | 536,259 ms | 544,453 ms |
| Consultas sem suporte que receberam candidatos | 3/3 | 3/3 |

| Categoria | Denso Hit@1 / Hit@3 | Híbrido Hit@1 / Hit@3 |
| --- | --- | --- |
| Página exata (6) | 100% / 100% | 100% / 100% |
| Paráfrase (6) | 66,67% / 83,33% | 83,33% / 83,33% |
| Revisão conflitante (5) | 60% / 100% | 60% / 100% |
| Distrator similar (4) | 100% / 100% | 100% / 100% |

**Falha reproduzida:** caso P04 ("quanto dura a formação inicial?")
não ofereceu a página esperada, ml33_formacao_r1_p01. Ambos os modelos
priorizaram trechos sobre prazos de agendas em suas três primeiras posições.
A ambiguidade entre duração de formação e antecedência de agenda merece
corpus independente e classificação de contexto antes de ajustar pesos.

**Limite de abstenção:** todas as três perguntas cuja resposta estava
ausente ainda retornaram três trechos. O RAG não comprovou que sabe dizer
"não há fonte suficiente". Uma resposta final segura precisa conferir
fundamentação antes de usar os trechos como evidência; Hit@3 sozinho não
aprova essa etapa.

**Custo da preparação isolada:** 120 vetores codificados em lote em
538.353,586 ms (aproximadamente 8 min 58 s), preparação de chunks em
1,256 ms, gravação SQLite em 8,838 ms. O carregamento do modelo nesta
execução foi 1.138,753 ms porque o runtime já estava aquecido; essa
observação não representa carga fria. RSS amostrado do processo inteiro
atingiu 2.213.318.656 bytes (~2.111 MiB), sem VRAM medida.
A execução total observada foi 560,256 s. Os tempos de consulta foram
medidos **após** a indexação; não somar etapas sobrepostas como se fossem
latências do usuário.

**Limitação da execução:** as 48 buscas concluíram e as métricas foram
gravadas em JSON, mas o processo terminou com código 1 quando o Windows
impediu a exclusão de um SQLite temporário ainda bloqueado. Os números
salvos são medições reais; o status final do comando NÃO foi sucesso.
O script foi ajustado posteriormente para tentar coleta de lixo e
registrar explicitamente se a limpeza temporária ocorreu; esse reparo
passa por teste simulado de CLI, mas o benchmark real de nove minutos
não foi reexecutado após o reparo.

**Gate:** ML.3.3 é um **baseline experimental**, não melhoria ativada nem
aceite de páginas de PDF real. Falta validar proveniência com páginas reais
autorizadas, dados alterados, revogação, abstenção e qualidade da resposta
em teste separado. Não modificar seleção ou políticas da aplicação com
base somente nessas 24 questões.
