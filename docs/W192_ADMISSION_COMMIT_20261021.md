# P0.W19.2 — Admissão de origem e cerca de persistência (experimental)

Data: 21/10/2026. Escopo: biblioteca de documentos do Celsius, processamento e índice local. **Não habilitado na instalação normal.**

## O que foi implementado

1. **Posse conjunta por conta/nome de arquivo e por ID do documento.** O modo experimental `durable_reindex_ownership=True` passou a proteger `submit_upload`, `submit_reindex` e o caminho síncrono `import_path` (este reaproveita o upload protegido e aguarda seu worker). A chave de nome inclui a identidade da conta e o nome normalizado; processos participantes compartilham o mesmo lock por origem. Uma nova tentativa com mesmo nome é recusada *antes* de substituir o cadastro ou arquivo enquanto outra instância segura a posse.
2. **Verificação no limite do commit do vetor.** `_begin_job_commit` confirma que o claim persiste como ativo, com identidade, digest e `claim_id` originais, que o arquivo gerenciado pertence ao mesmo registro e que seu SHA-256 continua igual ao admitido. Falha impede chamar a escrita vetorial nessa etapa, inclusive quando a alteração ocorre depois de extrair o texto. O `RAGService` existente chama esse hook imediatamente antes de `collection.add`; há testes com RAG sintético sem encoder real.
3. **Término controlado.** Os dois locks persistem durante o trabalho, são encerrados em estado terminal e também são liberados ao cancelar uma tarefa ainda na fila. Uma importação protegida só retorna sucesso após confirmar no armazenamento que seu trabalho terminou.
4. **Recusa após queda.** Um subprocesso de teste submeteu um upload fictício e foi encerrado deliberadamente. Outra instância confirmou que a origem permaneceu íntegra e recusou upload e reindexação, sem tomar posse de claims ativos abandonados. Esse teste não encerrou nenhum processo real do usuário.
5. **Separação entre contas.** Duas identidades distintas podem indexar `mesmo.txt` independentemente; cada uma vê apenas seus próprios registros. Os locks de uma conta não bloqueiam a outra.

## Alterações de código

- `core/documents.py`: admissão experimental protegida de upload, reindexação e importação; associação e fechamento dos dois locks e validação de versão no commit.
- `core/document_job_ownership.py`: validação da identidade do claim durável imediatamente antes de persistir.
- `tests/test_document_commit_fence.py`: mudança de bytes, claim adulterado e arquivo de origem substituído durante o commit.
- `tests/test_document_upload_ownership.py`: conflito de nome, upload versus reindexação, queda sintética e isolamento de contas.
- `tests/test_document_import_ownership.py`: concorrência na importação e falha de processamento.
- Testes anteriores `tests/test_document_reindex_ownership.py`, `tests/test_document_job_ownership.py` e regressões de documentos mantidos.

## Limitações / critérios de segurança ainda abertos

**W19.2 NÃO está concluída.** Não há operação de recuperação administrativa ou retry explicitamente autorizado, transação única entre catálogo e índice vetorial, nem homologação de comportamento com encoder/modelo real. Um claim `active` depois da morte de um worker continua bloqueando nova indexação — decisão fail-closed intencional, que exige reconciliação antes de permitir reprocessamento. Não introduzir simples botão "tentar de novo" enquanto isso não existir.

O mecanismo só coordena instâncias participantes com o argumento experimental ativado, acessando o mesmo filesystem local. Processos legados, acessos externos ao armazenamento, rede compartilhada/multihost, alterações diretas no RAG e chamadas privadas de biblioteca não são cobertos. Em caso de erro depois de trocar a origem num upload, ainda falta desenho de rollback transacional completo que preserve a versão anterior. O fluxo padrão continua usando `durable_reindex_ownership=False` e não cria novos locks.

## Validação

Os testes direcionados desse recorte passaram, incluindo a queda sintética e o isolamento de contas. A regressão ampliada terminou com **121 testes Python aprovados e 102 JavaScript aprovados**, sem falhas; Ruff, formatação e diff-check aprovados. O Pytest registrou **7.957 avisos não auditados**. A evidência está registrada em `output/platform_w192_admission_commit_20261021/` (`python.log`, `python.xml`, `node.log`, `ruff.log`, `format.log`); conferir seus códigos de saída para aprovar a etapa. Teste web em navegador real, suíte Python geral e validação com encoder real ainda não foram realizados neste incremento.

**Próximo portão:** recuperação explícita só para reivindicações abandonadas comprovadas, com verificação de bloqueio entre processos, fonte/versão/hash/ledger, identidade e ACL atualizados, prevenção de operações legadas concorrentes, auditoria e rollback do índice. A reentrada deve ser atômica e não pode basear-se apenas em PID ou prazo de lease.
