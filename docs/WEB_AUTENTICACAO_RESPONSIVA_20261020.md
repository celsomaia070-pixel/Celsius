# Autenticação responsiva — P0.W9

Incremento sobre o estado W8, priorizando a versão web comercial. Dados exclusivamente fictícios; nenhum cadastro real, credencial instalada ou documento pessoal foi utilizado.

## Problema e correção

Entrar, renovar e encerrar sessões executava persistência síncrona no ciclo de atendimento HTTP. As verificações de token no middleware, dependências e conexão de eventos também podiam esperar nesse ciclo pelo mesmo mutex do serviço de usuários. Uma espera no armazenamento acabava impedindo até requisições independentes de saúde, sem autenticação.

As operações síncronas do serviço de usuários nas rotas de autenticação agora usam o threadpool já fornecido pelo servidor. O middleware, a dependência de acesso, a entrada móvel e as verificações do WebSocket seguem o mesmo caminho. A checagem de permissão continua consultando o usuário atual, com o contexto da conta propagado para a execução.

O mutex, hashes de senha, limite de tentativas, formato dos tokens, persistência atômica, cookies HttpOnly/SameSite, rotação e revogação permanecem nos serviços existentes. Requisições autenticadas continuam aguardando a validação quando o mutex está ocupado. A correção libera o ciclo HTTP; não promete que uma sessão passe sem a validação atual nem elimina a serialização do armazenamento.

Arquivos de produção: `core/web_api/auth_users.py` e `core/web_api/app.py`. Casos adicionais: `tests/test_web_auth_responsiveness.py`. Ensaio repetível: `scripts/benchmark_web_auth_concurrency.py`.

## Reprodução e medições

Os mesmos **11 testes falham antes e passam depois**. A baseline carrega somente as duas versões salvas dos módulos web em processos descartáveis; não restaura arquivos da árvore de trabalho.

| Retenção controlada de 1 segundo | Antes: observação da requisição independente | Depois |
|---|---:|---:|
| Login, refresh e logout, com outra conta consultando histórico | 1.086–1.096 ms | 31–161 ms |
| Validação no middleware, dependência de autenticação e acesso à rota | 1.012–1.019 ms | 2–48 ms |
| Quatro pontos de validação da conexão de eventos | 1.004–1.034 ms | 112–119 ms |

Os tempos incluem a preparação do cenário e a observação do teste; o aceite é a resposta independente concluir **enquanto a espera está retida**, sem impor um SLA. O teste de permissão altera a concessão durante a espera e exige resposta 403 após a revogação, com a identidade correta. Os quatro cenários de WebSocket também exigem fechamento 1008 após logout e ausência de inscrição órfã.

No **Chrome com HTTP/WebSocket reais e duas contas**, a retenção de armazenamento tem limite de 2 segundos. Requisição independente, sem cookies: **2.047,433 → 10,968 ms**, antes após liberar a retenção e depois ainda durante a retenção. Resultado **9/10 → 10/10 verificações**: login concluído, histórico autenticado recuperado, identidades preservadas, página sem reload, pong e evento privado apenas para o destinatário, sem erro JavaScript e sem aplicação Qt.

Não há inferência GGUF, ingestão documental ou medição de GPU nesse ensaio. A descoberta de endereço LAN tentou conexão a `8.8.8.8`, bloqueada pelo controle offline antes de conectar; o processamento continuou local. As primeiras duas tentativas do harness Chrome não atingiram a retenção porque uma espera Python impedia o atendimento dos callbacks de interceptação do navegador. Foram mantidas como falhas do harness; a espera passou a atender esses callbacks, e o mesmo harness final foi executado na baseline e na correção.

## Verificação e evidências

- Resultados, contagens e hashes: [P0.W9_results.json](../output/platform_web_auth_20261020/P0.W9_results.json).
- Baseline: `before_extended.xml` e `before_extended.log`; após: `after_extended.xml` e `after_extended.log` no mesmo diretório.
- **142 regressões aprovadas** de usuários, propriedade, HTTP, eventos, ciclo de vida, histórico, upload e acesso móvel: `regressions_final.xml` e log.
- Chrome: `browser_before/auth_browser.json` e `browser_after_3/auth_browser.json`; tentativas iniciais preservadas em `browser_after` e `browser_after_2`.
- Mypy: **zero erros em 175 arquivos**. Ruff e formatação dos quatro arquivos aprovados.
- Regressão geral posterior: **4.195 aprovados/3 ignorados/58 desmarcados**, cobertura **78,50%**, gate de 50% aprovado, em `output/platform_web_post_auth_20261020`. A execução precede W10; resultado final no JSON consolidado.

Repetir o Chrome, em uma pasta nova:

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_web_auth_concurrency.py --run --output-dir output/reensaio_auth_novo
```

Não certifica carga sustentada, saturação do pool de threads, múltiplas empresas ou lançamento público. Também não resolve o tempo de indexação e a renderização de grandes catálogos já registrados como pendências.

## Reversão

Patch isolado: `output/platform_web_auth_20261020/P0.W9.patch`. Verificar sem aplicar:

```powershell
git apply --reverse --check output/platform_web_auth_20261020/P0.W9.patch
```

Preservar as alterações anteriores do servidor e os demais incrementos. Uma reversão efetiva deve repetir o ensaio e reproduzir o bloqueio conhecido. Não houve alteração de defaults experimentais, exposição adicional de rede, migração ou implantação.
