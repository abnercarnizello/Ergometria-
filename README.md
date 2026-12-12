# ErgoCDB: integração da ergometria do CDB

App local para o PC da ergometria. Ele junta o **Gerador de laudos** ao **Micromed ErgoPC 13**, sem usar o `Auxiliar_Micromed.bat` nem a área de transferência.

## Fluxo

1. ErgoCDB lê o exame direto do `ERGOPC13.FDB` (Firebird 2.0):
   - preenche paciente, data e % da FC máxima prevista;
   - mostra o resumo: protocolo, duração, FC, PA, DP, METs, VO2, Duke e a tabela de PA.
2. O laudo é montado no Gerador, como antes.
3. **Gravar no ErgoPC** (Ctrl+Shift+Enter) grava o laudo em RTF no campo `ERGOMETRIAS.LAUDO` do exame.
4. O exame é impresso no ErgoPC. O WTT PACS Swap captura a impressão e a envia ao PACS/Pleres, como hoje.
5. **Copiar laudo** (Ctrl+Enter) copia o laudo formatado para colar na Central de Laudos.

## Instalação no PC da ergometria

1. Baixe `ErgoCDB.exe` e `ergocdb.ini.exemplo` dos artefatos do build (aba Actions → build-windows).
2. Na mesma pasta do .exe, copie `ergocdb.ini.exemplo` para `ergocdb.ini`. Ajuste `dsn` (caminho real do `ERGOPC13.FDB`) e `fbclient` (caminho do `fbclient.dll` do Firebird instalado).
3. Execute `ErgoCDB.exe`. O navegador abre em `http://127.0.0.1:8765/`.

O servidor escuta só em 127.0.0.1.

## Cuidados

- **Faça backup do `ERGOPC13.FDB` antes do primeiro uso.**
- Grave o laudo com o exame **fechado** no ErgoPC: o ErgoPC pode sobrescrever o campo ao salvar um exame aberto.
- Se já houver laudo no exame, ele é substituído. O app pede confirmação antes.

## Desenvolvimento

```
pip install -r requirements.txt
python -m ergocdb caminho/para/ergocdb.ini
```

- `web/gerador.html`: o Gerador original, sem alterações. Abre sozinho no navegador, como antes.
- `web/integracao.js`: injetado pelo servidor. Libera `connect-src 'self'` no CSP.

## Como usar

1. Copie `Ergometria.bat` e `gerador.html` para a mesma pasta no PC do exame.
2. Dê dois cliques em `Ergometria.bat` e deixe a janela aberta.

O lançador abre o ErgoPC (exame, ECG e esteira continuam nele), abre o gerador de laudos já ligado ao banco do ErgoPC e põe o laudo pronto na área de transferência para colar no ErgoPC e nos demais sistemas. Ele só lê o banco, não instala nada e atende só o próprio computador.

"Abrir PACS" abre o PACS Swap do CDB (só funciona na rede interna). O programa não guarda login nem senha: no primeiro acesso, deixe o navegador do PC do exame salvar.

Se o ErgoPC ou o Firebird estiverem fora do lugar padrão, ou se o endereço do PACS mudar, copie `ergometria.exemplo.ini` como `ergometria.ini` e preencha.

O mapa da pasta Ergo, o que a engenharia reversa encontrou, o desenho do fluxo e o que ainda falta testar no PC do exame estão em [docs/mapa-e-fluxo.md](docs/mapa-e-fluxo.md).

## Teste

`node tests/teste.mjs` confere a leitura dos exames com uma saída real do `isql` sobre um banco inventado (`tests/banco_sintetico.sql`). Não há dado de paciente no repositório.

`tools/dfm2txt.py` extrai os formulários do `ErgoPC.exe` a partir da evidência do REA: `python3 tools/dfm2txt.py ErgoPC.exe evidencia.json saida/`.

## REA (Reverse Engineer Anything)

O repositório já vem com o [REA](https://github.com/morluto/rea) (v7.0.0, licença MIT) configurado para o Claude Code:

- `.mcp.json`: servidor MCP `rea`, iniciado com `npx -y rea-agents@7.0.0 mcp`.
- `.claude/skills/reverse-engineer-anything/`: skill com o `SKILL.md` e os arquivos de referência.

A análise de binários roda localmente. Abra este repositório numa sessão do Claude Code no PC onde o programa-alvo está instalado; o Claude Code carrega o servidor MCP e a skill a partir destes arquivos.
