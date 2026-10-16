# ML.3.20 — cancelamento e orçamento do cache RAG integrado

Data: 14/10/2026. Base: `d560f85`, branch `agent/consolida-web-seguranca`.
Continuação de ML.3.19 e dos contratos de recursos/cancelamento de ML.1.
Cache permanece experimental e desligado por padrão. Sem ativação, migração,
modelos novos, dados de clientes, alterações de UI, commit ou push nesta rodada.

## Causas confirmadas e correções

`core/rag_experimental_cache.py` usava espera direta em RLock e não verificava
controle nas etapas de construção/varredura. Um cancelamento podia esperar
outra consulta terminar; deadline não era verificado entre lotes ou candidatos.
Agora usa `cancellable_lock`, verifica controle antes/depois de operações caras,
por lote de construção, por candidato e antes da entrega. Cancelamento/timeout
não provocam fallback nem conclusão de tarefa. Timeout na verificação de versão
não é confundido com snapshot obsoleto: matriz saudável não é descartada/recriada.

Construção interrompida fecha conexões, não publica matriz parcial e libera o lock.
Fechamento libera também matrizes, normas, IDs e contador de bytes, mesmo quando
um consumidor ainda guarda a instância. Cleanup continua funcionando sob contexto
cancelado; não foi transformado numa operação que pode desistir e deixar handles.

Havia outra falha de orçamento: `matrix[:len(ids)]` é uma view que mantém todo
o buffer original vivo. `self.matrix.nbytes` contava somente linhas aceitas, embora
as rejeitadas continuassem alocadas. O contador agora inclui o buffer completo
e normas, permitindo à LRU expulsar a conta anterior antes da próxima alocação.
Teste com duas contas, 33 vetores aceitos e 64 linhas rejeitadas por conta reproduz
essa situação; verifica descarte seguro, orçamento e ausência de resultado alheio.

Não há mudança na seleção/ranking, na regra “acesse”, ACL, fonte verificada,
revogação externa, opt-in ou fallback técnico. Controles existentes continuam
obrigatórios; fechar cache não revoga nem modifica dados de negócio.

## Evidência e limites

Nove regressões novas passaram com threads e SQLite reais temporários, embeddings
sintéticos: cancelamento/deadline enquanto outro worker segura o lock, cancelamento
após alocar, durante varredura e antes da entrega; timeout sem reconstrução;
liberação de arrays/handles; memória de views; integração sem fallback indevido.
O limite de dois segundos do teste de espera detecta bloqueio indefinido;
não é SLA de cancelamento da aplicação.

A primeira bateria ampliada no sandbox foi interrompida: havia erros de preparação
de fixtures e a limitação conhecida dos sockets internos do asyncio Windows.
Nova execução com temporários normais e sockets locais permitidos: 159 passaram,
um teste de fechamento WebSocket falhou com `concurrent.futures.CancelledError`.
Esse teste passou isolado em 2,35 s; alterações existentes no WebSocket foram
inspecionadas e preservadas. Não se atribuiu a falha ao cache nem se declarou
retroativamente aquela bateria aprovada. Reexecução final está em fechamento.

Evidências privadas: `.tmp/enterprise-plan/ML320-20261014`, snapshot de arquivos
anteriores e XML de testes. A suíte histórica do pacote ML.0 foi recuperada:
3.519 passaram/3 ignorados em 434,12 s em 13/10, com dez avaliações reais excluídas.
Ela não valida a árvore atual nem substitui a avaliação real separada de ML.0.

Cancelamento é cooperativo: uma operação NumPy, chamada SQLite ou verificação de
arquivo já iniciada não é interrompida no meio pelo Python. Controle é conferido
nas fronteiras seguintes; não se promete parada instantânea. Ainda faltam carga
integrada a 100 mil vetores, RSS multiusuário, teste com PDFs reais autorizados,
VRAM e procedimentos operacionais da autoridade externa. Orçamento de matrizes
não representa RSS total: Python, strings, SQLite e modelo também consomem RAM.

## Retomada

Próximo recorte: comparar busca original e cache integrado em corpus sintético
maior, vários usuários, orçamento/evicção, cancelamento e revogação durante carga,
com flag habilitada apenas na configuração descartável do ensaio. Não ligar em
produção antes dos gates administrativos de ML.3.19 e aceite do operador.
CI hospedado e classificação ML.4 continuam gates independentes; resultados de
laboratório não autorizam liberar módulos nem substituem avaliações reais.
