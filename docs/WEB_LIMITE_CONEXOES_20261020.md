# Disputa pela última conexão de eventos — P0.W12

Duas conexões podiam passar pela verificação inicial de capacidade antes de reservar a última vaga. A reserva do hub corretamente impedia ultrapassar o limite, mas a segunda conexão gerava uma exceção no endpoint. O servidor agora trata essa recusa e encerra a conexão já aceita com código 1013. O limite e as verificações de sessão/permissão foram mantidos.

Mudança de produção restrita a `core/web_api/app.py`; não altera autenticação, filas ou limites. A inscrição que falhou não entra no fluxo de transmissão nem exige limpeza de uma vaga que nunca reservou.

## Evidências

- Reprodução determinística com duas admissões simultâneas: **dois casos falham antes**, por cookie e Bearer; o controle de recusa antes da aceitação já passava. A mesma barreira de teste força as duas conexões a observar a última vaga disponível.
- **76 regressões finais aprovadas**, incluindo sessão, permissão, eventos privados, logout e limpeza de conexões.
- Chrome real com duas contas e **20 conexões extras**: **13/13 verificações**. Baseline de três assinaturas: uma interna e duas das telas. **13 extras admitidas e sete recusadas**, mantendo o limite existente de **16 assinaturas**.
- Todos os canais admitidos responderam ao ping; as telas originais permaneceram conectadas; o evento privado chegou somente à conta destinatária; fechar canais liberou as vagas e novas conexões puderam reutilizá-las.
- Seis observações de saúde HTTP sem cookies durante a saturação: mediana **3,068 ms**, máximo/p95 amostrado **11,211 ms**. Amostra curta, sem promessa de SLA.
- Mypy zero erros em 175 arquivos, Ruff/formatação e verificação reversa aprovados.

O Chrome observou códigos 1006 nas recusas anteriores à aceitação do transporte e 1013 em uma recusa depois da aceitação. O teste determinístico exige 1013 especificamente na disputa já aceita; não confunde esses dois caminhos. O primeiro harness foi interrompido por uso incorreto do gerenciador de contexto da API de teste; a tentativa está preservada, e o harness final descarta explicitamente esse recurso e fecha os canais antes de encerrar o navegador.

Não há inferência, ingestão de documentos, análise de banco ou medição de capacidade multiempresa nesse ensaio. A assinatura interna também consome o limite; uma conta pode ter vários canais. Os 16 slots não equivalem a 16 empresas ou usuários homologados.

[Resultados e hashes](../output/platform_web_event_capacity_20261020/P0.W12_results.json). JUnit e logs em `output/platform_web_event_capacity_20261020`; navegador em `browser_final/event_capacity.json`. A suíte geral W11 de 4.209 aprovados precede esta mudança; a próxima consolidação geral deve incluir W12/W13.

Repetir, em pasta nova:

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_web_event_capacity.py --run --connections 20 --output-dir output/reensaio_conexoes_novo
```

## Reversão

Patch isolado de cinco linhas: `output/platform_web_event_capacity_20261020/P0.W12.patch`. Verificar sem aplicar:

```powershell
git apply --reverse --check output/platform_web_event_capacity_20261020/P0.W12.patch
```

Preservar W9 e as demais mudanças anteriores do servidor. Não houve aumento de limite, exposição de rede, migração ou implantação.
