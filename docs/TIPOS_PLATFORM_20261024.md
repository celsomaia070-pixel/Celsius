# P0.T2 — regressão de tipos restabelecida

Em 24/10/2026, a base atual apresentava **17 erros de Mypy em cinco arquivos**, posteriores à consolidação anterior. Foram corrigidas as anotações de valores JSON polimórficos, callbacks dos adaptadores nativos, handle do lock e inventário de versões de permissão. A configuração booleana passa por uma variável local para preservar o estreitamento de tipo. O lock Windows usa o teste equivalente `sys.platform == "win32"`, reconhecido pelo verificador, mantendo sua operação com `msvcrt`.

Depois: **Mypy sem erros nos 180 arquivos** e **302 testes direcionados aprovados**, abrangendo modelos, configurações, migração de permissões e exclusividade documental. Ruff e formatação passaram. Não foi executada migração de contas nem alterado modelo, default, permissão ou flag. Os avisos de dependências permanecem fora deste aceite.

[Resultados](../output/platform_types_20261024/P0.T2_results.json) e [patch](../output/platform_types_20261024/P0.T2.patch). Os testes POSIX do lock não foram executados neste Windows. A anotação flexível do adaptador nativo não certifica assinaturas de todas as versões de llama-cpp.

A regressão geral conjunta consolidada em `output/platform_full_20261024_final/results.json` passou: **4.394 aprovados/3 ignorados**, cobertura **78,97%**. A proveniência registra seis grupos reaproveitados com fontes inalteradas e dois repetidos após correção apenas de testes. Não somar os 302 casos direcionados como testes únicos adicionais. A verificação reversa do patch passou sem aplicar a reversão. Preservar as alterações anteriores nesses cinco arquivos.
