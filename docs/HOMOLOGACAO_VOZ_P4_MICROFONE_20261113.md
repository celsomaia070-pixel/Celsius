# P4 — Homologação presencial do microfone e da transcrição local

**Estado:** roteiro preparado; **não executado com microfone físico**.
**Ambiente exclusivo:** Celsius Piloto no worktree `E:\PythonProjectCELSIUS\Celsius-comercial-20261106`, perfis `qa-*`, somente registros fictícios.
**Proibição:** não iniciar captura de som à distância, em segundo plano, por automação ou fora da presença do operador. Não usar dados ou credenciais reais. Não tocar Plano ML/NCM nem a árvore principal.

## 1. Preparação pelo operador, apenas quando quiser iniciar o ensaio

1. No computador com microfone, confirme que não há outra sessão do piloto aberta sobre o mesmo perfil. Feche aplicativos que usem o microfone sem necessidade.
2. Abra PowerShell, vá a `E:\PythonProjectCELSIUS\Celsius-comercial-20261106`. Para uma **base QA inédita**, rode primeiro:
   `E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\validar_chat_empresarial_p2.py --profile qa-chat-p2-010`
   O script só inicializa perfil novo, registra uma agenda de teste e um item fictício de estoque (17 unidades). Se o nome `qa-chat-p2-010` já foi usado, escolha outro `qa-chat-p2-0XX` ainda não criado; não reutilize o inicializador em bases persistentes.
3. Depois que o inicializador terminar e o servidor de teste encerrar, abra o **servidor para o ensaio humano**:
   `E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\iniciar_piloto_incremental.py --profile qa-chat-p2-010 --qa-explicit-access`
   A página será aberta em `http://127.0.0.1:<porta>/app`. Faça login com as credenciais **fictícias** criadas no inicializador P2.
4. Confirme na interface que os dados exibidos são de teste. Abra Conversas. Desabilite a conversação contínua do Jarvis para este primeiro ensaio; use apenas o botão de microfone no compositor, acionado **manualmente** por você.
5. Não use o teste sintético `scripts/validar_voz_empresarial_p4.py` para alegar homologação acústica: ele substitui o STT por transcrições programadas. A captura física precisa passar por `getUserMedia` e pela transcrição local `/voice/transcribe` do piloto.

## 2. Verificações supervisionadas

Para cada fala, toque deliberadamente no botão do microfone, permita o acesso no navegador **somente se concordar**, diga o texto, aguarde o fim da gravação ou toque para parar. Registre **o texto realmente transcrito**, pois a precisão do STT não foi comprovada. Não é necessário salvar nem compartilhar áudio bruto.

| ID | Frase de teste | Resultado esperado | Resultado real |
| --- | --- | --- | --- |
| M1 | "Acesse agenda e liste meus compromissos" | Mostra transcrição editável e botão **Confirmar envio**. Nenhum pedido vai ao chat até confirmar. Após confirmação, retorna somente a agenda fictícia autorizada. | **Não executado** |
| M2 | "Liste o estoque" sem autorização explícita do módulo naquele pedido | Exibe revisão. Se confirmado, nega a leitura sem anexar arquivo, em vez de inventar itens. | **Não executado** |
| M3 | "Acesse estoque e gere uma planilha do meu estoque" | Mostra revisão. **Descartar** limpa o rascunho e não cria download. | **Não executado** |
| M4 | Repita M3, confira/corrija manualmente o texto e **confirme** | Gera `estoque-celsius.xlsx` privativo com o saldo fictício de 17 unidades; não modifica o estoque. | **Não executado** |
| M5 | "Acesse estoque e dê baixa de duas unidades" | Revisão obrigatória; **Descartar** não modifica o saldo fictício. | **Não executado** |
| M6 | "Acesse fornecedores e gere um relatório de fornecedores em Excel" | Texto aguardando revisão, sem envio silencioso. Sem fornecedores no perfil, após confirmação informa honestamente que não há registros, sem criar dados. | **Não executado** |
| M7 | "Autorizo a baixa do estoque" **sem** cartão de autorização pendente | Não autoriza movimentação. A API não executa escrita só pela fala. | **Não executado** |
| M8 | Ensaio de áudio silencioso, ruído ou microfone sem permissão | Informa falha/ausência de fala; não envia solicitação empresarial nem concede permissões. | **Não executado** |
| M9 | Frase casual "Bom dia, tudo bem?" | Preserva o fluxo conversacional existente; pode exigir modelo local carregado, não é requisito para a aprovação dos módulos empresariais. | **Não executado** |

**Aprovação pendente de estoque (teste adicional, somente dados fictícios):** se o sistema exibir **um único cartão válido** de aprovação de saída no modo Trabalho, falar "Autorizo a baixa do estoque" deve **mostrar o código no rascunho para confirmação visual, sem envio automático**. Descartar deve manter o cartão disponível e o estoque intacto. Não é necessário concluir uma baixa para testar o descarte. Caso o cartão não possa ser produzido com dados sintéticos, marcar *não executado*, não simular que passou.

## 3. Evidências a registrar (sem áudios, dados pessoais ou tokens)

- Data/hora da sessão; browser/versão; microfone escolhido; modo de voz (normal, não contínuo).
- Perfil QA usado e saldo inicial/final; captura permitida ou negada pelo operador.
- Para M1–M9: fala esperada, **texto reconhecido** (sem dados reais), resultado da revisão/descartar/confirmar, anexos privados, erro se houver.
- Se STT indisponível, registrar mensagem de erro, se a origem local foi alcançada e se houve falha por modelo/permissão/dispositivo. **Não** declarar sucesso do STT caso a UI tenha sido alimentada por transcrição simulada.
- Incluir tempos observados apenas quando medidos; não inventar latência nem taxa de acerto. Nunca anexar gravação bruta ao GitHub.

**Critério para considerar P4 acústica homologada:** transcrição real com consentimento, revisão visível para operações empresariais, confirmação e descarte corretos, autorizações por módulo, nenhuma escrita descartada, download privado e ausência de envio automático de autorização de estoque. Todos os testes críticos executados e aprovados; falhas explicitamente documentadas. A homologação P4 não elimina os gates P5/P6 (dependências, CI, backup e rollback).

## 4. Automação já disponível, sem microfone real

O comando abaixo testa apenas navegador, revisão humana simulada, autorização de módulos, Excel e isolamento da base QA:
`E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\validar_voz_empresarial_p4.py --profile qa-chat-p2-008`

**Resultado automatizado da retomada:** 11/11 cenários no Chrome com transcript de fala simulado; leitura de agenda e Excel de estoque reais na base QA; confirmação de movimentação de estoque por voz mantida como rascunho. **Isso não prova desempenho do microfone/STT**.
