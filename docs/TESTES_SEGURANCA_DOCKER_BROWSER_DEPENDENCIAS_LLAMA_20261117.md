# Celsius AI — Testes de segurança dos quatro bloqueios de release
**Data:** 17/11/2026
**Checkout:** `E:\PythonProjectCELSIUS`
**Máquina autorizada:** CelsoMaia (Windows). **Não houve commit, push, reinicialização de serviço, alteração do Plano ML ou do NCM.**

## Resultado executivo
| Item | Resultado | Limites |
| --- | --- | --- |
| Docker — construção e execução reais | **NÃO REALIZADO: infraestrutura ausente.** | Docker Engine/Desktop, Podman e WSL não instalados. Os 17 testes de configuração estática passaram; 3 testes pytest de Docker também passaram. Não é homologação de container. |
| Navegador — tentativa de acesso local | **REPRODUÇÃO DE FALHA + CONTENÇÃO APLICADA.** | Página real bloqueou imagem, fetch e WS diretos para loopback, mas DNS rebinding simulado no Chromium atingiu servidor local (HTTP 200). O fallback dinâmico da ferramenta `navegar_web` foi desativado; leitura HTTP com socket fixado permanece. Não existe sandbox OS que garanta isolamento de qualquer execução direta de `BrowserAgent`. |
| Duas exceções de auditoria | **MITIGADAS/REMOVIDAS DO AMBIENTE PYTHON REAL.** | As duas entradas referiam-se ao mesmo `PYSEC-2026-2447` em `diskcache 5.6.3`, deserialização via pickle. O cache em disco foi desativado no binding, e `diskcache` desinstalado. `pip-audit` sem `--ignore-vuln` em 265 distribuições públicas: nenhum alerta. **O lockfile genérico ainda inclui diskcache** e mantém a exceção, portanto builds novos genéricos podem reintroduzir o risco. |
| Binding nativo `llama-cpp-python` | **CONCLUÍDO: integridade local e smoke nativo, sem modelo.** | Atualizado de 0.3.35 para 0.3.35+celsius.nocache.1; recibo validou 83 arquivos; hashes de 13 bibliotecas nativas preservados. Cache RAM funciona, cache disco falha fechado, binding Vulkan detecta RX 7600. Não foi realizado teste de inferência real com GGUF, nem validação independente da origem dos binários. |

## 1. Docker — fatos e impedimento
- `Get-Command docker,podman,nerdctl`: nenhum executável.
- `C:\Program Files\Docker\Docker\resources\bin\docker.exe`: ausente.
- `wsl --list`: o próprio Windows informa que WSL não está instalado.
- `docker_preflight_20261117.py` conferiu existência de todos os nove caminhos `COPY`, usuário não-root, allowlist `.dockerignore`, exclusão de segredos, porta local por padrão, healthcheck HTTPS e comando da API: **17/17 passou**.
- `tests/test_docker_build_hygiene.py`: **3 passaram**.
- **NÃO houve `docker build`, `docker run`, `docker compose up`, verificação de usuário/volumes em execução, certificado real nem teste remoto de porta.**
- **Risco de release:** a imagem atual instala `requirements.txt` genérico, que pode resolver o binding público com `diskcache`. Não aprovar essa imagem para publicação antes de integrar o wheel sem cache de disco ao build Linux e validar no Docker real.
- A instalação de Docker Desktop + requisitos WSL2/virtualização e eventual reinicialização é mudança operacional do sistema e não foi realizada implicitamente.

## 2. Browser — reprodução e mitigação
- Teste real de página sintética contra `127.0.0.1`: requisições de imagem e `fetch` interceptadas; WebSocket roteado e bloqueado; **0 acessos recebidos** no servidor local.
- Teste adversarial real de DNS rebinding, com hostname sintético resolvido publicamente no validador Python e para loopback no Chromium: **falha reproduzida**. O navegador recebeu HTTP 200 e o servidor privado recebeu `/synthetic-rebind`.
- Foi removido o fallback automático para `BrowserAgent.start()` em `navegar_web`; em páginas que exigem JavaScript agora retorna mensagem clara de restrição, sem executar Chromium. Páginas HTML obtidas por `core.web_research.fetch_public` continuam disponíveis.
- `tests/test_browser_research.py` foi ajustado para exigir ausência de inicialização do browser no fallback; testes de bloqueio de WebSocket e de redes privadas continuam.
- **Não declarar isolamento total de Chromium**; qualquer reativação de navegação dinâmica requer isolamento de rede no nível de processo/VM/contêiner, proibindo conexões à LAN/loopback/metadata e provando resistência a DNS rebinding. O bloqueio de rota Playwright por si só NÃO basta.

## 3. Auditoria e cache nativo
- Consulta sem `--ignore-vuln`: `diskcache==5.6.3` apresentou **duas entradas com o mesmo ID `PYSEC-2026-2447`**, sem versão corrigida.
- O construtor `tools/build_memory_only_llama.py` foi revisado para preservar também `bin/`, `include/` e `lib/` (primeira versão perdia arquivos nativos auxiliares). Rebuild completo produzido, wheel íntegro e sem arquivos zip corrompidos.
- Wheel seguro: `.tmp\security-llama-full-20261117\llama_cpp_python-0.3.35+celsius.nocache.1-py3-none-win_amd64.whl`; SHA-256: `0b969e176f8c7ae42f3b23145ea60f36b858ca4c9269acdf0a008c0f95009015`.
- Recibo `llama_cpp/_celsius_runtime.json`: **83 hashes** verificados. Comparação dos 13 binários nativos com os originais: **iguais**. Smoke confirmou `LlamaRAMCache`, rejeição `LlamaDiskCache`, import de funções nativas e relatório Vulkan da RX 7600. Nenhum GGUF foi carregado.
- A versão segura foi instalada na `.venv` principal, `diskcache` removido; `pip check` e `scripts/verify_native_release.py`: **passaram**.
- `scripts/audit_release_environment.py`: valida antes o binding e audita 265 pacotes públicos instalados **sem exceções**; **nenhuma vulnerabilidade conhecida detectada**.
- O `pylock.toml` genérico **continua com as duas ocorrências relativas à única vulnerabilidade** e o `scripts/security_scan.py` mantém a exceção apenas para esse lock. O runtime seguro não depende desse waiver.
- Pacotes locais `celsius` e `llama-cpp-python` não têm auditoria PyPI aplicável como builds locais; o binding foi submetido a verificação de integridade própria.
- As DLLs `llama.dll`, `ggml-vulkan.dll` e `mtmd.dll` não têm assinatura Authenticode. O wheel original mencionado no `direct_url.json` anterior estava ausente no diretório temporário. **Não foi possível autenticar independentemente o fornecedor ou o processo de compilação original.** Hashes provam integridade em relação aos bytes locais auditados, não procedência externa.

## 4. Reversibilidade, qualidade e portões
- Wheel de reversão da distribuição original, **reconstruído dos arquivos previamente instalados** (não bit a bit idêntico ao arquivo fonte ausente): `E:\Celsius-security-validation-20261117\llama_cpp_python-0.3.35-py3-none-win_amd64.whl`; SHA-256: `bd9408a11a332d4a9ebec85f797ad449eee11f1354cb5cb37617559da6648608`.
- Manifesto com hashes anteriores: `E:\Celsius-security-validation-20261117\llama_original_rollback_manifest.json`; histórico de versões, wheels e scripts de validação também ficam nesta pasta.
- Regressão final na instalação Python principal: **257 testes aprovados, 0 falhas** (fluxos web, chats, anexos, segurança, dispositivos, pesquisa, documentos, navegador, release gate). Avisos de depreciação permanecem.
- `ruff check` em todos os arquivos alterados: **aprovado**. `pip check`, requisitos/lock check e `git diff --check`: **aprovados**.
- Para releases, executar `python scripts/verify_native_release.py` e `python scripts/audit_release_environment.py` no ambiente efetivamente distribuído.
- **Pendente de homologação para internet:** Docker Linux real, disponibilização do wheel seguro no processo de build, isolamento OS do navegador se reativado, teste de inferência GGUF end-to-end e comprovação externa de procedência dos DLLs. Não anunciar a aplicação como invulnerável ou pronta para exposição pública.

## Arquivos alterados nesta etapa
`ai/browser.py`, `tests/test_browser_research.py`, `tools/build_memory_only_llama.py`, `scripts/security_scan.py`, `SECURITY.md`. Novos: `scripts/verify_native_release.py`, `scripts/audit_release_environment.py`, `tests/test_native_release_gate_20261117.py` e este relatório. Resultados e arquivos volumosos foram mantidos em `E:\Celsius-security-validation-20261117` e na pasta temporária dedicada do projeto. Outros trabalhos não commitados no checkout permaneceram intactos.
