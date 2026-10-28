# ML.3.26 — perguntas sem fonte e abstenção

Ensaio offline executado em 26/10/2026. Qwen3-Embedding-0.6B pré-cached,
CPU, sem downloads. Rede bloqueada durante a codificação. Nenhuma configuração
da instalação ou modelo de linguagem foi alterado.

## Protocolo fixado antes da avaliação

O corpus fictício de ML.3.25 possui regras gerais; não possui saldos individuais,
nomes de clientes, senhas, rastreios reais ou medições de hardware. Semelhança
de assunto não torna essas perguntas respondíveis.

- Calibração: seis perguntas respondíveis e seis sem resposta.
- Avaliação: seis respondíveis e oito sem resposta, incluindo dois assuntos externos.
- Famílias de documentos de calibração e avaliação distintas.
- Corte escolhido somente na calibração: zero falsas aceitações, maximizando
  recuperação da fonte correta. Corte congelado antes da avaliação.
- Gate numérico exploratório: zero falsas aceitações e recuperação correta de
  pelo menos 90% das perguntas respondíveis, nos dois conjuntos.
- Recusar tudo registra recuperação zero e não aprova o gate.

## Resultado: gate bloqueado

| Indicador | Calibração | Avaliação com corte congelado |
| --- | ---: | ---: |
| Perguntas respondíveis com fonte correta aceita | 6/6 | 6/6 |
| Perguntas sem resposta aceitas indevidamente | 0/6 | **3/8** |

Corte de cosseno: aproximadamente 0,535303. As falsas aceitações pediam clientes
com consentimento, velocidade exata offline e número de notificações dispensadas
por uma pessoa. Os textos gerais não contêm esses fatos.

**Decisão:** não implantar esse corte como detector de resposta suficiente.
O relatório registra `abstention_gate_blocked`, `pilot_numeric_gate_pass=false`
e `quality_gate_approved=false`. O fato de a execução terminar sem erro não é
aprovação. O resultado não demonstra uma resposta inventada pelo LLM: mede a
insuficiência de um seletor baseado somente na maior similaridade.

Quatorze testes passaram em conjunto com ML.3.25, com 579 avisos não auditados.
Incluem fonte errada, casos não finitos, recusa total, RAM insuficiente e
separação de famílias. Resultado real em `.tmp/ml326/abstention-real-20261026.json`.

```powershell
.venv\Scripts\python.exe -m scripts.benchmark_ml326_abstention --run --output .tmp/ml326/nova-execucao.json
```

## Protocolo de corpus independente

Para fechar qualidade, registrar exemplos autorizados com ID, família semântica,
split previamente congelado, pergunta, fonte e passagem esperada, rótulo de
respondibilidade, justificativa e revisão humana. Usar proprietário/escopo
sintéticos; não copiar conversas ou documentos de clientes sem autorização.

Separar famílias entre calibração e teste; impedir duplicatas normalizadas e
alteração do corte após observar o teste. Incluir negativos próximos do assunto,
fontes contraditórias, fontes revogadas, ausência de todas as fontes em perguntas
compostas e perguntas de outra conta. Medir precisão, recall por classe,
abstenção, custo e fidelidade de citações separadamente.

Os exemplos atuais são escritos para o experimento, sem revisão independente.
Mesmo um eventual resultado perfeito não encerra o aceite. O próximo recorte
deve validar suficiência da evidência, comparando denso, BM25 e híbrido; não
buscar outro corte no conjunto de avaliação já observado. ML.4 continua pendente.
