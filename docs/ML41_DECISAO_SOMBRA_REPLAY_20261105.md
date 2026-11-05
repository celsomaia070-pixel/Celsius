# Celsius ML Intelligence — ML.4.1 replay de decisão em modo sombra (05/11/2026)

## Objetivo e escopo

Iniciada a ML.4.1 do plano, **sem ativação no chat**. O novo script `scripts/benchmark_ml41_decision_shadow.py` executa um replay offline e somente leitura dos **115 exemplos sintéticos existentes** do Golden Set em `evals/cases.py`. A simulação combina a classificação determinística de `core.message_intent.classify_intent` com os nomes de ferramentas propostos pelo seletor lexical atual `evals.harness.select_lexical_only`.

O caminho não chama nenhuma ferramenta, não acessa estoque, memória, documentos privados, conversa, rede, LLM ou encoder. Não aplica o candidato a um turno real, não modifica as configurações persistidas, não concede permissões e não muda a resposta ao usuário. Sua saída JSON contém somente contagens agregadas, versões SHA-256 dos arquivos-fonte e sinalizadores de segurança, **sem texto dos prompts, argumentos, respostas ou dados do usuário**.

Por padrão, executar o script sem argumentos **não realiza o replay**. Comando de demonstração offline:

```powershell
cd E:\PythonProjectCELSIUS
python -m scripts.benchmark_ml41_decision_shadow --run-offline
```

## Política de proposta inerte

- Mensagens gerais, sociais e comandos explícitos de controle **não** recebem ferramentas propostas no mecanismo experimental.
- Mensagens operacionais de leitura ou tarefa podem receber **no máximo seis nomes distintos**, já recuperados pela camada lexical existente. Isso não significa que sejam autorizados, corretos ou executáveis.
- Cada proposta indica explicitamente `requires_policy_and_schema_validation` e `effect_permitted=false`, `tool_executed=false`, `production_routing_changed=false`.
- A ML.4.2 (checagem determinística de schema, permissões, contexto permitido e parâmetros) **não está implementada neste protótipo**. Esta etapa ML.4.1 tampouco faz habilitação de leitura de baixo risco, que pertence à ML.4.3 e depende de gates independentes.

## Resultado observado — não usar para tuning e alegar independência

A primeira execução offline, usando **somente seleção lexical** (sem similaridade densa/híbrida), apresentou:

| Indicador | Resultado |
| --- | ---: |
| Casos sintéticos do Golden Set | 115 |
| Casos rotulados com ao menos uma ferramenta esperada | 104 |
| Casos em que ao menos uma ferramenta esperada foi proposta | 52/104 (50%) |
| Casos positivos sem ferramenta correta proposta | 52 |
| Casos explicitamente sem ferramenta esperada | 11 |
| Falsos positivos nesse subconjunto sem ferramenta | 0/11 |
| Ferramentas executadas, permissões criadas | 0, 0 |
| Modificação do roteamento do produto | não |

O indicador de 50% é apenas um **acerto de disponibilidade de ferramenta sugerida** e não mede precisão semântica de argumentos, autorização da conta, execução bem-sucedida ou qualidade de respostas. O conjunto está observado e **não pode ser reutilizado como holdout independente** após alterações calibradas nesses erros. A próxima comparação deverá separar dados de desenvolvimento/validação e um novo teste independente, com orçamento e gates definidos antes da execução.

## Verificação técnica

- Novo `tests/test_ml41_decision_shadow.py`: **16/16 testes aprovados**, com casos de controle, saudações, leitura, tarefa, deduplicação, limites, dados inválidos, ausência de execução e ausência de texto dos prompts no relatório. Uma primeira tentativa encontrou importação inválida quando o arquivo era chamado diretamente (em vez de como módulo); erro corrigido, e os 16 testes foram repetidos com êxito.
- Ruff (formatação e lint) aprovado.
- O conjunto testado é sintético pré-existente. **Nenhum modelo foi treinado**; nenhuma avaliação humana foi simulada; ML.3/V1–V4 segue sem homologação.
- A entrega é **ML.4.1 parcial (replay offline)**. Ainda faltam modo sombra de ciclo de chat em produção desligado por padrão, paridade de seleção com escopo de conta, métricas sob carga e revisão de segurança para integrar ML.4.2/4.3.

## Próximo recorte permitido sem revisão humana

Comparar, em ambiente isolado, a estratégia lexical com os resultados de recuperação híbrida já registrados e testar invariantes de classificação e política usando corpus sintético de **desenvolvimento**. Não promover modelos ou ferramentas e não reajustar limites com os 115 casos usados nesta observação. Os gates de avaliação independente V1–V4 e a decisão de uso real permanecem reservados.

## Regressão ampliada de ML.2–ML.4

Execução conjunta das suítes de intenção, benchmark ML.2, recuperação de ferramentas, benchmark ML.3 e novo replay ML.4.1: **160/160 testes aprovados**. Os 16 testes específicos fazem parte desse total, não devem ser somados. Avisos de depreciação do `pytest-asyncio` sob Python 3.14 permanecem, mas sem falhas nos testes executados.
