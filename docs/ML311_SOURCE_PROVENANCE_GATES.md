# Celsius — ML.3.11: proveniência de arquivo gerenciado, páginas e revogação

**Data de conclusão experimental:** 14/10/2026.
**Branch de trabalho:** `agent/consolida-web-seguranca`.
**Status:** implementação e teste offline com origens sintéticas. Não é homologação de produto multiusuário.

## Objetivo e decisões

Na ML.3.10 os índices RAG foram separados por principal autenticado,
porém o índice continuava incapaz de provar qual arquivo originou cada
trecho ou qual página física correspondia à citação. A ML.3.11 acrescenta
uma cadeia verificável de **arquivos gerenciados pela biblioteca** e
bloqueio persistente da reindexação automática de documentos revogados.

Nenhum arquivo de cliente, banco da instalação ou modelo remoto foi usado
no benchmark. A migração automática de registros antigos continua
deliberadamente desabilitada.

## Implementação

- `core/rag_source_provenance.py`: SQLite `rag_source_ledger.sqlite3`
  separado do banco vetorial. Registro por `(owner_id, record_id)` com
  filename UUID da biblioteca, SHA-256 dos bytes originais, revisão
  incremental quando os bytes mudam e `revoked` permanente.
  `managed_passages` registra hash do chunk, página física (quando há),
  e hash do texto extraído daquela página.
- `core/documents.py`: no recebimento, grava arquivo gerenciado e
  vincula-o à identidade confiável da conta. Registros em nome de outra
  conta, mesmo com mesmo nome de arquivo, não aparecem na listagem nem
  podem ser usados para leitura/exclusão. A consulta de titularidade
  também depende do ledger independente, não só de campo `owner_id`
  no catálogo. Registros anteriores em modo `local` mantêm a
  compatibilidade histórica, mas não são compartilhados com contas
  autenticadas.
- A ingestão confere o SHA-256 do arquivo **antes e depois da extração**.
  Se o arquivo mudar durante processamento, a operação é recusada.
  O comprovante gerado pelo ledger precisa coincidir com o hash da
  extração, impedindo vincular conteúdo de uma revisão à fonte de outra.
- `ai/rag.py`: somente um comprovante criado e validado a partir do
  arquivo armazenado pode registrar metadados `provenance_mode=managed`.
  Passagens gerenciadas são revalidadas no ledger e contra os **bytes
  atuais do arquivo** durante a recuperação e imediatamente antes da
  resposta. O resultado cai fora se arquivo sumiu, mudou, foi revogado,
  passou a pertencer a outro dono ou não corresponde ao chunk registrado.
  Uma indexação de texto arbitrário não pode sobrescrever pelo mesmo
  nome uma fonte gerenciada existente.
- Para PDFs **com texto selecionável**, de até 48 páginas e compatíveis
  com pypdf, os chunks passam a ser gerados por página física; página
  começa em 1. O número só aparece na citação se tiver sido derivado
  dos bytes do PDF e reconhecido como verificado. PDFs grandes,
  escaneados/OCR, criptografados ou falhas de extração usam fallback
  sem alegação de página comprovada.
- `core/rag_isolation.py`: impede forjar os campos reservados de
  proveniência no `metadata` de ferramentas comuns.
- Revogação: `DocumentLibraryService.delete` insere o tombstone no
  ledger antes de remover vetores, arquivo e registro do catálogo.
  Restaurar acidentalmente vetores antigos não torna a fonte
  elegível. Registro revogado também bloqueia reindexação tardia,
  inclusive quando o arquivo original não existe mais.

### Compatibilidade e dados legados

- O índice `data_dir/rag_vectors.sqlite3` anterior permanece intacto
  e exclusivo ao principal legado `local`, como na ML.3.10.
- `SourceLedger.legacy_inventory(path)` é somente diagnóstico: abre
  SQLite com `mode=ro`, conta chunks e sinaliza trechos sem referência.
  Não altera nomes, donos, arquivos, permissões ou conteúdo.
- Não se atribuem automaticamente documentos antigos às novas contas;
  isso depende de prova independente de titularidade, confirmação
  operacional, backup e reingestão explícita, em etapa futura.
- Texto livre indexado fora da biblioteca mantém funcionalidade RAG,
  mas não recebe certificado de origem nem de página.

## Evidências sintéticas

Testes `tests/test_ml311_source_provenance.py` e benchmark
`scripts/benchmark_ml311_provenance.py` verificam:

1. SHA-256 obtido dos **bytes** do arquivo gerenciado;
2. revisão incremental e invalidação de recibos anteriores;
3. duas páginas físicas de PDF criadas em memória com conteúdo distinto;
4. nenhuma página atribuída a PDF sem texto selecionável;
5. recusa de path traversal e symlinks;
6. ocultação de fontes de outra conta mesmo com nomes iguais;
7. recusa após mutação dos bytes do arquivo;
8. tombstone permanente e vetores restaurados inelegíveis;
9. metadados `source_page` / `owner_id` falsificados sem efeito;
10. falha durante extração não deve certificar texto da versão antiga;
11. consulta ao legado com SQLite de **somente leitura**;
12. o benchmark exige `--run`, arquivo JSON **novo** e caminho em `.tmp/ml311`.

Benchmark final esperado em
`.tmp/ml311/managed-origin-fixed-20261014.json` (13/13 após
correção de critério de revogação). Uma consulta com o encoder sintético
pode recuperar **outro** documento válido; o teste de tombstone deve
recusar a fonte revogada específica, e não exigir resposta vazia.

### Comandos

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe -m pytest tests/test_ml311_source_provenance.py -q
.\.venv\Scripts\python.exe -u scripts/benchmark_ml311_provenance.py --run --output .tmp/ml311/novo-audit.json
```

O benchmark somente escreve IDs de checagem, flags, números e tempos.
Não grava texto, nome de cliente ou páginas do corpus em relatório.

## Limitações importantes — NÃO marcar como produção pronta

- Hash simples **não é assinatura criptográfica**: quem pode alterar
  conjuntamente arquivos e bancos do mesmo host tem poder para forjar
  prova; controles de filesystem, backups e chaves externas exigem
  avaliação separada.
- O ledger valida integridade do texto escolhido pelo extractor, mas
  não valida qualidade semântica, OCR nem ausência de alucinações de um
  modelo gerador. Não usar este trabalho como autorização para ligar NLI.
- **Revogação não equivale a apagamento de todos os vestígios**:
  outras cópias, caches de extração, exportações e históricos fora do
  RAG precisam de um fluxo próprio de eliminação.
- A biblioteca legada `local` permanece compatível com registros sem
  comprovação de conta. Contas autenticadas só veem fontes inscritas no
  seu ledger, sem migração automática.
- A validação do arquivo a cada trecho possui custo de I/O/hashing;
  medir latência e escalabilidade com arquivos grandes e índices com
  100 mil chunks antes de liberar.
- O caminho de paginação cobre apenas PDFs curtos com texto extraível,
  não indexação página-a-página de PDF digitalizado, OCR, DOCX e outros
  formatos. Não afirmar página sem o mecanismo específico.

## Próximos gates antes da liberação multiusuário

1. Homologar restauração/migração de fontes legadas com consentimento
   e prova do dono em fluxo administrativo separado.
2. Testar concorrência entre ingestão, atualização, exclusão e
   consulta em mais de um processo, inclusive falhas abruptas.
3. Auditar e centralizar autorizações nas outras rotas de leitura
   de arquivos, histórico e anexos. O ledger cobre biblioteca/RAG.
4. Implementar controle de revogação dos backups/caches derivados e
   medir custos do rehashing.
5. Melhorar suporte real a páginas digitalizadas e OCR com prova de
   localização e precisão mensurada.
6. Só após isso analisar liberação multiusuário e o modelo NLI offline.

**Nenhum push, download de modelo, ativação de ML.2 ou modificação de
base real foram necessários.**
