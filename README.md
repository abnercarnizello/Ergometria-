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
