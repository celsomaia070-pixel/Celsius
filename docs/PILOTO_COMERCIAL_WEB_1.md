# Celsius — versão comercial piloto 1.0 (somente WEB)

Decisão: a primeira demonstração e os primeiros pilotos usam a interface
WEB no navegador. Janela desktop PySide6 e instalador da interface desktop
não fazem parte do aceite desta rodada.

ESTADO: auditoria WEB automatizada aprovada (479 execuções de testes;
sete grupos, zero falhas; alguns testes repetidos entre grupos).
ATUALIZACAO 14/10/2026: testes reais no Chrome aprovaram login, chat Qwen3,
resumo de PDF ficticio de uma pagina, estoque, cadastro de cliente, agenda
e orcamento com persistencia. Ver docs/PILOTO_COMERCIAL_WEB_TESTE_REAL.md.
Ha base para um ENSAIO de demonstracao local assistida com dados ficticios;
a homologacao empresarial e um piloto com clientes ainda estao pendentes.
O Celsius web precisa de servidor local rodando no PC que hospeda modelos
e dados; uma URL local não significa que exista hospedagem pública.

## Abertura local, sem expor portas

No PowerShell do computador autorizado:

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m core.web_api --host 127.0.0.1 --port 8790 --http

Abrir http://127.0.0.1:8790/app no navegador do próprio computador.
Alternativa: abrir_web.bat --loopback.
Não publicar o servidor na internet nem mudar para 0.0.0.0 para uma
demonstração sem revisar autenticação, HTTPS e segurança LAN.

Usar apenas empresa, usuários, estoque e arquivos FICTÍCIOS.
Não alterar configurações da máquina ou instalar modelos automaticamente.

## Auditoria web automatizada

    .\.venv\Scripts\python.exe scripts\piloto_comercial_auditoria.py --run --output .tmp/piloto_comercial/auditoria-web-nova.json

O script cobre com testes automatizados existentes:
interface/API web, chat, documentos/PDF, estoque/permissões,
voz/celular, gestão e autenticação/servidor.
Não executa a GUI desktop ou instaladores.
Teste automatizado NÃO é prova de funcionamento em navegador real.
Relatório observado: .tmp/piloto_comercial/auditoria_web_20261014.json
Resultado: automated_gates_pass_manual_pending.
Todas as etapas de aceite manual da tabela abaixo continuam pendentes.

## Roteiro da apresentação (10 minutos)

| Tempo | Pela interface web | Aceite necessário |
| --- | --- | --- |
| 0–2 min | Abrir /app, fazer login, mostrar navegação | Login e páginas estáveis |
| 2–4 min | Perguntar ao assistente/Jarvis | Resposta real, sem travamentos |
| 4–6 min | Anexar PDF fictício, pedir resumo e pergunta localizada | Resumo verificável sem erro de limite |
| 6–8 min | Consultar saldo de item do estoque | Quantidade correta; baixa/entrada só com confirmação |
| 8–9 min | Mostrar clientes, agenda ou orçamento | Somente fluxos previamente validados |
| 9–10 min | Testar microfone web SE funcionar | Transcrição real ou limitação explicitada |

## Matriz de aceite atualizada (testes automatizados em Chrome real)

| Fluxo | O que fazer | Estado |
| --- | --- | --- |
| Login e /app | Conta fictícia, atualizar e logout | APROVADO no Chrome headless |
| Chat/Jarvis | Modelo real, 3 perguntas, cancelar resposta | Resposta real APROVADA; cancelamento não verificado |
| PDF longo | Carregar grande arquivo fictício e conferir fidelidade | NÃO VERIFICADO; apenas PDF curto aprovado |
| Estoque | Cadastro, baixa, histórico persistente | APROVADO no Chrome headless |
| Gestão web | Cliente, agenda e orçamento, atualizar página | APROVADO no Chrome headless, com módulos habilitados |
| Microfone web | Permissão, fala, transcrição e resposta | NÃO VERIFICADO em dispositivo físico |
| Celular | Parear em HTTPS na LAN autorizada | NÃO VERIFICADO em dispositivo físico |
| Reinício | Parar e iniciar servidor sem perder dados de teste | NÃO VERIFICADO fim a fim |
| Isolamento | Duas contas fictícias, informações não vazam | Testes automatizados aprovados; ensaio manual pendente |
| Demo de 10 min | Rodar sem improviso ou intervenção técnica | ENSAIO HUMANO PENDENTE |

O acesso no celular não é necessário para demo local inicial.
Um piloto assistido local com dados sintéticos pode ser oferecido
após passar manualmente pelos fluxos escolhidos. Não anunciar
serviço hospedado na internet sem homologação separada.

## Critério de entrega do piloto

1. Demo REAL no navegador: login, chat, e pelo menos um fluxo
   de negócio completo (PDF ou estoque) passando sem improviso.
2. Lista explícita dos recursos que NÃO estão inclusos no piloto.
3. Corrigir somente P0 (bloqueia demo ou segurança) e P1
   (prejudica experiência). P2 é melhoria futura, sem novo
   ciclo de pesquisa ML por padrão.
4. Preparar proposta comercial baseada em evidências de uso real.
5. Para produção externa, validar hospedagem, TLS, backup,
   privacidade, suporte, contrato e recuperação independentemente.

Este roteiro é para o PRODUTO WEB; não é um aceite de release.
