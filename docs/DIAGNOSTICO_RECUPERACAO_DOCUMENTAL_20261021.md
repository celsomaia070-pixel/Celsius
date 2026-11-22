# Recuperação documental após queda do processo

Diagnóstico local em 21/10/2026, posterior à incorporação W18. Não há correção de recuperação incorporada neste documento.

Uma instância descartável recebeu um TXT fictício e foi mantida na extração por um processador de laboratório. O processo pai encerrou exclusivamente o subprocesso que acabara de criar, após confirmar os marcadores de submissão e extração. Depois da saída confirmada, uma nova instância do serviço abriu os mesmos dados sintéticos.

O arquivo original permaneceu íntegro, com SHA-256 idêntico, mas a listagem retornou **`status="Processando"` e `processing=null`**. O estado do registro é persistido, enquanto `_jobs` e `_latest_jobs` são dicionários em memória inicializados vazios. O botão de reindexação está desabilitado pelo status “Processando”. O ensaio anterior W5 cobre reiniciar o mesmo objeto servidor, sem demonstrar recuperação após morte do processo.

[Evidência sintética](../output/platform_document_process_crash_20261021/probe.json). O protótipo de diagnóstico está em `.tmp/probe_document_crash.py`. Não houve modelo, encoder ou indexação, nem encerramento de processos da instalação do usuário.

A ausência de um job na memória de um serviço, sozinha, não demonstra que outro processo não está trabalhando no mesmo diretório. Uma correção precisa definir posse durável do job, concorrência entre instâncias e reconhecimento de interrupção. Reenfileirar automaticamente um processamento antigo também exige revalidar usuário, permissões, versão e integridade da origem. Não fazer essa recuperação por mero efeito de uma consulta de catálogo.

Critérios da próxima etapa: queda controlada durante extração e indexação; arquivo e índice anterior preservados; estado honesto após nova inicialização; retry explícito autorizado; nenhum reprocessamento duplicado; isolamento entre contas; substituição/cancelamento mantidos; compatibilidade com o reinício do mesmo servidor. A persistência deve usar os helpers existentes. A implementação permanece pendente.
