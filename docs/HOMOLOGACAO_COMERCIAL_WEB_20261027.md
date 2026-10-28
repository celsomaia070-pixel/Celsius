# Homologação comercial Celsius Web — 27/10/2026

**Resultado desta rodada: liberação comercial NÃO APROVADA.** A execução funcional local passou; segurança de dependências, orçamento de cancelamento e aceites operacionais ainda impedem a liberação. O pedido de homologação autorizou executar a avaliação e as correções, não altera o resultado medido.

## Escopo e configuração

Produto web local para uma empresa, Windows/Python 3.14.4/Chrome real headless. Dados inteiramente fictícios. Qwen3.5 9B Q4_K_M instalado, contexto 8.192, backend Vulkan AMD RX 7600. Sem publicação, exposição externa, migração da instalação, alteração de modelos ou atualização da `.venv` em uso. A sobreposição de dependências é outro ambiente em `.tmp/` e não prova instalação limpa.

## Evidências atuais

| Critério | Resultado | Limite |
|---|---|---|
| Regressão geral final | 4.629 passaram; 6 ignorados; 4.635 selecionados; zero falhas/erros; 79,24% cobertura | Oito processos novos; 59 casos slow/integration desmarcados; incidente Qt em processo único não resolvido |
| Código | Ruff/format aprovados em 615 arquivos; Mypy aprovado em 185 arquivos; 129 JavaScript passaram | Resultados locais; não substituem CI nas versões suportadas |
| Estoque pela web | 16/16 verificações Chrome; cadastro, saída, histórico, reload e logout | Dados descartáveis; sem integração financeira externa |
| Modelo e negócio reais | 5/5 casos curtos; saldo 120 + 20 − 7 = 133 confirmado no navegador e no chat | Não homologa grandes acervos ou bases externas |
| GGUF/PDF curto | Primeira resposta 14.804s; PDF 16.844s, fatos conferidos | Tempos ponta a ponta do ensaio, incluindo polling; amostra pequena, sem SLA |
| Conclusão documental | 18/18 desktop e 19/19 viewport 390×844 com Qwen3 Embedding real | Recurso experimental desligado por padrão; não é celular físico homologado |
| Integridade e recuperação | Fonte, índice e catálogo preservados; nenhuma nova chamada de modelo/job na regularização; repetição idempotente | Recorte de falha após catálogo; não é transação única de todos os arquivos |
| Backup/restauração | Ensaio SQLite serial de 1.000 registros por módulo aprovado | Componente descartável; não é restauração da instalação inteira |
| Cancelamento real | Terminal cancelled, mas 10.233s após solicitação | REPROVADO para a meta proposta de 2s nesta preparação fria; não apenas medir HTTP 200 |
| Dependências instaladas | 19 pacotes afetados; 161 ocorrências; 145 pares pacote/ID distintos | REPROVADO; avisos repetidos não são vulnerabilidades distintas |
| Candidata de dependências | 118 testes e 16 verificações Chrome passaram; pip check aprovado; restam diskcache e js2py | Correções em ambiente isolado; não aplicadas à instalação; ainda sem aceite de segurança |
| Lock da distribuição atual | 6 pacotes afetados em 147 entradas | js2py não integra este lock; não confundir todos os pacotes de desenvolvimento com runtime distribuído |
| Novos manifestos/lock candidatos | Gerados e sincronizados em cópia isolada; auditoria reduzida a diskcache | Pillow 13 exige Python ≥3.11; suporte declarado 3.10 precisa ser conciliado antes de aplicação. Patch não homologado como pacote completo |
| Código estático | Nenhum HIGH; dois MEDIUM SQL revisados com hashes e parâmetros; 81 LOW registrados | Não se afirma auditoria completa de todos os LOW ou ausência universal de vulnerabilidades |

## Alterações incorporadas

W19.5 expõe GET/POST `/api/v1/documents/{id}/completion` e o controle “Revisar conclusão” somente no serviço opt-in. Exige conta proprietária, write atual, corpo estrito, confirmação verdadeira e checkpoint completo (origem, duas posses, revisão e digest do índice). POST 200 confirma conclusão; não comunica job aceito. Revisão cancelada, resposta ambígua e troca de sessão não geram afirmação de sucesso. O fluxo compartilha o bloqueio de revisão e é invalidado no logout.

Correções de apoio: callbacks de ensaios prendem as variáveis da iteração e formatos/imports foram alinhados ao Ruff. Durante esse ajuste removi equivocadamente uma variável do escritor do ensaio ML.3.23; ela foi restaurada. Os sete testes dirigidos de concorrência passaram. O teste de memória agora cria fato pessoal pelo serviço atual; um controle adicional comprova que JSON legado sem dono não serve como evidência da conta. 66 testes de memória/avaliação de homologação passaram. Contagens dirigidas se sobrepõem à suíte geral e não devem ser somadas.

A rodada inicial geral teve quatro falhas: duas da fixture de memória antiga e duas do erro do script de ensaio. Foi preservada em `general_regression/`. A rodada final em `general_regression_final/` executou os oito grupos novamente, sem reaproveitamento.

## Bloqueios e continuidade

1. Empacotar runtime comercial mínimo e resolver os avisos remanescentes. js2py aparece via pipwin no ambiente herdado e **não integra o lock da distribuição**; diskcache é transitivo de llama-cpp-python e permanece na candidata. O catálogo consultado não oferece versão corrigida para esses avisos. Ausência de uso direto não foi tratada como dispensa automática de segurança.
2. Validar atualização das famílias de dependências, instalação limpa, manifestos/lock, atualização e reversão, preservando revogações e dados. **Pillow 13 exige Python ≥3.11, enquanto o projeto declara ≥3.10.** A candidata exige um perfil comercial e uma matriz de suporte coerentes antes de aplicação; não foi alterado o contrato da árvore em uso. O overlay foi ensaiado com o código, mas o lock recém-resolvido ainda não é um pacote aprovado.
3. Tratar orçamento de preparação fria/cancelamento sem abandonar threads/modelos nativos e sem reduzir silenciosamente a qualidade de recuperação. A medição atual não aprova a meta de 2s.
4. Concluir capacidade operacional em grandes acervos, CI da árvore completa, restauração integral e roteiro operacional já previsto no piloto. Multiempresa universal, microfone/celular físicos e publicação externa exigem seus próprios aceites.

Próxima etapa executável do plano: runtime web mínimo e revisão das duas dependências sem correção; depois orçamento de inicialização/cancelamento e instalação/recuperação do pacote. Cache/classificador e pipeline experimental não foram ativados nesta rodada.

## Reproduzir e revisar

O avaliador `scripts/evaluate_web_homologation.py` emite **exit 2** enquanto houver critério ausente ou reprovado. Não transforma uma demonstração aprovada em liberação comercial. Evidências ausentes, resultado parcial de auditoria e estado desconhecido são cobertos por testes negativos.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_web_homologation.py --evidence-dir output/homologacao_web_20261027 --output output/homologacao_web_20261027/verdict_nova_revisao.json
.\.venv\Scripts\python.exe scripts/benchmark_web_document_completion.py --run --real-encoder --mobile --output-dir output/nova_pasta_de_ensaio
.\.venv\Scripts\python.exe -m pytest tests/test_web_document_completion.py tests/test_web_homologation.py -q
```

Relatórios locais: `output/homologacao_web_20261027/verdict_final.json`, `general_regression_final/results.json`, `business_real.json`, `security_overlay_final/audit_after_pip.json`, `bandit_reviews.json`. Snapshots e patches W19.5/HOMOL.1 preservam alterações anteriores; não usar reset/clean/restauração integral. Não houve commit. Reversão apenas dos incrementos, em ordem inversa quando compartilharem contexto; verificar `patch_checks.json` antes de aplicar qualquer patch. Os dados e evidências de laboratório não integram uma distribuição comercial.
