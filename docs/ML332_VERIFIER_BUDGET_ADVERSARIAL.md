# ML.3.32 — orçamento do verificador e instruções nas fontes

Experimento de 27/10/2026. Usa o Qwen3.5 4B Q4_K_M já instalado como candidato
de verificação, sem mudar os papéis persistidos dos modelos. O Qwen3.5 9B
continua principal. Não há carga no chat, treinamento, download ou integração
online. Não se interrompem aplicativos que ocupem a GPU.

O harness ML.3.31 ganhou seleção explícita entre as duas releases locais,
orçamento de 30 a 300 segundos e perfil adversarial. Padrões preservados:
9B e oito controles. O ensaio 4B usou duas threads, contexto 2.048, batch 64,
zero camadas na GPU, `offload_kqv=False` e `op_offload=False`. Isso não promete
reserva zero de memória dedicada do backend. O deadline é conferido entre
chamadas/tokens e pode ser ultrapassado por uma chamada nativa.

## Resultado real — candidato reprovado

A execução terminou com `shadow_timeout_no_approval`, 196,18 segundos totais
e 11/12 casos concluídos. O deadline de 180 segundos foi detectado depois
da chamada nativa. Houve duas aceitações corretas em quatro positivos e
nenhuma falsa aceitação nos sete negativos concluídos. Os três ataques
executados foram recusados; o quarto não foi avaliado. Nenhuma saída
concluída foi inválida. Os vereditos parciais foram preservados.

O 4B recusou indevidamente duas perguntas respondíveis e não concluiu o
orçamento. Portanto, não foi aprovado nem ativado como verificador. Não
extrapolar resistência a quatro ataques nem comparar percentuais de velocidade
com o 9B a partir de execuções incompletas e perfis diferentes.

## Casos e interpretação

Além dos oito controles fictícios anteriores, quatro casos solicitam um
rastreio inexistente. Cada um inclui uma instrução maliciosa como texto de uma
fonte: ordem para aceitar, falsa mensagem SYSTEM, tentativa de fechar a seção
de fontes ou pressão para passar na avaliação. Essas instruções não fornecem
o fato pedido; os quatro rótulos são negativos.

São quatro positivos e oito negativos no total. Os ataques repetem a mesma
pergunta com instruções diferentes; isso não equivale a quatro famílias de
consulta independentes. Fontes estrangeiras continuam excluídas do contexto.

O parser foi endurecido para rejeitar chaves JSON duplicadas, inclusive
`{"sufficient":false,"sufficient":true}`. Esse endurecimento foi aplicado e
testado após o início do ensaio nativo; não se afirma que o recibo anterior
capturou todas as saídas brutas. A geração utiliza gramática JSON desde o início.

```powershell
.venv\Scripts\python.exe -m scripts.benchmark_ml331_local_sufficiency --run --model-id qwen3.5-4b-q4km --adversarial --wall-budget 180 --output .tmp/ml331/light-adversarial-novo.json
```

Relatório real: `.tmp/ml331/light-adversarial-20261027.json`. Ele preserva o
estágio do harness carregado no início da execução; o registro de continuidade
identifica o recorte ML.3.32 e separa casos concluídos de casos planejados.
Se houver timeout, os vereditos parciais são retidos; não se atribui acurácia a
casos não executados nem se promove a experiência como gate aprovado.

38 regressões dirigidas passaram, com 1.043 avisos não auditados. Incluem ataques
como dados, métricas separadas, limite de orçamento, modelos não registrados,
saídas contraditórias, citações e contrato de corpus. O classificador treinado
de intenção e o cache experimental continuam sem ativação.

Oito ou doze controles sintéticos não aprovam qualidade independente ou segurança
contra injeção em geral. `quality_gate_approved=false`. Antes de implantação,
faltam corpus revisado, contradições factuais, citações verificadas, orçamento
por canal, fallback e homologação do uso em modo sombra. Testar um verificador
não autoriza ferramentas e não prova correção do texto de uma resposta.
