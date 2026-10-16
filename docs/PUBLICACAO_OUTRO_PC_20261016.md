# Publicação para instalação em outro computador — 16/10/2026

## Escopo

Código funcional e documentação pendentes foram consolidados preservando as
alterações locais do usuário/OpenCode. O envio da branch de trabalho e da
`main` usa avanço normal do histórico, sem force push. Scripts avulsos de
diagnóstico e saídas temporárias da raiz permanecem locais, sem exclusão.

O pacote inclui o frontend, as integrações de voz, a continuação de respostas,
as consultas/relatórios de alunos, correções de cache e as evidências técnicas
pendentes. Também inclui `scripts/setup-windows.ps1` e o guia
[INSTALAR_OUTRO_PC.md](INSTALAR_OUTRO_PC.md).

O exemplo de configuração habilita o acesso explícito a módulos por pedido.
O script de preparação preserva `.env` e ambientes existentes, permite checar
pré-requisitos sem instalação e oferece preparo opcional de navegador,
WhatsApp e dependências de desenvolvimento. Não configura GPU automaticamente.

## Validação local

- Ruff lint/formatação: passaram em 512 arquivos Python de aplicação,
  ferramentas, scripts e testes.
- Mypy em `core/ workers/ ai/`: passou após corrigir tipos de processos/filas
  de voz, caminhos DOCX e variáveis opcionais de cache/proveniência. Os guardas
  adicionais falham explicitamente se o processo ou conexão não estiver disponível.
- Bateria final de documentos, Kokoro, voz, RAG/proveniência e cache: 109 passaram.
- Instalação/HTTP web/manifestos: 32 passaram. Inclui o diagnóstico PowerShell
  sem instalação, com caminho contendo espaços e `.env` existente preservado.
- Chrome com APIs sintéticas: 21 passaram (aparência, ações, seletor de modelos,
  opções de voz e integridade de reprodução). Não comprova síntese real no destino.
- Fila isolada: 11 passaram. Testes JavaScript diretos: 16 passaram.
  As baterias têm sobreposições e não devem ser somadas como casos distintos.
- Snapshot exportado do índice Git: sintaxe Python válida, dez assets HTML
  disponíveis, setup/guia presentes e ausência de pastas privadas verificadas.
- Scanner estático: 672 arquivos de origem/documentação examinados; sem os
  padrões de tokens/chaves ou caminhos privados procurados. Não prova ausência
  de todos os possíveis segredos ou dados pessoais.

A execução ampla selecionou 4.038 testes, mas foi interrompida após cerca de
62%: havia sido iniciada antes dos últimos ajustes e não representa validação
integral da revisão final. Nela houve uma falha no teste de prioridade da fila;
a bateria de fila executada isoladamente passou. A causa dessa instabilidade
sob a execução ampla não foi comprovada. Não foi removido ou relaxado o teste.
**Não considerar a suíte completa aprovada.**

## GitHub Actions e limites

Na publicação inicial, o GitHub Actions recusou iniciar os jobs: a anotação
informou pagamentos recentes com falha ou necessidade de aumentar o limite de
gastos da conta. Os jobs não executaram etapas de teste. Isso não bloqueou o
push, mas a validação remota continua pendente. Nenhuma configuração de cobrança
foi alterada e nenhum gate foi desabilitado.

Ainda é necessário fazer o aceite no computador de destino: instalar suas
dependências nativas, confirmar o backend de GPU, disponibilizar modelos,
recriar runtimes de voz e parear WhatsApp/celular. Não foi feita uma instalação
completa de dependências num Windows novo durante este pacote.

## Separação entre código e instalação privada

`.env`, dados empresariais, documentos, conversas, contas, chaves, sessões de
WhatsApp, modelos e ambientes virtuais não foram publicados. Os padrões de
exclusão de bancos/ambientes foram reforçados. O repositório é privado, mas
continua sem servir como backup dos dados pessoais. Para levar os dados e
recursos, siga a transferência privada descrita no guia, com os serviços
encerrados e backup prévio.

Evidências locais de auditoria e snapshot:
`.tmp/github-transfer-20261016/`. Nenhum serviço normal do Celsius foi reiniciado
para realizar a publicação.
