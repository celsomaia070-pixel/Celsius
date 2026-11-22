# ML.3.24 — top-k de trechos autorizados

Implementado em 26/10/2026. O caminho exato agora ordena os candidatos por
similaridade e seleciona até k trechos autorizados. Fontes revogadas ou de
outra conta não ocupam vagas. Empates conservam a ordem de inserção.

Antes da entrega, o RAG consulta novamente os registros e valida identidade,
proveniência e autorização. Uma exclusão concorrente pode reduzir o resultado
para menos de k; não há preenchimento usando conteúdo sem nova validação.
Cancelamento e revogação de dispositivo interrompem a seleção.

## Controle preservado e resultado

O benchmark de ML.3.23 mantém `legacy_postfilter` como padrão e reproduz o
comportamento anterior. O novo contrato é selecionado explicitamente como
`authorized_top_k`. O comparador ML.3.24 executa ambos, em diretórios isolados.

Ensaio com 5.000 vetores sintéticos, SQLite real e processos escritor/leitor:

| Comparação após exclusão/revogação | Exato | Cache experimental | Mesmo ranking |
| --- | ---: | ---: | --- |
| Controle anterior | 4 | 5 | Prefixo igual; um trecho adicional |
| Contrato autorizado | 5 | 5 | Sim, sem candidatos adicionais |

Resultado: `synthetic_authorized_topk_pass`. Os dois controles passaram os
gates de segurança do ensaio. O controle antigo continua registrando a
divergência; o novo contrato fecha esse recorte de paridade.

Relatório reproduzível: `.tmp/ml324/authorized-topk-5000-20261026.json`.

```powershell
.venv\Scripts\python.exe -m scripts.benchmark_ml324_authorized_topk --run --rows 5000 --output .tmp/ml324/nova-execucao.json
```

## Limites e próximo aceite

Sem dados de clientes, downloads, treinamento ou modelos reais neste ensaio.
O cache experimental permanece desligado na instalação normal. Solicitações
acima de 30 resultados usam o caminho exato em vez de truncar pelo limite do
cache. Embeddings de consulta não finitos são rejeitados.

Validação dirigida: **48 testes passaram**, incluindo ML.3.19–3.24 e RAG;
2.654 avisos não auditados. Mypy passou nos dois módulos de produção alterados.
Regressões cobrem preenchimento autorizado, empates, cancelamento, revogação
de dispositivo, exclusão entre seleção e entrega, consulta vazia e fallback.
Os resultados não aprovam isolamento multiempresa universal, carga prolongada,
CI global nem qualidade semântica. As três mutações coordenadas do benchmark
não são uma amostra suficiente para SLA.

Próximo recorte: corpus independente em português com relevância e múltiplos
rótulos, embeddings reais locais para documentos e consultas, separação entre
qualidade e segurança e critérios prévios de aprovação. Preservar ML.3.19–3.24.
