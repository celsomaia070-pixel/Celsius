# E5.1 — contrato de evidências locais de documentos

Data: 11/10/2026. Escopo: extração rotulada a partir de arquivos autorizados,
sem acesso a recursos externos e sem troca de modelo.

## Problema tratado

O preenchimento de formulários a partir de DOCX já preservava trechos e
localizações do Word, mas a extração de PDF não retornava a página do fato.
Isso impedia rastrear o dado `Nome: Maria` até a página que o continha.
Nenhuma resposta deve alegar fonte ou página que não foi efetivamente lida.

## Contrato incremental de E5.1

`core.document_intake.extract_source_values` mantém os campos antigos
`source`, `values`, `conflicts`, `field_count` e `evidence`; acrescenta:

- `sha256`: hash dos bytes efetivamente validados;
- `modified_at`: instante UTC da última modificação no momento da leitura;
- `extraction_status`: `labelled_values_found` ou `no_labelled_values`.

Todo item `evidence` de DOCX, PDF e texto recebe `source_sha256`
e `source_modified_at`, além de `source`, `key`, `label`, `value`
e `location`. A leitura de PDF registra `page` **1-based** e uma
localização `page:N/line:M`; M é a linha do texto extraído pelo
parser, **não** um número de linha visual certificado da página.
Documentos TXT/MD/CSV/JSON usam `line:N`; Word mantém posições de
parágrafos/tabelas que o extrator já informava.
O pipeline rejeita a extração quando SHA-256 da fonte muda entre
a leitura validada e o fim do parsing. A fase de escrita repete
a verificação do hash de template e fontes antes de salvar uma
nova cópia. Nenhum arquivo de origem ou modelo é alterado.

`core.document_pipeline.plan_fill_from_sources` inclui os novos
metadados no `sources[]` e vincula evidência física a cada
`mapping[]` aceito. Conflitos entre páginas e entre documentos
não autorizam adotar um valor arbitrário; o campo permanece aberto
para confirmação. Se o PDF não contiver valores rotulados,
a ausência é explícita em `extraction_status` e `still_open`.

## Ensaios e limitações

Regressão dirigida usa documentos **100% sintéticos**, incluindo
10 pares pergunta/resposta distribuídos em duas páginas de PDF,
um modelo Word preenchido por fatos em PDF, valores incompatíveis em
páginas diferentes, PDF sem texto, alteração concorrente do arquivo
e texto com referências de linhas. Não há inferência do modelo,
consulta de documentos pessoais nem teste em biblioteca real.

**Não comprova** geração autônoma de dez questões por LLM nem
extração de conteúdo de PDFs digitalizados por imagem. Não há OCR novo.
Planilhas XLSX continuam usando o contrato de valores anterior sem
localização física por célula; este aprimoramento fica para E5.2.
Assembleia de estado de conversa, memória corrigível, ranking e
validação semântica do conteúdo também ficam fora de E5.1.
Acessos do usuário e comando `acesse documentos` continuam exigidos
nos chamadores da ferramenta; metadados de evidência por si só
não concedem acesso à biblioteca.

## Próxima etapa técnica

E5.2: localização por célula XLSX, estado de conversa sem
herdar grants, e avaliação real dos dez pedidos de fundamentação
em PDF correto, separando caso sem OCR, evidência ausente e
falha de leitura. Os aceites físicos E1/E2/E4 continuam pendentes.

## E5.2 — complemento XLSX por célula

`core.document_intake._from_xlsx` conserva leitura `data_only=True`,
`read_only=True` e fechamento de arquivo. Agora associa cada par
rótulo/valor a `sheet:NOME/cell:COORDENADA`, também com SHA-256 e UTC
da fonte no contrato comum de evidências.

- Duas colunas: pares rótulo/valor, sem inventar dados da linha de
  cabeçalho `Campo | Valor`; as coordenadas apontam a célula do valor.
- Três ou mais colunas: primeira linha não vazia é cabeçalho,
  demais linhas são registros. Valores diferentes para a mesma chave
  são **conflito explícito**, não um registro composto arbitrariamente.
- Uma única linha de cabeçalho sem registros não gera valor fictício.
- Fórmulas não são calculadas/execu­tadas pela extração:
  a planilha é aberta `data_only=True` e apenas valores em cache
  entram como evidência. Não gerar resposta para fórmula sem cache.
- O limite preventivo é 50.000 linhas ou 256 colunas por aba,
  gerando mensagem para selecionar recorte menor. A leitura não
  carrega antecipadamente todas as linhas em memória.

Foi corrigido também o limiar de desempate de
`core.document_mapping.match_values_to_fields`: os scores
já arredondados a 3 decimais agora comparam a diferença também
arredondada, evitando que a diferença matemática exata de
0,10 entre 1,00 e 0,90 apareça como 0,09999999.
Por exemplo, `Idade` e `Cidade` ficam corretos quando
há fonte rotulada com correspondência exata, preservando
os candidatos descartados no relatório de revisão.

Este recorte **não** transforma o Celsius em analisador financeiro,
não usa fórmulas, não executa macros, não altera células e
não resolve sozinho qual pessoa/linha é a correta quando há
múltiplas entradas. Nesses casos a resposta segue pendente
de desambiguação explícita. Todos os testes usam planilhas
sintéticas e nenhuma planilha real foi aberta.
