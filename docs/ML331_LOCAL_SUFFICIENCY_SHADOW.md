# ML.3.31 — Qwen3.5 9B como verificador local em modo sombra

Experimento de 27/10/2026, sem integração ao chat ou alteração de permissões.
O Qwen3.5 9B Q4_K_M instalado foi verificado pelo registro de integridade e
usado apenas em texto. Não houve download nem carga do projetor visual.

As oito perguntas do corpus fictício ML.3.30 incluem duas fontes, duas passagens
do mesmo documento e fatos ausentes, inclusive informação existente somente
na conta estrangeira. O contexto enviado ao modelo contém exclusivamente os
documentos da conta sintética atual. Os rótulos e passagens esperadas não são
enviados. O modelo devolve somente `{"sufficient": true/false}` com gramática
JSON; parser estrito rejeita strings, números e campos adicionais.

Não são respostas finais nem citações verificadas pelo modelo. Um veredito
positivo indica apenas a previsão de suficiência. Ele não dá acesso a dados,
não autoriza ferramentas e não certifica verdade ou ausência de alucinação.

## Execução e recursos

Para respeitar a GPU ocupada, o experimento solicitou zero camadas na GPU,
duas threads, contexto de 2.048 tokens, batch 64 e offload de KV desligado.
A primeira execução deixou o offload de operações auxiliares no padrão do
backend. Acertou quatro positivos e quatro negativos em 79,08 s, mas a medição
externa observou 949.747.712 bytes de memória dedicada no processo. Portanto,
esse resultado **não foi certificado como execução exclusivamente CPU**.

O código foi corrigido para `op_offload=False`, com confirmação do parâmetro
no contexto nativo. A repetição registra o resultado separado em
`.tmp/ml331/shadow-host-ops-disabled-20261027.json`. Durante ela, quatro amostras
externas, com intervalo de dois segundos, observaram 37.195.776 bytes dedicados.
Isso mede reserva amostrada, não pico contínuo ou uso zero de GPU. O aplicativo
que já ocupava a GPU não foi interrompido.

A repetição terminou com `shadow_timeout_no_approval`, em 200,37 s totais:
o orçamento de 180 s foi detectado após uma chamada nativa. Não há acurácia
completa aprovada nessa configuração. Nessa execução, os vereditos parciais não
foram retidos; o harness foi ajustado depois para preservá-los em futuros
timeouts, com regressão específica. A execução cara não foi repetida novamente.

Há orçamento de 180 segundos após a carga, conferido entre gerações/tokens.
Não é um deadline rígido durante chamadas nativas. O modelo é fechado ao sair.
O teste exige pelo menos 10 GB de RAM livre e roda somente com `--run`.

```powershell
.venv\Scripts\python.exe -m scripts.benchmark_ml331_local_sufficiency --run --output .tmp/ml331/nova-execucao.json
```

## Limites e próximo aceite

Oito exemplos escritos para um piloto, sem revisão independente, são insuficientes
para aprovar implantação. `quality_gate_approved=false` mesmo com todos os
rótulos corretos. Não houve treinamento nem ativação de classificador, cache
experimental ou novo roteamento. A instalação mantém o Qwen3.5 9B principal.

Os testes dirigidos incluem saídas inválidas, aceitação total, recusa total,
filtragem das fontes por conta e cobertura de citações. Aceitação total gera
quatro falsos positivos; saída inválida não vira aceite. Os resultados não
substituem testes de autorização em produção.

Próximo recorte: resistência a instruções dentro dos documentos, evidência
contraditória, contexto incompleto e corpus independente revisado. Medir também
o custo incremental antes de considerar uso em modo sombra no chat real.
