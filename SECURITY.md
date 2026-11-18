# Security Policy

## Supported Versions

Enquanto o projeto estiver em fase beta, correcao de seguranca deve priorizar a
branch `main`.

| Version | Supported |
|---|---|
| `main` | Yes |
| Older local builds | Best effort |

## Reporting a Vulnerability

Nao publique segredos, chaves privadas, licencas ou payloads exploraveis em
issues publicas.

Preferencias:

1. Use o recurso de private vulnerability reporting do GitHub, se estiver
   habilitado no repositorio.
2. Caso contrario, abra uma issue sem detalhes exploraveis e marque como
   `security`.

Inclua, quando possivel:

- Versao/commit afetado.
- Sistema operacional.
- Passos gerais para reproduzir.
- Impacto esperado.
- Se envolve sandbox, arquivos locais, licencas, modelos ou rede.

## Security Scope

Areas sensiveis do Celsius:

- Sandbox de execucao de codigo.
- Processamento de anexos.
- Download de modelos.
- Licenciamento e chaves.
- Persistencia local de conversas, memoria e estoque.
- Automacao web.
- Telemetria e metricas.

## Sandbox

O Celsius executa codigo Python fornecido pelo usuario em ambiente restrito.
Toda execucao solicitada pelo LLM exige uma segunda confirmacao do usuario,
vinculada aos argumentos exibidos e com codigo de uso unico.

Camadas atuais:

| Camada | Unix/Linux | Windows |
|---|---|---|
| Analise AST | Bloqueia imports e atributos perigosos | Mesmo comportamento |
| Builtins restritos | Remove funcoes perigosas | Mesmo comportamento |
| CPU | `resource.RLIMIT_CPU` | Job Object/timeout |
| Memoria | `resource.RLIMIT_AS` | Job Object |
| Arquivos | Limites e validacao de caminho | Validacao e timeout |
| Rede | Imports/referencias bloqueados | Mesmo comportamento |

## Known Limitations

- A analise estatica e apenas uma camada; o subprocesso recebe builtins e imports
  reduzidos, e a execucao falha se os limites do Job Object nao forem aplicados.
- Windows nao oferece o mesmo isolamento de filesystem que containers dedicados.
- O sandbox reduz risco, mas nao deve ser tratado como ambiente seguro para
  codigo hostil de alta confianca.
- Modelos e dependencias externas devem ser tratados como cadeia de suprimentos.

## Supply Chain

Controles usados no repositorio:

- `ruff` para lint.
- `pytest` para regressao automatizada.
- `bandit` para varredura de seguranca em Python.
- `pip-audit` para vulnerabilidades conhecidas em dependencias.
- Dependabot para dependencias Python e GitHub Actions.
- `pylock.toml` (PEP 751) com versoes e hashes para builds reproduziveis.

Algumas vulnerabilidades transitivas podem ser aceitas temporariamente no CI
quando nao houver correcao compativel ou quando o pacote afetado nao for usado em
modo servidor/exposto. Essas excecoes devem ficar explicitas no workflow e ser
revisadas quando Dependabot abrir atualizacoes.

Excecao temporaria do **lockfile generico**: `PYSEC-2026-2447` em
`diskcache`, dependencia transitiva do `llama-cpp-python` publico. O provedor
de auditoria pode listar o mesmo ID duas vezes; nao sao duas CVEs distintas.

**O runtime comercial nao pode usar essa excecao como mitigacao.** Ele deve
instalar `llama-cpp-python==0.3.35+celsius.nocache.1`, sem dependencia de
`diskcache`, com cache em disco desativado e hash/recibo verificados.
Antes de distribuir, execute `python scripts/verify_native_release.py` no
**ambiente que sera entregue**, alem do `pip-audit` desse ambiente **sem**
`--ignore-vuln`. O wheel personalizado precisa estar disponivel no processo
de instalacao. Instalacoes a partir de `requirements.txt`/Docker genericos
podem trazer de volta a dependencia insegura, ate que o empacotamento de
distribuicao seja validado e ajustado.

O navegador Chromium de pesquisa dinamica esta desabilitado na entrada
`navegar_web`, apos reproducao de DNS rebinding capaz de acessar loopback.
Somente o cliente HTTP com DNS fixado ao endereco publico permanece habilitado
nessa funcao, ate existir isolamento de rede externo ao browser, testado.
O container Docker ainda nao foi construido: nao divulgar como homologado.

Antes de distribuir builds:

```powershell
python -m ruff check .
python -m pytest -q
python scripts\security_scan.py
python scripts\verify_native_release.py
python scripts\audit_release_environment.py
python tools\lock_requirements.py --check
```
