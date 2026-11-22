# ML.3.35 — ponte de proveniência gerenciada para fatos estruturados

Implementado em 27/10/2026 como entrada explícita experimental,
`core.rag_catalog.managed_structured_source`. Nenhum fluxo de chat ou busca
existente foi redirecionado para ela.

O método usa a conta atual e a autorização de knowledge para consultar um trecho
por ID. `LocalVectorCollection.read_passage` faz SELECT parametrizado em conexão
SQLite `mode=ro`, sem carregar vetores, encoder, reranker ou criar um índice.
Uma busca de outra conta ou índice ausente retorna vazio sem criar banco.
JSON de metadados inválido também não vira snapshot.

Somente trechos com `provenance_mode=managed` são elegíveis. É exigido ledger
existente e a mesma validação de proveniência já usada pelo RAG: registro/revisão,
hash do arquivo, hash do trecho e autoridade externa de revogação quando
configurada. Trechos legados sem essa prova não são promovidos a evidência
estruturada; o comportamento atual de busca de legados não foi alterado.

A revisão do snapshot incorpora o registro, a versão, o hash do arquivo e o
nome armazenado por meio de fingerprint. O texto também tem digest próprio.
O índice é relido após a checagem de proveniência, impedindo que uma exclusão
entre as duas etapas devolva o snapshot anterior. Identidade e permissão são
revalidadas na saída.

**A consulta pontual ao índice é somente leitura; a validação do ledger reutiliza
o SourceLedger existente, incluindo sua inicialização de esquema/ACL.** Não se
alega que todo o caminho evita essas rotinas de manutenção. Não há provisionamento
automático de autoridade externa pelo adaptador nem criação de ledger ausente.

## Regressões com dados isolados

Os testes usam SQLite e arquivos temporários reais, autoridade de revogação
provisionada apenas no diretório de teste e encoder simulado na indexação.
Durante a resolução, carregar encoder é proibido pelo teste.

Foram cobertos arquivo alterado, tombstone, vetor excluído, outra conta,
metadado inválido, trecho legado, SQL parametrizado, permissão negada antes
do banco e exclusão após a checagem de proveniência. Na integração com ML.3.34,
um callback de verificador simulado revoga o documento no ledger real e retorna
positivo; a revalidação impede a entrega. Esse callback não é um LLM real.

O adaptador não interpreta significado, não identifica fatos automaticamente e
não resolve conflitos entre duas fontes com o mesmo peso. Não abre acesso
entre contas nem implementa publicação empresarial compartilhada. Faltam parser
confiável, revisão independente dos requisitos/passagens e perfil operacional
aprovado. O controlador e o cache experimental continuam sem ativação no chat.

Validação conjunta final: **102 testes passaram**, com 4.836 avisos não
auditados, incluindo concorrência entre processos, cancelamento, dispositivos,
RAG e os novos componentes. Mypy passou nos quatro módulos de produção
alterados. CI global e o incidente nativo Qt permanecem abertos.
