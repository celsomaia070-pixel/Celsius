# Referência empresarial — E0

Data: 07/10/2026. Escopo: inventário, contratos e medições sintéticas locais.
Este documento acompanha E0.1/E0.2 de `PLANO_EVOLUCAO_EMPRESARIAL.md`.

## Entregas implementadas

- `scripts/enterprise_baseline.py`: comando único com inventário e seleção explícita de testes
  e medições. Tem prazo máximo por subprocesso e não inicia inferência por padrão.
- `evals/enterprise_baseline.py`: lê declarações por AST, sem importar executores/modelos;
  registra versões, hardware detectado e hashes das fontes no estado de trabalho.
- Preferências, perfil e arquivos usados pelos testes são isolados. O relatório não contém
  respostas, documentos, variáveis de ambiente, tokens de canais nem mensagens de falha completas.
- XML de testes é temporário e privado; somente contagens e nomes fixos de funções são conservados.
  Falha e timeout deixam o comando com resultado reprovado, sem transformar tentativa em sucesso.
- Dez testes do golden set que carregam o codificador real receberam `slow` e `real_model`.
  Seis verificações leves continuam na bateria rápida. Nenhuma asserção foi removida.
- Benchmark de identidade/capacidades agora permite 1–100 amostras, padrão 30, com percentil
  calculado proporcionalmente à quantidade de amostras.
- Recusa do navegador agora produz `ToolResult` de falha. Preservadas a validação de URL e a
  confirmação antes de abrir. Nenhum navegador externo foi aberto na validação com mocks.

## Como executar

Os caminhos de saída precisam estar dentro de `data/enterprise_baselines`, que é armazenamento
local ignorado pelo Git. Identificadores de execução devem distinguir antes/depois e ambiente.
Não publicar esses relatórios sem conferir seu conteúdo; eles são registros internos de engenharia.

```powershell
# Somente inventário: não executa ferramentas de negócio nem carrega o modelo.
.\.venv\Scripts\python.exe scripts\enterprise_baseline.py --output data/enterprise_baselines/inventory.json

# Contratos isolados + coordenador/persistência, sem LLM.
.\.venv\Scripts\python.exe scripts\enterprise_baseline.py --suite quick --measure fast --samples 30 --timeout 180 --output data/enterprise_baselines/quick-fast.json

# Suíte ampla de contratos, com o mesmo filtro e prazo explícito.
.\.venv\Scripts\python.exe scripts\enterprise_baseline.py --suite unit --timeout 240 --output data/enterprise_baselines/unit.json

# Arquivos e relatórios gerados com dados sintéticos, sem canal real ou inferência.
.\.venv\Scripts\python.exe scripts\enterprise_baseline.py --measure modules --samples 30 --timeout 180 --output data/enterprise_baselines/modules.json

# Codificador local real: execução separada e limitada; não é avaliação do LLM.
.\.venv\Scripts\python.exe scripts\enterprise_baseline.py --suite real-encoder --timeout 180 --output data/enterprise_baselines/encoder.json

# Só após conferir recursos livres e evitar disputa com o modelo do Celsius aberto.
# Usa o modelo já instalado/configurado; não baixa outro nem modifica preferências globais.
.\.venv\Scripts\python.exe scripts\enterprise_baseline.py --measure model --samples 30 --timeout 600 --output data/enterprise_baselines/model.json
```

O prazo é por subprocesso, não pela soma de testes + medição. A expiração termina somente o
processo criado pelo comando de referência e deixa o resultado incompleto. O serviço do usuário
não é encerrado. XML temporário e conversas sintéticas são removidos ao término normal do comando.
Não interromper o comando principal à força se for possível esperar o prazo configurado.

A suíte rápida usa `not slow and not integration and not real_model`. O marcador não exclui
testes sozinho: `pytest` sem esse filtro ainda pode executar testes reais/lentos. Usar o comando
acima ou especificar o filtro apropriado. A suíte real seleciona explicitamente `real_model`.

## Inventário e capacidade efetiva

Inventário do estado inspecionado: 13 módulos do catálogo, seis modos e 42 ferramentas declaradas.
Memórias é uma fonte adicional, não um módulo independente do catálogo visual. A tabela abaixo
descreve declaração de capacidade; funcionamento completo precisa dos testes de E4–E6.

| Fonte/módulo | Evidência atual | Validação de E0 / limite |
| --- | --- | --- |
| Estoque | Sete ferramentas vinculadas à fonte | Contratos de acesso; relatório sintético; histórico completo e carga grande pendentes em E1/E7. |
| Clientes | Listar/cadastrar | Escopo testado; fluxo completo, filtros e relacionamentos pendentes. |
| Fornecedores | Listar/cadastrar | Escopo testado; durabilidade e dois processos pendentes. |
| Produtos e serviços | Listar/cadastrar | Declaração e escopo; cálculos e vínculos pendentes. |
| Orçamentos | Listar/cadastrar | Declaração e escopo; itens, totais e PDF reconciliado pendentes. |
| Agenda | Listar/criar/lembrete | Consultas e acesso testados; recorrência e carga por período pendentes. |
| Processos e prazos | Listar/cadastrar | Declaração e escopo; prazos e histórico completo pendentes. |
| Documentos | Biblioteca + ferramentas de arquivos/preenchimento | Formulário sintético; prova com PDF real e qualidade generativa pendentes. |
| Relatórios | Ferramentas derivadas de outras fontes | Autorização depende da fonte operacional; ausência de entrada própria em `_SOURCE_TOOLS` não significa ausência do gerador. |
| Memórias | Buscar/salvar | Escopo testado; continuidade e qualidade de fatos pendentes. |
| Financeiro | Cadastro genérico; sem fonte/ferramentas equivalentes no mapa | Capacidade agêntica parcial; não declarar módulo concluído. |
| Canais e notificações | Integrações/outbox; sem fonte equivalente no mapa | WhatsApp com mocks; QR, entrega real e recuperação pendentes. |

| Canal | O que foi exercitado | O que não foi medido |
| --- | --- | --- |
| Web | Coordenador, persistência e contratos locais | Latência HTTP/browser, renderização e concorrência de contas. |
| Windows | Contratos compartilhados; nenhuma janela nativa aberta pelo baseline | Partida da janela, fluidez visual e recursos sob carga. |
| WhatsApp | Ingresso/escopo em testes com mocks | Pareamento, ack e entrega na rede real. |
| Celular | Fluxos não executados nesta etapa | Voz, sincronização e interface móvel. |

## Medição e interpretação

- Identidade/capacidades: 30 amostras por frase, conversa sintética nova por amostra; tempo do
  coordenador inclui persistência. `TAREFA:` também é exercitado. Não mede entrega por rede.
- Relatórios/formulário: geração e leitura/verificação de arquivos reais sintéticos; três
  amostras por formato. Não transformar essas três amostras em comprovação de p95 empresarial.
- O benchmark nativo existente avalia carga fria, duas gerações curtas, cancelamento e uma pergunta
  no respondedor com rota fixa. `--samples` controla os casos sem modelo; não cria 30 execuções
  nativas. Essa medição exploratória não comprova taxa de sucesso de tarefas complexas.
- Versão do pacote ou detecção de placa não comprova offload. Confirmação das camadas, contexto
  efetivo, memória livre/picos e comparação CPU/GPU pertencem a E3/E7.
- Sem melhoria na decisão de negócio neste pacote, diferenças de tempo não podem ser atribuídas
  a uma otimização. Comparar cargas/ambientes iguais, com fonte e modelo versionados.
- Resultados incompletos, casos não executados e mocks ficam explicitamente identificados.

## Sobreposições e recuperação

O diretório tinha muitas alterações do usuário/OpenCode. Foram preservadas; não houve reset,
commit, instalação nem atualização de modelo. Cópias dos arquivos existentes de código/configuração
e do plano foram guardadas em `.tmp/enterprise-plan/E0-20261007`, sem sobrescrever uma cópia já
existente. As demais alterações no índice foram incrementais.

| Arquivo | Sobreposição encontrada | Mudança desta entrega |
| --- | --- | --- |
| `tests/test_golden_set.py` | Recarga/cache do codificador já modificados | Apenas marcadores nos testes que de fato carregam encoder. |
| `scripts/benchmark_agent_latency.py` | Diagnóstico e configuração de carga já modificados | Quantidade de amostras e cálculo do percentil. |
| `ai/tools.py` | Mensagem amigável de recusa do navegador já modificada | Mantido erro legível, acrescentada classificação estruturada de falha. |
| `pyproject.toml` | Sem alteração anterior identificada nesta rodada | Registro do marcador; sem alterar dependências ou filtro global do pytest. |
| Plano e índice | Documentação anterior com alterações locais | Registro de andamento e links, preservando o restante. |

O baseline registra hashes e status Git apenas das fontes selecionadas. Isso permite identificar
qual código foi medido, mas não equivale a backup de todo o diretório ou dos dados empresariais.

## Resultados e pendências

Referência antes da correção do navegador:
`data/enterprise_baselines/e0-before-2026-10-07.json`.
Contratos: **509 aprovados, duas falhas, 56,342 s**.
Identidade/capacidades: medianas de 147,73–162,85 ms, p95 de 165,99–272,36 ms; zero chamadas ao
modelo nos quatro casos. São medições desta execução, não comparação de ganho com a auditoria antiga.

Verificação direta da correção: **20 testes de navegador aprovados**; não houve abertura externa.
Testes do baseline + golden leve: **15 aprovados, dez reais não selecionados pelo filtro**.

Referência após a correção: `data/enterprise_baselines/e0-modules-2026-10-07.json`.
Contratos: **510 aprovados, uma falha, 55,194 s**. Relatório PDF: mediana 473,98 ms;
DOCX: 385,60 ms; formulário fornecido: 326,83 ms. Três amostras por formato, verificação de
arquivo real e preservação do modelo original; sem inferência e sem entrega por canal externo.
Esses números são anteriores à mudança da persistência do estoque e permanecem versionados.

Falha legada classificada: o teste espera bloqueio após mudança do JSON; o serviço aceita a nova
assinatura silenciosamente. Não foi demonstrada substituição de dados SQLite. E1 definirá aviso,
bloqueio/reconciliação e recuperação com regressões, preservando a compatibilidade intencional
para bases antigas sem assinatura. O teste continua existente e reprovado até resolver o contrato.

Não foi iniciada inferência nativa nem teste real do encoder nesta entrega: existe serviço Celsius
ativo, e não foi demonstrada disponibilidade livre de GPU para carregar outro modelo. A comparação
com modelo real deve ser feita em execução controlada de E3, sem disputa ou restart implícito.

E1.1 foi implementado após essa referência. Resultados, limitações de ativação e próximo pacote
**E1.2** estão em `enterprise-progress.md`. Manter a falha legada e a avaliação real visíveis.
