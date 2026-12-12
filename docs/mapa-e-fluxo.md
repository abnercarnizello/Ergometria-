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

## 4. Fluxo único (`Ergometria.bat`)

Um duplo clique:

1. Abre o ErgoPC, se ainda não estiver aberto. **Exame, ECG e esteira continuam no ErgoPC.**
2. Abre o gerador em `http://localhost:47600/`, já ligado ao banco do ErgoPC.
3. No gerador, "Exame do ErgoPC" lista os 40 exames mais recentes. Ao escolher um, aparecem FC máxima atingida e prevista, PA pré e máxima, duração, protocolo, MET e VO2, e o % da FC máxima entra no laudo sozinho. Em medicina nuclear, o % da FC na injeção é calculado sobre a mesma FC prevista.
4. "Copiar p/ Micromed" põe o laudo formatado direto na área de transferência (bipe); é só colar no ErgoPC. Não precisa mais do `Auxiliar_Micromed.bat` nem da pasta Downloads.
5. "Abrir PACS" abre o PACS Swap do CDB na tela de entrada, para conferir o impresso capturado e finalizar. O endereço vem no lançador e pode ser trocado no `ergometria.ini`. Login e senha ficam por conta do navegador do PC do exame (a tela de entrada tem campos comuns de usuário e senha, que o navegador se oferece para salvar); o programa não lê nem guarda a senha.
6. "Copiar laudo" continua servindo a Central de Laudos.

Decisões:

- **Só leitura no banco do fabricante.** A consulta roda em `SET TRANSACTION READ ONLY`, pelo `isql.exe` que já vem com o Firebird do ErgoPC. Nada é instalado.
- **O nome do paciente serve só para conferir o exame na tela.** Não entra no texto do laudo, não é gravado em disco e não sai do computador.
- **O servidor atende só `localhost`**, e a gravação na área de transferência exige um cabeçalho que outra página do navegador não consegue enviar.
- Aberto direto pelo arquivo (`gerador.html`, sem o lançador), o gerador funciona como antes.

## 5. O que foi testado e o que falta

Testado neste ambiente (Linux): o PowerShell do lançador rodando em `pwsh` 7.4, `isql` do Firebird 3 contra um banco inventado com as mesmas tabelas (`tests/banco_sintetico.sql`), a consulta em transação só de leitura, a recusa de gravação sem o cabeçalho, e o caminho inteiro exame → % da FC → RTF com o gerador rodando em jsdom. `node tests/teste.mjs` confere a leitura da saída do `isql`.

Não testado, depende do PC do exame:

- Windows PowerShell 5.1 e a abertura da porta `47600` sem administrador.
- `isql.exe` do Firebird 2.0.1 contra o banco real, com o ErgoPC aberto.
- Área de transferência e colagem no editor de laudo do ErgoPC (a rotina é a mesma do `Auxiliar_Micromed.bat`).
- A aparência do painel novo num navegador: aqui não havia navegador para renderizar.
- Se `PSMAX`/`PDMAX` e `FCMAXPREV` vêm sempre preenchidos na base do CDB.
- O botão "Abrir PACS": o endereço só responde na rede interna do CDB. Falta ver se o navegador salva e preenche o login na tela de entrada do PACS Swap.

## 6. Próximos passos possíveis

- Curva de PA e FC por estágio (`REGISTROSPRESSAO`) no painel.
- Login automático no PACS Swap, ou envio do laudo por ele, sem passar pela tela: depende de teste dentro da rede do CDB, porque as páginas salvas não trazem os scripts do sistema.
- Gravar o laudo direto em `ERGOMETRIAS.LAUDO`, sem colar. É escrita no banco do fabricante e precisa de teste com o ErgoPC fechado e aberto.
- Substituir a captura de ECG e o controle da esteira por código próprio: exige descompilar (Ghidra), capturar o tráfego USB e serial no PC do exame e testar com o equipamento.
