# ML.3.27 — regressão transversal de negação em ML.2

Correção das regras compartilhadas de intenção em 26/10/2026. A classificação
ignora verbos de efeito diretamente negados por `não`, `não quero que você` ou
`sem`, preservando os demais comandos afirmativos da mensagem. Uma explicação
restrita após a negação pode seguir como pergunta geral; comandos adicionais
mantêm o encaminhamento operacional. Isso não concede nem revoga permissões.

Exemplos corrigidos:

- “Não cadastre nada, só explique o conceito de estoque”: geral.
- “Não quero que você rode código, só descreva a ideia”: geral.
- “Mostra o relatório já salvo, sem editar”: leitura com ferramentas.

Contraprovas incluem “não cadastre, mas atualize”, criação de relatório depois
de uma explicação, ordem afirmativa em outra frase e “não só cadastre”. Esses
pedidos mantêm o encaminhamento de tarefa. Prefixo explícito TAREFA conserva
o contrato anterior. A política de execução efetiva continua obrigatória.

Validação final: **461 testes passaram**, com 10.103 avisos não auditados;
Mypy passou no módulo de produção alterado. CI global permanece aberto.

## Comparação com controle anterior

Mesmo stress sintético de 60 frases, sem treinamento:

| Indicador das regras | Antes | Depois |
| --- | ---: | ---: |
| Acerto | 65% | 70% |
| Macro-F1 | 0,5981 | 0,6480 |
| Encaminhamentos críticos definidos pelo benchmark | 3 | 0 |

Somente os três exemplos acima mudaram de classificação. Esse conjunto foi
usado como regressão, não como teste independente novo. Zero nesses 60 casos
não comprova segurança universal. A cobertura social continua insuficiente.
O classificador treinado de ML.2.3 permanece desativado e seus quatro erros
críticos não são considerados corrigidos por esta mudança das regras.

Na regressão ampliada, uma fixture antiga inseria memória sem proprietário e
esperava recuperá-la. A falha foi reproduzida usando a versão anterior do
classificador. A fixture foi atualizada para o escopo v1, cobrindo leitura da
memória atribuída e ocultação da memória sem proprietário, sem carregar encoder.
Nenhum dado real ou regra de privacidade foi alterado por esse ajuste.

Próximos aceites: corpus independente, mensagens compostas/contextuais, CI nas
versões suportadas e validação dos canais. Negação em linguagem natural não é
um substituto de autorização, confirmação ou validação dos efeitos.
