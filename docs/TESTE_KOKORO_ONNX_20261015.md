# Kokoro ONNX — avaliação local de 15/10/2026

Teste real concluído no Ryzen 5 5500, 12 processadores lógicos e 31,87 GiB de
RAM detectada. A RX 7600 não foi utilizada: as duas sessões foram explicitamente
criadas com `CPUExecutionProvider`. Não houve mudanças na voz ativa, frontend,
configurações, dependências do `.venv` principal ou serviços do Celsius.

## Ambiente e arquivos

- Ambiente separado: `.tmp/kokoro-onnx/.venv`, Python 3.12.14 já disponível no
  runtime local. `kokoro-onnx==0.6.1` declara Python >=3.10 e <3.14; o ambiente
  principal usa 3.14.4. Nenhuma instalação global foi substituída.
- ONNX Runtime 1.31.0, NumPy 2.5.4, phonemizer 3.4.0, espeakng-loader 0.2.4 e
  psutil 7.2.2. O congelamento completo fica em
  `voices/kokoro/requirements-teste.txt`.
- Modelo `kokoro-v1.0.int8.onnx`: 92.361.271 bytes; estilos de voz
  `voices-v1.0.bin`: 28.214.398 bytes. Ambos vieram do release oficial
  `model-files-v1.0` do kokoro-onnx. URLs, tamanhos e SHA256 locais estão em
  `voices/kokoro/origem-modelos.json`. O release não forneceu um digest para
  comparar; os hashes registrados permitem identificar o que foi testado.
- Download foi uma preparação explícita, separada da inferência. A síntese
  usou arquivos locais, guarda contra conexões/DNS Python e telemetria do
  ONNX Runtime desabilitada. Isso não é uma regra de firewall do Windows.
- Somente os textos fictícios constantes do script foram sintetizados.
  Conversas, documentos, memória, estoque e credenciais não foram consultados.

## Resultados medidos

Cada execução carregou um processo novo, sintetizou duas vezes o mesmo texto
com Dora, Alex e Santa, e produziu três trechos de relatório fictício com Alex.
“Frio” significa primeira inferência do processo, sem garantir cache de disco
frio. As execuções ocorreram sequencialmente e não constituem um estudo
estatístico amplo.

| Medida | 2 threads | 4 threads |
|---|---:|---:|
| Importação de dependências | 382,39 ms | 276,47 ms |
| Carga do modelo + vozes | 1.058,96 ms | 1.070,50 ms |
| Primeira síntese, Dora | 2.679,78 ms | 2.200,59 ms |
| Mediana aquecida da frase de apresentação | 2.596,13 ms | 2.483,23 ms |
| Duração dessa fala | 6,8–7,0 s | 6,8–7,0 s |
| Primeiro trecho do relatório disponível | 1.538,14 ms | 1.562,23 ms |
| Pico RSS do processo | 500,09 MiB | 499,60 MiB |
| Média aritmética da CPU do processo, normalizada pelos 12 lógicos | 15,98% | 31,64% |
| Fator de tempo real observado | 0,357–0,455 | 0,324–0,371 |

Fator menor que 1 significa produzir áudio mais rápido do que sua duração.
O pico RSS foi amostrado a cada 25 ms, e a CPU apresentada é a média aritmética
das medições do processo durante a síntese, não o uso total do computador.
O tempo do primeiro trecho mede a geração de um trecho completo, sem incluir
a espera pelo LLM, carregamento do modelo, reprodução ou transmissão ao celular.
Os WAVs são mono, 24 kHz, PCM de 16 bits; não houve áudio vazio, não finito ou
silencioso nas verificações automáticas.

Neste ensaio, quatro threads reduziram a mediana aquecida cerca de 4,3%, com
quase o dobro de CPU. A recomendação inicial é **duas threads**, modelo mantido
carregado e reprodução por trechos. Não foi medida a concorrência com o LLM.

## Escutar as vozes

As amostras estão em `voices/kokoro/avaliacao-20261015-2threads-real/`:

- `pf_dora_2.wav`: Dora, feminina.
- `pm_alex_2.wav`: Alex, masculina.
- `pm_santa_2.wav`: Santa, masculina.
- `relatorio_pm_alex.wav`: os três trechos do exemplo fictício concatenados.
- `medicoes.json`: todas as medidas dessa execução.

A outra execução está em `avaliacao-20261015-4threads-real/`. Esses artefatos e
os modelos ficam em `voices/`, que já é ignorado pelo Git. Há também um primeiro
registro de falha em `avaliacao-20261015-2threads/`: o isolamento restrito
impediu a cópia temporária da DLL do fonetizador. As duas execuções acima foram
concluídas fora dessa restrição, sem remover o controle de rede do script.

## Reproduzir

Use uma nova pasta de saída para não sobrescrever medições anteriores:

```powershell
.\.tmp\kokoro-onnx\.venv\Scripts\python.exe scripts/benchmark_kokoro_onnx.py --run --model voices/kokoro/kokoro-v1.0.int8.onnx --voices voices/kokoro/voices-v1.0.bin --output voices/kokoro/nova-avaliacao --threads 2 --repeats 2
```

Sem `--run`, o comando recusa carregar o modelo. O teste não baixa arquivos,
aceita somente caminhos sob `voices/kokoro` validados pelo helper do projeto e
preserva saídas anteriores. O JSON usa a persistência atômica do Celsius.
Testes automatizados de proteção estão em `tests/test_benchmark_kokoro_onnx.py`;
eles não são medições de qualidade ou de desempenho do modelo.

## Próximo passo de integração

A qualidade da pronúncia ainda depende da escuta do usuário. Para experimentar
no chat, a alternativa compatível com o Python atual é um processo local
persistente em Python 3.12, com fila limitada, áudio WAV corretamente
identificado e cancelamento por trechos. Isso evita recarregar o modelo a cada
frase. Essa integração e o impacto durante a geração do LLM ainda não foram
implementados nem validados neste ensaio.

Fontes: [implementação ONNX](https://github.com/thewh1teagle/kokoro-onnx),
[release dos modelos](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0),
[vozes brasileiras](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md).
