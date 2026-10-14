# Celsius ML.3.5 — expansão de candidatos e auditoria de evidência

Data: 13/10/2026. **Resultado: experimento sintético concluído; sem rollout de produção.**

## Motivação

Na ML.3.3 o híbrido recuperou a fonte exata entre três resultados
em 20 de 21 consultas rotuladas. O caso P04 ("Quanto tempo dura a formação
de nível inicial?") ficou sem a fonte ml33_formacao_r1_p01 no top-3.
Na ML.3.4, o cross-encoder real foi bloqueado pela falta de modelo em
cache. Reordenar os três resultados existentes não pode recuperar P04.

Este pacote examina uma **segunda via de recuperação de fontes** usando
BM25 lexical leve para complementar, e não substituir, o conjunto real de
candidatos medido anteriormente. Inclui diagnóstico de ausência de
correspondência lexical; **não implementa abstenção automática**.

## Execução isolada e reprodutível

Script: scripts/benchmark_ml35_evidence_candidates.py.

O script valida o relatório JSON autêntico da ML.3.3 por
hash de corpus, rótulos sintéticos e identificadores válidos, usando a
validação introduzida em ML.3.4. Constrói índice BM25 **somente** com
títulos e parágrafos de fatos de 40 páginas fictícias (não com
documentos reais nem com os trechos extensos de aviso comuns em todas).
Preserva exatamente as três posições do baseline denso/híbrido, inclusive
passagens repetidas da mesma página; novas fontes com pontuação lexical
positiva entram **apenas depois** dessas posições, até o limite 6 ou 10.

Nenhum encoder, reranker ou LLM é carregado; nenhum banco produtivo,
conta, arquivo privado, índice operacional, função de execução ou rede é
tocado. Não altera ai/rag.py, permissões, configuração, ML.2 ou main.
Saídas sob .tmp/ml35, nunca sobrescritas e sem textos de usuário.
Todos os resultados de "Hit" com k>3 são **cobertura de candidatos**,
não melhoria da ordenação ou de respostas completas.

## Resultados em conjunto histórico de referência

Relatório: .tmp/ml35/lexical-expanded-20261013.json
(24 perguntas; 21 com página correta, três sem suporte).

| Política | Hit@3 exato | Hit@6 exato | Hit@10 exato | Média candidatos |
| --- | ---: | ---: | ---: | ---: |
| Denso original | 20/21 = 95,24% | 20/21 = 95,24% | 20/21 = 95,24% | 3,000 |
| Denso + lexical (limite 6) | 20/21 = 95,24% | 21/21 = 100,00% | 21/21 = 100,00% | 4,667 |
| Híbrido original | 20/21 = 95,24% | 20/21 = 95,24% | 20/21 = 95,24% | 3,000 |
| Híbrido + lexical (limite 6) | 20/21 = 95,24% | 21/21 = 100,00% | 21/21 = 100,00% | 4,625 |

P04: o complemento BM25 sobre títulos e regras sintetizadas colocou
ml33_formacao_r1_p01 como a **primeira fonte lexical**; ao anexá-la
ao híbrido ela apareceu na **quarta posição**, após as mesmas três
páginas que o baseline já oferecia. Nenhuma alteração na ordem dos três
primeiros é alegada. O ganho de 95,24% para 100% é limitado a este
corpus pequeno e apenas à possibilidade de encontrar a fonte no pool.

Comparação lexical **isolada** (sem modelo denso): no Golden Set sintético,
Hit@1=13/21 (61,90%), Hit@3=17/21 (80,95%) e Hit@10=18/21
(85,71%). A heurística lexical sozinha **piora** a cobertura e não deve
substituir a busca original. Nas 24 perguntas, a avaliação das consultas
lexicais em RAM durou ~2,94 ms ao todo; não é latência da aplicação,
não inclui a preparação do encoder nem a seleção posterior de fonte.

## Validação adicional, não usada no baseline de ML.3.3

Nove perguntas sintéticas novas sobre os mesmos dez manuais: seis com
página correta e três sem resposta. O índice lexical isolado acertou
Hit@1=3/6 (50,00%) e Hit@3=4/6 (66,67%). Não encontrou H04
("volume raro") e H05 ("rota azul") entre seus candidatos até top-10,
ilustrando a fragilidade da correspondência de palavras diante de
paráfrases.

O sinal "nenhum documento com pontuação lexical positiva" marcou
N01–N03 e H07–H09 (seis perguntas sem resposta), **mas também**
gerou falsos alertas nas perguntas válidas P01, H04 e H05.
Portanto, nem esse sinal é prova de ausência de fonte, nem uma
pontuação lexical positiva é prova de que a fonte sustenta a resposta.
Além disso, o top-3 real do RAG continua retornando três páginas
para N01–N03: **não existe abstenção operacional implantada**.

## Próximos gates

1. Medir fontes até k=6–10 no pipeline de recuperação **real**, com
   passagens e autorização de origem, em corpus sintético maior e
   validação cega; o relatório atual combina um top-3 real guardado com
   busca lexical por páginas, não o pipeline completo.
2. Avaliar seletor de evidências separado e passagem correta para
   resposta, sem vazar documento entre usuários; páginas e versões
   com proveniência real continuam pendentes.
3. Projetar política de resposta "evidência insuficiente" validada com
   falsos positivos/negativos e calibração independente. **Não**
   ativar heurística lexical sozinha, pois rejeitaria respostas válidas.
4. Modelos de reranking somente quando explicitamente autorizados,
   totalmente em cache offline, e com melhoria real suficiente para
   compensar custo e risco (ML.3.4 bloqueada).
5. Manter alterações pendentes do Codex/OpenCode e branch main intactas.

Reprodução, usando apenas relatórios sintéticos da ML.3.3 já presentes:

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml35_evidence_candidates.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml35_evidence_candidates.py --run --output .tmp/ml35/outro-ensaio.json

O script exige --run, impede caminho de saída externo e não sobrescreve
um arquivo existente. Relatório real somente sob .tmp/ml35.
