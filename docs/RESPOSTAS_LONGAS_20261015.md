# Correção de respostas cortadas — 15/10/2026

O ReAct limitava o chat a 1536 tokens inclusive para análises compostas; o teto
geral de 8192 não era o orçamento efetivamente oferecido. `finish_reason=length`
encerrava o chat ou pausava a tarefa imediatamente. Resumos diretos de anexos
também tinham um teto fixo de 256 tokens.

Análises, relatórios e sugestões de compra aproveitam agora o orçamento detalhado
existente: 3072 por padrão, respeitando tetos explícitos e contexto efetivo.
Consultas curtas mantêm a margem anterior. Resumo de anexo usa a política normal,
sem raciocínio oculto; o trecho de entrada continua limitado a 5000 caracteres,
com aviso de análise parcial quando aplicável.

Em corte real, `ai/response_continuation.py` permite até duas continuações de
redação (três chamadas no máximo), com teto agregado limitado por `num_predict`,
prazo/cancelamento herdados e nova contagem de contexto. Mantém histórico e
evidência, remove ferramentas das chamadas adicionais e não refaz consultas ou
efeitos. XML/chamadas incompletas não são continuados. Repetição, falta de espaço
e falha não são apresentadas como sucesso. O texto segue no mesmo fluxo, sem
inserir quebras arbitrárias em frases e tabelas.

Cancelamento fecha os streams e conserva o progresso. A bateria ampliada detectou
e corrigiu uma regressão: OperationCancelled do novo stream precisa seguir a
pausa/retomada já existente do ReAct, sem escapar como falha inesperada.

## Evidência

- 147 testes iniciais passaram. Integração ReAct comprova uma ferramenta executada
  uma vez, seguida de redação em duas chamadas, sem repetir a ação.
- Primeira bateria ampliada: 248 passaram/3 falharam. Corrigido cancelamento;
  dois casos dependiam de temporários fora do projeto e acesso ao lock no Temp
  do sandbox. Com temporários em outra raiz já autorizada: **251 passaram**.
- Após o ajuste final de recuperação para perguntas gerais: **78 testes
  posteriores passaram**, cobrindo respostas gerais, continuação e orçamento.
- Ruff/formatação dos sete arquivos Python deste pacote aprovados.

Ensaio real isolado carregou o GGUF, mas não concluiu em tempo útil e foi
encerrado. Não há resultado conclusivo de qualidade/velocidade; sua causa de
demora não foi determinada. Resultados com mocks não homologam o modelo real.
Evidências privadas: `.tmp/enterprise-plan/OUTPUT-20261015`.

Alterações anteriores foram preservadas. Sem commit/push, mudança de modelo,
dependências, dados empresariais ou configuração global. O backend já aberto
precisa ser reiniciado para carregar o código; recarregar apenas a página não
basta. Esse reinício não ocorreu, pois a árvore contém outros trabalhos ainda
em validação. Próximo: ativação e aceite real do pedido de estoque até o fim.

A ampliação de saída não cria histórico ausente nem transforma toda saída de
estoque em venda. Essa distinção deve permanecer explícita na análise.
