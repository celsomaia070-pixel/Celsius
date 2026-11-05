# ML V1–V4 — proteção contra sobrescrita concorrente de recibos (05/11/2026)

## Falha identificada e reproduzida

A rotina local `scripts/document_review_receipt.py::_write_once` verificava previamente `output.exists()`, escrevia e sincronizava um arquivo temporário privado, e o publicava com `os.replace(temporary, output)`. O bloqueio `locked_path` coordenava apenas processos Celsius que o respeitassem. Uma gravação **não cooperante**, surgindo após a verificação de existência e antes de `os.replace`, podia ser substituída sem aviso. Isso contradizia a garantia de **recibo com nome não sobrescrevível**.

Um teste determinístico inseriu um arquivo concorrente imediatamente antes da publicação. **Antes da correção, o teste falhou** porque não ocorreu a recusa esperada, confirmando o risco de sobrescrita entre processos.

## Correção aplicada

A publicação agora usa `os.link(temporary, output)`, após terminar `json.dump`, `flush` e `fsync` no temporário criado no **mesmo diretório** do destino. A criação de um hard link com nome novo é atômica e **falha se o caminho já estiver ocupado**, inclusive por um processo não cooperante. O temporário é removido após o êxito e também em casos de erro. Isso preserva o arquivo já existente; não altera o conteúdo do recibo, seus campos ou a lógica de reconciliação.

A disponibilidade de hard links depende do sistema de arquivos e das permissões. Onde o sistema os recusar, a operação **falha de modo fechado**, sem gerar saída e sem recorrer ao `os.replace` inseguro. O teste real foi executado no computador Windows conectado. A proteção de conta local é aplicada ao arquivo temporário pela rotina de ACL preexistente; não há promessa de assinatura digital ou auditoria criptográfica externa.

O novo mecanismo protege o **nome de saída** contra publicação concorrente; não prova veracidade ou integridade independente dos dados de origem e não impede que outro processo deliberadamente edite um arquivo já publicado. O protocolo ainda requer preservar os originais, hashes e uma revisão externa.

## Testes

- `test_receipt_publication_must_not_replace_noncooperating_competitor`: reproduz a condição de corrida e confirma recusa, preservação byte a byte do arquivo concorrente e limpeza do temporário.
- `test_receipt_output_is_written_atomically_without_overwriting`: publicação normal, leitura JSON e recusa de segunda publicação.
- `test_receipt_publish_failure_fails_closed_and_removes_temp`: se hard link não está disponível, nenhum arquivo parcial fica publicado.
- `test_receipt_serialization_failure_cannot_publish_partial_file`: erro de serialização não deixa uma saída incompleta.

Nenhum conjunto foi congelado ou reexecutado como holdout; nenhum modelo, consulta externa ou produção foi ativado. Sem commit nem push; a avaliação humana independente segue aberta.

## Resultado consolidado

Depois da correção e dos testes de erro, a suíte de recibos totaliza **39/39 verificações aprovadas** dentro da regressão documental de oito módulos, **250/250 testes aprovados**. Os dois novos casos de erro também passaram na execução completa. `ruff format` e `ruff check` aprovaram os dois arquivos Python alterados. Foram observados avisos de depreciação do `pytest-asyncio` no Python 3.14; não houve falha de teste.

O arquivo original existente foi preservado no teste de concorrência e os temporários foram removidos nos testes de recusa. Os totais dos testes de recibo estão contidos nos 250 e **não devem ser somados**.
