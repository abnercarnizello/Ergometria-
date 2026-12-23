# Mapa da pasta Ergo e fluxo único

Análise de 12/12/2026 sobre a pasta `Ergo` do Drive (249 arquivos, 2,33 GiB). Nenhum dado de paciente entrou neste repositório: o banco de produção (2,15 GB) não foi baixado e os testes usam um banco inventado.

## 1. O que há na pasta

| Item | O que é | Papel no fluxo |
|---|---|---|
| `Micromed/ErgoPC/ErgoPC.exe` | ErgoPC 13 (Micromed, 2012), PE32 x86, C++Builder 2009 | Faz o exame: captura o ECG, controla a esteira, calcula, imprime |
| `Micromed/ErgoPC/DB/ERGOPC13.FDB` | Banco Firebird de produção (2,15 GB, pacientes) | Onde o ErgoPC grava tudo |
| `Micromed/ErgoPC/DB Default/ERGOPC13.FDB` | Banco vazio de instalação (ODS 11, Firebird 2.0) | Usado aqui para confirmar o esquema |
| `Micromed/FireBird/` | Instalador do Firebird 2.0.1 e utilitários | Servidor do banco |
| `Micromed/USB ECG`, `Drivers/ECGUSB` | Driver SiLabs USBXpress | Eletrocardiógrafo USB |
| `Micromed/Centurion 300`, `Drivers/Centurion 300` | Driver SiLabs CP210x (USB serial) | Esteira Centurion 300 |
| `Central de Laudos/` | Aplicativo .NET (Digitalmed/Pixeon, 193 arquivos) | Cliente do Pixeon Pleres na nuvem, onde o laudo é liberado |
| `WTT PACS Swap*.mhtml` | Três telas salvas do PACS Swap (web, intranet) | Lista de trabalho, impressos capturados, Finalizar |
| `Gerador_Laudos_revisado.html` | Gerador de laudos por frases, arquivo único | Monta o texto do laudo |
| `Auxiliar_Micromed.bat` | PowerShell que vigia a pasta Downloads | Põe o RTF do gerador na área de transferência |

## 2. O que o REA encontrou

REA 7.0.0 (`npx -y rea-agents@7.0.0`). O `doctor` não achou nenhum motor de descompilação (Ghidra, IDA, JADX, Kuna), então rodaram só as inspeções estáticas. **Descompilação de funções não rodou.** Os formulários Delphi (DFM) embutidos no executável foram extraídos com `tools/dfm2txt.py`, a partir dos offsets que o `inspect-pe-resources` devolve.

| Achado | Evidência |
|---|---|
| ErgoPC.exe: PE32 x86, 7,9 MB, sha256 `5a27638a…e520ab` | `inspect-artifact`, `inspect-binary-hardening` |
| Importa `siusbxp.dll` (ECG USB), `hid.dll`, `setupapi.dll`, `wsock32.dll`, `winmm.dll` | `inspect-pe-imports` |
| 61 formulários e 1 módulo de dados em RCDATA | `inspect-pe-resources` + `tools/dfm2txt.py` |
| Acesso ao banco por dbExpress Firebird (`dbxfb4d12.dll`, `fbclient.dll`), usuário padrão `sysdba` | strings do executável e `dbxdrivers.ini` |
| Local do banco em `C:\Users\Public\Micromed\ErgoPC\DBC.INI`: `[DataBase] Tipo=Local\|Rede`, `Ip=`, `Local=` | strings do executável e `unins000.dat` |
| Esteira por porta serial (Com1 a Com4); modelos KT, EG700X, Trackmaster, Centurion, RT300 Pro, KR-320, Centurion 300 | formulário `TpFrmDialogoConfigGerais` |
| Medidor de pressão Tango+ por serial, opcional | formulário `TpFrmDialogoConfigGerais` |
| Laudo é um RTF gravado em `ERGOMETRIAS.LAUDO`, editado num RichEdit | formulário `TpFrmLaudo` (`pDBRichEditLaudo`) |
| Exportar e importar prova em arquivo `.erg` | strings do executável e `unins000.dat` |
| Central de Laudos: .NET 4 com navegador embutido (CEF), cliente do Pleres; nenhum banco local identificado | `inspect-managed-artifact`, `inspect-managed-members`, `.exe.config` |

### Modelo de dados do ErgoPC (o que o programa integrado usa)

Tabelas confirmadas no banco vazio de instalação. Chaves: `PACIENTES.NUMERO` → `EXAMES.NUMEROPACIENTE`; `EXAMES.NUMEROEXAME` → `ERGOMETRIAS.NUMEROEXAME`.

- `PACIENTES`: `NUMERO`, `NOME`, `DATANASCIMENTO`, `SEXO`, `REGISTROCLINICO`, endereço e telefones.
- `EXAMES`: `NUMEROEXAME`, `TIPOEXAME` (`'ERGOMETRIA'`), `NUMEROPACIENTE`, `DATA`, `HORA`, `RESPONSAVEL`, `CRM`, `CONVENIO`, `SOLICITANTE`.
- `ERGOMETRIAS`: anamnese, `PROTOCOLO`, `DURACAODAPROVA`, `FCMAXAVAL`, `FCMAXPREV`, `FCPREESF`, `PSPREESF`, `PDPREESF`, `PSMAX`, `PDMAX`, `METMAXAVAL`, `VO2MAX`, `DPMAXAVAL`, escores, `LAUDO` (blob RTF), amostras de FC e ST (blobs).
- `REGISTROS`, `REGISTROSPRESSAO`, `REGISTROSRITMO`, `RITMO`: traçados e medidas por estágio. `ESCORES`: Duke e VA. `FRASES`: frases de laudo do próprio ErgoPC.

Não foi lido: o protocolo de bytes do ECG USB e o da esteira. Sem descompilador e sem o equipamento, eles não saem da análise estática.

## 3. Fluxo de hoje

1. ErgoPC faz o exame e grava no Firebird.
2. O médico abre o gerador HTML, redigita o % da FC máxima e escolhe as frases.
3. "Copiar p/ Micromed" baixa um RTF; o `Auxiliar_Micromed.bat`, aberto à parte, joga o RTF na área de transferência.
4. Cola no laudo do ErgoPC e imprime; a impressão é capturada pelo PACS Swap.
5. Finaliza no PACS Swap e libera o laudo na Central de Laudos.

## 4. Fluxo único (`ErgoCDB.exe`)

Um duplo clique:

1. Abre o ErgoPC, se ainda não estiver aberto. **Exame, ECG e esteira continuam no ErgoPC.**
2. Abre o gerador em `http://127.0.0.1:8765/`, já ligado ao banco do ErgoPC.
3. No gerador, "Exame do ErgoPC" lista os 40 exames de ergometria mais recentes e marca os que já têm laudo. Ao escolher um:
   - paciente e data entram no laudo, e o % da FC máxima também; em medicina nuclear, o % da FC na injeção é calculado sobre a mesma FC prevista;
   - o painel mostra idade, sexo e peso, FC máxima atingida e prevista, PA pré e máxima, duplo produto, duração, protocolo, MET, VO2, escore de Duke, resposta da PA e a PA e FC por estágio.
4. O laudo chega ao ErgoPC por um de dois caminhos:
   - "Copiar p/ Micromed" põe o laudo formatado na área de transferência; é só colar no editor de laudo do ErgoPC. Não precisa mais do `Auxiliar_Micromed.bat` nem da pasta Downloads.
   - "Gravar no ErgoPC" grava o RTF direto no campo `ERGOMETRIAS.LAUDO` do exame escolhido, depois de uma confirmação.
5. "Abrir PACS" abre o PACS Swap do CDB na tela de entrada, para conferir o impresso capturado e finalizar. O endereço vem no programa e pode ser trocado no `ergocdb.ini`. Login e senha ficam por conta do navegador do PC do exame (a tela de entrada tem campos comuns de usuário e senha, que o navegador se oferece para salvar); o programa não lê nem guarda a senha.
6. "Copiar laudo" continua servindo a Central de Laudos.
7. A tela **Exame** do mesmo programa faz o exame sem o ErgoPC (ECG, FC, ST, estágios, esteira, pressão, registros) e entrega o resultado ao gerador. Ainda não rodou em aparelho: ver [exame-ao-vivo.md](exame-ao-vivo.md).
8. A tela **Pacientes** lê o cadastro do ErgoPC (tabela `PACIENTES`): sem busca, os 50 pacientes com ergometria mais recente; com busca, por palavras do nome (em qualquer ordem) ou começo do prontuário (`REGISTROCLINICO`), até 50, sem diferenciar acento nem maiúsculas: a comparação é feita no programa sobre o cadastro inteiro, porque o `CONTAINING` do Firebird distingue acento. A ficha mostra as ergometrias do paciente e a anamnese de cada uma (colunas de `ERGOMETRIAS` mais convênio, solicitante, responsável e CRM de `EXAMES`), abre o exame no laudo e abre um exame novo com os dados do paciente. Só `SELECT`: nada do cadastro ou da anamnese é gravado no banco do ErgoPC. A busca não liga para maiúsculas, mas liga para acentos, e letra acentuada minúscula não casa com maiúscula (banco sem charset).

Como o programa é feito:

- **Python** (pacote `ergocdb`), empacotado num `.exe` de 32 bits pelo GitHub Actions. Fala com o Firebird pelo `fbclient.dll` que já está no PC, por meio da biblioteca `fdb`. A escolha do Python é para caber, mais adiante, ECG (DLL USB de 32 bits) e esteira (porta serial) no mesmo programa.
- **Sem configuração.** O programa acha o ErgoPC em Arquivos de Programas, o banco pelo `DBC.INI` e o `fbclient.dll` ao lado do ErgoPC ou no Firebird instalado. O `ergocdb.ini` é opcional.
- **Lê o banco como o ErgoPC lê**: conexão sem charset, texto em cp1252.
- **A única gravação no banco do fabricante é o laudo**, e só quando você confirma. Se já houver laudo no exame, ele é substituído. Com o exame aberto no ErgoPC, o ErgoPC pode gravar por cima ao salvar: grave com o exame fechado.
- **Paciente e data entram no texto do laudo** quando um exame é escolhido (campos em "Identificação e observações"; dá para apagar). Nada é gravado em disco pelo gerador.
- **O servidor atende só este computador**: escuta em `127.0.0.1`, recusa pedidos com outro `Host`, e gravar laudo ou área de transferência exige um cabeçalho e uma origem que outra página do navegador não consegue enviar.
- Aberto direto pelo arquivo (`web/gerador.html`, sem o programa), o gerador funciona como antes.

## 5. O que foi testado e o que falta

Testado neste ambiente (Linux, Python 3.13, Firebird 3, banco inventado de `tests/banco_sintetico.sql`):

- `python tests/teste.py`: leitura do `DBC.INI`, lista de exames, leitura completa do exame com a anamnese, cadastro e busca de pacientes, gravação e releitura do laudo, recusa de `Host` e origem de fora, área de transferência em modo de teste, erro de banco chegando à página.
- O mesmo teste roda com `fb_shutdown` e `fb_shutdown_callback` simuladas como ausentes (ver abaixo).
- A página rodando em jsdom contra o programa: exame → paciente, data e % da FC → laudo copiado e gravado.

- `python tests/teste_aparelhos.py`: esteira KT e ECG USB contra aparelhos simulados (quadros, rampa, limites, parada, abertura do aparelho, derivações calculadas, bancada, calibração, escala e os dois filtros do ECG).

- `python tests/teste_exame.py`: o exame inteiro contra aparelhos e relógio simulados (calibração, FC, estágios e carga na esteira, registros automáticos, pressão, tela ausente, parada, recuperação, resumo, anamnese).
- No GitHub Actions: o `.exe` abre um exame em simulação e mede a FC do traçado sintético; as telas são fotografadas num Chromium, do cadastro de pacientes (banco inventado) ao laudo, e os prints vão para o ramo `prints`.

Não testado, depende do PC do exame:

- **O `.exe` no Windows do PC do exame.** O build usa Python 3.8, a última versão que roda no Windows 7; se o PC tiver Windows 10 ou 11, dá para subir a versão.
- **`fdb` com o `fbclient.dll` do Firebird 2.0.1.** Pelo código do `fdb` 2.0.4, ele liga todas as funções ao carregar, e duas delas (`fb_shutdown`, `fb_shutdown_callback`) só existem do Firebird 2.5 em diante. O programa contorna isso (a função ausente vira uma que só acusa o nome, e nenhuma das duas é usada). Não havia um `fbclient.dll` 2.0 aqui para confirmar que não falta mais nenhuma.
- Banco real, com o ErgoPC aberto e fechado: se o Firebird do PC aceita a conexão por `localhost` ou direta, e como o ErgoPC se comporta com o laudo gravado por fora.
- Área de transferência nativa do Windows e a colagem no editor de laudo do ErgoPC.
- **Teste de 19/12/2026 no PC do exame** (relato de quem testou o `ErgoCDB.exe` com o banco real, depois de cópia do banco; não conferido por este repositório): o exame em Simulação foi do início ao fim, Pacientes e Laudo leram o banco real, a cópia para o Micromed saiu em RTF com acentos e o PACS respondeu. Esteira e ECG não foram lidos. Os erros achados ali (busca que exigia acento, Fazer o laudo sem o exame escolhido, tipo do laudo, FC máx. abaixo da tabela) foram tratados no código depois; a correção ainda não voltou a rodar naquele PC.
- **Cadastro de pacientes e anamnese no banco real.** Os nomes das colunas vieram dos formulários do `ErgoPC.exe` e as consultas só rodaram no Firebird 3 com o banco inventado; faltam o Firebird 2.0.1 e o tempo da busca no banco de 2 GB. Se alguma coluna da anamnese não existir no banco do PC, o exame abre sem a anamnese e a tela diz por quê.
- A aparência do painel num navegador: aqui não havia navegador para renderizar.
- Se `PSMAX`/`PDMAX`, `FCMAXPREV`, escore de Duke e os registros de pressão vêm sempre preenchidos na base do CDB.
- **Esteira e ECG pelo ErgoCDB**: nada disso tocou num aparelho. O teste com simulador só prova que o programa fala o que foi lido do `ErgoPC.exe`.
- O botão "Abrir PACS": o endereço só responde na rede interna do CDB. Falta ver se o navegador salva e preenche o login na tela de entrada do PACS Swap.

**Antes do primeiro uso de "Gravar no ErgoPC", faça uma cópia do `ERGOPC13.FDB`.**

## 6. Próximos passos possíveis

- Login automático no PACS Swap, ou envio do laudo por ele, sem passar pela tela: depende de teste dentro da rede do CDB, porque as páginas salvas não trazem os scripts do sistema.
- Fazer o exame inteiro pelo ErgoCDB (protocolo de esforço, esteira, ECG na tela, registro), na ordem em que cada parte pode ser confirmada:
  1. **Bancada da esteira KT-16**, sem ninguém em cima (`ErgoCDB bancada esteira COMn`): o quadro, as escalas e a parada foram lidos do ErgoPC ([protocolos.md](protocolos.md), item 1a) e estão em `ergocdb/esteira.py`. Falta ver a esteira obedecer, e o que ela faz se o programa morre sem mandar a parada.
  2. **Bancada do ECG USB** (`ErgoCDB bancada ecg`): abertura, comandos de início e fim e o quadro estão em `ergocdb/ecg.py` (item 2). A calibração, a escala (200 unidades por mV) e os dois filtros do ErgoPC foram lidos depois ([ecg-escala-filtros.md](ecg-escala-filtros.md)) e também estão lá, conferidos só contra aparelho simulado. Falta ver o aparelho responder, a polaridade do traçado e comparar com o traçado do ErgoPC.
  3. **Formato gravado** (blobs de traçado no banco e arquivo `.erg`): lido do executável ([formato-gravado.md](formato-gravado.md)), sem conferência contra um exame gravado. Um exame de teste sem paciente, exportado em `.erg`, fecha isso. A lista do que ainda pede descompilador está no item 5 de [protocolos.md](protocolos.md).
  4. Só então a tela do exame (estágios do protocolo, ECG ao vivo, FC, ST, PA pelo Tango+) e o registro. Esteira e ECG são equipamentos de exame em paciente: trocar o programa do fabricante pede validação em bancada de cada etapa antes do primeiro exame real.
