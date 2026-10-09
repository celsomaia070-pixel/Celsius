# Acesso aos dados do Celsius

O Celsius consulta módulos privados somente quando você escreve ou fala
**acesse**, seguido da fonte e da ação, na mesma mensagem. Não há botão ou
seletor de acesso. A liberação vale **somente para aquele pedido**, na web,
na janela Windows, no celular e no WhatsApp:

- `acesse ESTOQUE e gere um relatório de estoque em PDF`
- `acesse ESTOQUE e gere um relatório de estoque em DOCX`
- `acesse ESTOQUE e consulte a quantidade de parafusos`
- `acesse DOCUMENTOS e encontre o relatório do aluno`
- `acesse AGENDA e liste meus compromissos desta semana`
- `acesse MEMÓRIAS e consulte minhas preferências salvas`
- `acesse CLIENTES e FORNECEDORES e consulte os cadastros`

Você pode deixar a sidebar neutra: módulos escondidos ou retirados da seleção
do menu continuam acessíveis pelo comando **acesse**. Isso não modifica suas
preferências nem faz o módulo reaparecer no menu. A sidebar serve para navegação;
nunca libera dados para o chat. Contas sem acesso e recursos realmente desligados
ou indisponíveis continuam protegidos.

Sem acesso, o Celsius informa **Sem permissão** e indica como liberar a fonte.
Você pode reenviar o pedido com o prefixo. `Liste meus clientes` não libera
CLIENTES; `acesse CLIENTES e liste meus clientes` libera somente aquela consulta.
Um pedido posterior sem o comando volta a ficar sem acesso. Perguntas como
`quem é voce?`, `quais são suas capacidades?` e explicações gerais não precisam
liberar dados privados. Pesquisas públicas também dispensam módulos privados.

O próprio comando **acesse** já é a autorização de consulta, inclusive quando
ditado por voz. O Celsius não deve pedir que você o repita, confirme por escrito
ou envie um código **AUTORIZAR** para ler os dados desse módulo. O avaliador de
risco não é chamado novamente para essas consultas locais. Outros módulos ficam
fora do contexto e das ferramentas disponíveis; não há varredura geral por pergunta.

Por exemplo: `acesse DOCUMENTOS e verifique os dados do PDF tal e preencha o modelo
tal com essas informações` libera a consulta aos documentos nesse pedido. Uma
confirmação de gravação, quando exigida, se refere à criação do arquivo preenchido,
não à liberação do acesso aos documentos. Dados ausentes ou ambíguos ainda podem
ser esclarecidos com o usuário.

RELATÓRIOS sozinho não libera ESTOQUE, CLIENTES ou outras bases. Para produzir
um relatório do estoque, libere **ESTOQUE**. Um documento anexado para preencher
fica disponível naquele pedido, sem liberar toda a base de DOCUMENTOS.

Liberar uma fonte não aprova uma alteração. Para dar entrada em peças ou enviar
uma mensagem a um contato, confira a proposta e só depois responda ao código de
confirmação apresentado pelo Celsius. Nunca reutilize um código de outra tarefa.
`AUTORIZAR` ou `RETOMAR` mantém apenas a autorização registrada naquela tarefa,
na mesma conta e conversa. Tarefas antigas sem esse registro precisam de um
novo pedido com acesso explícito; o histórico e os arquivos antigos permanecem.

No WhatsApp, `STATUS`, `CANCELAR` e `AJUDA` continuam disponíveis.
`REENVIAR RESULTADO` tenta entregar o resultado existente e não refaz a tarefa.
Receber documentos e áudios do WhatsApp ainda não está coberto por esta implantação.

## Configuração da instalação

Nesta instalação de desenvolvimento, a ativação fica no `.env` do projeto:

```dotenv
CELSIUS_AGENT__EXPLICIT_MODULE_ACCESS=true
```

O servidor web e a janela Windows leem essa configuração na inicialização.
Não há autorização permanente por mensagem ou preferência da sidebar.

Para iniciar o servidor web desta instalação, abra o terminal na pasta do
projeto e execute:

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe -m core.web_api
```

Abra `http://127.0.0.1:8790/app` e entre com sua conta. Para a janela Windows
do projeto Python, use `.\.venv\Scripts\python.exe main.py`. Não mantenha dois
servidores na mesma porta. Nesta etapa, a configuração foi ativada, mas a camada
de execução do Codex bloqueou a inicialização do serviço em segundo plano sem
justificativa detalhada; a
saúde do serviço em execução ainda precisa ser conferida depois de iniciá-lo.

Para voltar ao comportamento anterior, altere somente essa chave para `false`
e reinicie o serviço correspondente depois de conferir tarefas e filas.
Isso desliga as novas restrições por pedido; não corrige uma falha de segurança.
Não substitua o arquivo inteiro por um backup se outras configurações mudaram.

O padrão do código permanece desligado para instalações ainda não validadas.
A configuração em `.env` vale para o projeto Python; um executável empacotado
precisa de configuração própria. Não coloque tokens, senhas ou documentos neste guia.

Atualização de 05/10/2026: há um serviço aberto na porta 8790. As correções mais
recentes de agenda e continuidade de conversa foram verificadas em testes, mas
a sessão existente ainda precisa carregar o código atualizado por reinicialização.
Lembrar o assunto da conversa não libera acesso a módulos: o prefixo continua
necessário a cada consulta privada. Detalhes em `conversation-continuity.md`.
