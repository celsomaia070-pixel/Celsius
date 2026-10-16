# Voz local Kokoro ONNX — integração em 15/10/2026

O Celsius agora oferece Dora, Alex e Santa nas configurações de voz. A seleção
anterior foi preservada. Para experimentar, reabra o serviço/aplicativo com o
código atualizado, abra **Configurações → Voz**, escolha um perfil **Kokoro**,
use **Ouvir prévia** na web e salve. A prévia não altera a configuração salva.
Depois dessa primeira atualização do serviço, trocar e salvar a voz na web
vale para as próximas falas, sem reiniciar o servidor.

O mecanismo comum atende à web, ao encaminhamento de áudio para o celular e
ao worker da janela Windows. A integração trata WAV e MP3 separadamente; não
rotula áudio Kokoro como MP3. A instalação normal em execução não foi encerrada
nem reiniciada automaticamente durante esta implementação.

## Organização e limites

- `core/tts.py`: perfis, seleção de mecanismo, identificação do áudio e escolha
  atualizada pelas configurações. Importações de mecanismos são tardias.
- `core/kokoro_tts.py`: fila, processo persistente, prazos, cancelamento e junção
  de trechos WAV. Há uma síntese ativa e até duas requisições aguardando.
- `tools/kokoro_runtime.py`: recebe somente texto e parâmetros de voz por um
  canal local entre processos; retorna áudio. Não recebe conversas, credenciais,
  memória ou acesso às ferramentas dos agentes.
- `voices/kokoro/runtime`: Python 3.12 separado. O Python 3.14 principal não foi
  modificado, pois kokoro-onnx 0.6.1 exige Python >=3.10 e <3.14.
- O modelo INT8 usa CPU com duas threads por padrão; não disputa VRAM com o LLM.
  `CELSIUS_VOICE_KOKORO_THREADS` aceita 1, 2 ou 4. Isso é uma configuração
  específica de voz; não muda a configuração global de inferência.
- O processo permanece carregado entre falas e libera o modelo após cerca de
  120 segundos ocioso. Cada trecho tem prazo de 45 segundos, incluindo fila e
  eventual carga do modelo; uma falha gera erro explícito.
- O worker Windows começa com trechos de até 160 caracteres, seguidos por
  trechos de até 300. O endpoint web entrega um WAV completo por pedido; não
  implementa streaming de áudio contínuo. Textos longos demoram mais.
- Cancelar a prévia aborta o pedido. Desconectar o pedido HTTP cancela sua síntese,
  inclusive a espera na fila. Cancelar uma fala ativa encerra o processo que a
  executa; a próxima requisição pode recriá-lo. Cancelar um pedido na fila não
  interrompe a fala de outro pedido.
- O tom não é ajustável no Kokoro. Velocidade e volume são suportados com limites.
  A lista de vozes locais é fechada; caminhos e executáveis não vêm da interface.
- A síntese não baixa arquivos nem recorre à nuvem em caso de falha. Guardas de
  conexão/DNS Python e telemetria ONNX desativada complementam essa implementação;
  não são uma barreira de rede do sistema operacional.
- O texto não é incluído nos registros do processo de voz. Os testes reais usam
  frases públicas e fictícias.

## Preparação em outra instalação

O grupo opcional `kokoro` em `pyproject.toml` é a fonte das dependências. Ele não
entra nas dependências padrão nem altera o ambiente principal. Com `uv` e um
Python compatível disponíveis, a preparação explícita é:

```powershell
.\.venv\Scripts\python.exe tools/setup_kokoro_runtime.py --install --python C:\caminho\Python312\python.exe
```

Sem `--install`, o comando apenas informa como proceder. Reexecutá-lo preserva
o ambiente existente. Os modelos são uma preparação separada e explícita:

- `voices/kokoro/kokoro-v1.0.int8.onnx`
- `voices/kokoro/voices-v1.0.bin`

Nesta máquina ambos já estão instalados, assim como o ambiente isolado.
Proveniência e hashes estão em `voices/kokoro/origem-modelos.json`; o inventário
das versões usadas fica em `voices/kokoro/requirements-teste.txt`. Esses arquivos,
modelos e amostras são ignorados pelo Git. A instalação exige manter disponível
o Python de base do ambiente isolado. A distribuição automática pelo instalador
Windows e um Python independente do runtime do Codex ainda precisam ser preparados.

## Medições reais desta integração

Ryzen 5 5500, duas threads ONNX, frases fictícias, sem inferência simultânea do
LLM. “Frio” significa processo novo, sem garantir cache de disco frio.

| Verificação | Resultado medido |
| --- | --- |
| Primeira prévia Alex, incluindo inicialização | 3.006,68 ms para 3,26 s de áudio |
| Prévia Dora no processo já carregado | 1.852,44 ms para 3,29 s de áudio |
| Reutilização | Mesmo processo nas duas vozes |
| Cancelamento da síntese ativa e encerramento do filho | 21,33 ms |
| Próxima fala após cancelar | Funcionou, em novo processo |
| Maior intervalo da verificação de atividade do loop assíncrono | 34,24 ms |

Registro e amostras: `voices/kokoro/integracao-20261015/`. A avaliação anterior,
com mais repetições e comparação de duas/quatro threads, está em
`docs/TESTE_KOKORO_ONNX_20261015.md`. Esses números não são uma garantia de latência
sob carga nem uma avaliação humana da naturalidade das vozes.

## Validação e limites conhecidos

- Regressões de TTS, configurações, protocolos móveis e offline: 178 passaram
  na execução inicial; depois foi acrescentada uma regressão de cancelamento
  anterior ao início da fala.
- Contratos novos cobrem seleção salva, retorno ao Edge, prévia sem salvar,
  perfil inválido, instalação ausente, desconexão, fila limitada, timeout e
  cancelamento. A API usa áudio sintético nesses testes.
- Navegador Chrome real, com API/áudio sintéticos: seleção local, tom desativado,
  prévia, interrupção e retorno ao Edge passaram. Os testes de aparência também
  passaram; nenhum redesenho visual foi introduzido.
- Cinco testes nativos existentes de QThread/SDL passaram, com áudio WAV
  determinístico e dispositivo de áudio simulado. Um teste adicional de fila
  cheia confirmou que parar a reprodução encerra também o produtor.
- A execução ampliada de `tests/test_web_api.py` teve uma falha anterior ao pacote
  de voz: o teste da página ainda exige `data-theme-option="dark"`, dos antigos
  quatro atalhos. A interface já usa o painel de aparência com 16 paletas.
  Os outros 28 testes desse arquivo passaram. Esse teste não foi alterado aqui.
- O áudio real foi sintetizado pelo cliente de produção e pelo processo isolado.
  Ainda faltam o aceite auditivo do usuário, teste físico no celular com Kokoro
  selecionado e medição com o LLM trabalhando simultaneamente. Não houve envio
  externo ou teste com documentos particulares.

Comandos de retomada:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_kokoro_tts.py tests/test_kokoro_web.py tests/test_tts.py tests/test_settings.py tests/test_mobile_delivery.py tests/test_mobile_voice.py tests/test_offline.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_kokoro_browser.py tests/test_web_appearance.py -q
.\.venv\Scripts\python.exe -m pytest integration_tests/test_native_smoke.py integration_tests/test_kokoro_worker.py --run-native-smoke -k "tts or kokoro" -q
```

Alterações anteriores preservadas; sem commit ou push neste pacote.
