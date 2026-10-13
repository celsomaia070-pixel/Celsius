# ML.1.1 — inventário de modelos locais, sem inferência

**Data:** 13/10/2026. **Estado:** primeiro contrato de catálogo e disponibilidade **em laboratório**, não aceite ML.1 completo.

O comando `scripts/inventory_ml11_models.py` é intencionalmente de leitura, só inspeciona arquivos de modelos mapeados no catálogo de produto e registra um JSON **sem caminhos absolutos** em `.tmp`. Sem `--scan-local`, não toca nos modelos. Por padrão, apenas consulta nomes, tamanho de arquivos GGUF regulares dentro das pastas de recursos configuradas, e presença de `config.json` no cache Hugging Face, sem acesso à rede. Modelos não cadastrados não podem aproveitar o fallback genérico `model.gguf`. Links simbólicos para fora das pastas permitidas são recusados. O SHA-256 de arquivo de peso completo requer `--hash-local-gguf` explícito e é lido em blocos, limitado a 16 GiB. Nenhuma ferramenta altera o arquivo inspecionado ou configura o gerenciador de inferência.

## Observações no PC de desenvolvimento

| Categoria | IDs identificados | Interpretação |
| --- | --- | --- |
| GGUF presente | `qwen3-8b-q4km`; `qwen2.5-vl-7b-q4km`; `deepseek-r1-distill-qwen-7b-q4km` | Arquivo existe; **não comprova modelo carregável** |
| Metadados HF em cache | `qwen3-embedding-0.6b` | Só `config.json`; **não comprova pesos completos** |
| Demais modelos | 7 dos 11 IDs catalogados | Não encontrados, sem mapeamento ou não cacheados conforme relatório |

Tamanhos reais observados: Qwen3 8B **5.027.783.488 bytes**, Qwen2.5-VL 7B **4.683.072.032 bytes**, DeepSeek R1 Distill Qwen 7B **4.683.073.248 bytes**. São números de arquivo, não RAM/VRAM consumida.

O catálogo agora fornece um relatório por ID com formato previsto, backend previsto, tarefas e requisitos de RAM/VRAM **estimados**, diferenciados de observações locais. Os campos `license`, `model_revision`, `multilingual_supported`, `gpu_offload_verified`, `measured_inference_cost` permanecem ausentes/não verificados. O indicador histórico `commercial_friendly` do catálogo **não substitui análise da licença da versão concreta** — não autoriza redistribuir modelos em instaladores.

**Testes:** 12 testes novos de segurança, isolamento de cache e hashing explícito, além dos 4 testes existentes do catálogo, **16 aprovados**. Relatório descartável local: `.tmp/enterprise-plan/ML11-model-inventory.json` (não commitado).

## Uso seguro

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe scripts\inventory_ml11_models.py --scan-local
# Apenas se houver necessidade de verificar hashes de arquivos já instalados:
# .\.venv\Scripts\python.exe scripts\inventory_ml11_models.py --scan-local --hash-local-gguf
```

**Próximos gates:** ML.1.1 precisa de licenças e revisões verificadas externamente e documentadas para cada modelo que seria distribuído; hash integral versionado por escolha explícita; benchmark frio/quente separado do relatório de metadados. ML.1.2/ML.1.3 exigem estado de carga/queda/cancelamento e memória medidos sem bloqueio da UI. ML.2 classificador leve permanece inativo até haver golden set representativo. A validação do CI Linux/Windows segue independente.


## ML.1.2 — estado passivo do gerenciador local (13/10/2026)

Foi acrescentado `core/model_availability.py`, **sem gerenciador novo**: `passive_model_status(manager, requested_model_id=...)` consulta apenas uma vez `runtime_info()` do gerenciador existente. Reconhece os estados `unloaded_or_loading`, `identity_unknown`, `different_model_loaded`, `busy`, `cpu_fallback`, `loaded_not_probed` e `state_unavailable`. A ausência de informações, exceções ou estrutura inconsistente é relatada conservadoramente, sem caminho local nem detalhes privados; **não infere GPU ativa**, nem chama `start`, `is_healthy`, a rede, a UI ou modelos reais.

O estado `unloaded_or_loading` corresponde agora à ausência de uma informação de carga ativa; a extensão ML.1.3 acrescentou `loading=True` somente enquanto o construtor de modelo está em execução e `failed_to_load` quando o último carregamento falhou sem modelo residente. O estado `loaded_not_probed` indica uma instância residente, **não** um teste de geração bem-sucedido. O helper continua sem ativação automática na UI.

O contrato é exercitado em `tests/test_ml12_model_availability.py`, inclusive sobre exceções, fallback CPU, concorrência/busy, ausência de identidade e proteção contra chamadas de inicialização. ML.1.2/1.3 continuam **parciais**: ainda faltam prova de fallback real GGUF e avaliação de RAM/VRAM, recuperação e cancelamento com os contextos representativos. Não há treinamento de classificadores ML.2.


## ML.1.3 — cancelamento cooperativo e recuperação da carga GGUF (13/10/2026)

A classe **existente** `LlamaManager` foi estendida sem criar serviço/modelo
residente adicional:

- `runtime_info()` expõe `loading` apenas durante a seção crítica de carga
  e `last_load_error_type` como **nome da classe**, nunca caminho, mensagem,
  prompt ou traceback. `passive_model_status` distingue `loading`,
  `failed_to_load` e `different_model_loaded`, sem acessar a UI.
- Um cancelamento após o construtor nativo libera, sob o lock já adquirido,
  **apenas a instância nova**. Se a tentativa reutilizou uma instância já
  carregada, ela não é descartada. Uma falha após a alocação mas antes da
  confirmação também descarta o contexto incompleto.
- Cancelar enquanto espera o lock continua interrompendo antes de carregar,
  sem entrar na função de carga. `loading` é limpo no `finally` e o lock
  é liberado em sucesso, exceção, timeout e cancelamento.
- A função `stop()` explícita limpa a marca de erro anterior. Nenhum prompt,
  embedding, banco, serviço ou modelo real foi carregado nesse ensaio.

**Testes:** casos com eventos de thread bloqueando o construtor sintético,
cancelamento durante espera e após alocação, liberação de locks, exceção
de diagnóstico após alocação, preservação de modelo anterior após falha,
deadline expirado, além dos testes de estados passivos, saúde e warmup.
48 testes dirigidos passaram na primeira bateria antes do teste adicional
de falha pós-construtor. A revalidação com esse caso é exigida antes
do commit.

**Limite técnico importante:** nenhuma thread externa pode interromper
seguramente o construtor C/C++ do llama.cpp **no meio da chamada nativa**.
O cancelamento é cooperativo: é observado ao adquirir o lock, antes e
imediatamente após a chamada. Portanto, o tempo durante `Llama(...)`
pode exceder o deadline; não há promessa de interrupção instantânea nem
de que uma troca mal-sucedida restaure um modelo que já foi descarregado
para respeitar os limites de RAM/VRAM. Cargas reais, várias tarefas
concorrentes, medição de memória e UI seguem pendentes.

## Bloqueio externo do GitHub Actions

O run `38432836049` do commit `08a1125` terminou com falha
**antes de iniciar qualquer runner ou etapa**. `gh run view` apresenta
explicitamente para todos os jobs a anotação:

> The job was not started because recent account payments have failed or
> your spending limit needs to be increased.

É uma restrição de **Billing & plans / limite financeiro da conta GitHub**,
não um resultado do pytest, mypy, Bandit ou código. Requer revisão da
conta pelo proprietário. Não é apropriado remover testes ou tentar
simular que o CI verde para contornar cobrança. As verificações locais
precisam ser distinguidas da homologação remota.

**Revalidação final ML.1.3 (13/10/2026):** suíte dirigida de gerenciador GGUF, controle de operação, health-check, downloader, roteamento e disponibilidade com **173/173 testes aprovados**. A verificação de tipagem `mypy --platform linux core/ workers/ ai/` encerrou em **0 erros**; Ruff e Bandit também passaram. O estado `loading` é observado apenas após adquirir o lock; uma chamada que ainda espera por ele não é classificada como `loading`. O cancelamento é cooperativo, observado antes/depois da construção nativa, não durante o código C/C++.
