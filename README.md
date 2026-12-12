# Ergometria

Programa integrado de ergometria para o CDB.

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
