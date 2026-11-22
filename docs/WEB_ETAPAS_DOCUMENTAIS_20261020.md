# Acompanhamento da fila documental — P0.W10

Incremento sobre W9 para a versão web. A biblioteca agora distingue **Na fila**, **Extraindo texto**, **Criando índice de pesquisa** e **Salvando resultado**, com tempos medidos de espera e processamento. Não utiliza percentual ou previsão de término.

## Implementação

`core/documents.py` adiciona fase, timestamps UTC e durações ao contrato existente de job. O relógio monotônico mede fila, processamento e total; ao concluir ou falhar, os valores ficam congelados. Os relógios internos não são serializados. A listagem inclui o job mais recente de cada documento gerenciado, após as checagens existentes da conta e da origem.

`core/web_api/static/app.js` mostra a etapa e segundos decorridos na linha da biblioteca. Eventos de etapa atualizam os metadados da linha sem reler o catálogo inteiro. A mudança documental continua recarregando os dados autoritativos; eventos antigos de um job anterior não substituem uma reindexação mais recente.

Não há nova extração, decisão de permissão, alteração na prova de origem ou mudança no encoder. A criação do índice inclui sua preparação/importação e execução; as chamadas nativas não fornecem um percentual verificável.

## Verificações

- Quatro cenários novos falham na versão anterior. Na candidata, **238 regressões aprovadas**, incluindo propriedade, isolamento RAG, revogação, processamento offline, catálogo sem importar o motor e reinício.
- Quatro testes JavaScript verificam fila versus processamento, compatibilidade sem metadados, atualização por evento e rejeição de evento antigo. Um teste Python os integra à suíte quando Node está disponível.
- Chrome, HTTP e extração de dois textos reais da fixture, com indexador determinístico retido: **9/9 verificações**. Extração e fila aparecem juntas; a criação do índice é observada antes da conclusão; ambos os originais conservam seus hashes, sem reload, erro JavaScript ou aplicação Qt.
- A primeira tentativa candidata teve 8/9: a fase de criação já estava visível, mas o harness consultou o sinal do indexador antes de terminar sua preparação. Essa tentativa foi preservada. O harness passou a aguardar esse sinal antes de liberar a retenção; a segunda passou.
- **238 regressões finais aprovadas**, mypy zero erros em 175 arquivos, Ruff/formatação/sintaxe JavaScript e reversão verificados. Revalidação separada com PDFs e embeddings locais reais: **13/13 verificações**, incluindo reinício, sessão, chat rápido e hashes, em `browser_real_pdf/restart_browser.json`. Não mistura os tempos do indexador determinístico com os do encoder real.
- Regressão geral posterior: **4.200 aprovados/3 ignorados/58 desmarcados**, sem falhas/erros, cobertura **78,56%**, gate de 50% aprovado, em `output/platform_web_post_progress_20261020`. Resultados e hashes: [P0.W10_results.json](../output/platform_web_document_progress_20261020/P0.W10_results.json). Essa execução precede W11; a suíte W9 de 4.195 aprovados precede W10.

As retenções são controles do ensaio: os segundos observados não medem desempenho do encoder. A comprovação visual e os jobs de ambas as importações estão em `output/platform_web_document_progress_20261020/browser_final`; logs e JUnit permanecem no diretório do incremento.

Ensaio repetível, em uma pasta nova:

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_web_document_progress.py --run --output-dir output/reensaio_etapas_novo
```

## Limites e reversão

Os metadados de jobs continuam em memória: sobrevivem a parar/iniciar a mesma instância, mas não prometem recuperação após reinício de processo ou máquina. Documentos antigos sem job em memória mantêm sua apresentação e seus arquivos. Não há cancelamento documental, nova cota, redução do tempo de embeddings nem homologação de grande acervo nesta etapa.

Patch isolado: `output/platform_web_document_progress_20261020/P0.W10.patch`, restrito aos dois arquivos de produção. A verificação reversa não altera arquivos:

```powershell
git apply --reverse --check output/platform_web_document_progress_20261020/P0.W10.patch
```

Preservar as personalizações anteriores da interface e os incrementos no catálogo e ciclo de vida. Durante uma reversão efetiva, os novos testes e o harness devem acompanhar a versão do contrato. Não houve ativação de defaults experimentais, migração, publicação ou exposição adicional de rede.
