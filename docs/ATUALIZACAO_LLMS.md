# Atualização dos modelos locais do Celsius

A configuração principal desta atualização é Qwen3.5 9B Q4_K_M. Qwen3.5 4B Q4_K_M é a alternativa leve e Gemma 4 E4B QAT Q4_0 é uma alternativa multimodal. A seleção ocorre na lista de modelos já existente. Um único modelo fica carregado por vez; a escolha do usuário determina o modelo principal de texto e imagens.

## Um cadastro para cada release

`core/llm_releases.json` reúne identificação, capacidades, revisão imutável do repositório, SHA-256 dos pesos e do projetor, adaptador, contexto recomendado e limite de lote. O catálogo, o download e o roteador usam esse mesmo cadastro. Arquivos antigos continuam registrados e seleções existentes são preservadas até uma ativação explícita.

O download usa a revisão fixada e verifica os dois arquivos antes da carga. O projetor é verificado antes de liberar um modelo saudável. O adaptador MTMD usa o template do próprio GGUF, preserva o carregador seguro de imagens e normaliza o histórico de ferramentas. As chamadas nativas de Qwen e Gemma seguem o caminho existente de permissões e confirmação; decodificar uma chamada não autoriza sua execução.

Gemma usa imagem antes do texto, orçamento visual de 1.120 tokens e lote limitado a 512. Seu ajuste visual pertence à instância, sem alterar configurações globais do binding. O limite é aplicado tanto no roteador quanto na carga direta. Contextos nativos são fechados explicitamente antes da substituição; se uma carga falha, o gerenciador tenta restaurar a configuração anterior. Cancelamento não dispara uma recarga adicional.

## Validar antes de ativar

1. Acrescente uma release ao cadastro com arquivos e hashes verificados na revisão escolhida. O carregador rejeita revisões móveis, caminhos inválidos e adaptadores não implementados. Não edite pesos para contornar incompatibilidades.
2. Baixe modelo e projetor pelo seletor de modelos do Celsius, usando os arquivos registrados. Pause o serviço antes da validação em uma GPU com pouca memória.
3. Execute, a partir da pasta do Celsius:

```powershell
.\.venv\Scripts\python.exe scripts\validate_llm_release.py --model qwen3.5-9b-q4km --output .tmp\qwen35-9b-validacao.json
.\.venv\Scripts\python.exe scripts\validate_llm_release.py --model gemma4-e4b-q4_0 --output .tmp\gemma4-validacao.json
.\.venv\Scripts\python.exe scripts\validate_llm_release.py --model qwen3.5-4b-q4km --output .tmp\qwen35-4b-validacao.json
```

O comando contém a inferência em um processo separado, impõe prazo e registra falhas nativas. O teste é local, usa dados fictícios e verifica texto, chamada de ferramenta, histórico e imagem. Não acessa bases da empresa nem executa as ferramentas de demonstração. Não equivale a uma homologação de precisão empresarial.

O processo supervisor só marca `passed` após receber o resultado do processo de
teste e confirmar sua saída normal com `native_exit_code` igual a zero. Recibos
antigos sem esse campo não são aceitos para novas ativações: execute novamente a
validação. Essa mudança não altera uma seleção de modelo já ativa. Use arquivos
de relatório distintos para validações simultâneas.

4. Repita os fluxos do aplicativo com dados de avaliação: PDF, campos ausentes, instruções maliciosas no anexo, uso de ferramentas, troca de modelos, cancelamento e permissões. Confira o conteúdo das respostas, além do estado de conclusão. Modelos podem produzir cálculos ou extrações incorretos mesmo quando a integração está funcionando.
5. Ative somente releases cuja validação terminou com `passed`:

```powershell
.\.venv\Scripts\python.exe scripts\activate_llm_release.py --primary qwen3.5-9b-q4km --additional gemma4-e4b-q4_0 --additional qwen3.5-4b-q4km --report .tmp\qwen35-9b-validacao.json --report .tmp\gemma4-validacao.json --report .tmp\qwen35-4b-validacao.json
```

A ativação confere revisão, hashes, versão do backend, assinatura dos adaptadores e arquivos locais, preserva as outras preferências e cria uma cópia anterior com acesso restrito. Se os adaptadores mudarem, repita a validação. Reinicie o serviço depois. Variáveis de ambiente têm precedência; se fixarem uma seleção conflitante, a ativação é desfeita e informa o motivo.

A verificação de imagem do comando usa um schema JSON para restringir a forma da resposta. Esse recurso valida a integração de saída estruturada; não comprova que o modelo sempre seguirá o mesmo formato sem restrição, nem que toda imagem empresarial será lida corretamente.

## Recuperação e limites

Os pesos antigos são mantidos. Para retornar, pare o serviço e restaure a cópia `data/celsius_settings.before-llm-*.json` produzida pela ativação para `data/celsius_settings.json`, usando persistência atômica, e reinicie. Não publique essas cópias: elas contêm preferências privadas da instalação.

Uma família nova pode exigir outro codec, template ou versão do backend. O cadastro permite adicionar releases das famílias suportadas com menos alterações; não torna toda arquitetura futura automaticamente compatível. Atualizações do backend também devem repetir a validação. O funcionamento offline, a autorização por módulo, as confirmações de escrita e a integridade dos dados continuam obrigatórios.

O encoder Qwen3-Embedding-0.6B e os índices existentes não são migrados por esta atualização. Áudio nativo de Gemma e transcrição por microfone não fazem parte desta integração.
