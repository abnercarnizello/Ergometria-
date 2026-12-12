# ErgoCDB: a ergometria do CDB num programa só

Programa para o PC da ergometria. Um duplo clique abre o **Micromed ErgoPC 13** e o **gerador de laudos** já ligado ao banco do ErgoPC:

1. O exame, o ECG e a esteira continuam no ErgoPC.
2. No gerador, você escolhe o exame. Paciente, data e % da FC máxima entram sozinhos, e o painel mostra FC, PA, duplo produto, duração, protocolo, MET, VO2, Duke e a PA e FC por estágio.
3. O laudo vai para o ErgoPC por **Copiar p/ Micromed** (área de transferência, é só colar) ou por **Gravar no ErgoPC** (grava direto no exame, com confirmação).
4. **Abrir PACS** abre o PACS Swap do CDB. **Copiar laudo** serve a Central de Laudos.

## Instalação no PC da ergometria

1. Baixe `ErgoCDB.exe` nos artefatos do build (aba Actions → build-windows).
2. Dê dois cliques e deixe a janela preta aberta. O navegador abre em `http://127.0.0.1:8765/`.

Não precisa configurar: o programa acha o ErgoPC, o banco (pelo `DBC.INI` do ErgoPC) e o `fbclient.dll` do Firebird. Se algo estiver fora do lugar padrão, ou se o endereço do PACS mudar, copie `ergocdb.ini.exemplo` como `ergocdb.ini` ao lado do `.exe` e preencha só a linha necessária.

O programa atende só o próprio computador e não guarda login nem senha de nenhum sistema. No primeiro acesso ao PACS Swap, deixe o navegador do PC do exame salvar o seu.

## Cuidados com "Gravar no ErgoPC"

- **Faça uma cópia do `ERGOPC13.FDB` antes do primeiro uso.** É a única gravação que o programa faz no banco do ErgoPC e ainda não foi testada no PC do exame.
- Grave com o exame **fechado** no ErgoPC: aberto, o ErgoPC pode gravar por cima ao salvar.
- Se já houver laudo no exame, ele é substituído. O programa pede confirmação antes.

## Desenvolvimento

```
pip install -r requirements.txt
python -m ergocdb            # ou: python -m ergocdb caminho/para/ergocdb.ini
python tests/teste.py        # teste do programa inteiro; precisa de um Firebird local
```

- `ergocdb/`: `server.py` (servidor local e API), `ergopc.py` (banco do ErgoPC), `local.py` (o que é achado sozinho no PC), `clipboard.py` (área de transferência do Windows).
- `web/gerador.html`: o gerador de laudos, arquivo único. Aberto direto pelo arquivo, funciona sem o programa, como antes.
- `tests/banco_sintetico.sql`: banco inventado com as tabelas do ErgoPC. Não há dado de paciente no repositório.
- `tools/dfm2txt.py`: extrai os formulários do `ErgoPC.exe` a partir da evidência do REA (`python3 tools/dfm2txt.py ErgoPC.exe evidencia.json saida/`).
- `.github/workflows/build.yml`: gera o `ErgoCDB.exe` de 32 bits a cada push.

O mapa da pasta Ergo, o que a engenharia reversa encontrou, o desenho do fluxo e o que ainda falta testar no PC do exame estão em [docs/mapa-e-fluxo.md](docs/mapa-e-fluxo.md).

## REA (Reverse Engineer Anything)

O repositório já vem com o [REA](https://github.com/morluto/rea) (v7.0.0, licença MIT) configurado para o Claude Code:

- `.mcp.json`: servidor MCP `rea`, iniciado com `npx -y rea-agents@7.0.0 mcp`.
- `.claude/skills/reverse-engineer-anything/`: skill com o `SKILL.md` e os arquivos de referência.

A análise de binários roda localmente. Abra este repositório numa sessão do Claude Code no PC onde o programa-alvo está instalado; o Claude Code carrega o servidor MCP e a skill a partir destes arquivos.
