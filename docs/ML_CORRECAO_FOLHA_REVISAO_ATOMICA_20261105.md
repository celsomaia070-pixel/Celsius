# ML V1–V4 — publicação atômica da folha de revisão (05/11/2026)

## Problema reproduzido

O exportador local `scripts/prepare_document_review.py::prepare` verificava `output.exists()` e, após salvar uma folha HTML em um temporário privado, executava `os.replace(temporary, output)`. O bloqueio de `locked_path` é cooperativo: outro processo pode criar o nome de saída no intervalo entre a verificação de existência e a publicação. Nesse caso, `os.replace` pode sobrescrever a folha ou um arquivo já criado, apesar da promessa de não sobrescrita.

Foi introduzido `tests/test_document_review_sheet_atomicity.py` com corpus totalmente sintético e uma escrita concorrente injetada imediatamente no ponto de publicação. **Antes da correção, o teste falhou** porque o exportador não recusou sobrescrever a saída concorrente; o defeito ficou reproduzido de forma determinística.

## Correção localizada

A publicação da folha HTML passou a usar `os.link(temporary, output)`, mantendo o temporário no mesmo diretório, com gravação e `fsync` concluídos antes da publicação. A criação do nome final exige que ele esteja livre e falha quando outro processo chegou primeiro; o temporário é excluído no final. Não foram alterados o conteúdo renderizado, o modo de rótulos ocultos, o algoritmo do corpus nem a chamada a modelos.

Em diretórios ou sistemas de arquivos que não permitam hard links, a operação falha **sem publicar** e não recorre a uma substituição insegura. A ACL aplicada ao temporário segue a implementação existente. O teste executou no Windows do computador conectado; não foi feito teste de portabilidade em outros sistemas de arquivos.

## Verificações e restrições

- Publicação normal e segunda tentativa com nome ocupado: mantém integralmente a folha e o corpus originais.
- Corrida com outro escritor não cooperante: preserva byte a byte o arquivo concorrente e remove o temporário.
- Hard link não suportado: falha fechada, sem saída parcial nem arquivo temporário.
- `tests/test_document_review_sheet_atomicity.py` + `tests/test_rag_corpus.py`: **44/44 aprovados**.
- Ruff de formatação e lint aprovados nos dois arquivos alterados. Alertas de depreciação do `pytest-asyncio` no Python 3.14 não representam falha funcional.

A opção `--blind-labels` continua necessária ao usar o **exportador avulso** para revisão cega. O gerador de pacote versionado `scripts/prepare_document_review_bundle.py` já solicita explicitamente `blind_labels=True`. **Não encaminhar a folha sem a opção cega a revisor independente**.

Este incremento não cria autor/revisor, não garante novidade semântica, não congela teste, não executa LLM/encoder e não habilita a aplicação. Gate humano V1–V4 permanece bloqueado. Mudanças locais, sem commit, push ou alteração de produção.

## Fechamento de regressão

A regressão conjunta do fluxo documental, segurança de fontes, revisão, pacotes e recibos passou **253/253 testes**, incluindo os três casos novos desta correção. Os 44 testes dirigidos estão contidos nessa regressão e não devem ser somados. O ambiente exibiu avisos de depreciação do `pytest-asyncio` no Python 3.14, sem falhas funcionais.
