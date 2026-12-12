# Ergometria

Programa integrado de ergometria para o CDB.

## REA (Reverse Engineer Anything)

O repositório já vem com o [REA](https://github.com/morluto/rea) (v7.0.0, licença MIT) configurado para o Claude Code:

- `.mcp.json`: servidor MCP `rea`, iniciado com `npx -y rea-agents@7.0.0 mcp`.
- `.claude/skills/reverse-engineer-anything/`: skill com o `SKILL.md` e os arquivos de referência.

A análise de binários roda localmente. Abra este repositório numa sessão do Claude Code no PC onde o programa-alvo está instalado; o Claude Code carrega o servidor MCP e a skill a partir destes arquivos.
