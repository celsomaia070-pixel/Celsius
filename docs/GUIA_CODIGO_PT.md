# Guia de leitura do código do Celsius

Este guia organiza o projeto para quem está começando a programar. A regra é
seguir a mensagem desde a entrada até a resposta, em vez de abrir arquivos
aleatórios.

## Coluna vertebral

```text
main.py
  └─ ui/ ou core/web_api/
       └─ workers/ ou core/chat_service.py
            └─ core/turn_routing.py
                 ├─ resposta rápida
                 ├─ leitura direta autorizada
                 └─ ai/engine.py → ai/react.py → ai/tools.py
                                      ├─ core/llama_cpp.py
                                      ├─ ai/rag.py
                                      ├─ core/memory.py
                                      └─ processors/
```

`main.py` inicia a aplicação. A interface desktop fica em `ui/`; a interface
web e os endpoints ficam em `core/web_api/`. O trabalho demorado entra em
`workers/` ou no `ChatCoordinator`, para não bloquear a janela.

## O caminho de uma mensagem

1. `ui/`, web ou `core/whatsapp.py` recebe o texto e anexos.
2. `core/module_access.py` verifica se o pedido atual contém `acesse` e um
   módulo. Essa etapa não abre arquivo e não consulta a memória.
3. `core/message_intent.py` remove acentos, pontuação e o prefixo `TAREFA:`;
   depois separa conversa, pergunta geral, consulta de dados e tarefa.
4. `core/turn_routing.py` transforma a decisão em um `TurnPlan` único. O plano
   contém intenção, fontes autorizadas, caminho e argumentos da leitura direta.
5. Consultas exatas podem ir diretamente para `ai/tools.py`; perguntas gerais
   seguem para o modelo. Uma leitura sem acesso é recusada antes do modelo.
6. `ai/engine.py` monta o contexto restante. `ai/react.py` executa o ciclo de
   ferramentas quando a solicitação realmente exige planejamento.
7. `core/llama_cpp.py` transmite a resposta do modelo local. `TurnMetrics`
   registra as fases sem gravar o texto completo do usuário.
8. O worker publica chunks, estado, cancelamento e resultado para a interface.

## Como ler os arquivos principais

| Arquivo | Pergunta que ele responde |
| --- | --- |
| `core/message_intent.py` | Que tipo de pedido foi escrito? |
| `core/module_access.py` | O usuário liberou qual módulo nesta mensagem? |
| `core/turn_routing.py` | O pedido pode ser resolvido sem modelo? |
| `core/chat_service.py` | Como web e celular recebem o trabalho? |
| `workers/ai_worker.py` | Como a janela executa trabalho em segundo plano? |
| `ai/engine.py` | Como contexto, atalhos e ReAct são combinados? |
| `ai/react.py` | Como o agente escolhe ferramentas e encerra? |
| `ai/tools.py` | Qual função local realiza uma ação? |
| `core/tool_policy.py` | A ação é leitura, escrita ou destrutiva? |
| `core/llama_cpp.py` | Como o GGUF usa GPU, streaming e cancelamento? |
| `ai/rag.py` | Como documentos indexados são recuperados? |
| `core/memory.py` | Como fatos de conversas são armazenados e buscados? |
| `processors/` | Como cada tipo de arquivo é lido ou convertido? |

## Convenção de comentários

Os comentários explicam decisões e limites, principalmente: por que algo fica
antes do modelo, por que uma permissão é negada, por que um lock é necessário
e como o cancelamento é propagado. Nomes de funções, tipos e docstrings
explicam o que cada unidade faz. Comentários repetindo literalmente cada linha
deixariam o código mais longo e esconderiam a lógica; para estudar cada linha,
use o mapa acima e os testes correspondentes.

## Onde aprender pelo teste

- `tests/test_turn_routing.py`: frases equivalentes, módulos, acesso e caminho
  rápido.
- `tests/test_message_intent.py`: acentos, pontuação, identidade e intenção.
- `tests/test_module_access.py`: isolamento e permissões.
- `tests/test_local_source_reasoning.py`: memória local sem pesquisa web.
- `tests/test_agenda_chat.py`: leitura direta e cancelamento.
- `tests/test_model_messages.py`: formato aceito pelo modelo local.

Ao alterar uma função, leia primeiro seus testes, mude o menor bloco possível e
execute os testes do módulo antes da suíte maior. Não remova `data/`,
`backups/`, `resources/`, `voices/` ou modelos sem uma migração explícita:
esses diretórios contêm dados ou recursos de execução, não código morto.

## Ordem recomendada para apresentar o projeto

Comece pelo problema e pela mensagem. Mostre o `TurnPlan`, depois a política
de módulo, a ferramenta e finalmente o modelo. Essa ordem demonstra que o
Celsius não consulta tudo a cada pergunta e que o modelo não é responsável por
conceder acesso a dados privados.
