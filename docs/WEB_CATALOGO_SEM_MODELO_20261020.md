# P0.W8 — abrir a biblioteca sem carregar o motor de IA

A listagem precisava apenas de metadados, mas o primeiro acesso criava o serviço
RAG e importava Torch/Transformers. Num catálogo gerenciado de seis documentos
e 53 trechos, a primeira chamada levou 9.237,563 ms sem profiler; chamadas quentes
levaram 104–106 ms. O profiler frio confirmou importações no caminho da listagem
(12.518,390 ms com sua própria sobrecarga). Não havia pesos de encoder carregados.

`core/rag_catalog.py` concentra o snapshot por conta e a conferência de trechos.
`ai/rag.py` delega os mesmos critérios de integridade ao helper compartilhado;
`core/documents.py` lê o catálogo sem criar o motor quando ele ainda não existe,
preservando serviços RAG injetados. Caminho validado, propriedade, hash do trecho,
prova atual da fonte e revogação permanecem conferidos, sem cache de validade.

Na candidata, o mesmo catálogo gerenciado abriu em **138,391 ms** sob profiler,
sem importar os módulos de IA. Essa leitura direta não mede HTTP ou concorrência
com o encoder. O alvo exploratório de 500 ms durante embeddings reais de W4
permanece pendente; não foi promovido a sucesso por esta medição sem contenção.

## Reprodução isolada e escala

O script público cria duas contas de teste lógicas com SQLite separado e textos
sintéticos não gerenciados, vetores determinísticos e nenhum arquivo de cliente.
Não equivale a ingestão/validação de cem ou mil PDFs nem a busca semântica medida.

| Medida (100 documentos por conta) | Antes | Depois |
|---|---:|---:|
| Primeira listagem | 9156.355 ms | 6.967 ms |
| RSS após menos RSS antes da listagem | 416.73 MiB | 0.34 MiB |
| Importou estrutura de modelos | Sim | Não |

A variação de RSS não é pico de memória nem VRAM. Uma rodada por versão não
define SLA ou percentis. Depois: **7/7 verificações** de contagem, isolamento,
motor não criado e cache experimental desligado.

Escala adicional: **1.000 documentos por conta** (2.000 linhas vetoriais ao todo),
listagens em 14.876 ms, 13.945 ms, 15.724 ms,
**7/7 verificações**. Mediu metadados; não processamento de 2.000 fontes reais.

Chrome com 1.000 entradas: **5/5 verificações**. Clique até observação das mil
linhas em 236.271 ms; filtro até a última entrada
em 51.022 ms; limpar filtro restaurou as mil.
Houve tarefa longa de **118 ms** durante a renderização,
mantida como deficiência de escala. Esses tempos incluem polling do harness;
não são medidas exatas de pintura ou capacidade de implantação.

## Regressões e limites

- **233 regressões finais aprovadas**, incluindo fontes alteradas,
  revogadas, trechos adulterados, caminho fora da pasta, contas e invariantes offline.
- Teste novo barra tentativas de importar o motor de IA ao listar as duas contas.
  O teste de caminho passou a interceptar o helper comum após a extração;
  a primeira rodada da candidata, com a interceptação antiga, foi preservada.
- Chrome com PDFs e embeddings locais reais, antes/depois de reinício:
  **13/13 verificações**, sessão, eventos, arquivos/hashes e tela preservados.
  Sem erros JavaScript ou QApplication; chat rápido sem GGUF.
- Revalidação posterior com encoder real: **9/9 verificações**. O documento de
  12 páginas conservou hash e 48 trechos verificados; a outra conta, autorizada
  a abrir a biblioteca, não listou/baixou/encontrou o documento. Não certifica
  cobertura integral de PDFs arbitrários ou de outros tamanhos.
- Experimento fora da produção: agrupar a inserção das linhas num fragmento
  de DOM não mostrou ganho. Duas rodadas originais: tarefas de 115/119 ms;
  duas candidatas: 117/117 ms. Mesmas cinco verificações funcionais aprovadas.
  A mudança JavaScript **não foi aplicada**; não se justifica por essas amostras.
- Mypy: **zero erros em 175 arquivos**; Ruff/formatação aprovados nos arquivos
  envolvidos. Não foi alterada regra de tipos ou default experimental.
- Suíte consolidada anterior a W8: **4.183 aprovados/3 ignorados/58 desmarcados**,
  cobertura de **78.48%**. A suíte posterior W8 terminou com **4184 aprovados/3 ignorados**, cobertura de **78.49%**.

[Consolidação com hashes](../output/platform_web_catalog_cold_20261020/P0.W8_results.json).
Todos os dados e relatórios usados são fictícios; os ensaios com alvos não
atingidos de W4 foram preservados. A descoberta de IP do helper LAN foi bloqueada
pela sonda offline nos ensaios com servidor, sem conexão externa de inferência.

## Repetição e reversão

```powershell
.venv\Scripts\python.exe scripts/benchmark_web_catalog_cold.py --run --documents 100 --output-dir output/catalog_nova_rodada
.venv\Scripts\python.exe scripts/benchmark_web_catalog_cold.py --run --documents 1000 --output-dir output/catalog_escala_nova
.venv\Scripts\python.exe -m pytest tests/test_document_catalog_lazy_import.py tests/test_document_listing_concurrency.py tests/test_documents.py tests/test_rag.py tests/test_hybrid_rag.py tests/test_ml310_rag_isolation.py tests/test_ml311_source_provenance.py tests/test_ml318_revocation_authority.py tests/test_module_access_ingress.py tests/test_resource_access.py tests/test_offline.py tests/test_web_service_restart.py tests/test_web_api.py -q -m "not slow and not integration"
git apply --reverse --check output/platform_web_catalog_cold_20261020/P0.W8.patch
```

O patch isola a extração em três arquivos de produção. Reverter somente W8,
preservando W4/W5 e trabalho anterior. As regressões novas devem voltar a expor
o carregamento indevido após a reversão; o teste de caminho precisa acompanhar
o módulo onde a função estiver definida. Nenhum schema ou dado foi migrado.

Próximos pontos: consolidar a suíte pós-W8, orçamentar renderização do catálogo
grande e progresso/cancelamento da indexação, mantendo a prova atual das fontes.
