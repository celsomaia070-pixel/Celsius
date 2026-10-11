# E4.4d.2 — proposta de política v2 e simulação operacional

**Situação:** mecanismo de simulação pronto para avaliação. **Execução de
descarte, expurgo, movimentação e deduplicação física NÃO autorizadas.**
**Data:** 11/10/2026. **Política executada na instalação:** v1,
`preserve_all`, sem prazo de expiração e sem exclusão.

## O que está implementado

O administrador pode estudar um prazo **hipotético** de 1 a 36.500
dias. Nenhum prazo tem valor padrão, e informar um número não modifica
a política v1. O motor `core.quote_retention_simulation` avalia
um lote paginado do inventário E4.4d.1 e classifica:

- `review_retention`: revisão antiga ou proposta excluída que, pelo
  carimbo de tempo do manifesto, alcançou o prazo hipotético.
- `review_duplicate`: duplicata íntegra, suficientemente antiga e
  **explicitamente incluída** pelo solicitante; a referência original
  precisa continuar preservada.
- `manual_investigation`: arquivo adulterado, ilegível, ausente,
  manifesto inválido, link inseguro, snapshot divergente,
  versão de política desconhecida ou falta de data comprovável.
- `hold`: documento vigente, recente ou com data futura suspeita.

Não existe estado de **"apto para apagar"**. A data do manifesto
é informativa e não é prova legal de prazo vencido. Cópias externas
ao repositório de exportações não são abrangidas.

A saída expõe `mode=simulation_only`,
`execution_enabled=false`, `can_apply=false`,
`destructive_actions=[]` e as condições ainda pendentes.
`preview_sha256` é apenas um identificador do recorte e da
consulta, **não é assinatura/autorização para executar**.
`truncated=true` (inclusive com outra página disponível) sinaliza
inventário não integral: contagens representam só o lote auditado.

## Interfaces e controle de acesso

- Web: botão **Simular retenção** somente visível ao administrador
  do módulo Orçamentos; modal com prazo explicitamente informado,
  revisão de duplicatas opcional, resultados e paginação, avisos
  persistentes, carregamento não bloqueante e AbortController
  (31 segundos de limite). Fechar/trocar de módulo cancela a
  consulta do navegador e impede resultados de outra sessão.
  Os resultados são escritos com `textContent`.
  Larguras testadas: 1366, 390 e 320 pixels; em 320 pixels
  a janela rola verticalmente.
- Desktop PySide6: botão **Simular retenção** visível somente
  ao administrador. `RetentionPreviewDialog` solicita prazo,
  executa o inventário em worker com cópia do contexto de
  autorização e apresenta estados em `QTextEdit` rolável.
  O loop Qt não é bloqueado pela varredura. Larguras inspecionadas:
  620 e 320 pixels, além do editor de orçamentos a 930 pixels.
- API: `POST /api/v1/quotes/exports/retention/preview`, protegida
  por autenticação, `quotes:read` e papel administrativo, com
  JSON estrito (`extra=forbid`), prazo `1..36500`, limite de
  lote `1..100` e offset `0..10000`.
- **Sem** rota `apply`, `purge`, `delete` ou tarefa agendada.
  `GET` e `DELETE` da rota de simulação são recusados.

## Evidências e limitações

Os testes comparam hashes antes/depois de um inventário sobre
PDF e manifesto **fictícios**. Exercício separado com arquivos
sintéticos testa a restauração de uma cópia temporária, com
SHA-256 preservado. Isso **não é um backup validado da
instalação real** e não deve ser apresentado como tal.

A simulação reusa o inventário E4.4d.1. Um lote pode resultar
incompleto por limites de pastas, arquivos, páginas ou verificação
de conteúdo. Análise de arquivos muito grandes pode levar tempo;
o cancelamento do navegador não interrompe à força a leitura de
disco do servidor. Não usar o mecanismo como SLA de varredura
integral ou prova legal de eliminação.

## O que continua bloqueando uma política v2 executável

1. Definir prazo de guarda por tipo de documento e região, e
   obter aprovação jurídico-contratual do controlador dos dados.
2. Mapear exigências legais, contratos, litígios, retenção
   obrigatória e usuários titulares.
3. Gerar **backup real íntegro e isolado**, testar recuperação,
   registrar hashes e RTO/RPO.
4. Projetar e homologar quarentena reversível sob lock
   transacional, com dupla aprovação, trilha imutável e
   política de reversão; impedir corrida com novas exportações.
5. Provar operação e restauração com usuários autorizados no
   Windows físico e revisar requisitos de segurança e LGPD.
6. Aprovar explicitamente a versão de política e ativação,
   por ambiente, antes de qualquer eliminação.

Até que todos esses itens tenham aceite, **o produto permanece
na política v1, preserve_all**. O checkpoint E4.4d.2
fecha somente o mecanismo de simulação e controles contra descarte
sem autorização; a política executável requer uma futura entrega
com aceite próprio.

## Controles adicionais de revisão

O `preview_sha256` usa a data UTC (sem segundos/minutos) e as
classificações do lote, para que uma consulta repetida no mesmo dia,
sem mudança material, gere a mesma impressão digital. Alterações de
arquivo, parâmetros ou estado classificatório mudam o digest.
Ele não confere permissão para executar nem garante integridade
jurídica. O campo `as_of` conserva o instante completo de execução.

O campo numérico Qt usa `QIntValidator` e limite de cinco
caracteres; colar milhares de dígitos não pode acionar conversão de
inteiro gigante no manipulador de eventos. O servidor rejeita
campos não declarados, incluindo `execute: true`.

## Revisão de segurança do contrato antes do aceite

O contrato HTTP foi endurecido para **tipos estritos**:
`min_age_days`, `limit` e `offset` exigem inteiros reais;
`include_duplicate_review` exige booleano real.
Valores como `true` no prazo, `"90"`, `limit: true`,
`offset: 1.5` ou `"true"` para duplicatas geram **422**,
sem consultar/alterar documentos. Essa correção eliminou a coerção
automática perigosa de `true` para 1 na API.

Qualquer estado futuro desconhecido vindo do inventário recebe
`manual_investigation`, jamais `hold` com aparência de prova
de integridade ou elegibilidade. O fingerprint da prévia também
abrange os metadados completos do lote; mudar um timestamp
dentro do mesmo dia — sem alterar `age_days`/decisão — muda
`preview_sha256`. Esse hash continua **não sendo autorização**.

## Evidência final de automação

A implementação **somente de simulação** obteve 3.134 testes
Python aprovados na suíte geral, 3 pulados, 10 excluídos,
zero falhas e cobertura 76,61%, além de 33 testes JavaScript
aprovados. Chrome/Chromium e Qt foram inspecionados em
larguras compactas; o worker Qt continua responsivo.
Ressalva: o aceite físico, requisitos de acessibilidade
do ambiente real e a autorização jurídico-contratual do
descarte **não estão cobertos** por esses testes.
