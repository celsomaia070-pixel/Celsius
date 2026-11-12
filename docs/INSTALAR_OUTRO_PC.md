# Instalar o Celsius em outro PC pelo GitHub

Esta versão reúne o código atual das interfaces Windows/web, agentes, acesso
explícito a módulos, documentos, relatórios, voz e integração WhatsApp.
Clonar o repositório reproduz o **código**, não copia automaticamente os modelos,
dados, logins, vozes instaladas ou configurações deste computador.

## 1. Preparar o Windows

Instale Git e Python **64 bits**, versão 3.11 ou superior, conforme
`pyproject.toml`. Python 3.12 é uma opção também compatível com o runtime
separado do Kokoro. O código principal foi testado localmente com Python 3.14;
os mecanismos de voz podem exigir outras versões em ambientes separados.

As dependências nativas, especialmente `llama-cpp-python`, podem precisar de
Visual Studio Build Tools com C++, CMake e SDK Windows quando não houver wheel
compatível. Instale FFmpeg para os recursos que o utilizam. Para WhatsApp,
instale também Node.js 22 ou superior. Não copie `.venv` de um computador para
outro: ambientes virtuais e DLLs dependem da instalação e dos caminhos locais.

## 2. Baixar e preparar

O repositório é privado: entre com sua conta autorizada no GitHub Desktop,
GitHub CLI ou no gerenciador de credenciais do Git. Não cole tokens nos comandos.

No PowerShell, dentro da pasta em que deseja guardar o projeto:

```powershell
git clone https://github.com/celsomaia070-pixel/Celsius.git
cd Celsius
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup-windows.ps1 -CheckOnly
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup-windows.ps1 -WithBrowser -WithWhatsApp
```

O `Bypass` acima vale só para o processo do script; não altera a política global.
O script cria `.venv` se necessário, instala dependências e cria `.env` somente
se ele ainda não existir. Não instala drivers, baixa modelos, abre portas na
rede ou altera os seus dados. A instalação usa as faixas de versões declaradas
em `pyproject.toml`/`requirements.txt`; **não é uma cópia binária exata** do
ambiente original. `pylock.toml` registra a resolução usada no fluxo de release.

Se houver vários Pythons, informe o caminho do executável, sem argumentos:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup-windows.ps1 -Python C:\Python312\python.exe -WithBrowser -WithWhatsApp
```

Também é possível instalar manualmente conforme o README. Não é preciso ativar
o ambiente virtual: os comandos abaixo chamam seu Python diretamente.

## 3. Modelos e GPU

Disponibilize os arquivos GGUF e os projetores multimodais correspondentes em
`resources/`, ou configure a pasta de modelos pela aplicação. Eles não entram
no Git. Você pode copiá-los do computador atual por disco externo/rede privada
ou fazer um download explícito pelo gerenciador de modelos do Celsius.

O `.env.example` usa `qwen2.5-vl-7b-q4km`. Se instalar outro modelo, selecione-o
na interface e ajuste as configurações correspondentes. Não selecione um modelo
que não foi baixado ou uma variante visual sem seu projetor.

GPU depende do driver **e** de um build de `llama-cpp-python` com backend
compatível. Uma instalação pip padrão pode funcionar só em CPU. Copiar o código
não transfere a aceleração Vulkan desta máquina. Não copie DLLs avulsas para o
Windows/System32 nem configure CUDA em uma placa AMD. Primeiro confirme o
backend efetivo nos diagnósticos do Celsius; depois prepare o build apropriado
ao hardware de destino. Mantenha a detecção automática de hardware e evite
copiar limites de VRAM/contexto de outra placa sem verificá-los.

## 4. Iniciar, entrar e conferir

```powershell
.\.venv\Scripts\python.exe main.py
```

Para usar apenas o serviço web:

```powershell
.\.venv\Scripts\python.exe -m core.web_api
```

Abra `http://127.0.0.1:8790/app` na configuração local padrão. HTTPS/celular são
ativados separadamente; use o endereço/QR Code mostrado na instalação nova.
Evite iniciar dois serviços na mesma porta. Faça o cadastro inicial oferecido
pela interface; sem levar os dados privados, o login antigo não é transferido.

Teste uma saudação e capacidades; depois anexe um documento de teste, solicite
um relatório e baixe o arquivo. Nos módulos privados, use comandos como
`ACESSE DOCUMENTOS: liste todos os alunos registrados` e
`ACESSE ESTOQUE: liste os itens`. O exemplo de configuração já ativa essa regra
por pedido; esconder módulos na sidebar não concede nem revoga permissões.

## 5. Vozes e WhatsApp

- Vozes locais precisam dos modelos e de um runtime **recriado no destino**.
  Kokoro: siga [KOKORO_INTEGRACAO.md](KOKORO_INTEGRACAO.md), com Python 3.10–3.13,
  `uv`, o script de setup e os dois arquivos de modelo. Não copie sua pasta
  `voices/kokoro/runtime` como se fosse portátil.
- Piper: o código espera `voices/piper/runtime` e os modelos/configurações
  `pt_BR-cadu-medium`, `pt_BR-faber-medium` e `pt_BR-jeff-medium` em
  `voices/piper/models`. Supertonic e Chatterbox também dependem de runtimes e
  assets próprios em `voices/`. O repositório contém a integração, não esses
  ambientes. A instalação automatizada desses três mecanismos ainda não está
  incluída; uma voz ausente deve aparecer como indisponível. Configure uma voz
  disponível até preparar o mecanismo desejado. Edge TTS precisa de internet.
- WhatsApp: após instalar a ponte, abra a integração e faça **novo pareamento
  por QR Code**. Não publique nem copie a sessão ativa do aparelho atual pelo
  Git. O funcionamento continua dependendo da rede e do serviço WhatsApp.
- Celular: faça o pareamento na instalação nova; IP, certificados locais e QR
  Code são específicos daquele computador. Consulte [WhatsApp](whatsapp.md)
  e a seção de acesso local/celular no [README](../README.md) para os fluxos disponíveis.

## 6. Se quiser levar também seus dados

Git não é backup dos dados privados. Para preservar documentos, conversas,
cadastros, memórias, contas e saídas geradas, faça uma **transferência privada**
com o Celsius e seus serviços encerrados nos dois PCs. Preserve primeiro uma
cópia de segurança de cada instalação; não mescle bancos ou substitua pastas
do destino que já contenham dados importantes.

Transfira a pasta de dados efetiva inteira (em execução pelo código, normalmente
`data/`; no instalador, consulte o caminho configurado em `%LOCALAPPDATA%`).
Os documentos, metadados, identidades e bancos precisam permanecer juntos.
Há instalações antigas com arquivos legados fora dessa pasta: siga
[migração e retenção](migracao-e-retencao.md) antes de decidir o que mover.

Revise `.env`, pastas autorizadas, caminhos absolutos, preferências e referências
a arquivos externos no novo PC. Algumas credenciais/chaves vinculadas ao Windows
podem exigir novo login ou configuração; copiar a pasta não garante a migração
de todos os segredos. Refaça os pareamentos de celular/WhatsApp. Leve modelos e
assets de voz separadamente, recriando seus ambientes virtuais no destino.

Não envie `.env`, `data/`, conversas, bancos, chaves, certificados privados,
documentos de alunos/clientes, `.venv/`, `voices/`, `resources/` ou tokens para
o GitHub. Mesmo um repositório privado não substitui esse cuidado.
