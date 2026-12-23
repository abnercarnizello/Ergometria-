# ErgoPC 13: protocolos recuperados por análise estática

Alvo: `ErgoPC.exe` (PE32 x86, C++Builder 2009, sha256 `5a27638a…e520ab`, ImageBase 0x400000).
Método: desmontagem das regiões de interesse com capstone e pefile, tabela de exportação do próprio EXE (1125 símbolos com nomes C++), RTTI, strings e os DFMs. Os endereços abaixo são do executável e podem ser conferidos em qualquer desmontador.
Itens 1–5: sem descompilador. Item 6: Ghidra 12.1.4 pelo REA (12/12/2026), mesmo executável (sha256 conferido).

**Nada aqui foi validado em hardware.** "LIDO" = está no código, com endereço. "INFERIDO" = interpretação. Não há dado de paciente neste arquivo.

O que virou código: `ergocdb/esteira.py` (família KT, item 1a) e `ergocdb/ecg.py` (item 2), com teste contra aparelhos simulados em `tests/teste_aparelhos.py` e teste de bancada em `ergocdb/bancada.py`. O exame inteiro (fases, estágios, FC, ST, registros) está em `ergocdb/exame.py` e `ergocdb/medidas.py`, com a tela em `web/exame.html`, conferido só em simulação: ver [exame-ao-vivo.md](exame-ao-vivo.md).

## Tabela-resumo

| Item | Estado | Confiança |
|---|---|---|
| 1a. Esteira KT 10/12/16, ATL, SATL (Inbramed) | Porta, quadro, escalas, rampa, parada: lidos | Alta no que foi lido; semântica do lado da esteira não verificável |
| 1b. Outros modelos (EG700X, Trackmaster, Centurion, RT300, KR-320, C300) | Baud/paridade, limites, temporizadores, endereços das rotinas; quadros só em parte | Média (parâmetros) / baixa (quadros) |
| 2. ECG USB Micromed (SiUSBXp) | Abertura, linha, reset, comandos de 1 letra, quadro, canais, derivações, 600 Hz, 12 bits | Alta na estrutura. Escala, calibração, filtros e mapa dos comandos: lidos depois, em [ecg-escala-filtros.md](ecg-escala-filtros.md) |
| 3. Blobs do banco e `.erg` | Layout em [formato-gravado.md](formato-gravado.md); leitores, quebras de linha, regra 2.0, TipoRegistro e Fase no item 6 | Alta no código; nada conferido contra exame gravado |
| 4. Tango+ | Porta e comandos ASCII lidos | Alta nos comandos; resposta só em parte |

---

## 1. Esteira

Classe `TEsteira` (código 0x41b200–0x41fe50), sobre o componente serial `Vacomm::TVaComm` (TMS Async32; métodos exportados, p.ex. `WriteBuf` 0x70cfd8, `SetBaudrate` 0x70e7c4, `SetParity` 0x70e810, `Open` 0x70ce5c).

### 1a. Família KT (modelo do CDB: 'KT - 16 km/h' = índice 2)

**LIDO**
- Seleção de modelo: `0x41bc34`, `switch` com tabela em 0x41bc6d (11 casos, 0–10, na mesma ordem do combo do DFM de configuração). Casos 0–4 gravam velocidade máxima em `[this+0x44]` = 10, 12, 16, 24, 30 km/h e inclinação máxima `[this+0x48]` = 26 %.
- Porta (casos 0–4, p.ex. 0x41bf72–0x41bf85): `mov dl,7 → SetBaudrate`; `xor edx,edx → SetParity`. Tabela de baud do componente em 0x82fda8: índice 7 = **9600**. Paridade 0 = nenhuma. Bits de dados e de parada não são alterados: valem os padrões do construtor do TVaComm (0x70c17b `[+0xaa]=4` → tabela 0x82fde8 → **8 bits**; 0x70c185 `[+0xab]=0` → **1 stop**). Controle de fluxo: padrão do `TVaFlowControl` (construtor 0x711c34 zera tudo) = sem handshake, DTR e RTS desabilitados. Nome do dispositivo com prefixo `\\.\` (UTF-16 em 0x70c534), `CreateFileW` em 0x70c670.
- Temporizador: `push 0xA5` (165 ms) com callback `0x41bb30` (0x41bfcb–0x41bff4).
- Quadro periódico (callback 0x41bb30, só enquanto `[this+0x68]`≠0):
  ```
  0041bb4d  mov byte ptr [esp], 0xa0
  0041bb79  mov dl, byte ptr [ebx+0x66]   ; velocidade bruta (byte baixo)
  0041bb81  mov byte ptr [esp+1], dl
  0041bb85  mov cl, byte ptr [ebx+0x64]   ; inclinação bruta
  0041bb88  mov byte ptr [esp+2], cl      ; eax=3
  0041bb95  call VaComm.WriteBuf
  ```
  KT-10/12/16 e KT-ATL: **3 bytes `A0 VV II`**. KT-SATL (modelo 4, 0x41bb59): **4 bytes `A0 VVhi VVlo II`**. Sem checksum, sem terminador.
- Escala de velocidade: `SetVelocidade` 0x41b878: modelos 0,1,2 multiplicam por 15.0 (const 0x41ba44 = `00 00 70 41`); demais por 10.0 (0x41ba4c). Confirmado pela conversão inversa em 0x41bbb0 (extended 1/15 em 0x41bbd4) e 0x41bbc0 (0,1 em 0x41bbe0). Logo KT-16: `VV = km/h × 15` (16 km/h = 240 = 0xF0).
- Rampa: `SetVelocidade` não escreve na porta; calcula sentido ±1 (`[this+0x30]`) e nº de passos (`[this+0x34]`). A cada tique de 165 ms o valor bruto anda 1 unidade (0x41bb42–0x41bb4a). Equivale a ≈0,40 km/h por segundo nos KT-10/12/16.
- Inclinação: `SetInclinacao` 0x41ba50, ramo padrão 0x41bb04: `II = trunc(% × 2.0 + 0.5)` (consts 0x41bb28/0x41bb2c). Sem rampa no software. Máx. 26 % → 52.
- Parar/zerar: `0x41b6d0` desliga os temporizadores e, para KT, envia **um byte `AA`** (`mov dl,0xaa → WriteChar`, 0x41b76d), depois zera os valores brutos. É chamada logo após abrir a porta (0x41b68a).
- Ligar/desligar: `0x41b7e0` abre a porta se preciso e habilita/desabilita o temporizador de 165 ms.
- Leitura: nos casos 0–4 nenhum manipulador de recepção é atribuído (os casos 5–10 atribuem 0x41d060 a `[VaComm+0x100]`). A "velocidade atual" exibida é calculada do valor enviado.

**INFERIDO**
- `A0` = cabeçalho "ajustar velocidade/inclinação"; `AA` = parada/reset. O envio contínuo a cada 165 ms sugere que a esteira espera quadro periódico (watchdog), mas isso não está no código do PC.
- Não existe comando separado de "partir" nem de "emergência" no caminho KT: partir = começar a enviar `A0` com velocidade > 0; parada = `AA`.
- Nome da porta `\\.\COMn` (só o prefixo foi lido).

**NÃO recuperado**
- O que a esteira responde (o ErgoPC não lê). Comportamento do firmware a quadros fora de faixa. Se o conversor USB-serial exige DTR/RTS ativos.

### 1b. Outros modelos

**LIDO** (casos do mesmo `switch`; baud pela tabela 0x82fda8; paridade 2 → DCB.Parity=2, par)

| Idx | Modelo (ordem do DFM) | Vel. máx / mín | Incl. máx | Serial | Temporizador → callback | Parada em 0x41b6d0 |
|---|---|---|---|---|---|---|
| 5 | EG700X | 16,04 / – | 25 | 4800 8N1 | 500 ms → 0x41cc2c | byte `A1` |
| 6 | Trackmaster | 19,2 / 2,4 | 22 | 9600 8N1 | – (rotinas 0x41c72c, 0x41c878, 0x41cb38) | byte `AA` |
| 7 | Centurion | 18 / 1,5 | 26 | 9600 8E1 | 1000 ms → 0x41dbc8 | rotina 0x41db0c |
| 8 | RT300 Pro | 25 / 1,5 | 25 | 4800 8E1 | 1500 ms → 0x41df1c | rotina 0x41e4e4 |
| 9 | KR-320 | 20 / 0,5 | 20 | 4800 8N1 | 1500 ms → 0x41f4a0 | rotina 0x41eba4 |
| 10 | Centurion 300 | – | 26 | 9600 8N1 | 1000 ms → 0x41f648 | rotina 0x41f740 |

Todos estes atribuem o manipulador de recepção 0x41d060 e chamam `SetControlDtr(0)`/`SetControlRts(0)`. Constantes vistas: Trackmaster grava `C0`, `A2`, `A4 '0' '0' '0' '0'` num buffer em `[this+0x88]` (0x41c74b–0x41c859); Centurion 300 monta `02 54 00 00` (0x41f772) e passa por 0x41f794. RTTI mostra filas `TEsteira::Comando` e `TEsteira::KR320_Comando`. Centurion 300 por USB é CP210x (VID_14E6 PID_0005, `MMDC300.inf`), ou seja, porta COM virtual.

**INFERIDO**: Trackmaster segue o protocolo público de bytes A0–A4/C0 com 4 dígitos ASCII.
**NÃO recuperado**: quadros completos, checksums e parser de resposta destes seis modelos (rotinas localizadas, não lidas).

---

## 2. ECG USB Micromed

Classe `TEletro` (`TEletro.cpp`, código ≈0x46b000–0x4718d4). Transporte abstrato com duas implementações: vtable 0x7f5580 (USB/SiUSBXp) e 0x7f5520 (serial COM). Ordinais do import resolvidos contra a `SiUSBXp.dll` da instalação.

**LIDO**
- Identificação (0x470c2c): `SI_GetNumDevices`; para cada índice `SI_GetProductString(i, buf, 3)` comparado com `"14e6"` (0x7f4c29) e `(i, buf, 4)` com `"0004"` (0x7f4c2e); depois `(i, buf, 0)` e `SI_Open(i, &h)`. Bate com `MMDECG.inf` (USB\VID_14E6&PID_0004).
- Configuração após abrir (0x470d61–0x470db3):
  ```
  SI_SetFlowControl(h, 0,1,1,0,0,0) ; Sleep(50)
  SI_SetFlowControl(h, 0,0,0,0,0,0)
  SI_SetBaudRate(h, 0x38400)          ; 230400
  SI_SetLineControl(h, 0x0800)        ; Sleep(200)
  ```
  `SI_SetTimeouts` não é importado. Fechar (0x470de4): `SI_FlushBuffers(h,1,1)` + `SI_Close`. Reset (0x470e90): `SI_SetFlowControl(h,0,0,1,0,0,0)`, Sleep(10), tudo 0, Sleep(200); em falha, fecha/reabre e reinicia o dispositivo via SetupDi (`CSetupDIMgr`).
- Leitura/escrita: `SI_Read(h, buf, n, &lidos, &overlapped)` (0x470e28) com `WaitForSingleObject(…,100)`/`GetOverlappedResult`; `SI_Write` (0x470e4c); escrita de 1 byte (0x470e70); `SI_CheckRXQueue` (0x471030).
- Comandos = **1 byte ASCII**, despachados por `TEletro::Comando(código)` em 0x46d01c:

  | Código | Byte | Contexto lido |
  |---|---|---|
  | 10 | `O` | limpa 13 buffers, estado de aquisição (0x14), flush antes |
  | 20 / 120 | `P` | parar; flush, Sleep(100) |
  | 110 | `O` | estado 0x1E: soma 256 quadros por canal (medida de offset) |
  | 130 | reset, (`B` se `[this+0x60]`), `O` | reinício |
  | 50 | `B` | `[this+0x60]=1` (amostras passam a ser zeradas, 0x46e7e7) |
  | 60 | `A` se USB, senão `B` | `[this+0x60]=0` |
  | 70, 80, 90, 100, 140, 150 | `S`, `U`, `Z`, `C`, `F`, `G` | só o envio |
  | 160 / 170 | `J` / `K` | `J` quando chega amostra 0x000 ou 0xFFF; `K` após contagem regressiva |
  | 180 | `L` | também enviado após reset se `[dev+0xc]==1` |
  | – | `I` | sincronismo: envia `I` e lê 1 byte até 20 ecos `I` seguidos; 1500 ms → erro 0x3C (0x46ce4c) |
  | – | `E` | espera eco `E` (0x46cf5c) |
- Quadro recebido (thread USB 0x46e684, máquina de estados em `[this+0x3b0]`):
  `55 AA` + palavras de 16 bits little-endian. Em cada palavra: **bits 0–11 = amostra, bits 12–15 = canal** (0x46e75d–0x46e78f). Amostra = `(w & 0xFFF) − 0x800` (0x46e83a–0x46e83f), menos offset do canal `[this+0x1f8+2c]`, vezes ganho Q20 `[this+0x1c4+4c]` (`imul` + `sar 0x14`; ganho inicial 0x100000 = 1,0). O quadro termina na palavra de canal 8 e volta a esperar `55 AA`.
- Mapa de canais (0x46e796–0x46e7d9): 0→0, 1→1, 3..8→6..11, 2 e >8→12. Derivações calculadas a cada quadro (0x46eb34): `[2]=[1]−[0]`, `[3]=−[0]/2−[1]/2`, `[4]=[0]−[1]/2`, `[5]=[1]−[0]/2`. Total de 13 buffers int16 circulares.
- Taxa: 0x4b7541–0x4b755e: tipo de aparelho 2 (USB) → `push 0x258` (**600 Hz**); outro → `0x12c` (300 Hz). Buffer = 2200 × (f/300) amostras (0x4a2bbc).
- Variante serial do mesmo aparelho (0x470978): `CreateFileA`, 57600 (0xE100) 8N1, DTR/RTS habilitados, `SetupComm(0x8000, 0x40)`, timeout de leitura total 300 ms; reset por CLRDTR/CLRRTS, 50 ms, SETRTS/SETDTR, 50 ms (0x470b90). Thread própria em 0x46dff8.

**INFERIDO**
- Índices 0=DI, 1=DII, 2=DIII, 3=aVR, 4=aVL, 5=aVF, 6–11=V1–V6 (as fórmulas são exatamente as de Einthoven/Goldberger); 12 = canal auxiliar. Aparelho mede 8 canais (I, II, V1–V6), ADC de 12 bits.
- `O` inicia e `P` encerra o envio; `I`/`E` são testes de eco; `J`/`K` aceleram a recuperação de linha de base na saturação; `B`/`A` ligam/desligam um modo de teste/bloqueio.
- Significado dos argumentos de `SI_SetFlowControl` (pulso de RTS+DTR = reset do aparelho) e `0x0800` = 8N1: pela documentação pública da SiLabs, não conferida aqui.

**Lido depois** (em [ecg-escala-filtros.md](ecg-escala-filtros.md)): a calibração inteira (0x46d60c), a escala de 200 unidades por mV, os dois filtros com os coeficientes e o ponto de envio de cada comando de uma letra.

**NÃO recuperado**: o que o aparelho faz por dentro com `S Z C U F G J K L` (não está no executável; só a bancada mostra). Parser da variante serial (0x46dff8), que o CDB não usa.

---

## 3. Dados gravados

**LIDO** (DFM `TPDATAMODULEERGOPCFIREBIRD`): RITMO tem `Ritmo_1..13` e `Media_1..13` (blobs); REGISTROS tem `Amostras`, `Medias`, `Cores`, `NivelPTJ`, `InclST`, `NivelST`, `AmplR`, `Sensibilidade` (blobs) e `ComprimentoMedias` (smallint); REGISTROSRITMO tem `Amostra`; ERGOMETRIAS tem `AmostrasFC`, `AmostrasST`, `Laudo`. A classe `TSerializacaoDeExame` (unidade termina em 0x4b5ea4) usa `TMemoryStream`; filtro "Provas do ErgoPC (*.erg)". Há zlib ligado ao executável (`EZlibError`).

**INFERIDO**: os 13 blobs por linha correspondem aos 13 buffers int16 do item 2 (mesma contagem; leitor 0x46d3dc usa `movsx word`), a 600 Hz no USB.

**Lido depois** (em [formato-gravado.md](formato-gravado.md)): os blobs são int16, int32 ou float32 crus, sem cabeçalho e sem compressão, com tamanhos fixos pela frequência; o `.erg` é texto UTF-16 com os blobs embutidos. Nada conferido contra um exame gravado.

---

## 4. Tango+ (classe `TTango`, métodos exportados)

**LIDO**
- Construtor 0x659614: porta 1, `SetBaudrate(7)` = 9600, `SetParity(2)` (DCB.Parity=2, par), `SetDatabits(4)` = 8 bits. `Abrir` (0x65a154) abre e ativa DTR e RTS; `Fechar` os desativa.
- `Enviar` (0x65a4ac) = `WriteText`. Comandos (strings terminadas em `\n\r`): `IniciarTeste` → `INIT`; `FinalizarTeste` → `ENDD`; `IniciarMedida` → `STRT`; `UltimaMedida` → `DATA`; `PararMedida` → `STOP`; `Limpar` → `CLRR`.
- Resposta (`pSerialRxChar` 0x659838): lida por `ReadBuf`, separada em linhas por 0x0A, com campos numerados 1–4; compara com `INITR\n\r00000\n\r00000\n\r00000\n\r` e `0000T`.

**INFERIDO**: campos = sistólica, diastólica, FC. **NÃO recuperado**: posição exata de cada campo e códigos de erro. Conferir no aparelho se a paridade par é a que ele está usando.

---

## 5. O que falta, e por onde sai

Estado em 12/12/2026. Os itens 5 e 6 abaixo e o nome das medidas de ST (item 3) foram resolvidos pelo descompilador: ver item 6 deste documento. Os itens 1, 2, 4 e 7 continuam abertos. Depois disso, QRS, FC, batimento médio e cálculo do ST foram lidos por desmontagem em [ecg-qrs-st.md](ecg-qrs-st.md), e protocolos, máquina de estados, registros, pressão e fórmulas de VO2 em [exame-sequencia.md](exame-sequencia.md); o que cada um deixa em aberto está no fim de cada documento.

**Para o descompilador** (lógica longa, ruim de seguir instrução a instrução). É o que a tela do exame precisa:

1. Detecção de QRS e cálculo da FC: `TEletro`, do fim de quadro `0x46eb34` em diante; a FC fica em `[this+0x404]`.
2. Batimento médio: como `[this+0x74+4c]` é montado e alinhado, a sentinela 10000, e de onde saem os índices de linha de base, ponto J e J+X (`[this+0xb0]`, `[0xb4]`, `[0xb8]`).
3. Medidas de ST: rotina `0x4700d0`–`0x47038b` (os nomes dos quatro campos foram inferidos, não confirmados).
4. Máquina de estados do exame e protocolos (Bruce, Ellestad e os demais): o formulário principal (`FormActivate 0x4b7468`, início `0x4e322c`, relógio `0x4cbeec`, estado em `[obj+0xb64]`, valores 0x1e e 0x28 vistos); onde ficam os estágios (tempo, velocidade, inclinação) e como a troca de estágio chama a esteira.
5. Leitores do que foi gravado: `0x455653` (impressão; como deduz o comprimento de `REGISTROS.Amostras`) e `0x46c26f` (Sensibilidade e Cores). Valores válidos de `TipoRegistro` e `Fase`.
6. `.erg`: bytes das quebras de linha (constantes em `0x4afca8`), saltos `0x4b3c88` e `0x4b3cf8`, regra de campos da versão 2.0 (`0x4b32ef`) e a renumeração na importação (`0x4b4ffc`).
7. Resposta do Tango+ (posição dos campos e códigos de erro).

**Não sai do executável, só da bancada ou do PC do exame:**

- O que o aparelho de ECG faz com `S Z C U F G J K L`, a polaridade do traçado e se o canal auxiliar vem mesmo no quadro.
- Se a esteira obedece ao quadro lido, e o que ela faz se o programa morre sem mandar a parada.
- Tipos de coluna e subtipos de blob do banco: `isql -x` com o Firebird 2 do próprio PC do exame (o Firebird 3 não abre ODS 11).
- Um exame de teste sem paciente, exportado em `.erg`, para comparar byte a byte com [formato-gravado.md](formato-gravado.md).

---

## 6. Achados do descompilador (Ghidra 12.1.4 via REA)

Sessão REA sobre o mesmo `ErgoPC.exe` (sha256 `5a27638ada888420fbd7821cad3a495e0bab3973614e9cc77b4a14cc37e520ab`), provedor `ghidra`, análise padrão. Pseudocódigo do Ghidra, não fonte original. Handlers sem função criada pelo Ghidra (só referenciados pela tabela de métodos publicados) foram lidos por desmontagem. Nada conferido em exame gravado nem no aparelho.

### 6.1 Escala: as quatro medidas de ST têm nome e unidade

**LIDO** (impressão do registro, `0x4528c8`; strings em `0x7edc68`–`0x7edd18`): a folha mostra duas medidas escolhidas na configuração (`[[0x839e3c]+0xe70]` e `[+0xe74]`), cada uma por um `switch`:

| Índice | Campo do banco (REGISTROS) | Rótulo impresso | Origem no TEletro |
|---|---|---|---|
| 0 | `AmplR` | `AmpR` | `[+0xf4]` |
| 1 | `NivelST` | `STY` | `[+0x15c]` |
| 2 | `NivelPTJ` | `STJ` | `[+0x128]` |
| 3 | `InclST` | `InclST` | `[+0x190]` |

Unidade: se `[[0x839e3c]+0xea8]==0` o sufixo é `mV`; senão os valores (exceto InclST) são multiplicados por 10,0 e o sufixo é `mm` (laços entre `0x4541b9` e `0x45427e`). InclST leva `mV/s` (string `"  mV/s  mm/mV"`). Formato `#,##0.00`.

Consequência: os float32 gravados em AmplR/NivelST/NivelPTJ estão **em mV** (×10 = mm só a 10 mm/mV) e InclST em mV/s. `STJ` = ST no ponto J; `STY` = ST no ponto Y (J+X). Isso confirma a leitura de [ecg-escala-filtros.md](ecg-escala-filtros.md) §1 (200 unidades = 1 mV) e substitui a nomeação "inferida" dos quatro campos de lá.

### 6.2 Filtros: onde a interface liga e desliga

**LIDO** (métodos publicados resolvidos pela tabela RTTI do formulário principal):

| Handler | Endereço | Efeito |
|---|---|---|
| `pMenuItemFiltroRedeClick` | `0x4bcf9c` | sincroniza menu/botão/checkbox; `TEletro[+0x68]` ← estado (`0x4bd005`); config `[[0x839e3c]+0xec8]` ← estado; `[cfg+0xec4]=1` (config alterada) |
| `pMenuItemFiltroMuscularClick` | `0x4bd03c` | idem para `TEletro[+0x69]` (`0x4bd09e`) e `[cfg+0xec9]` |
| `pCheckBoxFiltroRedeClick` | `0x4bcdc8` | chama o handler comum e marca `[cfg+0xec4]=1` |

`TEletro` fica em `[form+0xb5c]`. A escolha persiste na configuração (`0xec8` rede, `0xec9` muscular) e é gravada em cada registro (`FILTRO60HZ`, `FILTROMUSCULAR`, `0x46f5c0`). Não há outro filtro no caminho de impressão: a rotina `0x4528c8` desenha o buffer gravado sem filtrar (desenho em `0x444148`).

### 6.3 Traçado gravado (REGISTROS): quem grava, quem lê

**LIDO**
- Criação do registro: `0x4ceaac(form, tipo)`, chamada por `pBotaoRegistroCurtoClick` (`0x4ce7f8`, **tipo 0**), `pBotaoRegistroLongoClick` (`0x4ce8e8`, **tipo 1**) e `pBotaoRegistroDeRepousoClick` (`0x4ce9d8`, **tipo 2**). Faz `Append` no REGISTROS e preenche: NumeroExame; NumeroRegistro = RecordCount+1; **TipoRegistro = tipo**; minutos/segundos do exame (`[form+0xb7c]`, `[+0xb7e]`) e a hora codificada; contador `[form+0xb84]`; **Fase = `[form+0xb64]`** (estado do exame); velocidade e inclinação (float); estágio; texto do protocolo; o campo em `+0x220` do data module recebe 1 se tipo 2 (repouso), senão `[form+0xbf4]`; Sensibilidade (13 bytes, getter `0x46f588`) e Cores (13 dwords de `[cfg+0xd1c]`). Por fim liga `TEletro[+0x4a9]` (`0x46f59c`).
- A thread de aquisição (`0x46c174`, laço principal do TEletro; o `0x46c26f` citado antes está aqui, não é leitor) vê `[+0x4a9]`, chama `0x46f5c0` (amostras, médias, medidas, FC, filtros) e posta `0x81F4` com wParam `0xFA`. O despacho `0x4e4ecc` → `0x4b6f6c` → `0x4cfe94` faz o `Post` (se o dataset estiver em edição/inserção). A mesma thread manda o comando 130 (reinício) após 50 leituras vazias seguidas (`0x7f4acc` > 0x32).
- Leitor da impressão (`0x4528c8`): `Amostras.SaveToStream` (`0x455658`) e cópia de **26·A bytes fixos** (`A·0x1a`, `0x4717c0`); derivação d começa em `d·2·A`. `Medias`: 26·B bytes (`0x455d9c`), comprimento útil de `ComprimentoMedias`. Sensibilidade: 13 bytes; Cores: 0x34 bytes, zeradas se o blob vier vazio ou `[cfg+0xed2]==0`. O canal da tira longa é o valor do campo `+0x220` (deslocamento `canal·2·A`).
- Desenho (`0x444148`): para no primeiro valor **10000** da série. A sentinela vale para qualquer traço desenhado, não só para a média.

**INFERIDO**
- TipoRegistro 0 = curto, 1 = longo, 2 = repouso (nomes dos botões). O campo `+0x220` é o canal de ritmo (repouso fixa 1 = DII).
- Fase 0x1E (30) = esforço e 0x28 (40) = recuperação: só esses dois valores aparecem nas comparações (`0x4cbeec`, `0x4cfe94`, `0x4ceaac`); valores < 0x28 são pré-recuperação. Outros valores não foram enumerados.
- Para a impressão, `Amostras` deve ter 13 blocos de A amostras; um registro de 12 ou 3 derivações será lido com os blocos fora de posição. A resposta para L ≠ A: o leitor não usa o tamanho do blob, usa A.

### 6.4 Arquivo .erg: o que faltava

**LIDO**
- Quebras de linha: as constantes de `0x4afca8` vêm de strings ANSI em `0x81416a` = `0A 0A 0A` e `0x81416e` = `0A 0A`, convertidas para UnicodeString. No arquivo: **LF puro** (`0A 00` em UTF-16LE), sem CR.
- `0x4b3c88` (pula espaços): na leitura, descarta LF, CR, espaço e TAB antes de um bloco e recua 1 caractere. Logo o importador também aceita CRLF e indentação entre blocos.
- `0x4b3cf8` (ressincronização): após erro num bloco, lê caracteres até achar de novo a sequência `\n\n\n` e continua do próximo registro.
- Bloco de tabela `0x4b2c38`: pula espaços, lê até `;`, exige prefixo `Tabela` (senão "Bloco de tabela não começa com 'Tabela'. O bloco será rejeitado."), índice = `StrToInt` do resto (`0x50d678`), lê o nº de campos. Se diferente de `FieldCount`: com versão `2.1` é erro; com versão `2.0` (string `0x8147fc`) só passa se for a tabela **1 (Exames)** com **exatamente 1 campo a menos**. Depois exige `\n\n` e lê cada campo (`0x4b3e74`).
- Conflito de paciente na importação `0x4b4ffc`: lê `Nome` e `DataNascimento` do registro importado e abre um diálogo. Opção 0: `Locate('Nome;DataNascimento')` na base e usa o `Numero` do paciente existente. Opção 1: renomear; se o novo nome ainda colide, pergunta "Tentar resolver novamente?"; se não colide, grava o novo Nome. Cancelar ou erro: "A importação foi cancelada."

**INFERIDO**: o campo que falta na versão 2.0 de Exames é `Numero` (a única coluna de EXAMES preenchida depois por `UPDATE EXAMES SET NUMERO=NUMEROEXAME`). Não confirmado em `0x4b3e74`.

**Ainda aberto**: detecção de QRS e FC, batimento médio, cálculo das medidas de ST (só os nomes foram resolvidos), máquina de estados e protocolos, resposta do Tango+ (itens 1, 2, 3 em parte, 4 e 7 do item 5).

## 7. Lido depois do item 6

- [ecg-qrs-st.md](ecg-qrs-st.md): detector de QRS (`0x46c810`), FC pela média dos últimos 8 RR, batimento médio em blocos de 16, pontos fixos do ST (isoelétrica 56,7 ms antes do R, J 60 ms depois, Y a 80 ms do J por padrão) e as quatro medidas em mV e mV/s.
- [exame-sequencia.md](exame-sequencia.md): os 18 protocolos de fábrica (tabelas PROTOCOLOS e ESTAGIOS do banco), fases 0, 5, 10, 20, 30 e 40, troca de estágio, rampa, recuperação, registros automáticos, disparo e leitura do Tango+ e fórmulas de VO2 e MET. A FC máxima prevista não foi localizada.
