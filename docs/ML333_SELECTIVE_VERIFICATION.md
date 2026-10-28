# ML.3.33 — admissão seletiva e fallback de verificação

Implementado em 27/10/2026 como componente experimental **sem ligação ao chat**.
Não carrega modelos, não guarda perguntas ou fontes e não altera permissões.
O Qwen3.5 9B permanece principal. Não houve nova rodada cara de inferência.

`core/rag_verification.py` recebe sinais tipados da orquestração confiável e
callbacks de autorização atual, disponibilidade do modelo residente e inferência.
Falta de evidência e contradição sinalizada retornam fallback sem inferência.
Esses sinais não vêm da confiança do modelo nem concedem autorização.
**O componente não detecta contradições semânticas:** reage a uma sinalização
que ainda exige um detector validado ou dados estruturados confiáveis.

## Política experimental

- Desativado por padrão; perfil não validado também bloqueia a chamada.
- Tempo estimado deve caber no restante da requisição e no limite do controlador.
  A referência de 15 s por chamada em CPU não cabe no teto experimental de 2 s.
  Esse teto não é SLA aprovado.
- Modelo não residente não é carregado. Indisponibilidade retorna fallback.
- Uma chamada por controlador; concorrentes não entram em fila nem duplicam inferência.
- Revogação e cancelamento são conferidos antes e depois da chamada.
- Resultado atrasado, inválido ou com erro não vira evidência suficiente.
- Mesmo `candidate_supported` mantém `answer_authorized=false`: falta verificar
  passagens, resposta final e autorização de cada ação pelo caminho existente.

O callback recebe deadline monotônico e deve cooperar com cancelamento.
Chamadas nativas podem ultrapassá-lo; o controlador descarta a saída tardia,
mas **não promete interrupção rígida**. Uma integração futura precisa executar
em worker, nunca bloquear a UI, e usar um controlador por backend residente.
Não encaminha dados a provedores externos como fallback.

## Evidência

67 testes passaram, com 2.627 avisos não auditados. Mypy passou no módulo novo.
Cobrem fila ocupada, liberação de lock após falha, modelo frio, orçamento,
autorização revogada durante inferência, guarda de dispositivo, cancelamento,
veredito inválido, prazo excedido e regressões de citações/dispositivos.

Seis cenários sintéticos de admissão passaram com **zero chamadas ao backend**:
desativado, perfil não validado, perfil lento, ausência de fontes, contradição
sinalizada e modelo frio. Não são medições de latência ponta a ponta nem provas
de suficiência semântica. Recibo: `.tmp/ml333/admission-20261027.json`.

```powershell
.venv\Scripts\python.exe -m scripts.benchmark_ml333_selective_verifier --run --output .tmp/ml333/nova-execucao.json
```

## Próximo aceite

Validar detector de contradições e evidência incompleta com corpus independente;
definir estimativa conservadora por hardware e limite por canal. Só considerar
integração em modo sombra após um perfil passar qualidade/custo e autorização
do fluxo existente. ML.3.31/3.32 continuam bloqueios ativos; ML.4 e o aceite
empresarial não foram encerrados por este controlador.
