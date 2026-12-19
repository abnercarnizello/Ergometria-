# ErgoCDB: a ergometria do CDB num programa só

Programa para o PC da ergometria. Um duplo clique abre o **Micromed ErgoPC 13** e o **gerador de laudos** já ligado ao banco do ErgoPC:

1. O exame, o ECG e a esteira continuam no ErgoPC.
2. No **Laudo**, você escolhe o exame (ou chega nele pela ficha do paciente, ou por **Fazer o laudo** ao encerrar o exame feito aqui). O tipo do laudo fica no último usado neste computador. Se a tabela de PA tiver FC acima da FC máx. gravada no ErgoPC, o laudo avisa antes de copiar. Paciente, data e % da FC máxima entram sozinhos, e o painel mostra FC, PA, duplo produto, duração, protocolo, MET, VO2, Duke e a PA e FC por estágio.
3. O laudo vai para o ErgoPC por **Copiar p/ Micromed** (área de transferência, é só colar) ou por **Gravar no ErgoPC** (grava direto no exame, com confirmação).
4. **Abrir PACS** abre o PACS Swap do CDB. **Copiar laudo** serve a Central de Laudos.
5. A tela **Exame**, no mesmo programa, faz o exame sem o ErgoPC: ECG de 12 derivações, FC, ST, estágios, esteira, pressão e registros. **Ainda não rodou em aparelho**; ela abre em Simulação para conhecer a tela. Ver [docs/exame-ao-vivo.md](docs/exame-ao-vivo.md).
6. A tela **Pacientes** busca no cadastro do ErgoPC por nome ou prontuário (só leitura; a busca ignora acento e maiúsculas e aceita as palavras em qualquer ordem), mostra as ergometrias de cada paciente com a anamnese e abre o exame escolhido no laudo ou um exame novo com os dados do paciente. A **anamnese** do ErgoPC (indicação, antecedentes, fatores de risco, medicamentos, convênio, solicitante, responsável) aparece no laudo; no exame feito pela tela Exame ela é preenchida na abertura e fica guardada com o exame. **Ainda não rodou contra o banco real.**

## Instalação no PC da ergometria

1. Baixe `ErgoCDB.exe` em **Releases → ErgoCDB (prévia)**, que o build do ramo `fluxo-unico` republica a cada build verde (ou nos artefatos do build, aba Actions → build-windows).
2. Dê dois cliques e deixe a janela preta aberta. O navegador abre em `http://127.0.0.1:8765/`.

Não precisa configurar: o programa acha o ErgoPC, o banco (pelo `DBC.INI` do ErgoPC) e o `fbclient.dll` do Firebird. Se algo estiver fora do lugar padrão, ou se o endereço do PACS mudar, copie `ergocdb.ini.exemplo` como `ergocdb.ini` ao lado do `.exe` e preencha só a linha necessária.

O programa atende só o próprio computador e não guarda login nem senha de nenhum sistema. No primeiro acesso ao PACS Swap, deixe o navegador do PC do exame salvar o seu.

## Cuidados com "Gravar no ErgoPC"

- **Faça uma cópia do `ERGOPC13.FDB` antes do primeiro uso.** É a única gravação que o programa faz no banco do ErgoPC e ainda não foi testada no PC do exame.
- Grave com o exame **fechado** no ErgoPC: aberto, o ErgoPC pode gravar por cima ao salvar.
- Se já houver laudo no exame, ele é substituído. O programa pede confirmação antes.

## Esteira e ECG pelo próprio programa (em bancada, sem paciente)

O protocolo da esteira Inbramed KT e a aquisição do ECG USB da Micromed foram lidos do `ErgoPC.exe` ([docs/protocolos.md](docs/protocolos.md)) e já têm código, mas **nunca rodaram no aparelho**. O exame continua no ErgoPC até a bancada confirmar. Feche o ErgoPC antes (a porta e o aparelho só aceitam um programa por vez) e rode no prompt de comando, na pasta do `.exe`:

```
ErgoCDB bancada esteira COM3          comanda a esteira pelo teclado: v 3.5, i 4, p (parar), s (sair)
ErgoCDB bancada ecg 10 captura.csv    calibra o ECG, captura 10 s e grava captura.csv e captura_filtrado.csv
```

- Esteira: **ninguém em cima**. Confira se a velocidade e a inclinação do painel batem com as pedidas e se ela para no `p`, no `s` e ao fechar a janela. `COM3` é a porta do conversor USB-serial (Gerenciador de Dispositivos).
- ECG: o comando faz a calibração que o ErgoPC faz ao abrir o exame (sem paciente, o aparelho mede a própria referência), grava as amostras em unidades de 5 µV (200 por mV) e, ao lado, a versão com o filtro muscular e o de rede e linha de base do ErgoPC ([docs/ecg-escala-filtros.md](docs/ecg-escala-filtros.md)). Se a calibração não passar, ele diz por quê e grava cru. Com um simulador ou um sinal de 1 mV conhecido dá para conferir a escala e a polaridade contra o ErgoPC. A captura da bancada não mede FC nem ST; isso é da tela Exame.

## Exame pelo próprio programa (tela Exame)

Depois das duas bancadas, e ainda **sem paciente**: aba **Exame** → "ECG e esteira de verdade" → um exame inteiro com simulador de ECG e ninguém na esteira. Para a esteira ser comandada, ponha a porta no `ergocdb.ini` (`[aparelhos] esteira = COM3`); sem isso o exame roda só com o ECG. Feche o ErgoPC antes. O que a tela segue do ErgoPC, onde difere e o que falta está em [docs/exame-ao-vivo.md](docs/exame-ao-vivo.md).

## Desenvolvimento

```
pip install -r requirements.txt
python -m ergocdb            # ou: python -m ergocdb caminho/para/ergocdb.ini
python tests/teste.py        # teste do programa inteiro; precisa de um Firebird local
python tests/teste_aparelhos.py   # esteira e ECG contra aparelhos simulados; não precisa de nada
python tests/teste_exame.py       # o exame inteiro contra aparelhos e relógio simulados
python tools/prints.py prints     # prints das telas em simulação (precisa de playwright, chromium e Firebird local)
```

- `ergocdb/`: `server.py` (servidor local e API), `ergopc.py` (banco do ErgoPC), `local.py` (o que é achado sozinho no PC), `clipboard.py` (área de transferência do Windows), `esteira.py` (esteira KT pela serial), `ecg.py` (ECG USB, calibração e filtros), `medidas.py` (QRS, FC, batimento médio e ST), `exame.py` (o exame: fases, estágios, registros), `anamnese.py` (campos e rótulos da anamnese do ErgoPC), `simulado.py` (aparelhos de mentira), `bancada.py` (teste da esteira e do ECG sem paciente).
- `web/exame.html`: a tela do exame. `web/pacientes.html`: o cadastro de pacientes do ErgoPC. `web/gerador.html`: o gerador de laudos, arquivo único; aberto direto pelo arquivo, funciona sem o programa, como antes.
- `tests/banco_sintetico.sql` e `tests/banco.py`: banco inventado com as tabelas do ErgoPC. Não há dado de paciente no repositório.
- `tools/dfm2txt.py`: extrai os formulários do `ErgoPC.exe` a partir da evidência do REA (`python3 tools/dfm2txt.py ErgoPC.exe evidencia.json saida/`).
- `.github/workflows/build.yml`: gera o `ErgoCDB.exe` de 32 bits a cada push e publica os prints das telas (exame em simulação) no ramo `prints`.

O mapa da pasta Ergo, o que a engenharia reversa encontrou, o desenho do fluxo e o que ainda falta testar no PC do exame estão em [docs/mapa-e-fluxo.md](docs/mapa-e-fluxo.md). Os protocolos da esteira, do ECG e do Tango+, com o endereço de cada achado no executável, estão em [docs/protocolos.md](docs/protocolos.md).

## REA (Reverse Engineer Anything)

O repositório já vem com o [REA](https://github.com/morluto/rea) (v7.0.0, licença MIT) configurado para o Claude Code:

- `.mcp.json`: servidor MCP `rea`, iniciado com `npx -y rea-agents@7.0.0 mcp`.
- `.claude/skills/reverse-engineer-anything/`: skill com o `SKILL.md` e os arquivos de referência.

A análise de binários roda localmente. Abra este repositório numa sessão do Claude Code no PC onde o programa-alvo está instalado; o Claude Code carrega o servidor MCP e a skill a partir destes arquivos.
