# ML.3.34 — conflitos e lacunas de fatos estruturados

Implementado em 27/10/2026, integrado ao controlador seletivo experimental de
ML.3.33, **sem ativação no chat**. Não houve inferência real, treinamento,
download, alteração dos modelos escolhidos ou uso de documentos de clientes.

## Contrato e limites

`core/structured_evidence.py` recebe requisitos e associações de fatos de um
parser confiável ou de anotações revisadas. A chave inclui entidade, atributo,
unidade, período e tipo. Unidades e períodos não são convertidos nem inferidos.
Valores numéricos usam Decimal: 10 e 10.00 equivalem; 10 e 20 para a mesma
chave sinalizam conflito. Valores textuais são comparados exatamente.

Cada associação aponta para offsets de passagem e valor, uma revisão e um hash
de texto. O valor é extraído do snapshot atual, não aceito como número fornecido
pelo LLM. Substrings de 100, -10 ou 10,5 não podem ser usadas como se fossem
o valor inteiro 10. Tipos, offsets e tamanho são limitados.

Esse contrato **não extrai fatos de prosa nem entende negação ou sinônimos**.
Uma associação errada entre uma chave e um trecho continua sendo um problema
do parser/revisor. Não aceitar associações do LLM como autoridade. Mesmo quando
todos os requisitos possuem valores consistentes, o estado é `unverified`,
com `semantic_sufficiency_verified=false`. Não há aprovação de resposta.

## Escopo e atualidade

A conta deve coincidir com a identidade autenticada e ter leitura de knowledge.
Isso é conferido pelo módulo, além do callback de autorização; não existe bypass
por papel administrativo. Snapshots de outra conta, inativos, de revisão/hash
diferentes ou com âncoras inválidas são rejeitados.

O resolver deve devolver a fonte atual e autorizada, nunca metadados arbitrários
de uma mensagem. As referências aceitas são revalidadas ao concluir a avaliação
e antes/depois do verificador. Mudança de conteúdo, versão, proprietário ou
revogação bloqueia a entrega por `EvidenceChangedError`. Revogação da permissão
do módulo e de dispositivo também impede a entrega.

## Integração seletiva

`SelectiveVerifier.verify_structured` deriva os sinais de falta/conflito dessas
associações e os encaminha à admissão. Conflitos e requisitos ausentes não
carregam nem chamam modelos. O tempo da avaliação é descontado do orçamento
restante. Consistência, isoladamente, não contorna o perfil desativado/não validado.

Há limite de 64 requisitos, 256 associações e 100 mil caracteres por snapshot.
A avaliação e futuros resolvers de arquivos devem executar em worker. Deadline
continua cooperativo; não se promete interrupção rígida de chamadas nativas.
O resultado não guarda texto ou valores e não autoriza ações.

Cinco controles sintéticos passaram com zero chamadas ao backend: conflito,
requisito incompleto, equivalência sem aprovação, período incorreto e fonte
estrangeira. Recibo: `.tmp/ml334/structured-20261027.json`.

```powershell
.venv\Scripts\python.exe -m scripts.benchmark_ml334_structured_evidence --run --output .tmp/ml334/nova-execucao.json
```

O recorte não fecha contradição semântica, corpus independente, qualidade global
ou homologação empresarial. A conexão com o ledger real está em
[ML.3.35](ML335_MANAGED_SOURCE_BRIDGE.md).
