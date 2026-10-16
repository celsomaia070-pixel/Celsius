# Documentacao do Celsius

Use este indice para encontrar rapidamente o guia certo.

## Para Usar o Projeto

- [Guia do iniciante](GUIA_INICIANTE.md): instalacao, venv, dependencias e testes.
- [Configuracao](CONFIGURATION.md): `.env`, modelos, RAG, memoria, voz e seguranca.

## Para Entender o Codigo

- [Guia de codigo em portugues](GUIA_CODIGO_PT.md): ordem de leitura, caminho de
  uma mensagem e mapa arquivo/pergunta. Comece por aqui.
- [Arquitetura](ARCHITECTURE.md): modulos, fluxo, seguranca e persistencia.
- [Mapa de ferramentas](MAPA_FERRAMENTAS.md): o que cada ferramenta local faz.
- [Modulos](MODULES.md): estrutura dos cadastros, fluxos e areas por empresa.
- [Camada de decisao](DECISION_LAYER.md): Jev/Kev, guardas e calibracao.

## Para Desenvolver

- [Plano de evolução empresarial](PLANO_EVOLUCAO_EMPRESARIAL.md): plano consolidado,
  prioridades, metas por hardware, critérios de aceite e etapas retomáveis para financiamento.
- [Referência empresarial](enterprise-baseline.md): inventário, testes e medições isoladas.
- [Progresso empresarial](enterprise-progress.md): entregas, resultados e próximo pacote pendente.
- [Propriedade e permissões](propriedade-e-permissoes.md): donos, contas, fontes, canais e legado.
- [Migração e retenção](migracao-e-retencao.md): E1.4, preparação, recuperação e ativação controlada.
- [Desenvolvimento](DEVELOPMENT.md): fluxo local, testes, lint e boas praticas.
- [Limpeza do projeto](PROJECT_CLEANUP.md): o que e regeneravel, o que e dado do
  usuario e o que ja foi removido da raiz.
- [Migracao web local](WEB_MIGRATION.md): API local, eventos e transicao
  incremental da interface.
- [Paridade desktop/web](desktop-web-parity.md): o que precisa funcionar igual
  nas duas interfaces.
- [Release](RELEASE_CHECKLIST.md): passos antes de publicar.
- [Contribuindo](../CONTRIBUTING.md): regras de commit e revisao.

## Seguranca e Privacidade

- [Politica de seguranca](../SECURITY.md): sandbox, vulnerabilidades e supply chain.
- [Privacidade e protecao de dados](PRIVACY.md): posture local, recursos externos e lacunas LGPD.
- [Acesso explicito a modulos](explicit-module-access.md): ingress, grant e
  checkpoint da autorizacao.
- [Guia de acesso a modulos](module-access-guide.md): como liberar módulos no
  desktop, web e WhatsApp.
- [Raciocinio com fontes locais](local-source-reasoning.md): memorias e
  documentos sem pesquisa web.

## Para Distribuir

- [Instalar em outro PC pelo GitHub](INSTALAR_OUTRO_PC.md): preparação Windows,
  modelos, vozes, WhatsApp e transferência privada dos dados.
- [Build e instalador](BUILD.md): PyInstaller, Inno Setup, modelos e licencas.
- [WhatsApp](whatsapp.md): ponte, pareamento e limites da integracao.

## Relatorios e Medicoes

Arquivos de resultado; servem de evidencia, nao de especificacao.

- `*-measurements*.json`, `semantic-routing-*.json`: medidas de roteamento e de
  acesso a modulos.
- [Continuidade de conversa](conversation-continuity.md),
  [Relatorio de capacidades](capabilities-report-routing.md),
  [Latencia e inteligencia](intelligence-latency-audit.md),
  [Desempenho de pesquisa/WhatsApp](research-whatsapp-performance.md),
  [Desempenho de decisoes](agent-decisions-performance.md),
  [Plataforma de agentes](agent-platform.md),
  [Preenchimento de documentos](document-filling.md),
  [Supervisor Kev](kev-supervisor.md),
  [Personalizacao da barra lateral](sidebar-personalization.md).

## Arquivos Importantes na Raiz

- `README.md`: resumo publico do projeto.
- `main.py`: ponto de entrada da aplicacao.
- `pyproject.toml`: fonte unica das dependencias e configuracoes de ferramentas.
- `requirements.txt`: lista de execucao gerada para compatibilidade com `pip -r`.
- `requirements-dev.in`: lista de desenvolvimento gerada para compatibilidade.
- `.env.example`: exemplo de configuracao local.
- `.gitignore`: arquivos que nao devem entrar no Git.
- `AGENTS.md`: comandos, estrutura e invariantes para quem automata tarefas aqui.
