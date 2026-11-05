# Retomada — verificação documental em modo de observação

Registrado em 04/11/2026 a pedido do usuário, antes de atingir o limite da
sessão. O usuário quer concluir o plano ML original com testes proporcionais,
sem ciclos excessivos. Ele autorizou prosseguir com a integração controlada da
verificação ao Celsius; a resposta normal não deve ser alterada pelo piloto.

## Estado real

O caminho de observação começou a ser implementado, mas **não está concluído,
validado integralmente ou ativado na instalação normal**. Não apresentar o
trabalho como pronto nem como comprovação semântica. A opção
`settings.rag.experimental_answer_shadow` está `False` por padrão. Não foi
alterada a configuração persistente ou reiniciado o Celsius.

Alterações locais não commitadas:

- `core/rag_answer_verification.py`, `core/rag_lexical_support.py` e
  `core/rag_untrusted_text.py` contêm o código movido de `evals/` para `core/`,
  porque a distribuição Python inclui `core*`, mas não `evals*`. Os arquivos
  antigos em `evals/` agora reexportam as funções para manter o avaliador.
  A checagem numérica foi ajustada para não contar dígitos dos rótulos de
  citação como números da resposta; isso precisa de revisão de segurança.
- `ai/rag.py` registra apenas IDs de trechos gerenciados e autorizados que
  foram efetivamente recuperados, somente quando a opção estiver ativa.
  `core/chat_service.py` chama `core/rag_answer_shadow.py` após a resposta,
  no worker e no contexto de acesso do turno. `core/turn_metrics.py` guarda
  diagnósticos sem perguntas, documentos ou identificadores no relatório
  público e limpa os IDs temporários. O status fica nos metadados de tempos
  da conversa; não altera texto ou libera acesso. Verificar cancelamento,
  permissões, revogação concorrente, isolamento por conta, custo e persistência.
- A verificação aceita somente o formato extrativo estrito do avaliador, com
  ID gerenciado e citação literal. Respostas comuns em linguagem natural são
  `unsupported_format`; não são verificadas. Mesmo `literal_checks_passed`
  **não** significa correção semântica, ausência de alucinação ou aprovação.
- O inventário de hashes de `scripts/evaluate_document_flow_answer.py` foi
  ampliado para os módulos movidos a `core/`. Recibos anteriores continuam
  históricos; preflights precisam ser refeitos após mudanças de componentes.
- O diretório de trabalho contém muitos arquivos pessoais e auxiliares não
  relacionados que já existiam. Não limpar, sobrescrever, incluir em commit
  ou reverter esses arquivos. Há também documentação e corpora ML desta sessão
  ainda não rastreados. Base Git: `247291a00a4d0aedc696d23477f47d1c78953d70`.

## Verificações já realizadas

Sete testes focados passaram após a correção dos IDs numéricos: unidade do
observador, recuperação de fonte gerenciada, coordenador e contrato HTTP do
chat com resposta e fonte sintéticas. Ruff passou no conjunto verificado.
Esses testes não são ponta a ponta com modelo real nem certificam produção.

Foi criado `tests/test_rag_shadow_browser.py`, que sobe serviço local em porta
efêmera e usa Chrome com resposta sintética e fonte simulada. A primeira
execução falhou porque `networkidle` nunca foi atingido; foi alterada para
`domcontentloaded`. A segunda execução foi **interrompida pelo usuário antes de
retornar resultado**. Nenhum processo Python com esse teste foi encontrado na
checagem posterior, mas confirme isso antes de iniciá-lo novamente. Não afirmar
que o teste de navegador passou.

O último teste anterior do verificador experimental produziu duas respostas
sem suporte e reprovou; a revisão da Érica está em
`ML_REVISAO_RESPOSTAS_VIVEIRO_VALE_V1.md`. As regras posteriores são lexicais e
continuam com erros de generalização, incluindo recusa de temperatura expressa
em graus sem a palavra literal. O plano completo segue aberto: ML.3 em avaliação
e ML.4–ML.11 ainda pendentes.

## Ordem sugerida de retomada

1. Ler `git status --short` e este arquivo; preservar todas as alterações.
   Conferir se não há processo do teste de navegador ainda em execução.
2. Executar apenas o teste de navegador após a alteração de espera:
   `.\.venv\Scripts\python.exe -m pytest tests/test_rag_shadow_browser.py -q --tb=short`.
   Corrigir eventual problema do teste ou da integração; não tocar no serviço
   real nem nas conversas do usuário. A resposta e fonte desse teste são
   simuladas, não uma demonstração com o GGUF real.
3. Revisar criticamente a integração: captura apenas após autorização e
   revalidação; checagem novamente de fonte e principal; limpeza de IDs em
   cancelamento/erro; falha do piloto não modifica resposta nem autoriza ação;
   diagnósticos não expõem dados privados; estado padrão permanece desligado.
   Checar a expressão que remove rótulos de citações da verificação numérica,
   inclusive texto com colchetes, contra falsos positivos.
4. Rodar regressões dirigidas pertinentes a RAG, coordenador, verificador,
   permissões e offline, mais Ruff/formatação. Não criar baterias exaustivas.
   Como a movimentação dos módulos ocorreu após os 186 testes anteriores,
   aqueles 186 não validam a árvore atual.
5. Se a integração estiver correta, documentar o que foi testado, os formatos
   não suportados e o custo. Não ativar silenciosamente a opção persistente;
   qualquer teste de uso real deve ser claramente identificado e preservar
   permissões, dados e resposta atual. Depois prosseguir pelos gates originais
   do plano, distinguindo avaliação direcionada de validação independente.

Comando de retomada sugerido: “Continue a partir de
`docs/HANDOFF_ML_SOMBRA_20261104.md`, preserve minhas alterações, conclua a
integração em observação e os testes proporcionais, e prossiga com o plano ML.”

## Adendo — retomada executada em 04/11/2026

Esta seção é posterior ao relato de teste interrompido acima. O teste de navegador foi corrigido para usar cadastro/login reais em instância sintética, e **passou (1/1)**. O cenário com fonte de outra conta falhou na auditoria, como esperado. A regressão dirigida passou em **30/30**; após endurecimento de cancelamento passaram **3/3** testes adicionais. Ruff e formatação passaram. Consulte [ML_SOMBRA_REVISAO_20261104.md](ML_SOMBRA_REVISAO_20261104.md) para a matriz de controles, comandos e limitações.

Código adicional desta retomada: `tests/test_rag_shadow_browser.py` (login do navegador/owner), `tests/test_rag_answer_shadow.py` (revogação entre leituras, numeração/colchetes), `core/chat_service.py` (não publicar diagnóstico de turno cancelado) e `tests/test_chat_service.py` (cancelamento durante o observador). Alterações locais preservadas, sem commit nem ativação persistente. **Próximo bloqueio: qualidade e independência do corpus V1–V4**, não o teste sintético de navegador; ML.3 continua em avaliação e ML.4–ML.11 continuam abertas.
