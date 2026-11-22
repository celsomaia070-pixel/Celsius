# Jarvis no fundo do Celsius Web

Atualização de 18/10/2026, sobre `be12d0b`, exclusiva do frontend web.

## Referência e escopo

O usuário esclareceu que deseja o Orb do Lively atrás dos textos da conversa,
sem cartão ou janela. A captura nativa listou somente Codex e Chrome; não foi
possível capturar a área de trabalho como janela. Foram consultados os arquivos
locais do Lively: `WallpaperLayout.json` identifica no monitor principal o pacote
`wr1iegjj.mbf`; seu `LivelyInfo.json` aponta `particle-sphere-wallpaper.html`.
A miniatura desse pacote foi inspecionada visualmente, junto com seu código.
É uma esfera de partículas verde-azulada, com Celsius no centro, repulsão e
mudança para rosa perto do cursor. A implementação web é própria, inspirada
nessa referência; não incorpora o wallpaper, seu Three.js ou sua CDN.

## Comportamento

- Inativo por padrão, inclusive após recarregar a página. Ativar pelo símbolo
  da tela inicial ou por `… → Jarvis` na área de mensagem.
- Esfera grande, transparente e centralizada na área de conversa, atrás das
  mensagens. Não há janela flutuante, arraste, tamanho de janela ou moldura.
- Mouse deforma as partículas e colore a região próxima; pressionar aumenta
  temporariamente a dispersão. Eventos passivos não impedem seleção, links,
  rolagem ou toque. A interação por mouse não captura o gesto de rolagem móvel.
- A revisão seguinte intensificou a repulsão: alcance de 65 para 100 unidades
  do desenho e força de aproximação de 10 para 54. A recuperação é mais lenta,
  tornando a dispersão perceptível. O nome dentro do Orb foi removido.
- **Ouvindo: verde-turquesa. Falando: violeta.** A região próxima do cursor
  mantém a cor desses estados durante a voz. Entrada ambiente com amplitude
  detectada também usa turquesa. O áudio aumenta o raio, as ondulações da
  superfície e o tamanho das partículas, com maior sensibilidade à fala baixa.
- Controles discretos acima do compositor: som ambiente, respostas por voz,
  pergunta por microfone, interromper e desativar.
- A opção **som ambiente** pede microfone somente ao clicar. Analisa amplitude
  localmente, sem gravar, transcrever, enviar mensagens ou chamar o modelo.
  Desliga ao ocultar a aba, sair da conversa, desativar o Jarvis ou interromper.
  Não volta a escutar automaticamente ao retornar à aba.
- Ao ativar o Jarvis, o navegador solicita o microfone e inicia a conversa por voz.
  Fala sustentada seguida de uma pausa é transcrita e enviada; silêncio e ruídos
  breves não geram pergunta. Durante a resposta, a escuta normal é suspensa para
  não reenviar a voz do Celsius. O microfone retoma após a resposta; o botão pausa
  ou retoma a conversa. Fechar o Jarvis, ocultar a aba ou perder o microfone encerra
  a captura. A transcrição continua usando o serviço local existente.
- Durante a fala do Celsius, uma detecção separada permite interrompê-lo com a
  própria voz. O reconhecimento da nova pergunta começa após a interrupção; o
  volume da saída participa do limiar para reduzir falsos disparos por eco.
- A opção de som ambiente continua separada da conversa e só analisa amplitude.
  Iniciá-la encerra a captura de pergunta, evitando dois fluxos de microfone.
- A fala do Celsius também alimenta o desenho, incluindo leitura manual das
  respostas. A análise observa uma cópia `captureStream` sem redirecionar o
  áudio original. Falta de suporte à análise não impede a reprodução.
- As ondas originais da tela inicial continuam visíveis com o Jarvis ligado.
  `home-waves.js` anima as três camadas SVG como água de um lago, mantendo as
  cores do tema. A amplitude do mesmo áudio modula sua ondulação, sem outra
  captura de microfone. Funcionam mesmo com o Orb desligado quando existe
  entrada explícita de voz ou reprodução de fala do Celsius na tela inicial.
  Ao começar a conversa ou abrir outro módulo, a animação da água para.
- Ocultar o Jarvis cancela captura/transcrição iniciadas por seus controles,
  inclusive permissões tardias, mas não cancela a tarefa textual em execução.
  Interromper usa o cancelamento já existente do chat.

## Desempenho e acessibilidade

Canvas 2D sem dependências, rede, imagens ou chamadas ao modelo. São 1.800
partículas em viewport inicial menor que 600 pixels e 3.600 nas demais; dados
geométricos usam arrays tipados e caminhos agrupados por cor. A resolução
interna é limitada a 960 × 960 e o agendamento a no máximo 30 quadros/s.
Não replica as 30 mil malhas 3D do wallpaper.

As ondas também usam limite de 30 quadros/s e pausam com aba oculta ou
movimento reduzido. A análise de áudio de saída só permanece ligada enquanto
algum visualizador está ativo; ela não altera a reprodução normal da voz.

O loop para quando desativado, fora da área visível ou com a aba oculta. A
preferência de movimento reduzido do sistema ou do Celsius usa desenho estático.
O desenho não participa da árvore de acessibilidade; os controles possuem
rótulos, foco por teclado, indicação de estado e status da interação por voz.

## Validação

Testes usam Chrome real com conta, API e áudio sintéticos, sem acessar o
microfone físico nem documentos do usuário. Cobrem:

- ativação explícita do Jarvis e captura automática somente após essa ativação;
- fundo atrás de mensagens, seleção de texto e interação do cursor;
- layouts de 390 e 1440 pixels, canvas quadrado e capturas clara/escura;
- som ambiente sem envio/transcrição, amplitude, recusa e permissão tardia;
- fechamento durante captura/transcrição e liberação de recursos;
- análise da saída sem parar ou silenciar a reprodução original;
- cancelamento do chat, navegação para módulos, aba oculta e movimento reduzido;
- pausa automática para envio, retomada depois da resposta, ruído curto e recusa
  de permissão sem tentativas em ciclo;
- regressões de aparência, Work, leitura de respostas, voz e entrega de assets.

Comando da bateria principal:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_jarvis_orb_web.py tests/test_web_appearance.py tests/test_voice_stream_integrity_browser.py tests/test_response_actions_browser.py tests/test_web_api.py::TestWebApi::test_web_shell_pairs_local_browser_without_exposing_token -q
```

Resultados finais e capturas ficam registrados nesta entrega e em
`.tmp/jarvis-orb-20261018/background-final/`. A primeira tentativa ampliada teve
33 testes aprovados e uma falha na preparação do mock de permissão; a função
simulada era executada pelo avaliador do navegador. O teste foi corrigido.

Bateria final: **34 testes aprovados em 64,11 segundos**. Após aprimorar o
status e a interrupção do som ambiente, os dois testes afetados passaram
novamente em 6,79 segundos. As 16 regressões JavaScript de aparência/composição
também passaram; sintaxe dos scripts e Ruff foram verificados.
O HTML da instalação normal respondeu HTTP 200 com as novas versões dos assets.

Revisão de intensidade, cores e água: **15 testes aprovados em 33,53 segundos**,
incluindo cores distintas, deslocamento maior que 25 unidades, expansão por
áudio, ondas visíveis junto ao Orb, movimento, amplitude compartilhada, parada
ao sair da tela inicial e análise de fala com Orb desligado. Capturas turquesa
e violeta foram inspecionadas em `.tmp/jarvis-orb-20261018/reactive-tests/`.
As 16 regressões JavaScript também passaram. Áudio dos testes continua sintético.
As outras **22 regressões de aparência, voz, leitura e entrega web** passaram
em 39,91 segundos após essa revisão: 37 testes pytest no total, em duas baterias.

Não foram medidas CPU/GPU nem homologados microfone e alto-falante físicos.
Não se captura automaticamente o áudio de outros aplicativos do Windows; som
ambiente usa o microfone e a saída analisada pertence ao próprio Celsius.

## Ativação

O serviço entrega os arquivos estáticos atuais sem reiniciar o backend.
Atualizar o navegador com **Ctrl+F5** e ativar o Jarvis. URLs dos assets foram
versionadas para invalidar cache. Nenhuma mudança na janela PySide6, bases,
permissões, modelos ou configuração global. Sem commit ou push neste pacote.
