# Celsius ML Intelligence — ML.5.1 contrato de metadados de exemplos (05/11/2026)

## Entrega independente de revisão humana

A etapa ML.4.3 permanece bloqueada por aceites de qualidade, segurança e execução. Para progredir sem inventar uma revisão, foi preparado o **contrato mínimo de ML.5.1** em `core/ml_training_example_contract.py`, com testes em `tests/test_ml51_training_example_contract.py`. As funções são **puras, em memória e não integradas à captura de dados do chat**: não leem mensagens, arquivos pessoais, estoque, memória ou dados de clientes. Não salvam candidatos, produzem datasets ou treinam modelos.

A função `assess_training_example_metadata` admite **apenas** o conjunto fechado de campos de metadados: identificadores opacos de exemplo, família, origem e escopo; versão da fonte e do classificador; rótulo anterior e rótulo corrigido; referência ao evento de correção e ao resultado declarado verificado; origem `synthetic` ou `consented`; estado e referência do consentimento; sinalização de ausência de conteúdo bruto. Chaves adicionais como `prompt`, `user_message`, `raw_answer`, `email` e `access_token` são recusadas. Identificadores devem ser opacos (32 dígitos hexadecimais), e os rótulos coincidem com as cinco classes existentes da ML.2.

**Atenção:** o validador confere **a estrutura** de referências, não sua autenticidade. Um `consent_receipt_id` preenchido, uma correção relatada ou um `outcome_evidence_id` **não comprovam** que o usuário consentiu, que a correção foi feita por uma pessoa ou que o resultado foi verificado. O retorno mantém `consent_independently_verified=false`, `correction_independently_verified=false`, `outcome_independently_verified=false`, `ready_for_training=false`, `training_permitted=false`. O campo `raw_content_stored=false` é uma exigência estrutural, não prova de ausência de cópias em sistemas externos.

Para `origin=synthetic`, o estado de consentimento precisa ser `not_applicable` e o escopo `synthetic`. Para `origin=consented`, exige escopo `account`, estado declarado `explicit_reported` e ID opaco de recibo; mesmo assim, a aprovação depende de **verificação confiável fora desta API**, ainda não implementada. Não se aceitará dado real para treinamento com base apenas nesses metadados.

## Revogação e modelos derivados

A função `plan_revocation_impact` usa um mapeamento de linhagem **que precisará vir de um manifesto confiável** e lista versões derivadas que requerem quarentena, retreinamento ou rollback verificado quando um exemplo é revogado. Se o ID revogado não existir no manifesto fornecido, `lineage_complete=false` e `requires_manual_lineage_reconciliation=true`; o plano **não pode concluir ausência de impacto**. Nenhum arquivo de modelo é tocado, e a influência em pesos existentes **não é apagada automaticamente**.

A validação também bloqueia fontes, recibos, IDs de exemplos e versões de classificador marcados como revogados ou aposentados. Essas listas só serão confiáveis quando vinculadas à infraestrutura real de revogação e autorização. Não existe ainda operação de deslearning, rollback ou invalidação persistente.

## Próximos gates

1. Integrar verificações autenticadas de origem, evento de correção, consentimento e autorização por conta, sem captar dados reais por padrão.
2. Definir retenção, auditoria, proveniência assinada ou confiável, exclusão e linhagem completa de versões derivadas.
3. Criar e revisar um corpus sintético com separação por família para ML.5.2; não reclassificar conjuntos usados no desenvolvimento como holdout independente.
4. Treinamento ML.5.3 e ativação ML.4.3 dependem dos gates anteriores, avaliação independente, regressão, segurança e rollback exercitado.

Não confundir esta preparação com uma autorização para treinar ou com conformidade automática à LGPD. Nenhum treinamento, inferência, atualização de modelo, captura de dados reais, deploy ou push foi autorizado por esse contrato.

## Evidências de execução

O contrato e o teste de regressão foram executados no Windows conectado com Python 3.14: **38/38 testes novos aprovados**. A regressão conjunta de dez suítes de ML.2–ML.5, recuperação, política e acesso terminou em **366/366 testes aprovados** (os 38 estão incluídos nos 366, não são somáveis). Ruff de lint/formatação aprovado. O `pytest-asyncio` emitiu avisos de depreciação no Python 3.14, sem falha. Dois cenários de revogação reprovaram antes do ajuste: ausência de conciliação para ID desconhecido no manifesto e ausência do parâmetro para invalidar o próprio ID de exemplo; ambos foram corrigidos e passaram.

**Estado de aprovação:** contrato offline de ML.5.1 **parcial**, não pronto para ingestão ou treinamento. A validação de referências é apenas sintática, e o plano de impacto não executa quarentena, rollback nem treinamento. Nenhum uso de dados reais ou consentimento foi simulado como aprovado.
