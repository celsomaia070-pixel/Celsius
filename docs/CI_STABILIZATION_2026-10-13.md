# CI — estabilização transversal (13/10/2026)

**Natureza:** manutenção transversal de qualidade e integração contínua, sem concluir requisitos de E1–E9.
**Referência original:** [GitHub Actions #38290844913](https://github.com/celsomaia070-pixel/Celsius/actions/runs/38290844913), commit da `main` `808f49f`. A intervenção foi baseada na branch de desenvolvimento `agent/consolida-web-seguranca` (inicialmente `45d8cb5`) e isolada em um worktree `agent/ci-stabilization-20261013`, sem modificar o worktree original.

## Diagnóstico confirmado

1. **Disco do runner Linux:** o workflow instalava `requirements.txt` e `requirements-dev.in` em seis combinações de sistema/Python e também nos jobs de mypy, segurança e testes nativos. Esse manifesto completo inclui `sentence-transformers`, `torch` (com NVIDIA/CUDA), `openai-whisper`, `faster-whisper` e `llama-cpp-python`. Os logs mostram wheels NVIDIA, Triton e compilação nativa; a instalação falhava com `[Errno 28] No space left on device`.
2. **Golden Set antigo:** na execução `main` de referência, recall 0,4519 (meta ≥0,85), zero-tool operacional 0,3269 (meta ≤0,10) e acurácia de modo 0,5789 (meta ≥0,85), com cinco regressões adicionais do encoder e da seleção semântica. A implementação da branch mais recente já difere substancialmente da `main`: comparar métricas da `main` diretamente com ela não prova o efeito isolado desta manutenção.
3. **Identidade da configuração:** `tests/test_golden_set.py` recarregava `core.settings` em tempo de execução. Isso recriava a classe `FeatureFlags` e invalidava `isinstance()` de outros testes que a haviam importado antes. O reload desnecessário foi removido sem diminuir expectativas funcionais.
4. **Erros de tipos preexistentes:** anotações ausentes e incompatibilidades com campos opcionais, tipos de conexão, sinais Qt e propriedades calculadas impediam o `mypy` completo. Foram corrigidas por estreitamento explícito, nomes distintos e validações de permissão, preservando políticas de acesso.
5. **Lock no Windows:** hash de `requirements.in` era sensível à conversão CRLF do checkout Windows. O cálculo agora normaliza CRLF para LF, sem alterar o conteúdo travado.

## Estratégia implementada

- `requirements-ci.in` é gerado a partir dos manifestos oficiais, preserva dependências de teste/UI/negócio, mas retira **somente do CI comum** os quatro backends de inferência, embeddings e voz pesados. `requirements.txt`, `pyproject.toml` e o bundle completo permanecem inalterados.
- O pipeline executa testes determinísticos e cobertura nas seis combinações, com modo offline e cache de pip desabilitado. Métricas com **encoder real** são cobradas em um job separado, com PyTorch **CPU-only**, download apenas no preparo do CI, modo local/offline na avaliação e sem suavizar metas.
- O smoke nativo recebe `llama-cpp-python` CPU-only explicitamente; não foi substituído por mocks, nem excluído do gate.
- O job de segurança audita **todas as versões fixadas no `pylock.toml`**, sem instalar CUDA/modelos, além de analisar código com Bandit. Exceções já existentes de `pip-audit` continuam explícitas e precisam de acompanhamento de vulnerabilidades.
- RSS agora utiliza `defusedxml.ElementTree`, dependência explícita no extra `web` e `all`; a mesma versão 0.7.1 já constava do lock de 144 pacotes, cujo fingerprint foi atualizado, preservando versões e hashes existentes.
- A varredura inicial do Bandit listou 19 achados médios. Um, `B314`, correspondia ao uso de `xml.etree` com entrada pública e foi corrigido. Os 18 `B608` restantes foram examinados: os identificadores de tabela vêm de enumerações internas ou são escapados com aspas duplas; as cláusulas são fragmentos constantes e os valores do usuário são passados em parâmetros SQLite. Cada expressão recebeu `# nosec B608` **individualizado**, sem desligar B608 globalmente. O arquivo e o motivo estão no código e neste registro; alterações futuras nesses fragmentos exigem nova revisão de injeção SQL.
- `mypy` continua rodando no código completo `core/ workers/ ai/`, sem desligar diagnósticos. Corrigidos problemas reais de estado opcional e guardas de privilégios, evitando abrir acesso em caso de ausência de autorização.
- A etapa Build Wheel permanece bloqueada pelos jobs de lint, testes, tipo, segurança, semântica e smoke. O CI conserva 3.10/3.12/3.14 em Windows e Ubuntu.

## Evidência e limitações

| Verificação | Resultado |
| --- | --- |
| CI de 12/10 na `main` | falha; 1.594 testes passaram, sete falharam, três foram pulados; cobertura observada ~71% |
| Golden Set da branch de desenvolvimento, com encoder Qwen local real | 17/17 testes dirigidos aprovados; recorte `real_model` 10 aprovados/6 deselected; Tool Recall 85,58%, Zero Tool Rate 3,85%, Mode Accuracy 94,74%, falsas ferramentas em perguntas gerais 0% |
| Manifestos `sync_requirements.py --check` e `lock_requirements.py --check` | aprovados localmente; normalização de EOL incluída |
| Ruff lint | aprovado localmente |
| mypy `core/ workers/ ai/` | aprovado localmente, código 0 |
| Regressões dirigidas do CI e contratos dos agentes/negócio/segurança | 464/464 aprovadas em rodada dirigida; 25/25 RSS/CI após parser seguro |
| `pip-audit` sobre o lock completo (144 pacotes) | código 0 local, **com cinco exceções de vulnerabilidade preexistentes** |
| Bandit, severidade média/alta | 0 achados não suprimidos após 1 correção de parser e revisão individual de 18 expressões SQL constantes/parametrizadas |
| Smoke nativo Windows/Python 3.14.4 (`--run-native-smoke`) | 19 aprovados, 1 pulado (geração de GGUF real exige opt-in); teste de lifecycle atualizado para exigir idempotência por configuração e troca correta ao mudar contexto |
| Injeção SQL em filtros de agenda, teste com entrada maliciosa | aprovado; conteúdo permanece dado parametrizado, tabela preservada |
| Suíte Windows ampla | execução chegou a ~96%, depois falha nativa de acesso à memória no Qt/pytest-qt, com threads `CelsiusPageQuery`; não declarar aprovação |
| GitHub Actions sobre a branch de estabilização | **ainda depende de execução e conferência remota** |

**Isolamento:** nenhum dado real de clientes foi migrado; nenhum serviço externo foi tornado obrigatório. Os arquivos não rastreados e a alteração do plano no worktree original foram preservados.

**Aceite:** CI não será declarado estabilizado até evidência no GitHub e fechamento dos diagnósticos restantes. O incidente nativo local permanece uma limitação caso não seja reproduzido e corrigido num ambiente limpo. A cobertura observada na execução original não substitui a cobertura do workflow atualizado.

## Pendências acompanhadas

- Validar matriz completa, tipo, segurança, encoder CPU, smoke e build no GitHub Actions de uma branch/PR sem force push.
- Investigar no ambiente Windows isolado o crash Qt próximo de 96% da suíte, com as versões e plugins apropriados.
- Reavaliar e remover as cinco exceções de vulnerabilidades quando houver correções compatíveis e comprovar que não existem achados ativos fora delas.
- Repetir verificação dos contratos dos agentes/voz/desktop em máquinas representativas antes de homologação física.
- Não marcar E7.7, E8, E9 ou outras fases futuras como concluídas neste pacote.
