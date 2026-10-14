# Celsius — ML.3.10: isolamento multiusuário do RAG e integridade do índice

**13/10/2026 — implementação local na branch agent/consolida-web-seguranca.**
**Segurança multiusuário no cenário sintético validada; proveniência do PDF
original e migração legada ainda PENDENTES de homologação.**

## Problema reproduzido em ML.3.9

O RAG compartilhava um índice local rag_vectors.sqlite3 para todas as contas
com acesso ao módulo knowledge. Uma conta B com permissão do módulo podia
recuperar texto da conta A. A proteção por módulo não selecionava
proprietário dos trechos, tampouco o BM25 restringia o catálogo.

Relatório anterior: .tmp/ml39/real-audit-inventory-20261013.json
(another_authorized_knowledge_user_saw_other_owners_passage=True).

## Correção efetiva implementada

- ai/rag.py e core/rag_isolation.py: seleção de banco SQLite por
  Principal.id **autenticado pelo contexto confiável**, nunca por owner_id
  vindo do usuário/modelo. Para contas autenticadas, caminho
  data_dir/rag_account_indexes/<SHA256('celsius:rag:v1:'+principal.id)>.sqlite3.
  O caminho não contém dados pessoais nem nomes fornecidos por clientes.
- Identidade local legada ('local') **preserva seu banco original**
  data_dir/rag_vectors.sqlite3, sem copiar ou apagar dados existentes.
  Nenhum dos índices das contas autenticadas abre/migra automaticamente
  o índice legado. Os documentos antigos não são atribuídos por suposição.
- Uma mesma instância RAGService que alterna contas reinicializa
  a referência ao banco e zera todas as entradas BM25 da conta anterior.
  Busca densa, busca híbrida, indexação, listagem, sumários e exclusão
  resolvem o escopo antes de consultar o armazenamento.
- core/vector_store.py: get_by_ids executa leitura parametrizada dos
  IDs atuais no SQLite antes de liberar trechos. A rotina de busca
  descarta passagens antigas, excluídas, adulteradas ou fora de escopo,
  antes de enviar ao reranker/decisor e, novamente, antes de montar
  o contexto final.
- Ao finalizar busca, o RAG revalida principal e acesso ao módulo
  knowledge (incluindo o resolver de permissões); mudança ou revogação
  no meio da consulta não libera a resposta antiga. A revalidação
  considera o SQLite corrente mesmo se outra instância removeu o trecho
  depois da construção do cache BM25.
- Indexação carimba owner_id, rag_scope_version=1, chunk_sha256,
  index_source_sha256 e estado explícito de que página/arquivo PDF
  não foram verificados. Campos reservados enviados via metadata
  não substituem esses valores.
- Em caso de falha do encoder, a nova indexação não apaga a versão
  anteriormente persistida. Reindexação bem-sucedida remove chunks
  obsoletos da mesma conta/nome após persistir os novos.
- get_by_ids evita uma consulta completa do índice para revalidar
  um pequeno número de trechos candidatos. A distância/cosseno
  continuam calculados sobre o índice **da própria conta**.

## Revogação demonstrada e seus limites

No teste com SQLite real descartável, remover documento sob a conta A
exclui os seus vetores. Eles não reapareceram após reabrir o serviço.
A conta B não conseguiu remover ou consultar o documento da conta A.
Um segundo serviço da mesma conta, com ranking já aquecido, também
não retornou os dados apagados. Se o módulo for revogado durante a
consulta, a entrega da resposta é bloqueada.

**Não é uma política completa de retenção ou revogação dos arquivos
originais:** o mecanismo remove apenas o índice vetorial; a biblioteca
de documentos e outros repositórios têm seus próprios fluxos. Uma
reindexação futura *autorizada* pode recriar o trecho a partir da fonte,
e a instalação legada 'local' ainda pode reconstruir dados do catálogo
histórico em seu caminho antigo. Não existe nesta etapa um ledger
imutável de tombstones ou integração plena com exclusão de arquivos.

O valor revoked fornecido manualmente em metadados não é um token
confiável de revogação: o controle demonstrado usa a **exclusão do
registro vetorial** e a **revalidação de permissões**.

## Proveniência verificável: limite explícito

SHA-256 de chunk_sha256 confere o texto **armazenado** com o hash
gravado na indexação; index_source_sha256 registra o digest do texto
total entregue ao RAG, após extração/normalização prévias.

Não é atestado dos bytes do PDF original, não comprova página
física/revisão imutável e não autentica modificações coordenadas
de texto+metadados por quem controla o SQLite. Essas alegações
**não devem ser apresentadas como verificadas**. Os campos
page_verified e source_file_verified permanecem False.
A formatação de citação de RAG continua baseada em nome e índice
do trecho, sem declarar páginas físicas verificadas.

## Avaliação de regressão

Runner: scripts/benchmark_ml310_isolation.py (inativo sem --run).
- A auditoria usa RAGService.search_context real com SQLite real
  temporário, principal/ModuleAccessGrant reais e vetores simulados.
- Múltiplas contas, mesmo nome de arquivo, troca de dono com instância
  compartilhada, cache BM25, busca híbrida, consulta densa, exclusão,
  metadados falsificados, substituição de texto, revalidação pós-busca,
  fonte legada, falha de encoder e múltiplas instâncias.
- Resultados sintéticos não contêm documentos/contas reais, não fazem
  download, não alteram produção e não acionam ML.2 nem NLI.

Relatório principal: .tmp/ml310/isolated-rag-20261013.json

| Gate | Resultado |
| --- | --- |
| Mesma conta ainda recupera seu trecho | PASS |
| Conta B não vê trecho de A | PASS |
| Conta sem permissão de knowledge é negada | PASS |
| Exclusão retira fonte da busca | PASS |
| Fonte não reaparece ao reiniciar o serviço | PASS |
| Conta B não remove documento da conta A | PASS |
| Origem e hash do texto entregue ao índice | PASS |
| Página e bytes do PDF de origem | **NÃO VERIFICADOS** |

Custo do ensaio completo ~8,20 segundos; pico RSS amostrado ~521 MB;
esses valores incluem importações/inicialização de testes e não são
latência SLA ou desempenho sobre 100 mil documentos.

Reprodução:

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml310_rag_isolation.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml310_isolation.py --run --output .tmp/ml310/outro-ensaio.json

## Plano de migração e gates para liberar clientes

1. **Não mover automaticamente o banco antigo.** Inventariar e
   identificar a titularidade das fontes antigas a partir da biblioteca
   original e dos registros confiáveis. Em caso de ambiguidade,
   quarentena e reingestão pelo dono mediante autorização explícita.
   Preservar backup/rollback do legado e verificar hash de origem.
2. Vincular a ingestão do PDF ao arquivo original, revisão e número
   de página real, registrando checksums por página e por fragmento
   e comprovando-os novamente na recuperação. Ajustar citações
   somente quando essa cadeia for demonstrada.
3. Integrar remoção/revogação da biblioteca original a tombstones
   de fonte, remoção dos vetores e invalidação de cache. Testar
   reindexação após revogação e contas desativadas.
4. Executar testes de concorrência multithread/multiprocesso com
   troca de conta, permissões mudando em voo, SQLite em caminhos
   normais, isolamento de origem por usuário e revisão contraditória.
5. Medir custos com bases maiores, inclusive reconstrução BM25 e
   múltiplas contas; avaliar filesystem ACLs, backup/restauração,
   limpeza de conta e impacto na experiência antiga.
6. Auditar fluxos que ainda possam ler documentos por outros
   módulos (biblioteca, arquivos e anexos). A presente correção
   vale **somente** para o componente RAG.
7. NLI ML.3.9 continua bloqueado por inexistência de modelo completo
   em cache. Não ativar verificadores NLI, reranker ou ML.2
   automaticamente.

**Conclusão:** a exposição entre contas no índice compartilhado
da ML.3.9 foi eliminada nos testes sintéticos, com índices reais
isolados. Não declarar **produto todo** multiusuário homologado
sem os gates acima e sem autorização de implantação.
