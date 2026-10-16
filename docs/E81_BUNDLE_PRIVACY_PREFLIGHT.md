# E8.1 — pré-auditoria de privacidade do bundle Windows

Data: 13/10/2026. **Estado: varredura estática de distribuição já existente; NÃO é release, instalador novo ou homologação E8.**

## Achados

O Celsius já tem `celsius.spec` (PyInstaller em diretório)
e scripts `installer/build.bat`, `installer/celsius.iss` e
`tools/release_preflight.py`. O fluxo original de build pode
atualizar dependências, limpar `dist` e `build`, executar o
executable self-test e gerar instalador: **nenhuma dessas ações foi
executada pela E8.1**.

O pré-teste `tools/release_bundle_audit_e81.py` exige
`--scan-existing`, lê **apenas os nomes, symlinks e tamanhos**
dos arquivos em `dist/Celsius`, e escreve JSON em `.tmp`.
Ele não copia, abre o conteúdo, instala ou executa o aplicativo.

Resultado sobre o bundle antigo:
- **7.391 arquivos**, tamanho total estimado **1.562.086.228 bytes**.
- **0 violações** dos padrões definidos para armazenamento
  privado: diretórios de `data`, `logs`, `backups`, `.tmp`
  em raízes do bundle, bancos `.sqlite3/.sqlite/.db`, chaves
  privadas identificáveis, `.env` local e arquivos como
  `memorias.json`, `chats.json`, `inventory.json`.
- O executável `dist/Celsius/Celsius.exe` foi criado em
  **29/09/2026**, anterior aos commits E7. Não corresponde
  necessariamente ao HEAD atual e não foi recompilado.
- Quatro ocorrências de `__pycache__` dentro de
  dependências foram inicialmente sinalizadas; são arquivos
  normais do bundle Python e o detector foi corrigido para
  evitar confundir cache do pacote com diretórios de trabalho
  do usuário. O teste de regressão cobre os exemplos.

**Importante:** o scanner não inspeciona strings, secrets embutidos
em binários, conteúdo arbitrário dos arquivos, proveniência das
dependências, antivírus, assinatura digital, licenças ou vulnerabilidades.
O resultado limpo **não prova** ausência total de dados pessoais
nem prontidão para distribuição. A ferramenta não tem função
de construção ou envio. A verificação E8.1 é uma barreira
adicional às checagens já existentes.

## Gates necessários para E8 posterior

1. Auditar dependências, DLLs nativas, PyInstaller hooks,
   licenças e recursos efetivamente incluídos na árvore atual.
2. Compilar uma versão **thin** a partir do commit congelado,
   com dependências reproduzíveis e sem qualquer dado,
   histórico, modelo ou segredo pessoal. Executar auditoria
   da árvore recém-gerada, self-test, atualização e restauração
   em Windows isolado.
3. Validar a separação entre `{app}` e os dados em
   `%LOCALAPPDATA%\Celsius`; atualização e desinstalação
   nunca devem apagar os dados do cliente sem consentimento.
4. Testar suporte a máquinas sem GPU Vulkan, a multimodal,
   Windows/antivírus, rede offline, licenças e assinatura do
   artefato. Registrar hashes do instalador **novo**.
5. Só publicar pacotes com aprovação operacional explícita.

## Execução de apenas leitura

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe tools\release_bundle_audit_e81.py --scan-existing --flavor thin --output .tmp\enterprise-plan\E81-existing-dist-audit.json
```

Relatório local não versionado em
`.tmp/enterprise-plan/E81-existing-dist-audit.json`.
Nenhum arquivo em `dist`, bancos operacionais,
serviços, modelos, chaves ou pasta pessoal foi alterado.

**O pacote E8.1 é somente um inventário preliminar com
teste de bloqueio de arquivos privados; E8 global está pendente.**
