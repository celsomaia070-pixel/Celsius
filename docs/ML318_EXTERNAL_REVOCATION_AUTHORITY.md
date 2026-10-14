# Celsius — ML.3.18: autoridade de revogação fora dos backups restauráveis

Data: 14/10/2026. Branch: agent/consolida-web-seguranca.
Status: validação sintética do MODO PROTEGIDO. Cache acelerado NÃO ativado.

## Problema reproduzido em ML.3.17

O único tombstone estava em data_dir/documents/rag_source_ledger.sqlite3.
Restaurar o banco anterior à revogação apagava o tombstone e fazia
o documento revogado aparecer de novo. Invalidar uma matriz em RAM
não resolvia o retrocesso da autoridade de origem.

## Implementação nesta etapa

core/rag_revocation_authority.py adiciona RevocationAuthority com
SQLite externo ao conjunto padrão de backups do RAG.
O operador provisiona o banco explicitamente. A interface é monotônica:
só grava revogações, sem função de desrevogação ou deleção.
Cada registro é uma combinação de hashes SHA-256 de owner e record_id;
hashes aqui ocultam identificadores, NÃO são assinaturas digitais.

core/rag_source_provenance.py consulta essa autoridade externa,
se configurada, ao validar origem, passagem, dono e reindexação.
No revoke, o tombstone externo é persistido PRIMEIRO,
por BEGIN IMMEDIATE + synchronous FULL, antes de mutar o
ledger restaurável. Uma falha entre as operações mantém a
revogação no armazenamento externo.

Para evitar downgrade acidental: se um caminho externo foi configurado
e a autoridade estiver ausente, inválida ou inacessível,
operações protegidas falham fechadas; não criam uma nova autoridade.
A pasta precisa estar fora de data_dir e não pode ser symlink.
As conexões SQLite são fechadas explicitamente no Windows.

## Regras de implantação

Proteção EXPLICITAMENTE opt-in. Nenhuma pasta externa é criada
automaticamente na instalação atual e os dados reais não são tocados.

1. Escolher pasta sob administração e ACLs rígidas,
   FORA da árvore de backups e restaurações do Celsius,
   preferencialmente em um volume ou serviço separado.
2. Criar manualmente a pasta.
3. Provisionar administrativamente uma única vez:
   RevocationAuthority.provision(Path(EXTERNAL_DIR), data_dir=DATA_DIR)
4. Configurar CELSIUS_RAG_REVOCATION_AUTHORITY_DIR para a pasta
   aprovada e reiniciar TODOS os processos Celsius que acessam
   fontes RAG, para que usem a MESMA autoridade.
5. Fazer inventário de tombstones históricos antes do rollout.
   A etapa NÃO migra donos nem tombstones antigos automaticamente.
6. Ensaiar backups, separação física, revogações entre processos
   e recuperação de indisponibilidade antes de habilitar em clientes.

Sem a variável de ambiente, o comportamento legado permanece.
Assim, a instalação padrão AINDA não protege contra a restauração
de um ledger antigo; não afirmar o contrário.

## Provas de laboratório (apenas documentos fictícios)

Script: scripts/benchmark_ml318_external_revocations.py
Relatório: .tmp/ml318/pilot-fixed-20261014.json
Testes: tests/test_ml318_revocation_authority.py

- Após uma revogação, restaurar AMBOS os bancos (vetores e ledger)
  com cópias antigas não liberou o trecho quando a autoridade externa
  permaneceu íntegra. A validação de origem e reindexação recusaram
  o ID antigo.
- Revogação feita em subprocesso persistiu após restaurar o banco
  anterior no processo principal.
- Simulação de queda após gravar tombstone externo e antes de mutar
  ledger local: a autoridade conservou a revogação.
- Simulação de falha da autoridade: o sistema não confirma uma
  revogação que não foi gravada.
- Remover/ocultar a autoridade configurada impede acesso às
  fontes gerenciadas; não aprovisiona banco vazio de novo.
- Revogação idempotente com threads concorrentes e separação
  de registro de mesmo ID para donos diferentes foram testadas.
- Um teste de limite demonstra que, se o PRÓPRIO armazenamento
  externo for restaurado de backup antigo, o tombstone pode sumir.

## Limitações importantes

Este é um controle separado da coleção RESTAURÁVEL do RAG,
não um armazenamento imutável inviolável. NÃO resiste a um
administrador que restaure simultaneamente o registro externo,
corrupção/falha catastrófica do próprio dispositivo externo,
arquivos protegidos por ACL insuficiente, ou backups de volume
que incluam essa pasta. Uma garantia superior demanda autoridade
remota, armazenamento WORM, assinatura/âncora monotônica
independente e procedimentos auditados de recuperação.

A proteção aplica-se às fontes de proveniência managed que
consultam SourceLedger. Vetores legados sem proveniência,
outras formas de documentos e módulos independentes não ficam
automaticamente cobertos. O cache ainda NÃO foi integrado ao
RAGService de produção. Nenhuma feature flag de cache foi ativada.
Não houve downloads de modelos, push ou alteração de dados reais.

## Próximo gate sugerido

ML.3.19: preflight operacional do armazenamento externo,
inventário de revogações anteriores, simulação de restauração do
conjunto completo e então integração experimental do cache
com feature flag DESLIGADA por padrão, fallback para busca
tradicional, métricas de observabilidade e rollback seguro.
A homologação empresarial multiusuário continua pendente.

## Reproduzir

cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe -m pytest tests/test_ml318_revocation_authority.py -q --disable-warnings
.\.venv\Scripts\python.exe scripts/benchmark_ml318_external_revocations.py --run --output .tmp/ml318/outro-relatorio.json

O runner é inerte sem --run, recusa sobrescrever relatórios JSON
e limita processos auxiliares à pasta ignorada .tmp/ml318.
