# Aparência do Celsius Web

Implementado em 15/10/2026 somente na versão web. A janela nativa do Windows não
foi modificada neste pacote.

## Como usar

Atualize a página com `Ctrl+F5` e abra **Aparência** no rodapé da lateral ou no
menu do perfil, no canto superior direito. Os ajustes são imediatos e ficam
salvos neste navegador; não são sincronizados entre dispositivos ou contas.

- Conversa sem caixas por padrão. É possível habilitar um balão apenas nas
  mensagens do usuário. Respostas, tabelas, código e anexos continuam na mesma
  conversa e preservam os controles existentes.
- 16 paletas: Celsius, Grafite, Azul, Oceano, Turquesa, Floresta, Sálvia, Oliva,
  Âmbar, Laranja, Coral, Rosa, Ameixa, Lavanda, Café e Areia.
- Modos claro, escuro e automático, acompanhando a preferência do sistema.
- Personalização de destaque, fundo, painéis e texto, separada por modo. Cores
  sem contraste suficiente são ajustadas. Escolher outra paleta redefine as
  cores personalizadas, preservando os ajustes de leitura.
- Espaçamento confortável ou compacto; largura de leitura, ampla ou total;
  texto de 14, 16, 18 ou 20 pixels; redução de animações e transições CSS.
- Prévia no painel e opção **Restaurar padrão**. Fechar o painel mantém as
  escolhas já aplicadas.

## Implementação

`core/web_api/static/appearance.js` valida e aplica as preferências, migra os
quatro temas anteriores e usa `localStorage` na chave `celsius-appearance-v1`.
Não acessa módulos, modelos ou documentos. Somente cores hexadecimais completas
são aceitas. Preferências inválidas retornam aos padrões; falhas na gravação
são comunicadas no painel. As alterações também acompanham outras abas abertas.

`appearance.css` é carregado depois dos estilos existentes e remove as molduras
externas das mensagens. Mantém cartões que são controles funcionais, como
anexos e confirmações. Uma regra por largura do compositor evita sobreposição
entre opções e microfone em janelas intermediárias.

`index.html` acrescenta o painel acessível e seus dois atalhos. `app.js` delega
a aparência ao novo componente sem substituir suas demais alterações locais.
Não há novas dependências, fontes remotas ou mudanças no backend.

## Validação

```powershell
node --test tests/js/*.test.cjs
python -m pytest tests/test_web_appearance.py -q
python -m ruff check tests/test_web_appearance.py
python -m ruff format --check tests/test_web_appearance.py
```

Os testes JavaScript cobrem normalização, migração, contraste, cores próprias e
preferências, além das regressões existentes da web. Os testes de navegador
usam Chrome real com API sintética interceptada, sem servidor, modelo ou dados
reais: renderização, persistência após recarga, modo automático, teclado, anexos
e posições clicáveis entre 360 e 1920 pixels. Chrome/Playwright precisam estar
disponíveis para essas verificações; isso não valida o backend, microfone
físico ou a instalação normal em execução.

## Campo de mensagem — escolha visual de 15/10/2026

A pedido do usuário, somente a caixa de mensagem do refinamento foi mantida.
`composer.css` preserva o campo compacto, crescimento automático, botão Work,
anexo, microfone, envio e menu de opções. O restante retornou à aparência
anterior: sidebar, globo, ondas, oito atalhos, tipografia das respostas e
apresentação da atividade dos agentes. A busca lateral, o redimensionamento,
as ações Copiar/Tentar novamente e a nova faixa de progresso foram retirados.

As 16 paletas, cores personalizadas, modos de leitura e mensagens sem caixas
continuam disponíveis. A janela Windows e o backend não foram modificados.
