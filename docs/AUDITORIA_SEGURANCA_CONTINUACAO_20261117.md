# Celsius AI — continuação da auditoria de segurança
Data: 17/11/2026
Escopo: checkout principal em `E:\PythonProjectCELSIUS`; validação isolada em `E:\Celsius-security-validation-20261117`.
Não houve deploy, restart, push, atualização da venv principal nem acesso ao laboratório NCM ou aos dados privados.

## 1. Ambiente isolado de validação (Python 3.12.13)
Foi criada a venv `E:\Celsius-security-validation-20261117\.venv`, sem `--system-site-packages`. O script `select_security_packages.py` selecionou 14 bibliotecas do lock corrigido: aiohttp, cryptography, FastAPI, httpx, componentes OpenTelemetry, Pillow, pypdf, PyJWT, uvicorn, certifi, urllib3 e filelock. O instalador resolveu as dependências transitivas deste subconjunto, mas **não instalou os 148 pacotes completos do produto**.
- `pip check`: passou, nenhuma dependência quebrada.
- `pip-audit` sobre o `pip freeze` da venv isolada: nenhum alerta conhecido no momento da consulta.
- `security_library_smoke.py`: smoke de FastAPI TestClient, token JWT fictício, leitura e escrita de PDF sintético, PNG sintético e OpenTelemetry: passou.
- As versões verificadas incluíram: pypdf 6.21.4, PyJWT 2.15.1, Pillow 13.0.0, OpenTelemetry API 1.45.2, FastAPI 0.162.0 e aiohttp 3.14.5.

## 2. Testes HTTP dinâmicos sintéticos
Adicionados `tests/test_security_dynamic_boundaries_20261117.py` (testes com TestClient e `tmp_path`).
- Verificação de 401/403 para endpoints sem autenticação, incluindo consulta de conversas e envio de mensagem.
- Origem externa e Host inválido rejeitados; tentativa de login com Origin externa não recebe cookie.
- Conta comum não acessa listagem de usuários; conta administrativa acessa.
- Headers CSP, frame e MIME conferidos em endpoint de saúde.
- Anexo com prefixo de travessia normalizado para nome seguro, salvo apenas no diretório de anexos; outro usuário não resolve o identificador.
- Upload não autenticado não cria arquivo.
- Suíte ampliada (`pytest` em dez arquivos de segurança, incluindo o teste de Docker): **122 passed**, sem falhas; houve avisos de depreciação de dependências.

## 3. Endurecimento adicional do container
Dockerfile passou a criar usuário de sistema `celsius`, pastas operacionais próprias e a executar o aplicativo com `USER celsius:celsius`, sem privilégios root. A verificação do contrato foi adicionada a `tests/test_docker_build_hygiene.py`.
**Limitação:** Docker não está instalado no computador; não se confirmou por execução a compatibilidade de todo o container, permissões efetivas do volume, inicialização, TLS, nem comportamento de saúde. O container não está homologado.

## 4. Busca heurística de credenciais
`secret_source_audit.py` verificou 398 arquivos de código versionados do checkout com padrões de chaves privadas, tokens comuns e credenciais literais. Resultado: **0 candidatos**. O procedimento não lê todos os binários, dados e arquivos não versionados; não substitui git-history scanning, gitleaks/trufflehog nem garante ausência de credenciais.

## 5. Riscos restantes e próximos portões
1. **CRÍTICO PARA RELEASE:** a `E:\PythonProjectCELSIUS\.venv` original continua instalada com versões vulneráveis (194 alertas em 18 pacotes no levantamento inicial; algumas entradas duplicadas). O ambiente isolado menor não conserta a venv principal. Fazer migração integral só em clone/venv de homologação com smoke dos modelos, testes, rollback e manutenção planejada.
2. O lock corrigido mantém duas ocorrências expressamente ignoradas pela política da auditoria; revisar especialmente `diskcache` (`PYSEC-2026-2447`) e outras exceções de cadeia de suprimentos.
3. DNS rebinding/TOCTOU entre resolução de URL e conexão HTTP/Chromium ainda requer verificação e eventual pinning do IP/TLS. O validador atual faz checagem de DNS, mas a conexão pode resolver novamente. Não se declarou SSRF totalmente mitigado.
4. Docker real, TLS confiável para uso externo, usuário sem privilégios, controle de volumes e auditoria de rede precisam de testes em máquina com Docker.
5. Testar anexos e automação com casos adversariais mais amplos; os testes HTTP sintéticos não simulam um invasor remoto nem garantem ausência de falhas.
6. Antes da publicação, executar auditoria completa de segredos no histórico Git, revisão de licenças, SAST/DAST e teste de autorização multiusuário end-to-end.

## 6. Estado das alterações
- Alterados nesta continuação: `Dockerfile`, `tests/test_docker_build_hygiene.py`.
- Adicionados nesta continuação: `tests/test_security_dynamic_boundaries_20261117.py`, este relatório.
- Dados e scripts de validação foram mantidos **fora** do repositório, em `E:\Celsius-security-validation-20261117`.
- Mudanças de trabalhos anteriores (inclusive Plano ML) foram preservadas. Nenhum commit ou push foi criado.
- Conclusão: **melhoria e validação de componentes aprovadas, homologação completa de produção pendente**.
