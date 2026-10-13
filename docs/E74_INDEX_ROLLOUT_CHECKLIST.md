# Celsius E7.4 — critérios e plano de ativação dos índices parciais

Atualizado: 12/10/2026. **Status: laboratório concluído no escopo sintético; ativação real NÃO autorizada.**

## O que está implementado

O par opcional `business_records_valid_sort_e73` / `business_records_invalid_json_e73` acelera a paginação sem ocultar registros cujo `payload` não é JSON válido. A primeira consulta rejeita qualquer payload inválido **no módulo solicitado**, antes de devolver uma página. A escrita de JSON inválido continua possível e é detectada posteriormente, preservando o comportamento anterior.

A E7.4 acrescenta `drop_staged_indexes(connection)`, reversão transacional por savepoint, e o comparador `scripts/benchmark_e74_write_restore.py`, limitado a **bases fictícias de 1k, 10k ou 100k registros**. O comparador inclui operações INSERT/UPDATE/DELETE com COMMIT durável por transação, hashes completos de `id/module_id/payload`, backup SQLite online em WAL, restauração em outro banco e simulação de JSON inválido numa **cópia**. Não aceita caminho de entrada para bancos reais e não instala índices no startup.

Executar somente o experimento:

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe scripts\benchmark_e74_write_restore.py --rows 100000 --samples 30
```

O resultado JSON reside sob `.tmp/enterprise-plan`. Todos os diretórios e bancos do ensaio são descartáveis. Valores p50/p95 são latências locais de transações de um processo, com cache variável; não constituem SLA.

## Gates obrigatórios antes de oferecer ativação em base real

| Gate | Requisito observável | Situação até E7.5 |
| --- | --- | --- |
| G1. Integridade e reversão | Hash do conteúdo de todas as linhas idêntico entre regimes de índice, backup e restauração; `PRAGMA integrity_check=ok`; índices reversíveis sem tocar nos registros; falha no segundo DROP reverte o primeiro | Verificado em sintéticos; **não verificado na base real** |
| G2. Dados legados inválidos | INSERT/UPDATE de texto inválido continuam reversíveis; falha explícita de leitura, sem página parcial; corrupção preexistente preservada e visível em backup/restauração | Verificado em sintéticos |
| G3. Autorização/cancelamento/ordenação | Nenhuma mudança de permissões, módulo, Unicode, desempate por rowid ou cancelamento; testes dirigidos e regressão automatizada antes/depois | Testes E7.1–E7.5 no escopo automatizado; versão real pendente |
| G4. Concorrência operacional | Homologar escrita simultânea desktop/web, WAL, múltiplos processos, checkpoints, fechamento e recuperação de queda durante a criação dos índices | **E7.5: laboratório aprovado** com 4 writers/3 readers, WAL, checkpoint, snapshot de leitura e crash simulado; instâncias desktop/web reais ainda **pendentes** |
| G5. Desempenho e disco | Comparar p50/p95 em 1k/10k/100k, writes e reads, pelo menos três rodadas alternando ordem sem/com índice, espaço de backup, índice e WAL; limite provisório a debater: p95 da escrita com índice ≤2× o sem índice e acréscimo ≤5 ms por transação na máquina-piloto | Uma rodada por faixa não constitui aceite |
| G6. Plano de rollback físico | Ensaio de restauração a partir de backup de **cópia da base operacional**, com hash, prova de conteúdo, espaço livre e tempo de recuperação; janela sem escritores/serviços ativos | **Pendente** |
| G7. Responsável e aprovação | Aprovação humana explícita, registro do estado/versão, backup testado, manutenção agendada, plano de retomada e monitoramento pós-migração | **Pendente** |

**Bloqueio:** mesmo que os números de desempenho satisfaçam o limite provisório, G4 em serviços reais, G6 e G7 impedem ativação automática. E7.4 é um ensaio de decisão, não um instalador/migrador de produção.

## Procedimento proposto para piloto futuro — não executado

1. Congelar versão/commit, recolher aceite do operador e identificar todos os processos que escrevem no mesmo SQLite. Reservar janela sem execução de tarefas ou writers; não copiar arquivos `.db` isoladamente enquanto WAL está ativo.
2. Criar backup consistente pela API `sqlite3.Connection.backup`, em pasta privada sob política de paths/ACL; verificar o arquivo restaurando em uma **cópia isolada**. Guardar hash, quantidade de linhas, dados legados inválidos e esquema; confirmar `PRAGMA integrity_check`.
3. Na cópia, aplicar ambos os índices juntos via `create_staged_indexes` com savepoint; repetir leituras, escritas, Unicode, corrupção histórica, crash/recovery, cancelamento e carga concorrente. Obter autorização separada para qualquer migração física posterior.
4. **Somente após aprovação específica**, considerar ativação no banco operacional em janela de manutenção, com locks cooperativos, espaço para WAL/índices e ponto de retorno verificado. Nunca inferir que a existência de um índice implica dados íntegros.
5. Se houver regressão, interromper escritores, chamar `drop_staged_indexes` de forma transacional no banco aprovado ou restaurar a cópia aprovada conforme o incidente. Validar `integrity_check`, hash/contagem de linhas, históricos, índice e buscas. Manter logs sem segredos ou dados pessoais.
6. Liberar o piloto por etapas, verificando latência real, fila, erros SQL, disco, fragmentação/backup, lock contention e produtividade do usuário. Reversão em caso de falha de integridade, erro de corrupção oculto ou regressão relevante.

A implementação **não contém uma função de ativação silenciosa**, não instala índices no `BusinessRecordService._load()`, não reinicia processos nem acessa os cadastros do usuário. O trabalho de E5 sobre `Biblia.pdf` continua adiado; E6 WhatsApp físico e E7 benchmarks GGUF/RAG ainda precisam de homologação.
