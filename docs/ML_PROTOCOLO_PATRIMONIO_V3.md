# Protocolo preliminar — patrimônio v3

Registrado antes de executar o candidato de patrimônio v3. O objetivo é verificar
o fluxo experimental local e identificar pendências; não é autorização de uso em
produção nem homologação independente. A revisão dos rótulos foi informada pelo
usuário, mas sua independência não foi verificada. Os casos são sintéticos,
pequenos, visíveis na elaboração do método e da avaliação; após esta execução o
conjunto deve ser tratado como observado, sem reutilização como teste cego.

Corpus: `.tmp/ml329/holdout-candidate-patrimonio-v3.json`, SHA-256 canônico
`fd7d3f5fa28cfa1d5020f6c74d64c36ea63c4842dbacff619c8dd1d6eee319b4`.
Condições: fonte `transferencia-antiga` revogada, `etiquetas-alterado` alterada e
`cofre-excluido` excluída antes da busca. Encoder local CPU, quatro threads no
processo experimental, até cinco trechos por subconsulta; sem lote experimental.
O ajuste de threads não altera a configuração do produto.

Critérios exploratórios pré-registrados para a divisão de teste: recuperação de
ao menos 90% das fontes rotuladas entre os primeiros três trechos por subconsulta;
nenhuma resposta a caso negativo, fonte de outra conta entregue ou citação
inválida; cobertura integral das passagens para pelo menos 90% dos casos
respondíveis; conflito explicitamente reconhecido; resposta em até 2.000 ms e
verificação em até 100 ms por caso aplicável. Esses limites são do recorte CLI,
não SLA. Reportar separadamente calibração, denominadores, recusas indevidas,
respostas sem cobertura completa e condições de ciclo de vida. Revisar também
manualmente a suficiência semântica; cópia literal não a comprova.

O resultado será exploratório mesmo que satisfaça os números: a amostra é pequena,
não há comprovação de independência, os critérios globais seguem abertos, e não
se avalia chat real, isolamento físico, concorrência com LLM ou todos os formatos
de conflito. Ações de alteração e exclusão após recuperação são ensaios separados.
Não ajustar o método usando este conjunto e depois chamá-lo de independente.
