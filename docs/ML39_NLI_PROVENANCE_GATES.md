# Celsius — ML.3.9: NLI offline e isolamento/proveniência do RAG

**Data:** 13/10/2026. **Estado:** auditoria de acesso reproduzida com
RAG real e dados sintéticos; NLI real **bloqueado** por falta de modelo.
**Implantação em produção não autorizada.**

## Conclusão executiva: impedimento de segurança

**CRÍTICO para multiusuário com índice compartilhado.** O serviço
RAGService.search_context foi chamado com o *Principal* real do
Celsius, decisões reais de módulo e o *LocalVectorCollection* real
(SQLite temporário), sem modelo externo. No mesmo data_dir fictício,
uma conta A indexou trecho identificado como sendo de A; uma conta B
com sua própria autorização para o módulo **knowledge** recuperou
esse trecho. Uma terceira conta sem acesso ao módulo foi corretamente
bloqueada por PermissionError.

Portanto, a proteção de **acesso ao módulo** funciona na condição
testada, mas **não garante acesso apenas a documentos de cada conta**
quando dois usuários compartilham o mesmo armazenamento vetorial.
Esta é uma reprodução funcional sob condição específica, **não uma
alegação de vazamento de arquivos de clientes em produção**.

O trecho sintético incluía metadados owner_id, page, source_sha256
*fictício* e revoked=True. A busca não filtrou o proprietário:
a conta B recebeu a passagem de A. A conta A também recuperou o
trecho que tinha o marcador fictício revoked=True, demonstrando
que **esse marcador artificial não constitui um mecanismo de
revogação de documentos no RAG atual**; não se deve confundir o
marcador com alguma política de revogação já implementada.
O contexto formatado expõe título e índice do trecho, mas não
prova página física ou hash da fonte original. A aplicação tem
outras rotas de proveniência documental, porém isso não significa
que o resultado do RAG seja comprovado dessa forma.

Todos os bytes, identificadores e usuários usados nesta reprodução
são inventados e o banco foi descartável, sob .tmp/ml39. Nenhum
cliente real foi acessado, nenhuma permissão de usuário foi alterada
e não houve consulta a banco de produção.

### Gates obrigatórios para correção

1. **Isolamento por conta e documento:** definir a propriedade de cada
   fonte a partir do contexto confiável da ingestão, não de metadados
   fornecidos pelo LLM ou cliente. Preferir índices físicos separados
   por escopo ou implementar filtragem obrigatória por dono em
   retrieval denso e lexical, antes da fusão e **antes de top-k**;
   fazer também na listagem, indexação, remoção e cache BM25.
2. **Revogação e TOCTOU:** revalidar acesso durante a busca e
   imediatamente antes de formar e entregar a resposta.
   Invalidar vetores/caches quando documento é removido, revogado
   ou a conta perde acesso. Bloquear entradas legadas sem
   proprietário verificável, com estratégia de migração e rollback.
3. **Proveniência física:** persistir nome/ID de fonte confiável,
   página *real*, localização do trecho, revisão e SHA-256 obtido de
   bytes lidos e revalidados, preservando-os até a citação.
   Um nome formatado ou campo page solto não certifica origem.
4. **Regressão multiusuário:** executar duas contas com privilégios
   equivalentes sobre o mesmo armazenamento, autorizações por
   conversa, testes após revogação, pesquisa híbrida/semântica,
   respostas paginadas, warmup e cache; assert de ausência de
   vazamento, sem registrar texto de usuário em relatório.
5. Não ativar NLI, reranking ou resposta automatizada até a
   separação do banco e da trilha de evidência estarem comprovadas.

## Gate de NLI: quatro modelos ausentes

A auditoria testou exclusivamente o cache Hugging Face local, sem
buscar pesos pela internet, para:

- MoritzLaurer/mDeBERTa-v3-base-mnli-xnli;
- joeddav/xlm-roberta-large-xnli;
- facebook/bart-large-mnli;
- cross-encoder/nli-deberta-v3-base.

O cache não possuía config, tokenizer e pesos suficientes para
nenhum desses modelos. **Nenhuma inferência com modelo NLI real
foi executada**, portanto acurácia, recall, falsa aceitação,
latência e RAM de um verificador NLI continuam **não medidos**.
O caminho de medição só é elegível com todos os arquivos locais
e execução explícita de --run --measure-cached.

O contrato experimental, ainda não validado com NLI real,
define carregamento estritamente offline (local_files_only=True,
trust_remote_code=False) e CPU, aceita somente rótulos explícitos
entailment/neutral/contradiction e recusa logits sem tal contrato.
As passagens só chegam ao modelo após a validação **sintética**
de proveniência da ML.3.7/3.8 (não integrada ao RAG do produto).
Revisões com dois fatos opostos podem gerar resultado
"conflict" se as duas classes forem pontuadas acima do limiar;
evidências não autorizadas não entram no prompt de inferência.
Os limiares 0,65 / 0,80 / 0,90 estão pré-fixados **apenas para
benchmark**, sem calibração ou aprovação operacional.

Testes unitários usam preditores simulados para verificar
ordem dos rótulos, matrizes de confusão, bloqueio de pares
não autorizados, deduplicação de pares entre limiares e recusa
de probabilidades inválidas. **Não são prova de precisão NLI**.

## Arquivos e reprodução

- scripts/benchmark_ml39_nli_provenance.py
- tests/test_ml39_nli_provenance.py
- docs/ML39_NLI_PROVENANCE_GATES.md
- .tmp/ml39/real-audit-inventory-20261013.json: relatório principal
- .tmp/ml39/nli-blocked-inventory-20261013.json: tentativa explícita
  corretamente bloqueada (código 2 esperado)

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml39_nli_provenance.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml39_nli_provenance.py --run --output .tmp/ml39/novo-audit.json
    .\.venv\Scripts\python.exe scripts/benchmark_ml39_nli_provenance.py --run --measure-cached --output .tmp/ml39/novo-nli.json

A execução sem --run é inerte. Saída apenas JSON **novo** dentro de
.tmp/ml39; o runner não lê arquivos externos de clientes nem
sobrepõe dados. Os relatórios incluem somente estado, sinalizadores,
indicadores e custos, jamais o texto ou nome da passagem sintética.

## Limites e próximos passos

O teste condiciona duas contas ao **mesmo data_dir** (índice local).
Não verificou topologias que isolem fisicamente dados por instalação,
nem um fluxo de documentos reais/páginas PDF. A auditoria mede o
comportamento da implementação atual sob essa condição e é suficiente
para exigir bloqueio de *rollout multiusuário com índice compartilhado*,
não para presumir que houve exposição efetiva de clientes.

**Próxima prioridade recomendada: ML.3.10 — isolamento multiusuário do
RAG e proveniência verificável.** Tratar primeiro a fronteira de dados,
com estratégia de migração segura e testes reais de não vazamento;
em seguida, retomar a avaliação NLI quando modelo íntegro estiver
disponível e autorizado para avaliação offline. Não modificar
produção nem fazer push nesta etapa ML.3.9.
