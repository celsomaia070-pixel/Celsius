# Auditoria e correção de segurança — Celsius AI
**Data:** 17/11/2026. **Checkout:** `E:\PythonProjectCELSIUS`.
**Natureza:** inspeção e correção autorizadas no computador conectado; testes sintéticos e uma requisição HTTPS pública controlada. Não equivale a pentest externo completo, certificação nem homologação de produção.

## Sumário executivo
Os riscos de empacotamento, exposição padrão, dependências conhecidamente vulneráveis e DNS rebinding nas operações HTTP controladas foram tratados no código e no ambiente principal, com rollback preparado. Os módulos principais e a pesquisa NCM não foram sobrescritos.

| Item | Antes | Depois / comprovação |
| --- | --- | --- |
| Build Docker | `COPY . .`, sem `.dockerignore` | Copia apenas diretórios de runtime; contexto allowlisted e filtros de segredos. **Imagem não construída** (Docker indisponível). |
| Porta Docker Compose | Publicação padrão em todas as interfaces | Publica em `127.0.0.1:8790` por padrão; LAN explícita. |
| Usuário do container | Aplicação como root | Criado usuário `celsius` sem privilégio; volumes de trabalho configurados, runtime ainda não verificado em Docker. |
| Entrada Docker/HTTPS | Parâmetro de entrada inexistente e healthcheck HTTP | CLI real de `core.web_api`, checagem HTTPS e TLS exigido no servidor fora de loopback. |
| DNS rebinding | Validação DNS antes de abrir socket, permitindo segunda resolução na conexão | `core/network_security.py` conecta diretamente ao endereço público validado no momento de criar o socket. Host original preservado para Host/SNI e verificação TLS. Redirecionamentos reverificados; proxies automáticos desabilitados nestes acessos. |
| Saídas de IA | HTTP pesquisa e imagem faziam sua própria abertura | `core/web_research.py` e `core/llama_cpp.py` usam agora o conector protegido. |
| Browser | Service workers e WebSockets podiam escapar das regras de rota HTTP | `ai/browser.py` bloqueia service workers e WebSockets externos; não garante IP pinning de todo o tráfego Chromium, ver riscos. |
| Dependências instaladas | 194 registros de vulnerabilidade em 18 pacotes no primeiro inventário | 28 pacotes atualizados na `.venv` principal; `pipwin` e `Js2Py` removidos por serem ferramentas alheias ao runtime. Auditoria em 266 distribuições públicas: **sem alertas conhecidos adicionais, 2 excluídos pela política vigente**. |
| Regressão | Antes: testes menores no levantamento | Depois: **249 testes aprovados** na venv principal, incluindo HTTP, autenticação, anexos, pesquisa, documentos e chat. |

## Testes e verificações
- Testes novos: `tests/test_network_ssrf_pin_20261117.py` (9 casos) e `tests/test_browser_egress_security_20261117.py` (3 casos). Também permanecem os testes criados na etapa anterior em `tests/test_security_dynamic_boundaries_20261117.py` e `tests/test_docker_build_hygiene.py`.
- Conexão pública de teste: `https://www.python.org/`, resposta HTTP 200; 64 bytes lidos, nenhum dado local ou segredo enviado.
- `pytest` na venv principal, 15 grupos de testes, **249 passed**. Avisos de depreciação e atualização de nome de DuckDuckGo não equivalem a falhas.
- `ruff check` dos arquivos alterados: **aprovado**.
- `bandit` em quatro arquivos sensíveis: 0 altos, 0 médios, 1 baixo — importação `xml.etree.ElementTree` em `core/web_research.py` usada somente para capturar `ParseError`; não há uso direto de parser naquele arquivo.
- `pip check` na venv principal: **nenhum requisito quebrado**.
- `pip-audit` de 266 distribuições públicas instaladas: **No known vulnerabilities found, 2 ignored**; `pip-audit . --locked` também sem alertas adicionais e com 2 ignorados.
- `tools/sync_requirements.py --check`, `tools/lock_requirements.py --check` e `git diff --check` nos arquivos da intervenção: aprovados.

## Pacotes e reversibilidade
O inventário e materiais de recuperação estão fora do repositório em:
`E:\Celsius-security-validation-20261117`
- `main-before-security-upgrade-20261117.txt` — snapshot completo do `pip freeze` anterior.
- `rollback-installed-versions.txt` — versões de pacotes alterados e ferramentas removidas.
- `rollback-installable-wheels.txt` e `rollback-wheels\` — wheels baixados das versões anteriores (rollback de emergência).
- `restore-pipwin-0.5.2.zip` e `restore-js2py-0.74.zip` — cópias dos arquivos instalados dos utilitários removidos, inclusive da variante local de pipwin não disponível como wheel público nesta versão.
- `main-security-patch-pins.txt` — versões corrigidas efetivamente aplicadas.
**Não restaurar automaticamente as versões antigas, pois reintroduziriam vulnerabilidades; reverter apenas se uma incompatibilidade for comprovada.** Os modelos e dados do usuário não foram alterados.

## Riscos e validações ainda pendentes
1. **Docker não disponível no PC:** construir, inspecionar a imagem e testar a API de verdade, permissões de volumes preexistentes, chaves TLS e healthcheck. A configuração está endurecida, mas não homologada.
2. **Exceção de dependência:** duas ocorrências explicitamente ignoradas via `--ignore-vuln PYSEC-2026-2447`. Exceção não é correção; verificar e remover quando houver versão ou mitigação aprovada.
3. **Bibliotecas locais:** `celsius` e `llama-cpp-python` instalados fora do PyPI não são cobertos pela auditoria de 266 distribuições públicas; requerem inspeção de origem, hash, SBOM e testes próprios.
4. **Navegador Playwright:** mesmo com barreiras contra service workers, WebSockets e destinos DNS privados, o Chromium não possui fixação obrigatória de IP por socket. Permanecem cenários DNS TOCTOU em subrecursos e outras vias de rede do browser. Para sites não confiáveis, executar navegador em sandbox com bloqueio de rede privada no firewall ou desabilitar a navegação dinâmica.
5. **Testes completos:** testes unitários/sintéticos não equivalem a validar modelos com GPU, áudio, agentes operando, autenticação multiusuário em rede real nem pentest externo autorizado.
6. **TLS de clientes:** certificado autoassinado só atende testes locais/pareamento apropriado; implantação externa exige certificados confiáveis e política de acesso.
7. Permanecem alterações pré-existentes não commitadas no checkout principal; não devem ser incluídas em commit de segurança sem revisão.

## Conclusão
**Correções de código, ambiente Python principal e testes automatizados concluídos nesta intervenção.** Nenhum commit, push ou implantação. A segurança de exposição pública permanece condicionada a testes reais Docker, isolamento do navegador e revisão das exceções e artefatos locais. Não declarar o sistema invulnerável ou pronto para internet.
