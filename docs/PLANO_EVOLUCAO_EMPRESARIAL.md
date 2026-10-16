# Celsius — diagnóstico e plano de evolução empresarial

Inspeção inicial: 07/10/2026 (revisão 2, comparação com Muse Spark).
**Situação atualizada em 13/10/2026 — revisão 4:** E0 concluída no escopo local; E1–E4
continuam em andamento, com vários recortes técnicos validados. E5.1–E5.5 possuem recortes
automatizados, porém o aceite real de `Biblia.pdf` (João 4:12–33) está **reprovado e adiado**.
E6.1–E6.9 têm entregas de pesquisa/segurança/idempotência validadas em recortes, mas a E6
global continua sem aceite físico de entrega WhatsApp/reconexão e depende do gate E5.
E7.1 estabeleceu a linha de base sintética 1k/10k/100k; E7.2 comparou índices em
bancos descartáveis. E7.3 implementou suporte condicional a índices parciais seguros,
com testes de JSON inválido e reversão atômica, **sem criar índices na instalação real**.
E7.4 mediu custo de escrita e validou backup/restauração/rollback em cópias
fictícias. E7.5 validou WAL multiprocessos e crash simulado, sem homologação
física entre serviços. E7.6 mediu o pipeline RAG em dados sintéticos e fez
comparação exploratória de inferência GGUF local CPU/GPU Vulkan com RSS.
**E7.7** mediu qualidade de recuperação com Qwen3 Embedding real em 12 casos
fictícios, estritamente offline; reranker, VRAM e aceite amplo seguem pendentes.
**E8.1** realizou pré-auditoria estática de privacidade do bundle antigo;
instalador novo, assinatura e aceite de E8 e E9 permanecem pendentes. Nenhum resultado de teste equivale a homologação integral.
**Registro detalhado e fonte de verdade:** [progresso empresarial](enterprise-progress.md).

**Complemento iniciado em 13/10/2026:** [Celsius ML Intelligence — etapas ML.0–ML.11](PLANO_ML_INTELLIGENCE.md).
Reaproveita roteamento/embeddings/agentes existentes, prioriza classificação leve na CPU e
avaliação no Ryzen 5 5500/RX 7600, com integração a E3/E5/E7/E8/E9. Baseline real e
correções locais em [diagnóstico ML.0](ML0_DIAGNOSTICO_DECISAO.md). Catálogo público
em cache preservou as 115 decisões e reduziu primeira seleção de 67,53 s para 0,85 s
em novo processo, após carga do encoder. Inferência GGUF CPU/Vulkan medida em escopo
curto; faltam CI (ML.0.4), primeiro conteúdo/contextos maiores e medições completas
dos canais. Treinamento/ativação aguardam os gates. Não substitui E0–E9
nem encerra aceites reais pendentes. ML.9 (privacidade) e ML.8 (medição) são transversais.

## O que mudou nesta revisão

- Mantidos os identificadores E0–E9 para permitir retomada sem confundir planos anteriores.
- Incorporados início rápido da janela, recursos opcionais sob demanda, streaming econômico,
  paginação da interface, acessibilidade e empacotamento seguro.
- Acrescentados achados sobre inicialização, atualização de texto, compatibilidade de configuração,
  Docker e gravação dos backups de conversa. Referências são do estado inspecionado.
- Integridade dos dados e isolamento continuam anteriores à reorganização ampla do código.
- Removidas como premissas: modelo 7B-VL obrigatório para toda pergunta, documentação sem índice,
  congelamento de todo relatório, desempenho garantido por quantidade de RAM e prazo fechado.
- Novos modelos, agentes, cortes de memória e contexto maior ficam condicionados a medições.

## Decisão principal

O Celsius tem uma base funcional de assistente com ferramentas e tarefas locais. Para se tornar
um produto empresarial confiável, deve priorizar integridade dos dados, isolamento de usuários,
conclusão verificável das tarefas e desempenho medido. Aumentar contexto ou acrescentar agentes
isoladamente não resolve esses requisitos.

A arquitetura recomendada mantém uma aplicação local modular. Uma mesma operação de negócio
deve atender desktop, web, celular e WhatsApp. O modelo interpreta e redige; serviços determinísticos
consultam, calculam e alteram dados. Computadores modestos executam consultas sem depender de um
LLM grande; máquinas potentes podem receber mais capacidade após medições. Microserviços e novos
agentes não são pré-requisitos desta evolução.

## Escopo, limites e evidência

- Inspeção de `ai/`, `core/`, `workers/`, `ui/`, `processors/`, API web, integração WhatsApp,
  avaliação, configuração, dependências e CI. Análise estrutural e verificações locais.
- O diretório tem muitas alterações anteriores, inclusive exclusões e scripts auxiliares novos.
  Elas foram preservadas. Este plano descreve o estado de trabalho, não uma release publicada.
- A auditoria inicial não alterou serviços, modelos, configurações globais ou dados empresariais.
  As alterações posteriores de código e a ausência de ativação estão no registro de progresso.
- Não houve novo benchmark de inferência GGUF, carga multiusuário ou qualidade de pesquisa web.
  Não declarar tokens/s, consumo de VRAM ou taxa de sucesso empresarial desta rodada.
- Achados estruturais têm referências abaixo. Alertas de ferramenta e riscos ainda não reproduzidos
  são identificados como tal. A varredura não constitui prova de ausência de outras falhas.

Política preservada: todos os módulos instalados devem ser acessíveis por comando explícito
`acesse <módulo>`, independentemente da visibilidade na sidebar. Esse comando libera a consulta
daquele pedido sem uma segunda confirmação. Não concede privilégios de outra pessoa nem permite
ações destrutivas automaticamente. Histórico, PDFs e respostas do modelo não concedem acesso.
Pedidos compostos precisam liberar cada fonte privada necessária; solicitar apenas a fonte faltante.

## Regras de produto e de execução do plano

1. Não criar botões de liberação de módulos. Comando escrito ou reconhecido por voz usa a mesma
   interpretação de `acesse <módulo>`, inclusive acentos, caixa e pontuação como “Acesse, agenda”.
   Seleção de modo, sidebar, documento anexado ou resposta do LLM não substitui esse comando para
   módulos privados. Sem liberação, indicar a fonte necessária sem fazer varredura nela.
   Arquivo enviado no próprio pedido tem autorização limitada ao anexo conforme a política
   existente; isso não libera a biblioteca de Documentos nem outros arquivos de tarefas anteriores.
2. Consultas já liberadas não pedem uma segunda autorização. Aprovação de ação destrutiva ou
   envio externo continua específica à ação e ao usuário; não ampliar privilégios pelo modo usado.
3. Histórico conversacional ajuda a manter assunto, mas não reabre fontes privadas. Cache, resumo,
   embeddings e memória derivados de módulos têm origem/escopo e passam pela política vigente.
4. Preservar processamento documental, RAG e inferência locais. Pesquisa web e entrega externa
   são capacidades separadas: quando a configuração exige offline integral, não abrir sockets
   externos e explicar a limitação, sem inventar uma pesquisa concluída.
5. Não mudar modelo, instalar recursos, reduzir proteção ou configuração global para melhorar
   uma demonstração sem antes identificar o gargalo. Não retirar funcionalidades para obter um
   repositório visualmente menor; explicar compatibilidade e migrar consumidores primeiro.
6. Tratar metas e estimativas como propostas. Não prometer “zero alucinação”, tokens/s, suporte
   a 8 GB ou aprovação em edital antes de apresentar os respectivos resultados.

## Bases que devem ser mantidas

- `core/turn_routing.py`: plano barato compartilhado e caminhos sem modelo para pedidos conhecidos.
- `core/module_access*.py` e `core/module_tool_access.py`: escopo de fontes e revalidação nas ferramentas.
- `core/operation_control.py`: cancelamento cooperativo e espera por locks com verificação de controle.
- `core/sqlite_store.py` e `core/json_persistence.py`: transações, WAL, backup e escrita durável.
- `core/chat_outputs.py`, `core/agent_artifacts.py`: entrega persistente e verificação de arquivos reais.
- `core/whatsapp_outbox.py`: entrega separada da execução; evita refazer uma operação para reenviar a resposta.
- Workers e streaming: manter a interface livre durante processamento pesado.
- CI, suíte extensa e testes offline: melhorar sua cobertura real, preservando os controles existentes.

## Achados, riscos e prioridades da auditoria inicial

Referências abaixo retratam o código em 07/10 antes da implementação. Correções e resultados
posteriores ficam em `enterprise-progress.md`; não tratar achado já corrigido como comportamento
atual sem conferir o registro e o serviço efetivamente carregado.

P0: integridade/segurança para uso empresarial. P1: capacidade e desempenho dos fluxos essenciais.
P2: manutenção, escala e distribuição. Prioridade não significa que toda falha já foi explorada.

| ID | Prioridade | Evidência no código atual | Implicação e melhoria |
| --- | --- | --- | --- |
| D01 | P0 | `core/inventory.py:209` apaga e reinsere itens e movimentações; grava só `[-200:]` | Custo cresce com a coleção e o histórico mais antigo deixa o banco nessa gravação. Migrar para comandos SQL incrementais e histórico durável, com retenção explícita/exportação. Não recuperar registros já descartados sem backup. |
| D02 | P0 | `core/inventory.py:201` compara tamanho/mtime do arquivo principal do SQLite, enquanto o store usa WAL | A assinatura pode não representar mudanças presentes no WAL. Reproduzir com desktop e web em processos distintos; usar versão de dados transacional/invalidação explícita. |
| D03 | P0 | `core/suppliers.py:79` tem persistência própria com replace, sem fsync/helper compartilhado; captura erro e só registra log | Operação pode parecer concluída apesar de falhar a persistência; lock é apenas de threads e cache não é atualizado entre processos. Unificar transações, propagar falhas e testar concorrência. |
| D04 | P0 | `core/web_api/chat.py:53`, `:58`, `:100` acessam stores globais sem parâmetro de proprietário; `get_job`/`cancel_job` também | Autenticação não equivale a isolamento. Adicionar proprietário/ACL para conversa, job, upload, download, cancelamento e exclusão. Pode haver dados compartilhados da empresa, mas conversas pessoais devem seguir política explícita. |
| D05 | P0 | `core/web_api/events.py:45` distribui cada evento a todos; `core/web_api/app.py:735` autentica conexão, mas envia a fila inteira | Usuários autenticados podem receber eventos de outros usuários. Filtrar no servidor por identidade/empresa/conversa; UUID desconhecido não é controle de acesso. Testar com duas contas isoladas. |
| D06 | P0 | `core/web_api/agents.py:48` condiciona identidade ao rollout de acesso; agendamentos usam scope de conversa | Propriedade de tarefas/agendamentos deve existir independentemente da flag. Definir principal confiável e ACL por operação, também em confirmações e retomadas. |
| D07 | P1 | `core/modules.py:107`/`:144` marcam Financeiro e Notificações como prontos; `_SOURCE_TOOLS` em `core/module_tool_access.py:75` não contém fontes correspondentes | Existe cadastro/integração parcial, mas falta contrato agêntico equivalente. Implementar ferramentas e validadores ou mostrar disponibilidade parcial. Envio por WhatsApp existe em outro fluxo; não confundir com um módulo completo de notificações. |
| D08 | P1 | `core/business_records.py` usa `fields: dict[str,str]`; listagem carrega todos os registros do módulo; buscas filtram em memória | Cadastros genéricos não bastam para finanças, relacionamentos e milhares de registros. Adotar schemas de domínio, chaves/referências, Decimal, datas/timezone, paginação e índices. Manter migração compatível. |
| D09 | P1 | `core/chat_service.py:166` usa um worker e `:241` recusa qualquer novo job enquanto o anterior está ativo | Serializar inferência em GPU pequena é adequado; bloquear todas as conversas não é escalabilidade empresarial. Criar fila limitada com prioridades, cancelamento e consultas independentes fora da fila pesada. Não aumentar threads de inferência indiscriminadamente. |
| D10 | P1 | `core/model_router.py:234` retorna padrões do perfil antes dos ajustes globais | Override de contexto/GPU pode não valer. Reprodução sintética: solicitado 24.576/CPU; retornado 16.384/-1 para Qwen3 8B. Criar resolução única, prioridade explícita e diagnóstico de configuração efetiva. |
| D11 | P1 | `core/model_selector.py:149` aceita faixa com VRAM mínima quando `not profile.has_gpu` | Perfil sintético de 32 GB/6 núcleos sem GPU recebe `completo`, com parâmetros de GPU. Corrigir faixas, testar CPU/iGPU/GPU dedicada e dimensionar pelo backend efetivo e memória disponível. |
| D12 | P1 | `core/llama_cpp.py:144` não informa contexto real; `:234` reutiliza modelo pelo ID; `:332` tenta CPU para qualquer exceção de carga | Mudança de parâmetros pode não recarregar; falha de arquivo/backend não é necessariamente falta de VRAM. Comparar configuração efetiva, classificar falhas, reduzir contexto quando apropriado e informar degradação. |
| D13 | P1 | `core/settings.py:598`/`:604`: 3.072/1.536 tokens; `ai/context_budget.py:133`: reserva de 15%; parcelas somam 105% dos tokens livres | Tetos independentes não garantem entrada+saída dentro da janela real. Em 16k, reserva de 2.457 é menor que teto de tarefa de 3.072. Sincronizar orçamento, ferramentas, template e saída; registrar truncamento. Os máximos somarem 105% não prova overflow de cada pedido. |
| D14 | P1 | `ai/react.py:2382` busca RAG antes da resolução posterior de documento; `ai/rag.py:569` não recebe filtro de documento | Selecionar PDF autorizado antes da busca, filtrar por ID/hash, preservar página/trecho e tratar ambiguidade de título. Evitar resposta apoiada no documento errado. |
| D15 | P1 | `ai/rag.py` mantém RLock na busca/reranking/gate; `core/vector_store.py:115` lê vetores e calcula distância em Python sobre toda a coleção | Busca cresce com a base e processamento disputa lock. Medir escala; restringir corpus, usar cálculo vetorizado/chunks e snapshots. Adotar índice aproximado somente quando ganho e recall forem demonstrados, preservando execução offline. |
| D16 | P1 | `ai/rag.py:482` avalia candidatos no JEV; pruning pode estar desligado; embeddings, reranker e classificação têm caminhos próprios | Custo pode não trazer melhoria. Medir cada etapa; cache por versão; mover calibração não necessária para fora da resposta; semântica/reranking/reflexão apenas quando agregarem benefício demonstrado. |
| D17 | P1 | `core/conversation_context.py:86` seleciona por termos; `ai/context_budget.py` usa resumo mecânico; memória de trabalho tem slots limitados | Continuidade longa precisa guardar objetivo, entidades, correções e evidências com origem, respeitando acesso do novo turno. Evitar promover afirmação anterior do modelo a fato confirmado. |
| D18 | P1 | `ai/task_runtime.py:244` conta texto novo como progresso; `:478` verifica ferramentas/arquivos e evidência em alguns tipos de tarefa | Sucesso da ferramenta e existência de PDF não provam cumprimento do pedido. Criar critérios por tarefa e marcos verificáveis; uma prova precisa de fonte correta, número de questões e arquivo; relatório precisa reconciliar valores. |
| D19 | P1 | `ai/multi_agent.py:295` faz contribuições sequenciais e `:361` chama supervisor | Mais agentes podem multiplicar a latência e duplicar contexto. Usar uma execução quando suficiente; delegar só partes independentes e compartilhar evidência validada. Benchmark antes de paralelizar inferência. |
| D20 | P1 | `core/web_research.py` usa RSS/busca/HTML e valida URLs; `core/whatsapp.py`/outbox tratam transporte separadamente | Validar qualidade, datas, localidade e suporte de cada afirmação; medir execução e entrega separadas. WhatsApp por QR depende da ponte; reconexão, duplicação e atualização da ponte exigem testes próprios. |
| D21 | P2 | `ai/react.py` tem 3.688 linhas; `ai/tools.py` 2.420; `ui/window.py` 1.789; frontend concentrado em `app.js` | Responsabilidades misturadas dificultam regressão e paridade de canais. Extrair componentes por fronteira estável, após testes de contrato; não reescrever o sistema inteiro nem fundir diretórios úteis só para reduzir pastas. |
| D22 | P2 | Scripts `add_*`, `fix_*`, `check_*` novos na raiz; lint global falha; 12 arquivos de UI fora da formatação | Separar ferramentas de desenvolvimento do produto distribuído e padronizar. Referência/import ausente não prova que um utilitário está morto. Remover só com evidência e recuperação; preservar dados/modelos. |
| D23 | P2 | `evals/harness.py:43` declara sucesso com LLM/recuperação como não medidos; CI tem testes e native smoke, mas não matriz de latência empresarial | A suíte protege contratos, porém não comprova inteligência diária. Criar cenários ponta a ponta, baselines, avaliação humana e metas por hardware. |
| D24 | P2 | `tools/release_preflight.py:52` trata mypy como não bloqueante; `pylock.toml` está desatualizado na checagem | Release precisa reproduzir dependências e validar tipos das fronteiras críticas. CI contém auditoria com exceções; revisar validade/prazo das exceções antes de publicar. Não foi consultada base atual de vulnerabilidades nesta rodada. |
| D25 | P2 | Handlers async em chat executam algumas operações de arquivos/stores diretamente; streaming e áudio móvel compartilham eventos | Medir bloqueio do loop/Qt e separar I/O pesado, TTS e entrega. Upload tem limite, mas gravação/validação e JSON extensos podem ultrapassar orçamento de interface. |
| D26 | P0/P2 | Auditoria já minimiza conteúdo; stores/outbox/arquivos possuem políticas distintas de retenção/backup | Definir ciclo de vida único, backup consistente, restauração testada e redaction de erro/argumentos. Revisar permissões de arquivos e destinos. Não alegar conformidade ou backup completo apenas pela presença de helpers. |
| D27 | P1 | `main.py:267` chama `context.start()` antes de mostrar a janela; `core/app_context.py:204` importa bibliotecas opcionais e `:314` prepara embeddings quando habilitados | O caminho de partida contém trabalho pesado antes da janela principal. Separar configuração essencial de carga opcional; recursos sinalizam preparando/pronto/falhou. Cronometrar partida real e não atribuir um número de segundos sem medir. |
| D28 | P1 | `ui/chat/chat_view.py:119` acumula cada token e atualiza o conteúdo integral do balão | Pode aumentar custo de renderização em respostas longas. Agrupar atualizações, renderizar parcialmente durante o stream e finalizar Markdown ao término; medir custo, seleção de texto e rolagem. Congelamento e complexidade exata ainda precisam de reprodução. |
| D29 | P2 | `core/config.py:264` mantém Settings legado, mas `get_settings()` encaminha ao canônico; há ModelRouter em `core/llama_cpp.py:682` e `core/model_router.py:478` | Há dívida de compatibilidade e potencial divergência; não são duas configurações ativas comprovadas em todos os caminhos. Mapear imports/consumidores/testes, migrar e manter adaptadores temporários antes de remover classes. O comentário sobre 7B-VL não determina o modelo configurado. |
| D30 | P1/P2 | `Dockerfile` usa `COPY . .`; `.dockerignore` não existe no estado inspecionado | O contexto de build pode incluir dados, modelos, ambientes e segredos locais. Definir allowlist/exclusões e conferir o artefato; separar pacote desktop de serviço web sem interface gráfica. Não construir/publicar imagem com o contexto atual antes dessa correção. |
| D31 | P0/P2 | `core/conversations.py:66`/`:70` grava backup versionado com `Path.write_text`, fora do helper atômico | Interrupção pode deixar backup incompleto. Usar escrita atômica durável e permissões antes da exposição; testar interrupção, recuperação e ordenação das versões. Presença de arquivo não prova backup recuperável. |
| D32 | P2 | UI usa textos distribuídos; `ui/chat/input_area.py` contém nomes acessíveis em controles específicos, sem evidência de auditoria completa nesta rodada | Avaliar teclado, foco, leitura assistida, contraste e erro por canal. Organizar catálogo pt-BR sem exigir tradução integral para o primeiro piloto. Ausência de auditoria não prova que todo controle seja inacessível. |

Bandit apontou duas ocorrências de severidade média: construção de SQL em
`core/business_records.py:157` e parsing XML em `core/web_research.py:143`. Na inspeção, o SQL usa
placeholders e valores parametrizados: o alerta não comprova injeção. XML externo deve ter
parsing defensivo e testes de payload adversarial; a leitura já tem limite de bytes. Zero alertas
altos desse scanner não significa ausência de vulnerabilidade, especialmente nas ACLs acima.

Dois contratos falharam de forma reproduzível nesta rodada. Em
`test_browser_refusal_is_reported_as_task_failure`, a recusa simulada do navegador produziu
mensagem de falha seguida de “Tarefa ... concluida”; a avaliação deve distinguir o efeito obtido
do término do fluxo. Em
`test_legacy_file_changed_by_old_version_does_not_replace_sqlite_records`, a alteração do JSON
legado não foi sinalizada como o teste espera: `BusinessRecordService._check_legacy_signature`
apenas atualiza a assinatura. Isso não demonstrou perda dos registros SQLite; exige uma decisão
explícita sobre avisar/reconciliar escritas de versões antigas e atualizar o contrato com evidência.

### Ajustes à proposta do Muse Spark

- A documentação já tem índice em `docs/README.md`; melhorar o índice existente.
- Perguntas rápidas já dispõem de desvios sem modelo; preservar e medir esses desvios, em vez de
  carregar um modelo de 0,6B/3B para respostas que não precisam de inferência.
- Função síncrona executada num worker não demonstra bloqueio de Qt. Rastrear o chamador de cada
  relatório/refresh; a inicialização antes da janela e atualização de stream são achados próprios.
- `api_key="dummy"` em `local://llama` é compatibilidade, não credencial exposta comprovada.
  Remover apenas quando consumidores deixarem de depender do contrato.
- `except Exception` pode ser legítimo na fronteira do worker. Distinguir captura final com
  registro/propagação de erro ocultado; preservar cancelamento e timeouts. Não substituir todos
  os tratamentos por uma classe genérica que apague a causa.
- `print` é aceitável em ferramentas CLI; proibir saída acidental/sensível no runtime e usar
  logs estruturados. Tipagem mais rigorosa começa nas fronteiras críticas, sem exigir modo
  estrito global antes de corrigir os erros existentes.
- Não usar 500 linhas como limite de qualidade. Extrair responsabilidades e testar contratos;
  não dividir uma classe só para satisfazer contagem.
- Limites de listagem são paginação, não corte silencioso de resultados. Não restringir memória
  a top-1 nem reduzir iterações de toda tarefa como solução universal.
- Warm-up respeita o lock do backend e a fila. Não gerar simultaneamente no mesmo modelo para
  disfarçar tempo de carga. Manter durabilidade de banco; qualquer mudança de fsync/synchronous
  precisa de teste de queda e política explícita, não apenas de benchmark mais rápido.

## Cobertura empresarial a entregar

Disponibilidade real exige schema, serviço, API/tela, ferramenta do agente, permissão e teste de
conclusão. Cadastro visível não basta para declarar um módulo completo.

| Módulo | Base atual observada | Fluxo prioritário e validação |
| --- | --- | --- |
| Estoque | Itens, entradas/saídas, status e relatórios | Saldo transacional, histórico completo, reposição, busca/paginação; entrada duplicada não altera saldo duas vezes. |
| Clientes | Cadastro via registros empresariais e ferramentas de listar/cadastrar | Busca exata, dados de contato e vínculo a orçamento/atendimento; não misturar clientes homônimos. |
| Fornecedores | Cadastro próprio, busca e ferramentas | Persistência confiável, vínculo ao produto e lead time; concorrência desktop/web. |
| Produtos e serviços | Catálogo comercial e operações | Código único, preço/custo Decimal, vínculo válido e indicadores consistentes. |
| Orçamentos | Cadastro e workflow; campos genéricos | Itens, totais calculados, versão e estado; PDF reconcilia com os dados da proposta. |
| Financeiro | Catálogo/cadastro genérico; sem ferramentas correspondentes no mapa | Contas a pagar/receber, categorias, vencimento, estado e fluxo de caixa; não simular integração bancária ou contabilidade fiscal. |
| Agenda | Compromissos, lembretes e ferramentas | Datas/timezone, intervalo explícito, recorrência e cancelamento; nenhum compromisso omitido sem aviso de paginação. |
| Processos e prazos | Cadastro e workflow | Datas, responsáveis, pendências e histórico; lembretes não equivalem a aconselhamento jurídico. |
| Documentos | Biblioteca, processamento, RAG e preenchimento | Arquivo selecionado, dados com origem, preservação do modelo e download de DOCX/PDF verificado. |
| Relatórios | Geração local e artefatos | Fonte explicitamente autorizada, cálculos conferidos e conteúdo correspondente ao pedido. |
| Memórias | Busca local e aprendizado de fatos | Origem, correção e revogação; separar pessoa/empresa/conversa e hipótese/fato. |
| Canais e notificações | Integrações e outbox; sem ferramentas equivalentes no mapa | Canal/contato autorizados, confirmação de efeito externo, entrega rastreada e reenvio sem reexecutar negócio. |

## Arquitetura alvo

```text
Desktop / Web / Celular / WhatsApp
             |
      Ingresso comum: identidade + intenção + fontes autorizadas
             |
      Operação tipada e critérios de conclusão
        /                 |                    \
Consulta determinística  Tarefa com ferramentas  Pergunta para o modelo
        \                 |                    /
         Serviços de domínio e repositórios locais
             |
      Evidência -> validação -> artefato -> entrega por canal
```

Uma camada central de autorização atende todos os caminhos, incluindo cache, jobs e downloads.
Dados compartilhados pela empresa e dados privados por usuário têm políticas diferentes. Uma
instalação por empresa é o ponto inicial; hospedagem de várias empresas no mesmo serviço depende
de isolamento específico validado, não de acrescentar um login.

## Plano incremental e retomável

O estado abaixo acompanha a implementação. Cada etapa entrega diff, testes e registro de medição.
Não é necessário terminar toda a reorganização para corrigir integridade ou latência.

| Etapa | Dependência | Primeiro pacote verificável | Estado |
| --- | --- | --- | --- |
| E0 | Auditoria atual | Inventário, baseline reproduzível e protocolo de testes | Concluída no escopo local; modelo real pendente em E3 |
| E1 | E0 mínimo | Histórico do estoque, backup, propriedade/ACL; depois migração e fechamento | E1.1–E1.3 validadas; E1.4 prepara/recupera cópias e mantém legado local; aceite/ativação reais e limites de auditoria pendentes |
| E2 | E0; E1 nas fontes alteradas | Consultas independentes e cancelamento; depois partida/stream/refresh | E2.1–E2.3.3 validadas no escopo registrado; chamada geral única, leituras independentes e prioridade/espera justa implementadas; corpus detalhado medido, ainda com truncamento e geração lenta; filtros/paginação e concorrência Qt pendentes |
| E3 | E0; instrumentação de E2 | Configuração efetiva e fallback; depois orçamento de contexto | Em andamento |
| E4 | E1; contratos de E2 | Um fluxo completo por módulo, começando pelos do piloto | Em andamento |
| E5 | E1; E3; fontes de E4 | PDF correto, estado de conversa e validação do objetivo | E5.1–E5.5 com recortes técnicos automatizados; aceite real de `Biblia.pdf` João 4:12–33 **reprovado e adiado**; E5 global aberta |
| E6 | E1; E2; validadores de E5 | Pesquisa fundamentada e entrega sem repetir efeitos | E6.1–E6.9 com recortes automatizados e pesquisa pública verificada; idempotência Web/WhatsApp endurecida, sem alegar entrega exatamente uma vez. Reconexão física/WhatsApp real e gate documental E5 pendentes para E6 global |
| E7 | E2–E5 no cenário medido | Carga sintética e comparação CPU/GPU | E7.1–E7.5: escala, índices parciais, WAL e recuperação sintética. **E7.6:** [benchmark RAG/CPU/GPU](E76_BENCHMARK_RAG_CPU_GPU.md). **E7.7:** [embedding Qwen real, offline, com 12 fontes e gabarito](E77_OFFLINE_SEMANTIC_RAG.md); densidade/latência medidas; reranker real não disponível no cache, VRAM, corpus maior e homologação operacional pendentes. [Checklist](E74_INDEX_ROLLOUT_CHECKLIST.md); índices reais não ativados |
| E8 | Contratos estáveis do escopo distribuído | Build sem dados privados, dependências e instalador | **E8.1:** [pré-auditoria estática da distribuição antiga](E81_BUNDLE_PRIVACY_PREFLIGHT.md), 7.391 arquivos e zero violações dos padrões definidos. Não é build atual nem certificação de privacidade; compilação nova, self-test, instalação, assinatura e aceite real pendentes |
| E9 | Etapas aprovadas no escopo do piloto | Piloto, comparação e dossiê | Pendente |

Empacotamento seguro, correção de falha de autorização e tratamento de dados não aguardam uma
refatoração em E8. Protótipo interno de demonstração pode antecipar um roteiro de E9 com dados
sintéticos e limitações declaradas; não equivale a produto pronto. Prazo/custo por pacote serão
estimados após E0, com base no trabalho restante, sem compromisso de 4–6 semanas nesta revisão.

### E0 — baseline e definição do produto

- Congelar uma cópia de referência dos resultados, sem reverter as mudanças atuais.
- Inventariar operações realmente entregues, versões do Python/backend/modelos e extras instalados.
- Criar conjunto de cenários sintéticos por módulo, por canal e por classe de hardware.
- Identificar consumidores de Settings/routers legados e operações de UI que chamam I/O/modelo.
- Registrar conflitos/sobreposições com mudanças do usuário/OpenCode por arquivo; reaproveitar
  correções já feitas e manter cópia recuperável do estado que será alterado, sem commit automático.
- Classificar as duas falhas reproduzidas: defeito de comportamento ou contrato desatualizado.
  Corrigir comportamento incorreto; não apagar teste apenas para produzir relatório verde.
- Separar golden tests que carregam modelos reais, com timeout e execução explícita. Montar
  a bateria curta e a bateria real, com relatório dos cenários não executados.
- Separar serviço monoempresa compartilhado de conversas pessoais e funcionalidades futuras.
- Entrega: matriz de capacidade/risco, baseline e parâmetros do piloto. Aceite: comandos repetíveis,
  sem dados pessoais, distinguindo modelo frio/quente, mocks e testes reais.

### E1 — dados e permissões confiáveis [P0, D01–D06, D26, D31]

- Corrigir histórico e escrita incremental do estoque; testar falha no meio da transação e saldo.
- Migrar fornecedores com backup/checagem de integridade e rollback de schema.
- Definir detecção/aviso para alterações em arquivos legados por versões antigas; demonstrar que
  registros não são sobrescritos nem alterações legítimas ignoradas sem aviso.
- Adicionar propriedade e ACL a jobs, conversas, anexos, eventos e agendamentos.
- Aplicar papéis por módulo/ação; `acesse` libera escopo apenas dentro dos privilégios da conta.
- Migrar gravação dos backups de conversa para o helper durável; restaurar num diretório isolado
  e verificar contagem, saldos e vínculos antes de considerar um backup útil.
- Tornar rastreáveis alterações por serviço, inclusive caminhos diretos: ator, operação, fonte,
  resultado e versão. Ocultar conteúdo sensível nos logs; identificar efeito sem copiar documento.
- Definir retenção/exportação por classe de dado e tratamento de interrupção entre efeito e resposta.
- Entrega: testes com dois usuários, dois processos e ações duplicadas. Aceite: zero leitura/ação
  cruzada não autorizada nos cenários; nenhuma perda de movimentação; restauração demonstrada.

### E2 — responsividade diária, partida e interface [P1, D09, D16, D25, D27–D28]

- Ampliar consultas diretas com filtros/schemas, mantendo o modelo para ambiguidade real.
- Criar fila limitada por identidade, prioridade interativa, backpressure e cancelamento visível.
- Consultas locais não devem esperar relatório/LLM; serializar o modelo conforme recursos disponíveis.
- Instrumentar prefill, geração, busca, locks, persistência, artefatos e entrega; retirar trabalho
  de calibração/extrator não urgente do caminho de resposta.
- Fazer ingressos web/desktop/WhatsApp usar o mesmo encaminhamento. Conversa e pergunta geral
  não viram tarefa só pelo modo Work; leituras simples evitam modelo, sem proibir análise que
  realmente exige combinar fontes. Preservar comandos explícitos e autorizações.
- Partida: mostrar a janela com configuração/identidade prontas; carregar embeddings, voz e
  recursos opcionais sob demanda ou numa fila de fundo. Cache de hardware com invalidação;
  diagnóstico de saúde não faz stop/start bloqueante na thread Qt.
- Recursos pesados têm preparando/pronto/falhou/cancelado; impedir duas cargas concorrentes do
  mesmo modelo. Cancelamento ou shutdown libera locks, iteradores e workers com resultado claro.
- Stream: testar agregação entre 50–100 ms como parâmetro inicial, sem perder texto final, seleção,
  rolagem ou cancelamento. Status do agente permanece recolhido por padrão, igual entre canais.
- Listagens, agenda e Kanban: leitura em worker quando pesada, paginação e atualização por versão;
  medir antes de virtualizar. Visualizador/voz reduzem trabalho segundo recursos e preferência.
- Aceite: metas da tabela abaixo, inclusive durante um relatório longo; cancelar libera recursos
  e não repete efeito já executado. Benchmark demonstra o benefício antes de ampliar paralelismo.

### E3 — backend e contexto por hardware [P1, D10–D13]

- Unificar prioridade configuração explícita -> perfil medido -> padrão seguro; respeitar CPU.
- Informar modelo/hash, backend, contexto real, configuração de carga e motivo de fallback.
- Aplicar perfil apenas como recomendação segura quando não houver override explícito; verificar
  suporte efetivo do backend instalado. “GPU detectada” não significa camadas realmente na GPU.
- Medir modelo residente, memória livre e uso real por etapa. Evitar descarregar/recarregar a cada
  pergunta e evitar modelos adicionais residentes no perfil de 8 GB sem orçamento demonstrado.
- Reservar saída conforme operação e espaço efetivo; incluir schemas/templates na contagem.
- Pedidos curtos continuam curtos; documentos usam seções/continuação verificável. Truncamento
  fica explícito, como já ocorre em parte de `ai/react.py`; não cortar silenciosamente.
- Testar 16k e 24k no setup atual. Só adotar 24k após estabilidade/latência aceitáveis; 32k é experimento.
- Testar batch, threads, offload e atenção otimizada separadamente, quando suportados; não definir
  valores universais pelo nome da placa. CPU/RAM/iGPU usam perfil próprio.
- Comparar qualquer troca de modelo em velocidade, qualidade, tamanho em disco, licença e modo
  offline; modelo menor não será adotado apenas por acelerar um caso fácil.
- Aceite: overrides efetivos, reload necessário funcionando, fallback explicado e teste frio/quente
  sem OOM. `FileNotFoundError` solicita correção de arquivo, não redução de contexto.

### E4 — módulos empresariais completos [P1, D07–D08]

- Contratos e operações tipadas para cada linha da matriz, usando serviços existentes.
- Financeiro começa por controle gerencial local; notificações expõem canais disponíveis de verdade.
- Consultas SQL paginadas, filtros, relacionamentos, Decimal e validação de datas.
- Parser compartilhado para filtros comuns: clientes de uma cidade, estoque abaixo do mínimo,
  compromissos por período. Entrada ambígua pergunta só pelo campo necessário, sem inventar dados.
- Acesso explícito ao módulo não troca modo nem amplia escrita. Relatórios locais recebem uma
  capacidade adequada ao pedido e à política, com fonte autorizada e operação pesada em worker.
- Aceite: fluxo ponta a ponta por módulo nos canais disponíveis; `acesse` funciona com sidebar oculta;
  nenhuma consulta a módulos alheios; relatórios reconciliados com a mesma versão dos dados.

### E5 — inteligência com evidência [P1, D14–D18]

- Resolver entidade/documento antes da busca; fontes estruturadas com arquivo, página/hash e data.
- Estado de conversa incremental com objetivos, correções e pendências; aprendizagem seletiva.
- Separar fatos do usuário, evidência de ferramenta e hipótese do modelo; preservar correções,
  datas, conflitos e incerteza. Memória persistente permite revisar/corrigir/excluir registros.
- Combinar histórico recente e resumo de estado, com orçamento e origem; não aumentar contexto
  indefinidamente para guardar conversa. Testar referência como “esse PDF”, mudança de assunto
  e retomada sem herdar permissões do turno anterior.
- Resultado de ferramenta distingue sucesso vazio, falha, evidência útil e efeito confirmado.
- Falha de abertura/consulta nunca recebe rodapé de sucesso. Progresso corresponde a documentos
  lidos, entidades resolvidas, cálculos ou artefatos validados; texto diferente não basta.
- Validadores por tarefa; tratar ambiguidade, falta de fonte e ausência de progresso com motivo útil.
- Aceite: prova de dez questões fundamentada no PDF correto; formulário preenchido no DOCX;
  memória corrigida respeitada; resposta local desconhecida não inventa instituição/sede/vínculo.

### E6 — pesquisa e entrega confiáveis [P1, D20]

- Pesquisa com consulta adequada, fontes abertas, datas/localidade e suporte de afirmações.
- Cache com validade e origem; timeout proporcional; parsing web/XML defensivo.
- Modo offline integral falha cedo para rede; em modo com web, distinguir ausência de evidência,
  erro de conexão e fonte ambígua. Não usar resposta local inventada como fallback de pesquisa.
- WhatsApp com reconexão, deduplicação, estado de entrega e formatação própria de texto/anexos.
- QR e sessão têm estados visíveis e recuperação; texto evita tabelas Markdown extensas no
  WhatsApp. Identidade do remetente vincula a conta autorizada; contato/ação externa é inequívoco.
- Usar fila de saída persistente, retentativa limitada e idempotência. Resultado gerado,
  enviado e recebido/confirmado pelo transporte são estados diferentes, sem prometer leitura humana.
- Aceite: clima/notícia usam evidência obtida; falha de conexão informada; PDF correto entregue;
  repetir entrega não executa novamente entrada/saída; nenhuma mensagem real a terceiros em testes.

### E7 — escala local e hardware potente [P1/P2, D15, D19]

- Medir busca e cadastros com 1k/10k/100k registros sintéticos e coleções vetoriais crescentes.
- Aumentar capacidade conforme memória livre, backend e latência, com orçamento compartilhado
  para LLM, embeddings, OCR e voz. Uma política única não pode impor a todos a limitação de 8 GB.
- Paralelizar I/O e processamento independente antes de tentar vários LLMs residentes.
- RAG: pré-filtrar por documento/escopo, vetorização e cache por versão. Busca lexical/híbrida e
  reranking seletivo são alternativas a comparar em tempo e qualidade; não reduzir top-k às cegas.
- JEV/reflexão/semântica recebem orçamento próprio e fallback que conserva políticas. Registrar
  o ganho de qualidade por custo; indisponibilidade nunca elimina autorização determinística.
- Aceite: relatórios p50/p95, RAM/VRAM e tarefas concorrentes; scheduler não gera starvation;
  escala superior demonstra benefício de throughput sem reduzir sucesso/isolamento.

### E8 — organização, acessibilidade e distribuição [P2, D21–D24, D29–D30, D32]

- Extrair de ReAct: contexto, seleção/dispatch de ferramentas, execução, evidência e apresentação.
- Registro declarativo único liga módulo, serviço, schemas, ferramentas, políticas e canais.
- Modularizar frontend/desktop mantendo comportamento; reduzir dependências obrigatórias pesadas
  conforme uso, preservando extras e funcionamento offline.
- Organizar utilitários e fechar lint/formatação/tipagem crítica; sincronizar lock; CI por categoria
  (rápida, integração, modelo real, offline, segurança e build/instalador).
- Deprecar Settings/routers legados depois de migrar consumidores; adaptadores documentados durante
  transição. Arquivar scripts com finalidade/recuperação; não deletar só por falta de import.
- Erros com código por domínio, causa técnica em log privado e mensagem acionável no canal;
  preservar cancelamento. Tipar mensagens, ferramentas, autorização, persistência e scheduler
  primeiro; aumentar rigor por pacote. Manter stdout adequado em utilitários CLI.
- PT-BR: consolidar textos e glossário, explicar o propósito dos componentes em documentação
  para iniciantes e comentar decisões não óbvias. Outras línguas dependem do piloto, sem duplicar
  cada linha do código em comentários. Auditar teclado, foco, contraste e leitura assistida.
- Pacote desktop e serviço web têm entradas/dependências distintas. Corrigir contexto Docker
  e verificar que build/instalador não levam `.env`, chaves, sessões WhatsApp, bancos, documentos,
  modelos ou ambientes de desenvolvimento. Adicionar smoke test em ambiente limpo.
- Versionar instalador a partir da release, documentar atualização/rollback e avaliar assinatura
  e custo operacional. Consolidar launchers por destino, preservando atalhos em uso.
- Atualizar changelog, guias e índice existente. Suporte gera pacote local de diagnóstico com
  prévia/redaction e escolha explícita de envio; telemetria externa continua opt-in e respeita offline.
- Revisar exceções de auditoria com motivo, responsável, prazo e verificação compensatória.
  Testar dependências e build de fato; ferramenta de lint não substitui teste de autorização.
- Aceite: release reproduzível em ambiente limpo, versão rastreável, rollback e installer sem dados
  pessoais. Não basta a aplicação iniciar no ambiente de desenvolvimento.

### E9 — pilotos e dossiê para financiamento [depende de E1–E8 no escopo vendido]

- Pilotos delimitados: estoque/orçamento em PME; documentos/agenda em educação; registro de
  tarefas administrativas. Dados sintéticos antes de dados reais com consentimento e isolamento.
- Comparar baseline com as melhorias no mesmo modelo/hardware/dataset; medir tempo humano economizado,
  sucesso verificável, correções exigidas, offline, consumo e custo operacional.
- Demonstrar um fluxo empresarial completo e um documental: entrada/consulta/relatório reconciliado
  e leitura de PDF/preenchimento de DOCX com arquivo real. Incluir um caso de falha e recuperação.
- Preparar matriz de funcionalidades com disponível/parcial/planejado e limitações por hardware;
  roteiro reproduzível de demo com modelo frio/quente, dados sintéticos e fallback explícito.
- Entrega: demonstrador instalado, resultados reproduzíveis, arquitetura, riscos, cronograma e
  orçamento por pacote; plano de manutenção e de resposta a falhas.
- Separar melhoria de engenharia de hipótese de pesquisa. Hipóteses possíveis: planejamento com
  evidência em modelos pequenos; recuperação incremental de conversa; agendamento sob restrição de
  recursos. A inovação e o enquadramento devem ser demonstrados frente a comparadores e ao edital.
- Não declarar nível de maturidade, conformidade ou vantagem competitiva só com número de testes.

## Perfis de execução propostos (a validar)

| Perfil | Hardware de referência | Estratégia inicial |
| --- | --- | --- |
| Essencial | CPU, 8–16 GB RAM, sem GPU dedicada | Operações de negócio sem LLM; modelo pequeno instalado e certificado; contexto conservador; OCR/indexação agendados; voz/visão opcionais. Testar 8 GB para definir suporte, não prometer paridade de velocidade. |
| Intermediário limitado | 16 GB RAM, GPU 4–6 GB ou memória compartilhada | Avaliar modelo/quantização e offload parcial com memória efetiva. Recursos opcionais e contexto conservadores; GPU integrada não recebe a mesma classificação de uma dedicada. |
| Equilibrado | 16–32 GB RAM, GPU dedicada 6–8 GB | Um modelo principal residente, consultas diretas e orçamento para embeddings/voz. Contexto depende do backend/modelo; começar conservador e testar 24k. |
| Avançado | 32–64+ GB RAM, GPU 12–24+ GB | Modelo/ctx mais amplos quando medidos, mais I/O concorrente e serviço local multiusuário com fila. Múltiplos modelos só com benefício de qualidade/throughput comprovado. |

Essas classes são propostas de teste, não mínimos certificados ou estimativas de tokens/s.
RAM total, VRAM nominal e suporte declarado de GPU não substituem teste do backend instalado.
SSD, modelo/hash, quantização, tokens de entrada/saída e carga simultânea devem constar dos resultados.

O setup Ryzen 5 5500/RX 7600 8 GB/32 GB/SSD 1 TB é a referência inicial do perfil equilibrado,
não a definição de hardware potente para todos os cenários. Medir também espaço livre/temporários,
tempo de carga em SSD e disputa de memória com outros aplicativos da empresa. Modelos maiores
e vários modelos residentes no perfil avançado dependem de medição e não são entregas obrigatórias.

## Metas de aceite iniciais (propostas, não resultados)

| Cenário | Meta inicial | Condições |
| --- | --- | --- |
| Identidade/capacidades | p95 <= 500 ms | Núcleo local, persistência incluída, zero inferência/embeddings/RAG; medir canal separadamente. |
| Janela pronta para interação | <= 15 s como alvo inicial | Partida fria no hardware de referência, sem aguardar modelo/embeddings opcionais; medir separadamente a disponibilidade de cada recurso. Reavaliar no perfil essencial. |
| Consulta empresarial direta | p95 <= 1 s | Perfil equilibrado, 10k registros, índice/filtro, sem LLM; alvo no essencial definido após baseline. |
| Pergunta curta com modelo quente | primeiro conteúdo útil p95 <= 3 s; completa <= 15 s | Perfil equilibrado, entrada <= 1k e saída até 256 tokens, sem rede. Excluir status genérico da medida. Validar viabilidade. |
| Cancelamento | confirmação na UI <= 300 ms; liberação cooperativa p95 <= 2 s | Medir prefill/OCR/RAG separadamente; chamada nativa não interrompível deve ter limite e comportamento documentado. |
| Relatório operacional direto | p95 <= 5 s | Até 10k registros e exportação padrão; inspeção do arquivo e download incluídos; sem redação longa pelo LLM. |
| Tarefa documental generativa | >= 90% de conclusão correta no corpus de piloto | Pelo menos 100 casos variados; avaliador confere formato, conteúdo, fonte e campos. Latência segmentada por OCR/páginas/tokens. |
| Acesso e efeitos | 0 acessos cruzados e 0 efeitos duplicados na bateria | Casos adversariais, interrupção e reconexão; resultado da bateria não garante ausência universal. |

Para rede/WhatsApp, medir até recepção/ack do transporte. Latência interna não equivale a entrega
ao usuário. Aumentar teto de saída permite respostas longas e também aumenta o tempo de geração.
Interface permanece utilizável em carga, com indicador de recurso indisponível e cancelamento.
Trabalho pesado acima de 100 ms deve ser retirado da thread Qt; perfis de renderização e I/O
registram eventuais bloqueios, além do tempo total de resposta. Não estabelecer tokens/s mínimos
ou perda percentual ao aumentar contexto antes do benchmark real.

## Protocolo de medição e evidência

- Baseline versionado; ambientes isolados; dados sintéticos com seed/hash, sem documentos pessoais.
- Faixas de entrada/saída, modelo frio/quente, ao menos 30 amostras de latência por cenário,
  p50/p95/pior caso e falhas. Qualidade precisa de casos variados, não só repetir uma pergunta.
- Medir primeiro token nativo, primeiro conteúdo útil, resposta final, arquivo pronto e entrega.
- Separar espera de fila/lock, leitura, RAG, classificação, carga, prefill e geração.
- Registrar consumo e fallback; picos requerem coleta ao longo do teste, não uma leitura final.
- Cenários: acentos/pontuação/`TAREFA:`, saudações compostas, mudança de assunto, correção,
  homônimos, PDF ambíguo, base vazia, cache desatualizado, offline, timeout, cancelamento,
  queda entre efeito e resposta, envio duplicado e acesso entre contas/processos.
- Tipagem/lint/testes não substituem avaliação do modelo real. Comparações só com mesmo cenário,
  hardware, modelo e carga; medidas históricas de outro modelo não são baseline desta rodada.

## Verificações da auditoria original — não repetidas na revisão documental

- Configuração local lida: Qwen3 8B Q4_K_M, contexto 16.384, num_predict 8.192, chat 1.536,
  tarefa 3.072; acesso explícito e JEV ligados; pruning JEV desligado.
- Hardware detectado: Ryzen 5 5500 (6C/12T), RX 7600 8.192 MB, 32 GB RAM.
- Reprodução sem modelo: perfil simulado sem GPU escolhido como `completo`; override de 24k/CPU
  retornado como 16k/-1; reserva de contexto 2.457 vs teto de tarefa 3.072; parcelas máximas 105%.
- Benchmark de coordenador/persistência: 25 amostras por quatro frases; zero chamadas ao modelo.
  Identidade: mediana 184,38 ms/p95 192,56; capacidades: 184,21/187,77;
  identidade com prefixo: 184,92/192,74; capacidades com prefixo: 210,39/372,24.
  Artefato: `data/logs/enterprise-audit-fast-2026-10-07.json`.
  Houve suíte/checks concorrentes nesta máquina; não comparar esses números diretamente com dias
  anteriores nem concluir regressão de latência. Máximo isolado de 1.206 ms no último cenário.
- Ruff global: 106 ocorrências; 104 em utilitários novos da raiz e 2 de whitespace em
  `ui/chat/input_area.py`. Formatação de runtime: 12 arquivos da UI pendentes.
- Manifestos: sync de requirements aprovado; checagem do lock informou `pylock.toml` desatualizado.
- Bandit: 2 alertas médios, nenhum alto nessa execução, com configuração de exclusões existente;
  análise e limites descritos acima. Não foi feita auditoria atual de dependências pela internet.
- Mypy em `core/ workers/ ai/ --ignore-missing-imports --no-error-summary`: reprovado;
  ocorrências em tipos de mensagens/histórico, autorização, ReAct, engine, tarefas, WhatsApp e
  composição dos serviços web. Vários avisos indicam ausência de estreitamento de tipos;
  não significam automaticamente falha em runtime. Devem ser corrigidos nas fronteiras críticas.
- Suíte ampla `-m "not slow and not integration"`: 2.279 itens coletados; execução interrompida
  durante `tests/test_golden_set.py`, que chama o codificador real sem marca de teste lento.
  Uma falha já apareceu em `tests/test_direct_browser.py`. A suíte ampla não foi aprovada nesta
  rodada. Separar testes de modelo real por marca/timeout é parte de E8.
- Bateria dirigida de contratos: **494 aprovados, 2 falhas, 57,20 s**, abrangendo encaminhamento,
  acesso a módulos/ferramentas, consultas sem confirmação extra, agenda, chat, capacidades,
  navegador, funcionamento offline, escopo no WhatsApp e tarefas. As duas falhas são os contratos
  de JSON legado e recusa do navegador descritos acima; ambas também reproduzidas isoladamente.
  Os testes usam isolamento e mocks quando aplicável; não comprovam inferência real, pareamento
  do WhatsApp ou entrega externa. Houve 11.745 avisos, predominantemente de depreciação do plugin
  asyncio no Python instalado. Não equivalem a 11.745 falhas da aplicação; compatibilidade da
  ferramenta de testes deve entrar na manutenção de E8.

## Termos usados no plano

| Termo | Significado prático |
| --- | --- |
| Baseline | Medições de referência feitas antes da mudança, nas mesmas condições da comparação. |
| p50 / p95 | Tempos abaixo dos quais ficam 50% / 95% das amostras; p95 evidencia respostas lentas que a média esconde. |
| Modelo frio / quente | Ainda precisa ser carregado / já está residente e pronto para inferência. |
| Primeiro conteúdo útil | Momento em que começa a resposta efetiva, excluindo avisos como “estou pensando”. |
| Prefill / geração | Processamento do texto de entrada / produção dos tokens da resposta. |
| RAG | Busca de trechos em fontes locais para fundamentar a resposta do modelo. |
| Worker | Execução em segundo plano, permitindo que a interface continue respondendo. |
| Lock / fila | Controle de acesso simultâneo a um recurso / organização dos pedidos que aguardam execução. |
| ACL / escopo | Quem pode acessar cada recurso / quais fontes aquele pedido pode consultar. |
| Idempotência | Repetir a tentativa não duplica uma entrada de estoque, pagamento ou outro efeito. |
| Artefato | Arquivo de resultado real, como DOCX/PDF, validado e disponível para baixar. |
| Critério de aceite | Evidência necessária para considerar a entrega concluída, sem apenas presumir sucesso. |

## Como retomar

Próximo pacote: **aceite real e fechamento do escopo de E1.4**.
Para retomar, usar: “Continue a etapa E1.4 de docs/PLANO_EVOLUCAO_EMPRESARIAL.md, lendo também
docs/enterprise-progress.md e docs/propriedade-e-permissoes.md; preserve as alterações existentes
e registre os resultados”.
E0.1/E0.2 foram entregues no escopo local; E1.1 e E1.2 implementadas e testadas com dados sintéticos.
E1.2 migra fornecedores, protege backups/arquivos legados e acrescenta 30 regressões. A bateria
ampliada passou com 626 testes; detalhes, verificação final e limitações em enterprise-progress.md.
Não iniciar ativação dos serviços existentes ou declarar avaliação de modelo real como concluída
sem o respectivo procedimento e evidência. E1.3 implementa propriedade, permissões, identidade dos
workers/canais e isolamento de eventos; detalhes e bateria final no registro de progresso.
Validação final: 932 testes aprovados em 145,103 s; Ruff nos 27 arquivos Python do pacote.
E1.4 deve preparar migração explícita e reversível do legado, validar vínculos da janela/celular,
concluir rastreabilidade/retenção pendentes e demonstrar restauração antes da ativação real.

Atualização E1.4: por decisão do usuário, manter dados antigos no operador `local`. Ferramenta
administrativa offline com `plan/prepare/verify/restore`, backup conjunto, catálogo de integridade,
preparação de fontes legadas e suspensão de efeitos pendentes implementados. Caches de modelos
e relatórios de testes são excluídos explicitamente, preservando os originais. Foram adicionadas
auditoria de gravações diretas/contas, proteção entre processos e omissão de argumentos/erros
sensíveis; política de retenção/exportação e protocolo em `migracao-e-retencao.md`.
Não há troca automática da instalação ativa, transferência para contas ou garantia de auditoria
transacional universal. Ler a evidência e o primeiro item pendente de E1.4 em
`enterprise-progress.md`; não repetir E1.1–E1.3 nem alterar o modelo para avançar esta etapa.

Continuação E1.4: aceite do legado local já registrado. Diário transacional implementado para
gravações protegidas de estoque/fornecedores/memórias/cadastros e contas, incluindo exclusão e
revogação de sessões; JSONL é projeção auxiliar. Exportação paginada privada disponível.
Evidências finais/cópia real e primeiro item pendente constam na última seção do progresso.
E1 permanece sem aceite funcional de produção enquanto vínculos/caminhos/canais não forem
validados. A nova garantia não cobre automaticamente SQL externo, arquivos e outros stores;
rotação manual privada dos logs históricos está disponível, sem purgar o diário. Definir
periodicidade e retenção continua requisito para piloto prolongado.

Atualização de 08/10/2026: preparo e recuperação do conjunto real concluídos. Inventário da
recuperação corresponde ao backup; verificação independente de 10 bancos, 57 documentos e
2 arquivos de contas passou. Os 111 checkpoints históricos sinalizados estão encerrados e
com autorização fechada; preservar sem reatribuição ou replay. O manifesto continua pedindo
revisão e não autoriza ativação. Uma falha de auditoria por SQL previamente preparado foi
reproduzida e corrigida pela invalidação dos statements ao vincular a origem da operação.
Evidência e teste final em `enterprise-progress.md`. Primeiro pendente: mapear as raízes reais
de runtime e validar login/permissões, `acesse`, downloads e canais em ativação controlada.
Comparar novamente as origens antes de usar a cópia; não substituir a instalação com um
snapshot antigo que divergiu, nem iniciar o aplicativo sobre a pasta de recuperação.

Continuação de 08/10/2026: `scripts/enterprise_migration.py review` verifica a integridade do
conjunto, mapeia todas as raízes e pode conferir a atualização das origens com escritores
encerrados. É revisão administrativa, sem troca automática da instalação. Contratos de login,
`acesse`, concessões, revogação e download privado são testados após preparar/copiar um candidato
sintético em runtime separado. Resultados e atualização da base real no registro de progresso.
Aceite do runtime ativo e transporte real continuam separados desses testes.
Revisão real concluída: bundle íntegro e sete raízes corretas; snapshot diverge em dois arquivos
de configuração/estado do WhatsApp alterados antes desta continuação. Preservados os originais.
Primeiro pendente atualizado: preparar/recuperar/revisar conjunto novo antes da ativação.
Bateria ampliada com 1.036 aprovados e verificação final de migração com 47 aprovados; escopos,
hashes e tempos no registro de progresso, sem interpretar esses números como testes do LLM.

Continuação do snapshot atualizado (08/10/2026): novo conjunto preparado e verificado em
`.tmp/enterprise-plan/E14-real-20261008-refresh/bundle`; revisão concluída com sete raízes
corretas e zero diferenças nas origens. Recuperação integral em pasta separada concluída,
com 38.397 arquivos e conferência independente de 10 bancos, 57 documentos e 2 arquivos de contas.
Acrescentada opção administrativa `restore --backup-only-recovery`, mantendo a verificação
integral do original sem depender de candidato danificado; padrão preservado. Bateria final
de migração passou com 55 testes (oito novos); não são medições do modelo nem aceite ativo.
Consultar o resultado final/primeiro item pendente no fim de `enterprise-progress.md` antes
de repetir qualquer procedimento em diretórios já existentes.
Consolidado privado: `data/enterprise_baselines/e14-refresh-closure-2026-10-08.json`.
Pacote offline concluído; E1 ainda requer aceite funcional com contas/interfaces/canais reais.
Primeiro pendente: ativação controlada com login/concessões, `acesse` e downloads, preservando
o legado local e sem replay de tarefas/mensagens. Revalidar origens se usadas antes da troca.

Continuação do aceite E1.4 em 08/10/2026: piloto TCP com cópia real revisada, login observado,
comandos seletivos, PDF baixado na interface e isolamento/revogação/WebSocket verificados.
Modelo nativo medido na RX 7600 com 37/37 camadas offloaded. Eliminada espera repetida pelo
JEV/KEV indisponível; saídas protegidas antes de exportar e nomes únicos de relatórios.
Detalhes e limites no último registro de `enterprise-progress.md`; não confundir com ativação
da instalação original. Primeiro pendente: janela Windows e resposta/arquivo nos canais físicos
celular/WhatsApp; depois rever origens antes da substituição controlada. E1 permanece em andamento.

Em cada etapa registrar: status, arquivos alterados, cenários, comandos, resultados reais,
falhas conhecidas, parâmetros do ambiente e próximo item pendente. Uma etapa só é concluída com
aceite demonstrado; implementação parcial fica explicitamente pendente. Registrar nova versão de
baseline a cada entrega. Esta análise não autoriza commit, push, envio externo ou publicação.

### Registro obrigatório ao interromper ou concluir um pacote

```text
Etapa/pacote:
Estado: pendente | em andamento | concluído | bloqueado
Objetivo e critérios de aceite:
Alterações anteriores encontradas e sobreposições:
Arquivos alterados nesta etapa:
Validação executada (ambiente, comando/cenário, resultado):
Medições reais / mocks / metas ainda não medidas:
Migração, backup e recuperação quando aplicável:
Falhas, limitações e decisões pendentes:
Primeiro item pendente e próximo comando/cenário:
```

Ao retomar, ler este plano e o registro mais recente, conferir o diff atual e executar apenas o
primeiro pacote pendente. Não repetir benchmark antigo como medição nova. Não mudar “pendente”
para “concluído” só por alcançar o limite de uso ou por deixar a implementação parcialmente pronta.
Cada entrega requer comparação apropriada e ausência de regressão no escopo afetado.

Continuação E1.4 em 08/10/2026: o usuário confirmou que o PDF da janela Windows ficou correto.
Conservada a fonte do relatório genérico após `acesse estoque`; evitado encoder pesado; link Qt
abre apenas relatório registrado e validado em worker. Companion web agora entrega anexos e
registra o turno antes das respostas imediatas. Aceite TCP/TLS sintético passou, incluindo QR,
download, isolamento, recusa sem `acesse` e revogação; não confundir com telefone real.

**Primeira etapa pendente ao retomar:** disponibilidade/pareamento do WhatsApp e aceite físico
de resposta/arquivo, mantendo canais/dados originais. Verificar também o companion legado da Qt,
que usa LOCAL e ainda não recebeu integração/aceite de anexos por conta. Depois revalidar origens
antes de ativar a instalação. E1 continua em andamento. Consultar o último registro de
`enterprise-progress.md` e `e14-desktop-mobile-acceptance-2026-10-08.json` antes de repetir testes.

Novo ponto de retomada de 08/10/2026: integração de arquivos do companion da Qt implementada e
aceita localmente por TLS/worker/PDF reais; WhatsApp físico teve aceite humano de resposta e PDF
aberto. A Qt continua LOCAL e não recebeu login multiusuário. Primeira pendência passa a ser
o companion no navegador do telefone, seguido de voz e revisão das origens/auditoria antes da
ativação de dados. Resultados e falhas conhecidas no último registro de `enterprise-progress.md`;
consolidado do pacote `e14-native-mobile-acceptance-2026-10-08.json`. Preservar a instância normal
e o pareamento; não repetir tarefas antigas ou substituir a base original para esse aceite.

Atualização do ponto de retomada — 08/10/2026: usuário confirmou voz (transcrição/resposta/fala)
e download do PDF no navegador do celular. Whisper móvel foi protegido contra download automático,
tokenizer ausente, cache incorreto, concorrência e cancelamento em esperas. Corrigida inicialização
concorrente do arquivo de lock Windows encontrada na bateria de auditoria. Consultar o último
registro de `enterprise-progress.md` e a evidência `e14-voice-audit-acceptance-2026-10-08.json`.
Primeiro pendente: identificar versão/processo do serviço do aceite e obter um período sem
escritores para comparar origens/snapshot/diários antes de ativar dados. O bundle antigo não tem
freshness atual certificada. Preservar sessões/pareamentos; não repetir os aceites já confirmados.

Novo ponto de retomada — 08/10/2026, após o aceite móvel: novo bundle preparado, recuperação
verificada em pasta separada e revisão das sete raízes concluída com zero divergências no instante
da revisão. Piloto atualizado em `http://localhost:8792/app`, fontes conferidas contra os 71 hashes
da bateria de 283 testes e **15 cenários TCP reais aprovados**. Copiados 290 arquivos empresariais/
runtime; 43.179 chaves de sessões WhatsApp excluídas somente do piloto sem transporte, mantendo
backup/candidato completos. Original, pareamento e históricos preservados. Detalhes, tempos e
limites em `enterprise-progress.md`, consolidado `e14-post-mobile-closure-2026-10-08.json`.

**Primeiro pendente:** revisão do lançamento/identidade da instalação normal para a ativação
final; depois E2 (responsividade e partida). Não repetir snapshots/testes físicos já aceitos
sem mudança ou risco novo que justifique. Conferir freshness antes de eventual substituição
de dados, que este consolidado não autoriza. O aceite do piloto está fechado no escopo acima;
E1 não é declarado pronto para produção, Qt segue LOCAL e retenção operacional prolongada
continua pendente. Não iniciar serviço sobre `recovered` nem escrever no bundle verificado.

### Ponto de retomada E2.1 — 08/10/2026

Revisão do lançamento normal realizada: atalhos da área de trabalho apontam para os batchs do
projeto; atalho do Menu Iniciar apontava para executável ausente e foi corrigido para a `.venv`
e `main.py`, com cópia reversível do anterior. Configuração efetiva lida sem iniciar serviços:
`acesse` ativo, móvel habilitado e GGUF Qwen3 8B disponível. Não houve substituição de dados,
replay de tarefas ou ativação da instalação original por este aceite. Retenção prolongada e
escopo LOCAL da Qt continuam limites de produção, sem impedir E2 nas fronteiras já testadas.

E2.1: bootstrap sem imports/preload de modelos opcionais, RAG aquecido somente quando necessário,
checagem/recuperação em worker sem aquecer modelo frio, respostas prontas em conversas independentes
durante inferência. Bateria de 178 testes passou; revisão final da entrada com 21 testes passou
(há sobreposição, não somar); 15 cenários TCP reais passaram no piloto reiniciado. Medição isolada
do logging: 38.421,690 ms antes e 0,485 ms depois, sem medir startup completo ou inferência.
Evidência `e21-startup-acceptance-2026-10-08.json`, detalhes em `enterprise-progress.md`.

**Primeiro pendente E2.2:** abertura da janela sem aguardar GGUF/serviços, estados de preparação
e falha/cancelamento, e depois fila limitada por identidade com consultas determinísticas
independentes. Construção da janela ainda levou 2,394 s no smoke isolado e a carga GGUF continua
no caminho principal. Não declarar E2 inteira concluída nem repetir migração/aceites físicos.

### Ponto de retomada E2.2 — 08/10/2026

Partida em worker implementada: janela aparece antes da carga, mantém identidade/capacidades rápidas,
mostra preparação/falha/cancelamento e permite tentar novamente. Diálogo de download usa thread Qt;
fechamento e cancelamento não duplicam limpeza. Fila FIFO limitada no coordenador: 8 pedidos pesados
no total e 2 por identidade, incluindo ativo; cancelamento remove espera, histórico mantém ordem e
`queue_wait` é medido. A janela Qt ainda conserva uma resposta por vez; prioridade e consultas locais
independentes não foram implementadas neste pacote.

Suíte revista: 2.561 aprovados, 3 pulados, 10 lentos/integração excluídos; 15 cenários TCP reais passaram.
Tentativa anterior abortou em Qt; corrigida preparação de dois testes, sem prova isolada da causa nativa.
Janela offscreen/cópia privada: construção/show 831 ms, carga pronta 16 s depois, identidade durante
preparação 321 ms após show. GGUF real reconheceu RX 7600/Vulkan, sem fallback CPU. Não é partida
completa da instalação normal nem comparação controlada de todas as configurações.

Pergunta geral real: 40,6 s fria, 31,4 s carregada e 6,1 s na repetição; respostas conhecidas paralelas
188/171 ms. Coletor inicial atingiu HTTP 429 a 10 Hz; coleta a 2 Hz passou, sem alterar a proteção HTTP.
Tempos são amostras; não atribuir variação à cache/contexto sem separar prefill/geração. Consolidado
`data/enterprise_baselines/e22-startup-acceptance-2026-10-08.json`, detalhes em `enterprise-progress.md`.
Piloto E22 apenas na cópia privada em 8792; status/marcador próprios, original/canais preservados.

**Primeiro pendente E2.3:** medir preparação/prefill/geração e contexto da pergunta geral sem ferramentas;
selecionar otimização com evidência; consultas locais independentes e prioridade/espera justa. Depois
construção da janela, stream e refresh. Modelo, dependências e configurações globais preservados.
Não declarar E2 completa ou ativação original concluídas; não repetir snapshots/aceites físicos.

### Ponto de retomada E2.3.1 — 09/10/2026

Implementadas mudanças pequenas após perfil real: a preparação quente era quase toda conexão
com JEV indisponível, não verificação de GGUF. Intervalo após falha agora 60/120/240/300 s, com
recuperação antecipada pela saúde positiva do modelo configurado. Decisões concorrentes seguem
fallback sem criar fila adicional; cancelamento/limite são conferidos antes/depois do provedor.
`model_prepare` conserva o agregado; `model_readiness`, `model_routing` e `local_decision` mostram
as parcelas, incluindo a consulta JEV dentro da seleção. Não somar parcelas e agregado.

Corrigido pedido breve singular: “responda em uma frase curta” agora usa o caminho breve já existente
do template Qwen. Pedidos detalhados, operações e prefixo explícito `TAREFA:` mantêm a política anterior.
Perguntas gerais continuam geradas pelo modelo. Sem troca de modelo, dependências ou configurações
globais. Mudanças anteriores do usuário/OpenCode preservadas; cópias `before-*` no pacote privado.

HTTP real indisponível, intervalo de 30 s: segunda consulta 2.044,634 ms antes e 0,031 ms depois.
Primeira falha continua ~2,06 s. GGUF Qwen3 8B/Vulkan, mesma pergunta sintética após pré-carga:
8,547 s antes e 4,182 s depois; repetição 7,407 s e 0,875 s. São amostras, sem sementes/percentis
ou avaliação de qualidade. Contadores nativos e limites em `enterprise-progress.md`; prefill
da repetição reaproveita contexto, não representa inferência fria. 350 regressões e 15 cenários
TCP passaram; suíte final ampla aprovada após a correção de memória descrita abaixo. Piloto E23 inicial frio em 8792, 86 fontes fixadas,
`server-status-e23.json`/`stop-server-e23`, sem canais externos ou substituição da instalação normal.

**Primeiro pendente após fechamento da revisão abaixo: E2.3.2**, para
avaliar rota de perguntas gerais sem ferramentas e consultas locais independentes, contexto/qualidade,
prioridades e métricas nativas contínuas. Não aplicar modo breve a raciocínio complexo sem avaliação;
não declarar E2 completa. Primeira conexão JEV falha e cancelamento nativo ainda são cooperativos.

Revisão da suíte E23: primeira execução ampla teve 2.577 aprovados/1 falha/3 pulados/10 excluídos.
Falha reproduzida como cache de memórias desatualizado, sem perda dos dois registros salvos.
Aplicada revisão transacional no esquema 4, preservando dados; migração/rollback/concorrência
validados em 250 testes selecionados. 88 fontes finais fixadas em `sources-final.json`; piloto
`serve_final.py`, status `server-status-e23-final.json`/marcador `stop-server-e23-final`.
Ruff passou em 12 arquivos; suíte ampla final aprovada. Consultar a revisão adicional no
registro de progresso; não contar a primeira suíte como aprovada nem somar baterias sobrepostas.

**Fechamento E2.3.1 — 09/10/2026:** 2.581 testes aprovados, 3 pulados, 10 lentos/integração
excluídos; 352,60 s de CLI. 15 cenários TCP aprovados na revisão final, fontes conferidas,
modelo descarregado e canais externos preservados. Consolidado
`data/enterprise_baselines/e23-responsiveness-acceptance-2026-10-09.json`.
Primeiro pendente **E2.3.2: perguntas gerais e consultas locais independentes**, seguido de
prioridades/espera justa e contexto/qualidade. Primeira conexão JEV indisponível continua ~2 s;
modo breve automático de toda pergunta geral não foi implantado. E2 e ativação original continuam
em andamento. Não repetir migração, snapshots ou aceites físicos sem nova razão.

### Ponto de retomada E2.3.2 — 09/10/2026

Fechada no escopo de perguntas gerais e listagens determinísticas independentes. Pergunta geral
usa uma chamada com histórico elegível/orçamento existente, sem ReAct, seleção de ferramentas,
embeddings ou especialistas. Anexos, fontes autorizadas e tarefas explícitas mantêm o caminho
operacional. Raciocínio detalhado permanece; não foi ativado modo breve para qualquer pergunta.

Leituras exatas usam um worker separado no coordenador web/canais compartilhados, limite 8/2 por
identidade, cancelamento/encerramento e permissões revalidadas. Mesma conversa conserva ordem.
Relatórios, escrita, web e memória não usam essa fila. Janela Qt usa a nova rota geral, mas continua
com uma resposta ativa. Registro de métricas acrescenta preparação de resposta, leitura de módulo
e identificação da fila; não registra documentos ou conteúdo sensível.

**Validação final:** 2.614 testes aprovados, 3 pulados, 10 desmarcados; 393,95 s. Ruff check/format
passou em 12 arquivos. 15 cenários TCP reais passaram no piloto privado com 94 fontes fixadas.
Consulta real da agenda durante inferência concluiu em 206,47 ms sem chamar modelo; cancelamento
posterior em 82,05 ms liberou o lock. São amostras, não percentis/SLA. Perguntas gerais tiveram
tempos variáveis, inclusive explicação mais lenta; geração detalhada atingiu primeiro token em
24,587 s, sem resposta visível antes da interrupção. Causa interna desse tempo ainda não separada.
Ver evidências, tentativas reprovadas e limites em `enterprise-progress.md`.

Piloto atual: `http://localhost:8792/app`, script `E232-general-20261009/serve.py`, status
`server-status-e232.json`, encerramento `stop-server-e232`; modelo frio e canais externos
desativados. Fontes `sources-verified.json`; consolidado local
`data/enterprise_baselines/e232-responsiveness-acceptance-2026-10-09.json`. Original, dados,
pareamento e rascunhos preservados. Sem novo commit/push; mudanças na instalação normal entram
na próxima inicialização. Não repetir aceites físicos/migração sem mudança pertinente.

**Primeiro pendente em E2:** prioridades/espera justa dentro da fila pesada e avaliação da
latência/qualidade de perguntas detalhadas com corpus. Separar prefill, raciocínio, decodificação,
cache e entrega em amostras frias/quentes; não trocar modelo/configuração global antes de medir.
Depois: consultas com filtros/paginação e integração de concorrência na janela. E2 inteira,
retenção e ativação original permanecem em andamento.

### Ponto de retomada E2.3.3 — 09/10/2026

Fechada a política de despacho da fila pesada: prioridade interativa, cota de duas perguntas
antes de uma tarefa em espera, alternância entre identidades e antiguidade após 30 s. Mantidos
limites por identidade, ordem da conversa, cancelamento, permissões e aprovações de escrita.
Não há preempção do ativo ou inferência paralela. Pergunta geral não inicia equipe apenas
porque o Work tem agentes selecionados. Leituras determinísticas seguem independentes.

Preferências de estilo compactadas somente na rota geral, mantendo modo/nível, continuidade,
exemplos e incerteza. `response_state` separa conclusão do fluxo, truncamento, erro e ausência
de resposta visível; parciais marcadas no histórico e excluídas da extração de fatos. Conclusão
do fluxo não certifica veracidade. Corpus sintético e benchmark opt-in versionados, sem exportar
conteúdo sensível, respostas, credenciais ou documentos.

Seis turnos reais por versão, Qwen3 8B/Vulkan/RX 7600, mesma configuração: mediana terminal
91,402 -> 75,819 s; primeiro texto visível 51,331 -> 38,305 s; prefill 22,349 -> 14,771 s.
Carga fria ~7,3 s nas duas versões. Nenhum modelo, dependência ou ajuste global alterado.
Todas as checagens de presença de fatos passaram, mas uma resposta posterior ainda truncou,
uma passagem de capacidade regrediu e correções chegaram a 112 s. São amostras com cache/
saída variáveis, não percentis, SLA ou prova geral de qualidade. Ver detalhes e tentativas
reprovadas em `enterprise-progress.md`; não tratar a coleta anterior encerrada com assertion
ou suítes incompletas/com falha como aprovações.

Validação final: **2.653 aprovados, 3 pulados, 10 lentos/integração excluídos**, 385,15 s de CLI;
Ruff em 23 arquivos Python e 15 cenários TCP reais aprovados. 100 fontes fixadas na suíte;
99 comuns no piloto, todos idênticos. Piloto privado `http://localhost:8792/app`,
`E233-priorities-20261009/serve_final.py`, status `server-status-e233-final.json`,
marcador `stop-server-e233-final`. Modelo descarregado/canais externos desativados. Consolidado
`data/enterprise_baselines/e233-responsiveness-acceptance-2026-10-09.json`. E2.3.2/E2.3.3
compõem o checkpoint solicitado; dados, modelos, pareamento e 37 rascunhos preservados.
Instalação normal receberá o código na próxima inicialização, sem substituição de dados.

**Primeiro pendente: E3.1 — backend/memória e orçamento/prázo de respostas detalhadas**, em
apoio a E2. Medir contexto/batch/VRAM e respostas completas antes de propor ajustes; avaliação
humana com corpus maior, sem impor modo breve ou configurações globais silenciosas. Depois,
continuar E2 com filtros/paginação e concorrência na Qt. E2 inteira, ativação original e retenção
continuam em andamento. Não repetir migração, snapshots ou aceites físicos sem motivo novo.

### E3.1 — backend/memória e orçamento/prazo (09/10/2026, fechada no escopo)

- Implementados orçamento por pedido e contexto efetivo: padrão 1.536 tokens/120 s;
  pedido explicitamente detalhado, em detalhes ou passo a passo: 3.072/240 s. Tetos explícitos
  e prazos externos menores continuam valendo. O prazo da Qt inclui preparação, não só geração.
- Contagem nativa do template GGUF textual compatível; reserva de saída e margem de 64 tokens,
  mantendo as duas trocas recentes. Formatos customizados continuam com estimativa declarada.
- Override explícito de contexto/CPU precede perfil; batch, threads, mmap/mlock e atenção/offload
  são repassados pelos caminhos de carga. Configuração idêntica reutiliza o modelo; diferente recarrega.
- Telemetria sem conteúdo: contexto/batch/threads, pedido de GPU e motivo de fallback;
  contagem/reserva de saída e memória RSS/RAM por etapa nos ensaios. Camadas realmente offloaded
  não são declaradas quando o binding não as informa.
- Pedido adicional de rapidez: restringir seleção do JEV aos modelos habilitados;
  definições factuais curtas usam template sem raciocínio prolongado quando compatível.
  Comparações, demonstrações e pedidos detalhados mantêm raciocínio. Não há respostas fixas novas.
- Encontrada no modelo real e corrigida a classificação de “Defina memória RAM”, que acionava
  preparação de ferramentas/embeddings. Definições não consultam memórias do usuário.

Retomada: `.tmp/enterprise-plan/E31-backend-budget-20261009`. Primeiro ensaio padrão
`data/latency_benchmarks/detailed-20261009-140536-031896.json`: seis respostas completas;
isso não representa certificado de qualidade. Série nativa serial em `bench_series.ps1`,
estado em `native-series-phase.txt`: controle com raciocínio versus caminho factual rápido,
batch 512 e contexto 24k, sem mudar configurações globais. Uma tentativa anterior foi
interrompida por carregar embeddings indevidamente; preservar seus logs como evidência negativa.
Validação aceita: **2.687 testes aprovados, 3 pulados, 10 lentos/integração excluídos**;
cobertura **75,28%**, Ruff check/format em 25 arquivos Python. A suíte final fixa 108 fontes,
e os 37 rascunhos preexistentes permaneceram idênticos. Tentativas com falhas foram preservadas
e substituídas pela execução aceita, sem somar baterias sobrepostas.

Comparação factual real, seis turnos por caminho, mesmo código/configuração/seed e modelo
carregado: mediana de resposta completa **18,098 -> 6,989 s**; primeiro texto visível
**7,057 -> 0,200 s**. São casos sintéticos pequenos, com checagem de presença de fatos,
não avaliação humana, percentis ou SLA. Validação nativa final: três perguntas simples,
medianas 6,868 s/0,196 s; três detalhadas, 44,564 s/17,598 s, todas completas e com os fatos
esperados. Prontidão fria foi medida separadamente (~7–8 s).

Batch 512 não demonstrou vantagem clara; contexto 24k aumentou a memória GPU compartilhada
na amostra e a espera. Permanecem 16k/1024 na configuração global. Alocações pontuais de GPU
não medem utilização nem provam a causa da demora; Vulkan/RX 7600 foi identificado pelo
runtime nativo. O resumo do binding pode omitir Vulkan e não certifica camadas offloaded.
Os últimos ajustes de compatibilidade visual e nomenclatura de diagnóstico passaram na suíte;
não alteram a inferência geral medida. Cancelamento de kernel nativo continua cooperativo.

Consolidado local: `data/enterprise_baselines/e31-responsiveness-acceptance-2026-10-09.json`.
Checkpoint inclui somente código, testes e plano; dados, documentos, modelos, pareamento e
rascunhos ficam preservados. Não houve reinício da instalação normal nem mudança global;
o código passa a valer na próxima inicialização normal. E3 inteira não está encerrada.

**Primeiro pendente: E3.2 — contexto/cache e orçamento de agentes/documentos por hardware**.
Medir os caminhos com ferramentas/RAG e saídas extensas, reutilização de contexto e espera,
com corpus maior e avaliação humana. Investigar microbatch/KV efetivos antes de qualquer ajuste
global. Em paralelo ao plano, E2 ainda requer filtros/paginação e concorrência na Qt; retenção
e ativação original continuam pendentes. Não repetir aceites físicos sem mudança pertinente.

### E3.2 — contexto/cache e agentes/documentos (09/10/2026, fechada no escopo)

Implementados contagem de ferramentas/memória por iteração no contexto efetivo, reserva de saída,
prazo da sessão e corte de trocas completas, sem separar chamada/resultado. Cache do template
compilado apenas, sem resultados privados; invalidado ao descarregar/trocar modelo/template.
RAG com lock cancelável e checagem antes/depois de embedding/reranking; erro estruturado não
vira fato confirmado, documento parcial recebe aviso e reranker fica offline.

Medições reais e tentativas reprovadas em `enterprise-progress.md` e no pacote
`.tmp/enterprise-plan/E32-context-20261009`. Reutilização do prefixo foi observada, mas não houve
ganho terminal demonstrado na comparação pequena. Contagem do template caiu de ~15,6 para
~1,9 ms; microbatch real 512 confirmado, sem alterar perfil global. Avaliação humana/corpus
maior continuam pendentes. Suíte conjunta aceita: **2.747 aprovados, 3 pulados, 10 excluídos**;
cobertura **75,39%**. Fixadas 340 fontes; 37 rascunhos e configuração local preservados.

E4.1 também validada neste checkpoint: **consultas empresariais com filtros seguros**,
começando por estoque abaixo do mínimo e buscas textuais explícitas de clientes/fornecedores.
Manter `acesse`, privilégios da conta, escrita com aprovação e pedidos compostos completos.

### E4.1 — consultas empresariais com filtros seguros (09/10/2026, fechada no escopo)

Leitura direta de estoque abaixo do mínimo, reposição e busca textual explícita entre aspas em
clientes/fornecedores. Sem inferência, memória ou RAG; mesmo parser nos canais. Pedidos compostos
e filtros desconhecidos continuam completos no modelo; `acesse`/ACL e escrita aprovada preservados.
Regressões de fontes, argumentos, acentos, igualdade no mínimo e janela passaram. Medições em
serviços/persistência/coordenador reais, dados sintéticos: medianas ~170 ms, três amostras por
consulta. Não são SLA ou validação em base grande. Suíte ampla conjunta passou; evidência local
em `data/enterprise_baselines/e32-e41-responsiveness-acceptance-2026-10-09.json`.
Checkpoint inclui somente 20 arquivos de código/testes/plano. Instalação normal não reiniciada.

**Primeiro pendente: E4.2 — consultas paginadas e filtros estruturados**.
Limitar materialização de registros em SQL, preservar busca Unicode e limites por conta/módulo;
ampliar períodos da agenda sem descartar ações compostas. Depois, seguir fluxos da matriz E4/E5
com evidência/artefatos; avaliação humana, E1 original e partes de E2/E3 permanecem pendentes.

### E4.2 — páginas e filtros locais (09/10/2026; fechada no escopo em 10/10/2026)

Clientes e fornecedores agora consultam uma página no SQLite, desserializando no máximo 200
registros. Busca mantém Unicode, caracteres literais e os campos existentes; filtros exatos
por status/tipo/segmento ou status/categoria usam parâmetros SQL. Desempate estável por rowid,
sem migração de esquema ou cache de resultados privados. Lista parcial informa mais resultados;
nenhum resultado na segunda página não é tratado como cadastro inteiro vazio.

Parser comum: `acesse clientes e liste clientes na página 2`; `acesse fornecedores e liste
fornecedores categoria "Aço"`; texto entre aspas pode incluir página. Comandos compostos,
campos desconhecidos e páginas inválidas mantêm o pedido inteiro. Serviços completos usados
pelas telas/exportação permanecem disponíveis; paginação das telas/API ainda pendente.

Agenda ganhou hoje/amanhã/semana civil/mês e duas datas inclusivas, com validação anterior à
leitura. `todos` inclui concluídos/cancelados no intervalo explícito, sem ignorar as datas.
Corrigida decisão que interpretava «hoje» como pesquisa web mesmo com leitura exata da agenda;
modo explicitamente escolhido e permissões continuam prevalecendo. Agenda ainda materializa
os registros para interpretar datas legadas: paginação SQL desse módulo permanece pendente.

404 regressões direcionadas passaram. Comparação sintética com 10 mil registros por módulo,
três amostras, mesmos resultados: primeira página ~84 -> 11 ms em clientes; ~79 -> 14 ms em
fornecedores. Pico de alocação Python ~8 MB -> 57 KB e ~6 MB -> 53 KB, respectivamente. Essa
rodada antecede a checagem adicional de cancelamento nas listagens antigas; medição final e
suíte ampla serão registradas no progresso. SQL ainda examina/ordena registros; não é SLA,
avaliação multiusuário ou medição da memória nativa do SQLite.

Retomada: `.tmp/enterprise-plan/E42-pagination-20261009`. Fechar medições/suíte/checkpoint antes
de ampliar escopo. Próximo técnico: E4.3 — paginação dos consumidores e consultas cronológicas
nos demais módulos; depois validadores e cobertura documental de E5. E1 original e partes de
E2/E3/E4 continuam pendentes; não declarar piloto inteiro concluído.


Fechamento em 10/10/2026: **2.862 aprovados, 3 pulados, 10 excluídos**;
cobertura **75.55%**, duração total da suíte 411,97 s (384,01 s no XML dos testes). Uma execução foi interrompida
sem XML final; log preservado em `full-suite-interrupted.log`, sem considerá-la aceita.
Execução completa em `full-suite-accepted.*` / `coverage-accepted.json`; 343 fontes verificadas,
37 rascunhos e configuração local preservados. Ruff check/format nos 15 arquivos Python.
Consolidação privada em `data/enterprise_baselines/e42-pagination-acceptance-2026-10-09.json`.
Instalação normal não reiniciada; esta etapa não comprova SLA/modelo/transporte reais.

**Primeiro pendente: E4.3.1 — ordenação cronológica e contrato HTTP paginado opcional**.
Depois E4.3.2: consumidores web/janela e agenda SQL; E5: critérios de conclusão e fontes.
E4.2 está fechada no escopo descrito, sem declarar E4 ou o piloto inteiro concluído.

### E4.3.1 — datas e paginação HTTP opcional (10/10/2026, fechada no escopo)

Datas DD/MM e ISO agora compartilham uma chave cronológica numérica no SQL, com desempate
por rowid. Listagens completas e páginas usam a mesma ordem; datas não interpretáveis ficam
no final, sem excluir registros ou regravar valores. Frações de segundo ISO consideradas na
precisão suportada pelo SQLite. Isso não substitui schemas/validação de datas nem define uma
política completa de fuso horário. Filtro de tipo de cliente usa o mesmo padrão legado “Outro”
que a interface já exibe; status ausente continua “Ativo”.

API de clientes/fornecedores aceita `limit=1..200`, `offset=0..2147483647` e filtros exatos;
qualquer offset explícito opta pela página, incluindo zero. Sem esses parâmetros mantém a
listagem completa anterior. Retorna `has_more`/`next_offset`; `count` conta os itens retornados,
não o total do cadastro. Conta e fonte do turno continuam verificadas pelo serviço. Uma página
vazia não libera outras fontes. Offset não garante snapshot entre requisições concorrentes.

Retomada/evidência: `.tmp/enterprise-plan/E43-consumers-20261009`. Regressões em serviços/API
isolados; medições sintéticas com três amostras, sem modelo/transporte real. Ordenação correta
adiciona custo SQL: primeira página de clientes ~21,65 ms versus ~110,06 ms para materializar
tudo na mesma versão, com 10 mil registros. Não afirmar melhora frente à rodada E4.2 em todas
as consultas. Suíte ampla final aceita com 344 fontes fixadas: **2.885 aprovados, 3 pulados,
10 excluídos; cobertura 75,57%; 406,04 s**. 37 rascunhos/configuração local preservados.
Consolidação em `data/enterprise_baselines/e431-consumers-acceptance-2026-10-10.json`.

**Próximo: E4.3.2 — consumidores e paginação da agenda.** Na web, preservar busca nos campos
exibidos e métricas totais (não apresentar contagem de página como total). Na janela, leitura
em worker, busca com debounce, cancelamento/resultados antigos, seleção após salvar e erros
claros. Medir interface com coleção grande e validar autorização antes de cada leitura.
Depois seguir E5, mantendo as pendências de ativação/avaliação descritas nos pacotes anteriores.

Retomada incremental de E4.3.2: medir e acelerar interpretação comum de datas da agenda,
preservando formatos legados; depois paginação/consumidores com os cuidados acima.

### E4.3.2a — interpretação rápida da agenda (10/10/2026, fechada no escopo)

Medição confirmou custo de tentar oito formatos para datas comuns. Caminho direto para
DD/MM/AAAA e ISO com data/hora/segundos, e HH:MM; validação por datetime, mantendo fallback
strptime para formas legadas. Formatos aceitos, datas inválidas, ano curto, espaços, acentos,
hora ligada ao dia da requisição e rejeição anterior de timezone/frações na agenda preservados.
Não confundir esse contrato com o updated_at empresarial, que admite ISO na chave de ordenação.

374 regressões direcionadas passaram; versão final do parser: 46 testes passaram. Em serviços
e SQLite reais com 10 mil registros sintéticos ISO: consulta do mesmo dia ~892,85 -> 194,22 ms,
mesmos 357 IDs, três amostras. Não mede modelo, GPU, transporte ou coleção empresarial real.
Agenda ainda materializa a coleção; melhoria não fecha a paginação SQL/consumidores de E4.3.2.
Formato legado com ano curto não teve ganho demonstrado; não alegar aceleração universal.

Evidência/retomada: `.tmp/enterprise-plan/E432-agenda-20261010`; snapshot da função anterior,
benchmarks antes/depois e hashes de 345 fontes. Suíte ampla aceita: **2.931 aprovados,
3 pulados, 10 excluídos; cobertura 75,59%; 402,46 s**. 37 rascunhos e configuração intactos.
Consolidação: `data/enterprise_baselines/e432a-agenda-acceptance-2026-10-10.json`.
**Primeiro pendente após o fechamento: E4.3.2b — consumidores paginados e canceláveis**, com
métricas totais/busca da web e preservação de seleção/fechamento da janela; agenda SQL permanece
na sequência, respeitando datas legadas e snapshot/ACL. E5 ainda pendente.

### E4.3.2b.1 — cadastros na janela Windows (10/10/2026, fechada no escopo)

Fornecedores e cadastros genéricos agora consultam páginas de 50 registros em worker local,
com busca após 200 ms sem digitação, uma única consulta pendente e descarte de resultados
antigos. Fechar a janela cancela a operação; a thread Qt não espera o worker terminar.
Identidade e permissões são preservadas entre os sinais Qt e verificadas antes da leitura,
na entrega e ao selecionar/salvar. Navegação não concede acesso a agentes: a regra “acesse”
continua independente. Seleção após salvar fora da página fica identificada explicitamente.

169 regressões direcionadas passaram, 2 puladas. Os testes iniciais detectaram cancelamento
ausente em janela ainda não exibida; closeEvent corrigido e evidência negativa preservada.
Revisão adicional reproduziu espera não cancelável no getter de fornecedores; corrigida para
lock cooperativo. Teste de prazo expirado impede início de leitura. Rodada final direcionada:
174 aprovados, 2 pulados; suíte ampla anterior interrompida antes do fechamento para testar
essa correção, com log parcial preservado e sem XML de aceite.
Prévia offscreen com 10 mil clientes sintéticos: abertura 12,27 ms, primeira página 49,44 ms,
uma amostra. Fontes carregadas apenas no script de prévia; não há alteração global de fonte.
Imagem inspecionada com página 2 legível e intervalo 51–100. Não é SLA nem aceite da instalação
normal. Gravações existentes ainda são síncronas; esperas nativas SQLite têm limitações.

Comparação isolada com o diálogo anterior da base 2880e76, mesmos serviços SQL preparados,
10 mil registros por módulo e três amostras alternadas, medianas: abertura de clientes
425,44 -> 4,17 ms, página pronta 425,44 -> 29,03 ms; fornecedores 343,83 -> 3,42 ms e
343,84 -> 23,07 ms. O diálogo anterior montava 10 mil linhas; o atual monta 50 por página.
É redução do trabalho inicial por paginação, mantendo navegação, não aceleração de renderizar
10 mil linhas de uma vez. São janelas offscreen com bibliotecas/fontes já carregadas, sem LLM.

Evidência de retomada: `.tmp/enterprise-plan/E432b-ui-20261010`. Suíte ampla concluída abaixo.
Não fechar E4.3.2b inteira: web, métricas globais, busca nos campos exibidos e agenda SQL seguem
pendentes; depois E5. Configuração/modelo e os rascunhos anteriores devem permanecer intactos.

Fechamento: **2.951 aprovados, 3 pulados, 10 excluídos; cobertura 75,86%; 471,48 s**.
348 fontes verificadas, 37 rascunhos e configuração local preservados. Consolidação em
`data/enterprise_baselines/e432b1-windows-pages-acceptance-2026-10-10.json`. Oito arquivos
selecionados para publicação; instalação normal não reiniciada. **Primeiro pendente: E4.3.2b.2
— contrato de visualização web com página/indicadores consistentes**, depois consumidor web
com busca/navegação/cancelamento. Agenda SQL e E5 continuam pendentes.

### E4.3.2b.2 — contrato da visualização web (10/10/2026, fechado no escopo)

Novos GET /customers/view e /suppliers/view, opt-in, com página limitada e indicadores
globais total/active/contactable/profiled. Filtros e página usam a mesma transação SQLite,
incluindo writer externo em WAL. A lista antiga e a paginação das ferramentas permanecem
compatíveis. A busca segue os valores/ordem do DTO exibido, incluindo ID, telefone, notas,
tipo e datas; status é literal, como no filtro atual da web. Origem/conta validadas antes
da leitura e na entrega, com cancelamento cooperativo quando há controle vinculado.

Contagem dos resultados de busca livre é opcional: count_matches=true. Por padrão retorna
filtered_count=null nesses casos; não é zero nem total global. has_more mantém a navegação.
Sem busca textual, a contagem exata usa o cálculo simples de status na leitura dos indicadores.
Medição inicial mostrou consulta contada de fornecedores mais lenta; evidência negativa mantida.

144 regressões selecionadas passaram; após incluir falha SQL/recuperação, 56 testes do contrato
passaram. Controles: escopo, conta, rejeição antes de ler, fonte não concedida sem inicializar
base, snapshot, defaults/null, caracteres literais, limites, página vazia e acesso sem lista inteira.
Ruff passou. A suíte ampla com fontes congeladas foi concluída no fechamento abaixo.

Três amostras alternadas, 10 mil registros por módulo, saída equivalente; comparação contra
lista completa + cálculo Python equivalente aos filtros/indicadores da web, sem navegador/LLM:
clientes inicial 129,69 -> 44,32 ms, telefone padrão 141,18 -> 80,10 ms, status 125,81 -> 42,15 ms;
fornecedores 111,65 -> 38,55 ms, telefone padrão 130,37 -> 88,51 ms, status 112,38 -> 41,31 ms.
Telefone com contagem exata: fornecedores 125,46 -> 144,34 ms, ainda mais lento; clientes
149,35 -> 136,66 ms. Não afirmar aceleração universal nem equivalência entre amostras de rodadas.
Pico Python separado da medição de tempo: ~14,4 MB -> 62–65 KB em clientes, ~9,9 MB -> 63–67 KB
em fornecedores. Não inclui memória nativa do SQLite. Indicadores ainda percorrem linhas SQL.

Pacote `.tmp/enterprise-plan/E432b-web-20261010`. Frontend ainda usa a lista antiga: esta etapa
prepara o contrato, não ativa paginação na tela nem cancelamento por desconexão HTTP. Próximo:
E4.3.2b.3 — consumidor web, debounce, navegação, respostas atrasadas, métricas e cancelamento;
depois agenda SQL/E5. Modelo, configuração global e instalação normal sem mudanças.

Fechamento: **3.007 aprovados, 3 pulados, 10 excluídos; cobertura 75,91%; 480,05 s**.
350 fontes verificadas e 37 rascunhos/configuração intactos. Consolidação em
`data/enterprise_baselines/e432b2-web-view-acceptance-2026-10-10.json`. Oito arquivos para
publicação; frontend/instalação normal não ativados. **Primeiro pendente: E4.3.2b.3a —
cancelamento por desconexão HTTP e prazo das leituras**. Depois b.3b, consumidor web com
paginação, métricas, busca, seleção e compatibilidade com servidor antigo durante atualização.
Agenda SQL/E5 permanecem pendentes. Contrato detalhado de retomada no pacote privado.

### E4.3.2b.3a — cancelamento das leituras HTTP (10/10/2026, fechado no escopo)

Os dois endpoints /view executam no threadpool com principal/contexto preservados, controle
cooperativo e prazo local de 30 s. Desconexão e cancelamento do await retiram a espera da fila,
sinalizam o worker e impedem entrega tardia. O prazo vale também para a fila antes do worker
iniciar; watcher não bloqueia o event loop. Não altera operações de escrita/relatórios/tarefas.
Falha, permissão e prazo retornam mensagens humanas sem conteúdo/credenciais nos logs.
CLI HTTP/HTTPS passa a desativar access_log, como já fazia a janela, para não registrar termos
privados presentes em URLs. Configuração global, modelo e instalação normal permanecem intactos.

150 regressões relacionadas passaram; após acrescentar grant do turno e verificar o lançador,
14 testes de controle/servidor passaram. Inclui desconexão antes/durante/depois, await cancelado,
fila bloqueada, prazo antes/durante leitura, papel e grant preservados e erro sem dados privados.
Teste de transporte real: socket TCP loopback + Uvicorn + endpoint real com leitor sintético
cooperativo. Ao encerrar a conexão, worker terminou em **69,94 ms**, uma amostra. Não mede banco,
modelo, navegador ou espera nativa; autenticação foi verificada nos testes do app completo.
Servidor próprio encerrado; nenhum serviço normal tocado. Esperas nativas SQLite mantêm limitação.

Suíte ampla: **3.019 aprovados, 3 pulados, 10 desmarcados; 453,99 s; cobertura 75,97%**.
352 fontes, 37 rascunhos e .env conferidos. Consolidação privada em
`data/enterprise_baselines/e432b3a-http-cancel-acceptance-2026-10-10.json`; pacote
`.tmp/enterprise-plan/E432b-http-cancel-20261010`. Seis arquivos selecionados para publicação.
Primeiro pendente **b.3b**: ativar consumidor web paginado/cancelável,
capturar contexto das mutações, limpar resultados atrasados no logout/troca de módulo e manter
fallback compatível com backend antigo, pois atualização de assets precede reinício normal.
Agenda SQL e E5 continuam pendentes.

### E4.3.2b.3b — consumidor web paginado (10/10/2026, validado em testes; commit e ativação pendentes)

Clientes/Fornecedores consultam /view com 50 registros, filtros literais e indicadores globais.
Anterior/Próxima, faixa e Cancelar busca ficam antes da tabela e funcionam em largura de celular.
Busca aguarda 200 ms, aborta a anterior e usa sequência, conta e módulo capturados para descartar
respostas atrasadas. Mudança de tela, logout, permissão/falha e prazo limpam dados/seleção; prazo
local 31 s acompanha limite HTTP. Polling de 15 s não reinicia consulta/debounce em andamento.
Não cria botões de autorização dos agentes nem altera política de comando "acesse".

Mutações capturam o módulo original; cancelamento do formulário não cancela a escrita autorizada,
mas resposta antiga não fecha novo formulário nem atualiza outra tela. Registro devolvido pelo
salvamento pode aparecer identificado fora da página sem falsear contagem/indicadores. Viewer
não inicia mutações. Backend continua responsável por permissão/escopo em cada operação.
Fallback apenas em 404/405 consulta servidor legado, preserva filtros/métricas e limita DOM a
50 linhas; nesse caso ainda transfere a lista completa. Não houve reinício/ativação normal.

19 regressões Node executam funções reais com fetch/DOM sintéticos; 152 testes Python relacionados
passaram antes da ampliação final do polling/cenários Node, que será coberta na suíte ampla.
Primeiro Node teve 2 falhas no DOM simulado (toggleAttribute ausente), corrigidas no harness.
Chromium instalado 1228, HTML/CSS/JS reais + API interceptada com 10 mil cadastros fictícios:
paginação, notas/acentos, total filtrado desconhecido, métricas, formulário/salvamento, pin e troca
de módulo passaram. Desktop e 390 px inspecionados; nenhuma rolagem horizontal ou erro de página.
Playwright esperava 1234 ausente: usou executável 1228 existente, sem instalar/alterar dependências.

Medição DOM/layout e duas frames, 3 amostras alternadas: mediana **1.829,40 → 41,50 ms**.
Antes desenha 10 mil linhas, depois a primeira página de 50 com total global; navegação validada
separadamente. Não inclui SQL/rede/modelo/inicialização nem promete SLA. Evidência em
`.tmp/enterprise-plan/E432b-frontend-20261010`. Em 11/10/2026, `consolidate.py` terminou
com êxito: **3.020 testes aprovados, 3 pulados, 10 excluídos, cobertura 75,97%, 492,22 s**;
357 fontes, configuração local e 37 rascunhos íntegros no manifesto anterior à atualização
exclusivamente documental deste fechamento. Node: 19 aprovados; navegador Chromium real com
API sintética interceptada, sem autenticação/backend real. Consolidado privado:
`data/enterprise_baselines/e432b3b-frontend-acceptance-2026-10-10.json`.
Validação automatizada fechada; commit/push não autorizados por este plano e instalação normal
não reiniciada. Fallback legado ainda materializa lista inteira; não declarar SLA/aceite físico.
**Primeiro pendente técnico: E4.3.3 — agenda SQL preservando datas legadas, intervalo e escopo**;
aceite físico de E1 e E5 também pendentes. E4 permanece em andamento.

### E4.3.3a — intervalo da agenda filtrado no SQL (11/10/2026, validado no escopo)

Iniciada E4.3.3 sem antecipar E5/E8: consultas por intervalo civil inclusivo agora
selecionam registros de agenda no SQLite antes de materializar os objetos Python.
O mesmo parser local interpreta DD/MM/AAAA, ISO, ano curto, formas legadas e HH:MM
relativo ao dia da consulta; datas inválidas não aparecem. O filtro mantém status,
desempate, cancelamento cooperativo e a exigência de permissão/`acesse agenda`.
Nenhuma migração de schema, índice persistente ou alteração de configuração/modelo.

Pacote isolado: `E433-agenda-sql-20261011` em `.tmp/enterprise-plan`.
Mudanças de produção limitadas a `core/agenda.py` e `core/business_records.py`;
novo `tests/test_agenda_sql.py`. Snapshot anterior e hashes guardados.
Cinco testes novos cobrem datas legadas, equivalência/ordem, ausência de leitura
completa, datas dinâmicas/inválidas, entrada inválida e acesso/conta. Bateria
relacionada: 134 aprovados, zero falhas. Ruff check/format e git diff --check
passaram. Suíte geral sem modelo real/integração: **3.025 aprovados, 3 pulados,
10 excluídos**, cobertura **75,99%**, **395,78 s** de pytest. Manifesto final:
358 fontes verificadas e 37 rascunhos anteriores preservados; .env intacto.

Em dados SQLite sintéticos com 10 mil registros de formatos mistos, três amostras
por caminho, o mesmo conjunto de 325 IDs e a mesma ordem: mediana da antiga
listagem+filtro Python **255,112 ms**; consulta SQL **129,189 ms**. Não mede
memória nativa, concorrência real, inferência, UI, canal ou SLA. Consolidação
privada: `data/enterprise_baselines/e433a-agenda-sql-acceptance-2026-10-11.json`.

**E4.3.3 permanece parcial:** o SQL aplica uma função Python por linha candidata;
não há índice cronológico nem página opcional na agenda. Consulta sem intervalo,
lembretes e consumidores web/Windows ainda materializam coleção completa.
Próximo pacote: **E4.3.3b — paginação SQL opcional e consumidores**, sem cortar
resultados silenciosamente; validar permissões, cancelamento e escritor WAL.
Aceite de E1 na instalação ativa e E5 ainda pendem. Sem commit/push/publicação nem
reinício de serviços; dados reais, modelos e pareamento preservados.

### E4.3.3b — paginacao SQL opcional e consumidor web (11/10/2026, aceite automatizado)

Apos o checkpoint E4.3.3a, o endpoint novo `GET /api/v1/agenda/view`
consulta pagina de 1..200 itens, deslocamento nao-negativo, busca literal
case-insensitive sobre titulo/cliente/responsavel/local/notas, status e intervalo
civil inclusivo opcional. Devolve `has_more`, `next_offset`,
`filtered_count` opcional e indicadores globais total/ativos.
A consulta SQLite usa o mesmo snapshot WAL para indicadores e pagina, parser
legado por linha candidata com cache de ate 4096 entradas limitado ao pedido,
desempate estavel e desserializacao apenas da pagina (limite + 1).
`GET /api/v1/agenda` permanece integral para consumidores antigos;
nenhuma migracao de banco/indice nem corte silencioso da lista original.

A interface web agora renderiza 50 linhas por pagina, com anterior/proxima,
busca com debounce, cancelamento e timeout, descarte de resultados antigos apos
mudanca de conta/tela, limpeza de lembretes e dialogos no logout, papel viewer
sem mutacoes, protecao contra fechamento de formulario novo por salvamento
antigo e fallback somente 404/405 para servidor legado. No fallback a colecao
inteira ainda trafega; dados privados/contas nao persistem na UI apos logout.
O componente Windows dos lembretes **mantem deliberadamente a consulta
completa**, para nao deixar alarmes antigos de fora do intervalo; nao foi
transformado em agenda visual paginada nesta etapa.

Pacote isolado: `.tmp/enterprise-plan/E433b-agenda-pages-20261011`;
snapshots de 8 arquivos, manifesto inicial base `7d94dca`, 358 fontes
anteriores e 37 rascunhos preservados. Alteracoes somente em
`core/agenda.py`, `core/business_records.py`, `core/web_api/agenda.py`,
`core/web_api/static/app.js`, `app.css`, `index.html` e
`tests/js/relationships.test.cjs`. Novos `core/agenda_pages.py`,
`tests/test_agenda_pages.py`, `tests/test_agenda_http_pages.py` e
`tests/js/agenda.test.cjs`. Nenhum modelo, banco empresarial real, canal,
servico em uso, configuracao ou .env alterado.

Aceite: **3.034 testes Python aprovados, 3 pulados, 10 excluidos**,
cobertura **76,06%**, 397,30 s (Python 3.14.4), codigo de saida 0.
**28 testes Node aprovados**, zero falha; Ruff check/format, JS sintaxe,
`git diff --check` aprovados. Chromium real com HTML/CSS/JS reais, 10 mil
registros sinteticos via API interceptada: 5 requisicoes, navegacao/busca,
indicadores e tela de 390 px, 2 screenshots e nenhum erro/overflow.
Contrato HTTP legado e pagina opcional testados, inclusive filtros e 422;
permissoes explicitas de leitura e writer WAL/snapshot testados em banco isolado.

Benchmark SQLite temporario de 10 mil registros mistos, pagina 50:
3 amostras alternadas, mesmos IDs/ordem. Mediana anterior **260,174 ms**,
paginada **52,048 ms**, aproximadamente **80% mais rapida** no recorte.
Pico tracemalloc de aproximadamente **11,18 MB → 165 KB**. A primeira versao
sem cache foi pior (256,889 → 347,628 ms); o resultado negativo foi guardado
em `benchmark-before-cache.json`. Nao extrapolar para SLA, latencia de
rede, modelo/GPU, UI completa ou uso concorrente em producao.

**E4.3.3b conclui o consumidor web no escopo automatizado, nao encerra E4.**
Pendentes: aceite fisico de instalacao/autenticacao e memoria/canais, otimizacao
futura do scanner de lembretes Windows sem perda de cobertura, comparacao em
ambiente real e demais partes de E4/E5 conforme roteiro de `next-scope.md`.
Testes omitiram explicitamente modelos reais/integracoes/slow; mais de 571 mil
avisos de dependencias permanecem para triagem. Commit/push desta entrega
devem ser registrados apos confirmacao de envio; ate la, sem ativar
servidores nem tocar na instalacao corrente.

**Registro de publicacao (11/10/2026):** E4.3.3b publicada na branch
`agent/consolida-web-seguranca` do repositorio Celsius, commit de codigo
`8cef1be67d6a4cebce6cd12ec2b822c3a16f045c` confirmado por
`git ls-remote origin`. Os 13 arquivos seletivos foram commitados e
enviados; 37 rascunhos preexistentes, bases, .env, modelos, logs e evidencias
privadas ficaram fora. Sem aceite fisico nem alteracao da instalacao ativa.
Primeiro pendente: validacao fisica do fluxo com conta real e plano E4
remanescente; nao antecipar E5 ou encerramento empresarial do produto.

### E4.3.3c — lembretes sem lista completa em Python (11/10/2026, validação automatizada concluída)

Seguindo E4.3.3b, o scanner de lembretes Windows, a API e os demais consumidores
continuam chamando `AgendaService.due_reminders`. A leitura agora usa
`BusinessRecordService.list_due_agenda_records` e um predicado SQLite local
sobre o modulo `agenda`, avaliando a mesma antecedencia em minutos, status,
marcador de envio, momento de inicio e tolerancia ate 12h depois do evento.
O predicado e validado novamente na camada de dominio antes da entrega do
alerta. Datas DD/MM/AAAA, ISO, DD/MM/AA, somente HH:MM e demais formatos
legados usam o mesmo parser. Status e marcadores aceitam espacos Unicode do
`str.strip()` Python, nao apenas ASCII. O parser usa cache limitado a
4096 entradas e descartado ao fim da consulta.

Nao ha `LIMIT`, janela arbitraria de dias ou corte por antecedencia:
compromissos de longo prazo com lembretes antecipados seguem elegiveis.
Somente avisos devidos sao convertidos em `BusinessRecord` no Python;
o SQLite continua verificando linhas candidatas, sem indice persistente.
A funcao original de marcar enviado, a permissao explicita
`acesse agenda`, a ACL do principal, os locks cancelaveis e a transacao
WAL permanecem. Nenhuma migracao, alteracao de configuracao, modelo,
pareamento, reinicio de serviço ou acesso aos dados empresariais reais.

Pacote privado `.tmp/enterprise-plan/E433c-reminders-20261011`: snapshot
inicial de 4 arquivos, manifesto anterior com 362 fontes e os mesmos
37 rascunhos. Produção alterada: `core/agenda.py`,
`core/business_records.py`; novo `core/agenda_reminders.py`;
regressoes novas `tests/test_agenda_reminders_sql.py`.
Cobertura focada: equivalencia integral de IDs/ordem da regra antiga,
fronteiras inclusivas, antecedencia de 2 anos, status invalido,
Unicode/NBSP, sent_at, marcação, cancelamento, permissões e escritor WAL.
Ruff aprovado e bateria focada de 36 testes aprovada na versao final.
28 testes de UI JavaScript permanecem aprovados, sem mudança no frontend.

Benchmark SQLite real temporario com 10 mil eventos sinteticos e 100 alertas
devidos, tres execucoes por caminho: mesmos IDs e ordem; mediana
**255,766 ms anterior → 41,477 ms novo**, reducao aproximada de 84%
nesse cenário. Pico tracemalloc **11.274.081 → 138.758 bytes**.
Nao inferir latencia de janela, som, entrega celular/WhatsApp, modelo,
p95 nem SLA empresarial a partir dessas medidas.

**A E4 inteira continua em andamento.** Aceite fisico da instalacao
original e fluxo de notificacao visual/sonora, inclusive multiplas contas,
ainda pendente; nao declarar que lembretes foram provados no desktop normal.
Depois deste fechamento automatizado, proximo fluxo empresarial isolado
prioritario e orcamentos tipados/Decimal com totais e PDF reconciliados,
conforme matriz E4. E5 so apos contratos de E4 pertinentes.

**Aceite automatizado final:** suite Python 3.14.4 repetida apos
compatibilidade Unicode, codigo de saida 0:
**3.040 aprovados, 3 pulados, 10 excluidos, 76,10% de cobertura,
384,71 s**, zero falhas. Node: **28 aprovados, zero falhas**.
Ruff e `git diff --check` passaram. Avisos da suite: **575.419**;
acompanhar deprecacoes sem tratá-las como falhas. Evidencia completa em
`.tmp/enterprise-plan/E433c-reminders-20261011`; relatorio privado
`data/enterprise_baselines/e433c-reminders-acceptance-2026-10-11.json`.
Ativacao fisica, alerta/beep em tela real, integracoes e ambiente de
produção nao executados; E4 permanece parcial.

**Publicação confirmada:** E4.3.3c publicada em
`agent/consolida-web-seguranca` no commit
`5b6efd0e4eebc61c576d7a153c37d7a7fa21cd9a`. Hash remoto
conferido com `git ls-remote origin`; seis arquivos pertinentes
enviados, sem rascunhos, modelos, dados, .env ou outros artefatos privados.
A implantação normal e o aceite físico continuam explicitamente pendentes.

### E4.4a — itens monetários estruturados e prévia reconciliada (11/10/2026)

Novo recorte de E4 após E4.3.3c, **validado em testes sintéticos, não no
piloto físico**. O orçamento antigo (`titulo`, `valor`, texto livre
`itens`) permanece legível e editável sem migração automática. Quando
o consumidor fornece `line_items` (descrição, quantidade de até
3 casas, preço unitário de até 2 casas), `core/quote_lines.py`
normaliza e calcula cada subtotal em `Decimal`, usando `ROUND_HALF_UP`
em centavos, somando os subtotais e gravando o valor canônico
no mesmo registro `quotes`. A soma enviada divergente é recusada
antes da escrita. São aceitos de 1 a 100 itens e limites explícitos
de valores; preços malformados, negativos, float, NaN e Infinity
não entram no fluxo estruturado. Não usar `float` como fonte contábil.

A estrutura fica no campo string `itens_estruturados`, preservando
a tabela e o texto legado; leitura recompõe subtotais e confere
`valor`. API POST/PATCH /quotes aceita `line_items` opcional
e `GET /quotes/{id}/preview` retorna linhas e total exato somente
com `acesse orcamentos` e permissão de leitura da conta. Resposta
de listagem mantém campos antigos e acrescenta `total_exact`,
`line_items` e `reconciled`. Registros legados recebem
`reconciled=false` e a prévia de itens recusa fabricar reconciliação.
Relatório operacional soma `total_exact` em `Decimal`, sem
depender do número float da interface.

Pacote isolado `.tmp/enterprise-plan/E44a-quote-lines-20261011`,
snapshot inicial de 5 arquivos, 364 fontes e 37 rascunhos prévios
conferidos. Alterações existentes: `core/workflows.py` e
`core/web_api/workflows.py`; criados `core/quote_lines.py`
e `tests/test_quote_lines.py`. Ruff e regressões focadas:
**28 aprovados**; 28 testes Node de interface existentes, zero falhas.
Suíte geral Python final sem slow/integration/modelo real:
**3.063 aprovados, 3 pulados, 10 excluídos, zero falhas**,
**76,19%** de cobertura, **375,06 s**, código 0;
**580.322 avisos** de dependências a classificar.

Benchmark de cálculo sintético (100 itens, 100 cálculos por amostra,
cinco amostras): mediana **57,535 ms por lote de 100**, total
reconciliado **5042,01**, pico tracemalloc **34.845 bytes**.
Não mede SQLite, PDF, rede, LLM, Qt, concorrência multiusuário nem SLA.
Evidências locais e relatório privado em
`data/enterprise_baselines/e44a-quotes-acceptance-2026-10-11.json`.

**E4.4a não encerra Orçamentos/E4:** E4.4b deve incluir editor visual,
versão/concorrência das propostas e testes de autorização por usuário.
E4.4c deve produzir PDF/DOCX a partir do mesmo snapshot validado,
verificando valor e acesso ao arquivo sem usar texto de LLM como
contabilidade. E1 físico, demais módulos E4 e E5 permanecem pendentes.
Nenhuma instalação/modelo/configuração global/dado real alterado.

**Publicação E4.4a confirmada (11/10/2026):** commit funcional
`550bba2ea32abe710cfa139b964c78b287fb11d5`, branch
`agent/consolida-web-seguranca`, hash remoto conferido com
`git ls-remote origin`. Seis arquivos do pacote publicados;
37 rascunhos, dados privados, `.env` e modelos não incluídos.
Primeiro pendente de implementação: **E4.4b — editor de itens e
versão/concorrência de propostas**, seguido de E4.4c PDF/DOCX
reconciliados. Aceite físico e E4 total permanecem pendentes.

### E4.4b.1 — editor web tipado e revisao otimista de propostas (11/10/2026, validado em testes automatizados)

Recorte incremental posterior a E4.4a; **nao declarar todo o E4.4b concluido**
sem o aceite do desktop Windows e da UI multiusuário em instalação real.
A proposta estruturada conserva `line_items`, subtotais e total em `Decimal`
no servidor. O editor web passou a ter modo legado (texto livre e valor
manual, sem conversão presumida) e modo itens calculados (1..100 linhas
com descricao, quantidade de ate 3 casas e preco ate 2 casas). A UI
usa `BigInt` sobre centavos e milésimos para computar os totais
sem `Number` como fonte de contabilidade; a API valida novamente
todos os subtotais com `Decimal`. O campo total fica somente leitura
quando o modo estruturado está habilitado e o modo nao pode ser
desativado para um orçamento já estruturado. O texto legado
`itens` permanece preservado como observação.

`core/workflows.py` passa a atribuir campo `versao` incremental a
cada orçamento criado ou editado. PATCH de propostas estruturadas
exige `revision` da leitura anterior; o serviço compara a versao
antes da gravação e `BusinessRecordService.save_record` compara de novo
**dentro de BEGIN IMMEDIATE no SQLite**, recusando sobrescrita de
outra sessão. A API retorna **HTTP 409** em conflito; nenhum
preço/status/formulário antigo sobrescreve uma nova revisão.
A edição dos legados sem `revision` permanece possível por compatibilidade
(com concorrência estrita somente quando o cliente informa revisão).
Novo editor web envia `revision` também para legados e limpa estado
entre trocas de tela, sessão e permissão. Viewer não recebe ações
de edição; respostas atrasadas de consulta/salvamento não repovoam
dados nem fecham outro formulário após troca de contexto.

Snapshots de 10 arquivos, manifesto de 366 fontes e 37 rascunhos
preservados em `.tmp/enterprise-plan/E44b-quote-editor-20261011`.
Arquivos alterados: `core/business_records.py`,
`core/workflows.py`, `core/web_api/workflows.py`,
`core/web_api/static/app.js`, `index.html`, `app.css`,
`tests/test_quote_lines.py`, `tests/js/agenda.test.cjs`,
`tests/js/relationships.test.cjs`, documentos do plano;
novos `tests/test_quote_revision.py`, `tests/js/quote_editor.test.cjs`.
66 testes Python focados/ACL foram aprovados; 33 Node aprovados,
zero erros. Chromium real com HTML/CSS/JS reais e API sintética interceptada
validou criar/reabrir proposta de duas linhas com total **R$ 3.602,61**,
desktop + viewport 390px, 2 screenshots e zero erro do navegador.

**Limites:** não houve migração de schema, transporte externo,
teste físico de Qt, PDF/DOCX nem carga multiusuário real.
O modo legado antigo sem número de versão ainda tem edição permissiva;
uma eventual obrigatoriedade universal exige estratégia explícita
para clientes antigos. O novo mecanismo protege os clientes que
fornecem `revision` e exige esse campo para propostas estruturadas.
Próximo pacote isolado: E4.4b.2 — interface Qt/desktop se aplicável;
E4.4c — PDF/DOCX derivado do mesmo snapshot revisado e conciliado,
com autorização para exportação e download. E1 e E4 gerais continuam
pendentes de aceite físico.

**Aceite automatizado final:** Python 3.14.4, suíte completa excluindo
slow/integration/real_model, código de saída 0:
**3.067 aprovados, 3 pulados, 10 excluídos, 76,21% de cobertura,
391,60 s**, zero falhas. Avisos externos: **582.429**.
Node: **33 aprovados, zero falhas**; Chromium real com API sintética,
dois screenshots, zero erros. Ruff check/format e diff-check aprovados.
Evidências e hashes no pacote `.tmp/enterprise-plan/E44b-quote-editor-20261011`;
aceite privado `data/enterprise_baselines/e44b1-quote-editor-acceptance-2026-10-11.json`.
Ainda não é validação da instalação real nem conclusão da UI nativa Qt.

**Publicação verificada (11/10/2026):** E4.4b.1 publicada no commit
`7ade613c488929d6cd03e2f92f439081715f3603`, branch
`agent/consolida-web-seguranca`. O hash remoto foi comparado ao local
após `git push`; 13 arquivos seletivos, sem .env, modelos, bancos
nem os 37 rascunhos preexistentes. E4.4b.2 Qt e E4.4c documentos
seguem pendentes.

### E4.4c — exportação local de propostas reconciliadas (11/10/2026, validação automatizada concluída)

A partir do contrato E4.4a e da revisão transacional E4.4b.1, apenas uma
proposta com `itens_estruturados` e subtotal/valor integralmente
reconciliados pode produzir PDF ou DOCX. A exportação usa exatamente o
snapshot retornado por `preview_quote`: descrição, quantidade,
preço, subtotal, total em string Decimal, moeda BRL, número e revisão.
O SHA-256 canônico desse snapshot é registrado no documento e no manifesto;
um SHA-256 adicional é calculado sobre os bytes produzidos. Não é
permitido fabricar valores a partir do texto legado ou de resposta de LLM.

`POST /api/v1/quotes/{id}/export` exige `revision` da proposta e
`output_format` `pdf`/`docx`, além das permissões do módulo
(`acesse orcamentos` e direito de execução da conta). A solicitação
com revisão ultrapassada retorna HTTP 409. O arquivo é gerado em caminho
temporário isolado, revalidado contra o registro atual depois de renderizar
e publicado por substituição atômica, com identificador UUID imprevisível,
metadado local e hash do conteúdo; conflito remove os temporários.
`GET /api/v1/quotes/{id}/exports/{export_id}` revalida a
permissão de leitura, titular da exportação, revisão atual e SHA-256
do arquivo antes de devolver o download. Revisão alterada, arquivo
adulterado ou exportação de outra conta são recusados. O documento
é local e não há envio para sistemas externos.

A tela de orçamentos apresenta Exportar PDF/DOCX somente para propostas
reconciliadas e contas com edição permitida; obtém o arquivo pelo
endpoint autenticado, descarta respostas tardias após troca de conta/tela
e mostra erro de conflito quando o orçamento mudou.

**Evidência direcionada:** 42 testes Python passaram, incluindo PDF/DOCX
gerados e lidos de volta, presença de subtotais/total/versão/hash,
bloqueio de legado, alterações concorrentes durante renderização,
bytes adulterados, download de outra conta, viewer sem execução,
API 201/422/409 e PDF multipágina com cem itens. 33 testes Node
existentes passaram, zero falhas, e Chromium real com HTML/CSS/JS e
API sintética interceptada acionou Exportar PDF e realizou o download,
sem erro de página. Visual de PDF com 100 itens inspecionado em
primeira/última páginas: **cinco páginas**, total e hash legíveis
e sem página final vazia; DOCX conferido por leitura dos parágrafos.
Estas evidências não são teste físico com autenticação real nem SLA.

Pacote isolado `.tmp/enterprise-plan/E44c-quote-documents-20261011`,
snapshot inicial de 7 arquivos, 368 fontes e os 37 rascunhos anteriores
verificados sem alterar .env, modelos, instalação, dados ou canais.
Arquivos de produção: novo `core/quote_exports.py`, alterações em
`core/workflows.py`, `core/web_api/workflows.py`,
`core/web_api/static/app.js`; novo
`tests/test_quote_exports.py`. Documentação deste checkpoint é
parte do commit seletivo; logs, PNGs e PDF/DOCX sintéticos permanecem
apenas na pasta privada de evidências.

**Limites de E4:** E4.4c entrega exportação coerente no escopo automatizado,
não conclui fluxo Qt nativo, E1 físico, política empresarial de histórico e
retenção de exportações nem demais módulos E4; E5 permanece após E4.
A leitura integral de arquivos para SHA-256 e a geração de PDF de 100
itens têm custo ainda não comprovado como SLA. A exportação já emitida
para revisão antiga é intencionalmente indisponível no download depois
da revisão; uma estratégia de histórico assinado exige outra etapa.

**Reforço final da integridade:** o endpoint de download também compara
o SHA-256 do snapshot atual com o manifesto da exportação; a revisão
numérica sozinha não basta quando algum integrador legado altera campos
sem atualizar `versao`. Duas regressões adicionais comprovam a
recusa desse arquivo e a rejeição de identificador de exportação inválido
ou de orçamento excluído. Total de **42 testes dirigidos aprovados**.
A política de versões legadas permanece aberta em E4; o exportador recusa
fornecer documento cuja fonte atual já não corresponda ao snapshot.

**Aceite automatizado definitivo E4.4c (11/10/2026):** segunda
suíte completa após os dois novos controles de integridade, Python 3.14.4,
retornou **código 0: 3.077 aprovados, 3 pulados, 10 excluídos,
zero falhas, cobertura 76,28%, duração 399,01 s**, com
587.006 avisos de dependências para acompanhamento.
Node: **33 aprovados, zero falhas**; Chromium com API sintética
e download validado; PDF multipágina (5 páginas) examinado visualmente.
Ruff e `git diff --check` sem erros. Logs, JUnit, screenshots e
manifestos ficam apenas no pacote privado
`.tmp/enterprise-plan/E44c-quote-documents-20261011`.
Nenhuma exportação de negócio real nem envio de PDF/DOCX ao GitHub.

**Publicação E4.4c confirmada:** commit funcional
`5cce8f95774bd81ee451f6c68ae3b8ec30b7c2d6` na branch
`agent/consolida-web-seguranca`, hash comparado ao
`git ls-remote origin`. Sete arquivos do pacote publicados
com testes e documentos; evidências, bancos, .env, modelos,
PDFs e DOCXs de teste ficaram fora do commit. A implantação
física e a política de histórico/retenção de exportações ainda
exigem aceite próprio.

### E4.4b.2 — editor Qt nativo para propostas (11/10/2026, aceite automatizado concluído)

Após o fechamento automatizado E4.4c, o desktop agora trata **apenas**
`quotes` em `ModernChatWindow._show_module_records_dialog` com
`ui.quote_dialog.QuoteDialog`. Todos os outros módulos permanecem no
`ModuloRegistrosDialog` genérico. O Qt não grava diretamente
`BusinessRecord.fields` para propostas: listagem de 50 por página via
`BusinessRecordService.search_page`, leitura tipada em
`BusinessWorkflowService._quote_item`, salvamento/atualização
em `BusinessWorkflowService.save_quote`, e documentos pelo mesmo
`export_quote/quote_export_file` validado na E4.4c.

O formulário PySide6 nativo possui número, título, cliente, validade ISO,
responsável, etapa, margem, notas, texto legado e opção de itens
estruturados (descrição, quantidade até três casas e valor em centavos).
Os subtotais e o total usam **`core.quote_lines.calculate_lines`
e `Decimal`**, sem replicar contas monetárias em Qt.
Em modo estruturado o total é somente leitura; a proposta já
estruturada não volta silenciosamente ao modo legado. O formulário
legado continua editável sem conversão automática. A interface tem
busca com debounce 250 ms, páginas de 50, confirmação antes de descartar
edições, mensagens de validação, scrollbar de formulário, layout em
930–1080 px e captura visual isolada com fonte Arial carregada
explicitamente no Qt offscreen (necessária apenas para a captura,
sem alterar fontes/configuração do cliente).

A leitura exige `require_sources("quotes")` e `quotes:read`; salvar
ou excluir exige `quotes:write`, exportar exige `quotes:execute`.
Papel `viewer` não tem ações de mutação. A edição envia `revision`
ao serviço e respeita CAS de E4.4b.1. A exclusão Qt agora também envia
a revisão e `BusinessRecordService.delete(expected_quote_revision=...)`
verifica **dentro de `BEGIN IMMEDIATE`** que ela não mudou antes
de apagar. A chamada legada `delete(record_id)` sem `revision`
continua permitida, intencionalmente, por compatibilidade com outros
consumidores; não declarar proteção universal de exclusão.

PDF/DOCX são produzidos pelo backend de E4.4c, sem LLM, e copiados
apenas para caminho escolhido pelo usuário via diálogo de salvamento.
A cópia é feita primeiro em arquivo temporário do destino, com flush
e fsync, seguida de nova verificação de acesso e integridade
e `os.replace`, sem deixar um documento parcialmente gravado se houver
falha. O arquivo original só é substituído após essas verificações.
O usuário deve salvar o orçamento estruturado antes de exportar.

Pacote e baseline isolados:
`.tmp/enterprise-plan/E44b2-native-quotes-20261011`.
Preflight confirmou HEAD `143276e`, 370 hashes-fonte do checkpoint
E4.4c, 37 rascunhos e configuração preservados; snapshots das
fontes preexistentes. Código modificado somente em
`core/business_records.py`, `core/workflows.py`, `ui/window.py`;
novo `ui/quote_dialog.py` e `tests/test_quote_dialog.py`.
89 testes direcionados e regressões empresariais passaram.
Capturas de desktop 1080x700 e compacta 930x690 usam dados fictícios
em banco isolado. Nenhum serviço, banco real, modelo, .env, canal,
pareamento, cliente físico ou exportação de documento real foi alterado.

**Pendente:** suíte completa, JUnit/cobertura, verificação SHA-256 final
e commit/push seletivos. **E4 ainda não está integralmente concluída**:
aceite humano da interface na instalação real, política de histórico/
retenção de exportações (E4.4d), reconciliação dos demais módulos
e aprovações físicas E1/E2 continuam separados. Não antecipar E5.

**Endurecimento de permissão de E4.4b.2:** dentro do
`BusinessRecordService.delete`, verificar o grant de fonte e
`quotes:write` **antes** de comparar `expected_quote_revision`.
Isso impede que uma conta sem permissão diferencie uma revisão
válida de uma ultrapassada. Caso de regressão reproduzido com
principal viewer e revisão incorreta; **89 testes focados aprovados**.
Uma primeira suíte completa pré-ajuste passou (3.089, cobertura 76,49%),
mas não vale como aceite da fonte definitiva; a segunda suíte tem
JUnit/log/cobertura final separados.

**Distinção entre navegação e grant:** o diálogo reutiliza
`require_sources("quotes")` com sua semântica existente. Havendo
um contexto de acesso de turno vinculado, acesso negado ou grant
insuficiente impede a leitura; sem contexto vinculado, navegação
local segue a permissão da conta `quotes:read`, como nos demais
módulos Qt. Clicar no menu não cria grant explícito nem
aumenta permissões. O fluxo de `acesse orcamentos` diz respeito
à autorização de ferramentas e turnos do assistente; não se
afirma que ele seja sempre solicitado ao abrir o módulo no desktop.

**Aceite automatizado final de E4.4b.2 (11/10/2026):**
após a correção de autorização da exclusão, a segunda suíte
Python 3.14.4 completou com **código 0: 3.090 testes aprovados,
3 pulados, 10 excluídos, zero falhas, 76,49% de cobertura,
395,26 s** e 593.739 avisos (principalmente dependências).
**89 testes focados aprovados**, 33 Node aprovados, zero erros;
Ruff, formatação e `git diff --check` aprovados. Qt real
renderizado em modo offscreen com duas capturas visuais,
banco inteiramente fictício. Evidências, manifesto de
integridade e relatório privado estão em
`.tmp/enterprise-plan/E44b2-native-quotes-20261011`.
O aceite não implica funcionamento certificado em instalação
física, acessibilidade completa ou multiusuário real.

**Publicação confirmada E4.4b.2:** commit funcional
`af705b956e74083b1b7945ebab3feba46d960e90` enviado
para `origin/agent/consolida-web-seguranca`. `git ls-remote`
confirmou hash igual ao HEAD local. Publicados apenas 7 arquivos
de código, testes e documentação; .env, modelos, bases,
arquivos de exportação, screenshots, logs, artefatos locais
e 37 rascunhos mantidos fora do repositório. A instalação
em uso não foi reiniciada nem validada fisicamente neste recorte.
Próximo checkpoint candidato: E4.4d — ciclo de vida e retenção
de exportações, sem excluir documentos sem política aprovada.

### E4.4d.1 — inventário e histórico não destrutivo de exportações (11/10/2026, aceite automatizado concluído)

Implementação **estritamente não destrutiva** do ciclo de vida PDF/DOCX
dos orçamentos, após E4.4c e E4.4b.2. Política técnica versionada
`docs/quote-export-retention-v1.md` e constante
`core.quote_export_lifecycle.RETENTION_POLICY_V1`:
`version=1`, `mode=preserve_all`, `automatic_deletion=false`,
`automatic_deduplication=false`, `expiry_days=null`. **Não existe
rotina/endpoint de apagar exportações nem tarefa automática de limpeza.**
A mudança não migra bases, não reescreve manifestos antigos, não reabre
modelos e não aciona serviços externos.

`core/quote_export_lifecycle.py` lê manifestos existentes com limites de
tamanho e varredura (`MAX_SCAN=1000`, `MAX_FOLDERS=250`), valida UUID,
hashes, proprietário, pasta da proposta e extensão, rejeita links
simbólicos e resume estados: atual, revisão anterior, hash do snapshot
divergente, origem excluída, arquivo ausente, conteúdo adulterado,
origem legada não conciliada, manifesto inválido, documento sem
manifesto, caminho inseguro ou leitura incompleta. A checagem de
`current` usa **exatamente `preview_quote` e `snapshot_digest` do
exportador** — e não a projeção `_quote_item` de listagem — evitando
falso positivo de snapshot alterado. Sinaliza duplicatas só se
proposta, proprietário, formato, hash do snapshot e hash dos bytes
coincidem; **não deduplica fisicamente** nem oferece download de versão
anterior. A classificação dos dados não equivale a autorização para
remover. Resultado limitado devolve `truncated=true` e não pode ser
interpretado como varredura completa.

`BusinessWorkflowService.quote_export_history` exige
`require_sources("quotes")` e `quotes:read`, confere existência da
proposta, restringe manifestos ao proprietário da sessão, respeita grant
explícito se vinculado e retorna histórico paginado.
`audit_quote_export_inventory` consulta globalmente apenas com papel
`admin` ou `system` autorizado; só nele aparecem órfãos e manifestos
sem dono confiável. A API oferece apenas **GET**:
`/api/v1/quotes/{quote_id}/exports/history` e
`/api/v1/quotes/exports/audit`, com `limit=1..100` e
`offset=0..10000`. Não expõe caminhos reais de arquivos.

O painel web passa a ter ícone próprio de **Histórico** por proposta,
para usuário autorizado inclusive viewer; mostra os estados em um
diálogo com texto seguro e o remove ao trocar de módulo/sessão.
O editor PySide6 passa a ter botão **Histórico**, usando o mesmo serviço
e permissões de leitura. Capturas Chromium com API sintética interceptada
confirmaram diálogos nas larguras 1366 e 390 px, duas revisões, fechamento
ao sair da tela, e zero erros; janela Qt 930 px foi inspecionada offscreen
com botão visível. Testes dirigidos incluem hash íntegro, alteração
por integração legada sem bump, exclusão da proposta, arquivo adulterado,
manifesto inválido, cópia duplicada, proprietário/grant, API autenticada,
limites de scan, permissões e ausência de limpeza. **Dados reais,
instalação ativa e modelos não foram acessados para essa inspeção.**

**Pendente:** suíte final, consolidação SHA-256 de fontes/configuração/
rascunhos e publicação seletiva. E4.4d.2 — política de retenção com
exclusão ou deduplicação física — **não autorizada nem implementada**,
dependente de critérios legais, aprovação do responsável, recuperação
e testes de restauração. Aceite físico E1/E2/E4 ainda necessário.

**Versionamento explícito adicional E4.4d.1:** os novos manifestos
`core.quote_exports` incluem `retention_policy_version=1`.
Manifestos antigos sem esse campo permanecem aceitos e identificados
como versão `0` (não versionados); política futura desconhecida
recebe `unsupported_policy` sem limpeza. Testes específicos
confirmaram as três situações. Regressão focada da fonte final:
**70 testes Python aprovados**, 33 Node, nenhum erro.
Captura final Chromium com botão Histórico/relógio verificou
2 consultas com API sintética, 4 screenshots, zero erro de página.

**Aceite automatizado E4.4d.1 (11/10/2026):** suíte completa Python
3.14.4 em fontes finais congeladas, com `not slow/integration/real_model`,
retornou **código 0: 3.102 testes aprovados, 3 pulados, 10 excluídos,
zero falhas, cobertura 76,56%, duração 407,20 s**, mais 599.391
avisos de dependências para triagem futura. Regressões focadas
**70 aprovadas**, Node **33/33**, Chromium real com APIs sintéticas
2 consultas de histórico, quatro capturas desktop/móvel e zero erro
de página; Qt offscreen inspecionado em 930 px. Ruff check,
formatação e diff-check aprovados. Evidências, JUnit e hashes no
pacote privado `.tmp/enterprise-plan/E44d-export-lifecycle-20261011`.
Não se declara saneamento/expurgo físico ou qualquer exclusão aprovada.

**Publicação verificada E4.4d.1:** checkpoint funcional
`f829d1a105122154b87f5705ac4e467224293413`,
branch `agent/consolida-web-seguranca`, com `git ls-remote origin`
confirmando o mesmo hash de `git rev-parse HEAD`. Onze arquivos
seletivos (código, testes e política/documentação), sem dados
reais, PDFs/DOCXs, .env, modelos ou rascunhos. Próximo checkpoint
seguro: aceite físico do histórico/auditoria e definição formal de
retentiva v2, condicionada a backup/restore e aprovação, **sem
ativação de expurgo enquanto não houver política aprovada**.

### E4.4d.2 — simulação e bloqueios da retenção executável (11/10/2026, aceite automatizado concluído)

A política v1 **preserve_all continua ativa e imutável**;
`docs/quote-export-retention-v2-draft.md` descreve uma política
v2 **proposta, não aprovada**. Não existe código/rota/job de
exclusão, quarentena operacional ou deduplicação física em
produção. O usuário pode informar prazo hipotético e pedir
uma revisão **somente leitura** do lote administrativo.

`core/quote_retention_simulation.py` implementa as categorias
`review_retention`, `review_duplicate`, `manual_investigation`,
`hold`, cruzando estado do arquivo, carimbo de tempo e
`duplicate_of`. Formatos íntegros atuais não são candidatos a
remoção; arquivo suspeito jamais é apontado para descarte.
O `preview_sha256` identifica o resultado para comparação,
não é token de execução. Invariantes de saída:
`mode=simulation_only`, `can_apply=false`,
`execution_enabled=false`, `destructive_actions=[]`.
Condições obrigatórias de aprovação, backup comprovado,
restauração, dupla autorização, locks e aceite físico seguem
sem preenchimento automático.

`BusinessWorkflowService.simulate_quote_retention` reusa
o inventário E4.4d.1 com autenticação de administrador e
`quotes:read`, e expõe apenas
`POST /api/v1/quotes/exports/retention/preview`
com schema Pydantic estrito (sem campos `execute` ou
`purge`), prazo 1..36500, limit 1..100, offset 0..10000.
Varredura por páginas: `truncated=true` se há mais dados;
não declarar lote como inventário completo. Não expõe
caminhos físicos nem modifica arquivos.

UI web `Simular retenção` em Orçamentos, visível só a
admin, modal responsivo para 1366, 390, 320 px, carregamento,
abort na troca de módulo/conta, limite 31s, navegação por
páginas, aviso de bloqueios, `textContent` contra HTML
malicioso. Qt: novo diálogo em worker `ThreadPoolExecutor`
com `copy_context()`, QTimer para atualizar a interface,
cancelamento no fechamento; telas 620 e 320 px e editor 930 px.
Testes Chromium reais usam somente APIs fictícias.
Exercício de recuperação com documentos fictícios valida
hash SHA-256 após restauração, sem tocar backup real.
**Não há SLA de produção nem ensaio físico nesta etapa.**

**Pendente para etapa destrutiva futura:** prazo legal/contratual
aprovado, retenção por classe, comprovação de backup/restore
físico, quarentena reversível com bloqueio de concorrência,
dupla aprovação e aceite de usuário. Não classificar
E4.4d.2 como autorização para exclusão real.

**Revisão técnica adicional E4.4d.2 (11/10/2026 à noite):**
a partir dos 3.131 testes do aceite prévio, nova revisão detectou
coerção de `true` para idade `1` no Pydantic.
`QuoteRetentionPreviewRequest` passou a validar todos os tipos
de entrada com `strict=True`; novos testes rejeitam números
como strings, booleans em campos numéricos e decimais em offsets.
Também foi fechada classificação de estado desconhecido para
`manual_investigation` e o `preview_sha256` passou a
absorver todos os metadados do lote, inclusive timestamp alterado
sem mudança de categoria/idade arredondada.
**67 testes direcionados aprovados** após as correções,
sem falhas; suíte geral definitiva separada em
`full-suite-verified.xml/.log` e `coverage-verified.json`.
As evidências antigas de 3.131 aprovados não substituem
o novo teste sobre as fontes finais.

**Aceite automatizado E4.4d.2, 11/10/2026:** após o
endurecimento de contrato e fingerprint, a suíte Python
3.14.4 final retornou **código 0: 3.134 aprovados, 3 pulados,
10 excluídos, zero falhas, cobertura 76,61%, 414,92 s**
e 607.177 avisos (pendência de triagem).
**67 testes dirigidos** passaram; 33/33 regressões JavaScript,
Chromium real com API 100% sintética: 1366×900,
390×844 e 320×640, requisições paginadas, cancelamento,
controle de admin e zero erros de página. Qt offscreen com
Arial local: 930, 620 e 320 px, worker não bloqueante.
Ruff, formatação, JS syntax e diff-check aprovados.
A política ativa continua **v1 preserve_all**; não foi criado
qualquer caminho de execução destrutiva, backup real ou descarte.
Artefatos e relatório no checkpoint privado
`.tmp/enterprise-plan/E44d2-retention-simulation-20261011`.

**Publicação GitHub confirmada E4.4d.2 (11/10/2026):**
commit funcional `355edbab6bb167e2f90bb9caf8c8bdeeaf1e85bc`,
branch `agent/consolida-web-seguranca`, comparado a
`git ls-remote origin` com SHA idêntico ao HEAD. Foram
publicados apenas **13 arquivos** de implementação, testes e
política v2 proposta. `.env`, modelos, dados locais, PDFs,
DOCXs e 37 rascunhos pessoais ficaram fora do Git. O aceite
é exclusivamente **simulação e responsividade automatizada**,
não autorização para eliminação física nem aceite empresarial E4
em cliente real. Backup real, restauração em cliente,
prazos legais e aprovações independentes continuam pendentes.

### E5.1 — proveniência verificável de informações documentais (11/10/2026, aceite automatizado concluído)

Primeiro pacote E5 após E4.4d.2. Não muda inferência, embeddings,
índice vetorial, credenciais, configuração, grants ou dados reais.
`core.document_intake.extract_source_values` passou a identificar
o SHA-256 dos bytes validados, timestamp UTC de origem, estado
explícito de extração rotulada e, para cada fato de PDF, página física
1-based e linha do texto extraído. Provas DOCX anteriores continuam
com posições por parágrafo/tabela; fontes TXT/MD/CSV/JSON passam
a registrar número de linha. Toda evidência física recebe SHA-256
da fonte e data de modificação. A extração compara hash inicial/final
para recusar fonte alterada durante o parsing, e a fase de
`fill_from_sources` preserva sua própria revalidação antes de
criar uma nova cópia. O plano de preenchimento `sources[]` e
`mapping[].evidence` transmite os metadados aos consumidores.
Conflitos entre duas páginas são marcados em `conflicts`,
sem preenchimento arbitrário; PDF sem texto rotulado retorna
`no_labelled_values`, não uma confirmação inventada.
Teste sintético com dez fatos PDF em duas páginas e documento
Word de destino, sem executar LLM e sem tocar dados reais.

**Limites:** linha do PDF significa linha do texto extraído, não
coordenada gráfica. Este marco não comprova geração automática
de uma prova de dez questões por modelo real ou leitura de PDF
escaneado/OCR. Evidência XLSX por célula, estado conversacional,
correção de memória e validação ponta a ponta do piloto permanecem
em E5.2+. O acesso explícito a documentos continua regido
pela política de módulos do Celsius. Contrato técnico:
`docs/E5-document-evidence-contract.md`.
Bateria inicial: **43 testes dirigidos passaram** e Ruff limpo.
Suíte geral, verificação de hashes e commit seletivo pendentes.

**Aceite automatizado E5.1 (11/10/2026):** Python 3.14.4,
`pytest -m 'not slow and not integration and not real_model'`
com cobertura `core/ai/workers/ui`, código zero:
**3.140 testes aprovados, 3 skipped, 10 deselected,
zero falhas, 76,70% de cobertura, 449,34 s**;
609.798 avisos pendentes de triagem. **43 testes focados**
e 33 regressões JavaScript passaram, Ruff e diff-check
sem erros. Testes de fato/localização/fill são sintéticos;
nenhuma avaliação em modelo real, documento privado,
biblioteca ativa ou cliente físico foi realizada.
Evidências em
`.tmp/enterprise-plan/E51-document-provenance-20261011`.
Próximo pacote E5.2: referências de células em XLSX e
validação de seleção/referência de documentos na conversa.

### E5.2 — localização por célula de planilhas e desambiguação (11/10/2026, aceite automatizado concluído)

`core.document_intake._from_xlsx` agora opera em streaming
somente leitura, com limite de 50.000 linhas e 256 colunas por aba,
extração segura de pares de duas colunas e tabelas com cabeçalho,
registrando aba/célula física por fato em `evidence[]` e
propagando o SHA-256 do XLSX. Dados divergentes de registros
múltiplos e abas diferentes são `conflicts`; não combina
pessoas nem seleciona arbitrariamente a primeira linha.
Planilha com apenas cabeçalho e fórmula sem valor em cache
não produz fato inventado. O arquivo XLSX nunca é alterado.
O serviço existente `core.document_mapping` teve fix
de comparação de score 1,00 versus 0,90: arredondamento
do delta para 3 casas evita falso empate `Idade`/`Cidade`.
Os candidatos rejeitados permanecem no relatório de revisão.

**Limites:** múltiplas pessoas ainda exigem seleção explícita
da linha; planilhas enormes precisam de recorte, macros e
fórmulas nunca são executadas. E5 estado conversacional,
memória corrigível, validação real de dez perguntas e
prova documental generativa ainda pendentes, assim como
aceite humano E1–E4, E6–E9. Testes usam planilhas
fictícias, nenhuma fonte de cliente. Contrato:
`docs/E5-document-evidence-contract.md`.
Bateria inicial **51 testes dirigidos aprovados**, zero falhas.
Suíte completa e publicação seletiva pendentes.

**Aceite automatizado E5.2 (11/10/2026):**
Python 3.14.4, suíte completa `-m 'not slow and not integration and not real_model'`
no código congelado: **3.148 testes aprovados,
3 pulados, 10 excluídos, zero falhas,
76,80% de cobertura, 429,08 s**,
613.666 avisos a triar; processo código zero.
Regressões focadas **51/51**, JavaScript **33/33**,
Ruff, formatação e diff-check aprovados.
Todas as planilhas de teste eram sintéticas, nenhum
arquivo real foi alterado. Aceite de conteúdo do modelo,
estado de conversa E5.3+, aceites físicos E1/E2/E4
e E6–E9 permanecem explicitamente pendentes.
Evidências privadas:
`.tmp/enterprise-plan/E52-spreadsheet-evidence-20261011`.
