# Consulta de alunos no módulo Documentos — 15/10/2026

## Causa reproduzida

Pedido: `ACESSE DOCUMENTOS: liste todos os alunos registrados`.

A autorização era reconhecida e o prefixo retirado corretamente. O classificador
recebia a frase restante e o módulo liberado, mas não considerava essa fonte para
identificar uma consulta local. O resultado reproduzido antes da alteração foi:

| Campo | Antes | Depois |
| --- | --- | --- |
| Intenção | general | tools |
| Consulta documental necessária | não | sim |
| Modo automático | assistente | documentos |
| Única fonte autorizada | knowledge | knowledge |

Isso desativava a busca documental e a oferta de ferramentas pertinentes. O
modelo podia responder como um assistente sem acesso a arquivos privados.

## Alterações

- `core/message_intent.py` conserva a intenção de consulta recebida no escopo,
  mesmo sem repetir o nome do módulo na frase. Saudações e capacidades continuam
  no caminho rápido. Uma pista de fonte não concede autorização.
- `core/turn_routing.py` escolhe Documentos quando essa é a única fonte liberada
  e a consulta é documental. Preserva outro modo explicitamente escolhido e
  consultas que realmente pedem pesquisa web.
- `ai/react.py` consulta o catálogo autorizado antes da primeira resposta do
  modelo também em perguntas comuns, sem precisar de `TAREFA:`. Essa consulta
  entra no histórico como resultado real de ferramenta. Uma falha é informada
  diretamente, sem fabricar uma resposta. A mesma consulta integra a verificação
  das fontes obrigatórias.
- O contexto lembra que o catálogo identifica arquivos, não comprova dados de
  alunos; trechos de RAG são parciais. O modelo deve consultar conteúdo pertinente,
  citar fontes e informar limitações de cobertura para pedidos de todos os registros.
- Nenhuma alteração nas regras de permissão por conta, consentimento de ações
  sensíveis ou autorização por turno. Nenhum novo agente, ferramenta ou dependência.

## Validação

- Primeira bateria: 306 testes passaram, incluindo classificação compartilhada,
  encaminhamento, leitura e geração de documentos existentes.
- Segunda bateria: 324 passaram, incluindo autorização de módulos, seleção de
  ferramentas, respostas gerais, coordenação web, fontes locais e offline.
- Depois foi acrescentado o caso de falha do catálogo: os 11 testes novos
  passaram. As baterias têm sobreposição; seus totais não devem ser somados como
  testes distintos.
- A frase exata, variações com acentos/pontuação, fonte apenas sugerida sem
  autorização, módulos fora da sidebar, saudações rápidas, seleção restrita de
  ferramentas e o encaminhamento pela coordenação web estão cobertos.
- Um teste percorre o mecanismo de resposta de produção, com documentos, catálogo
  e modelo simulados. Confirma busca e catálogo antes da inferência, sem consulta
  à web ou outros módulos. Outro confirma erro explícito se o catálogo falhar.
- Ruff e compilação dos três arquivos de produção passaram. Não foi executada
  a suíte completa nem feita uma avaliação real de qualidade do LLM neste pacote.

A instalação aberta precisa recarregar o código do servidor/aplicativo para
ativar a correção. Não foi encerrado nenhum processo do usuário. A relação real
de alunos, a leitura integral de todos os documentos e a resposta do modelo real
ainda precisam do aceite nessa instalação; os testes não comprovam essa cobertura.

A correção de áudio feita pelo usuário foi preservada. Sem commit ou push.
As versões anteriores dos três arquivos alterados foram guardadas em
`.tmp/enterprise-plan/DOCUMENTOS-CONTEXTO-20261015/`.
