# ECG USB Micromed (ErgoPC 13): escala, filtros e comandos

Complemento da seção 2 de [protocolos.md](protocolos.md). Análise só estática de `ErgoPC.exe` (PE32, ImageBase 0x400000), por desmontagem e com um emulador mínimo de x86 para tirar os coeficientes dos filtros das próprias rotinas. Nenhum dado de paciente foi lido. **Nada aqui foi conferido no aparelho.** Os pontos decisivos (fórmula do ganho, pulso de 200, divisor 200,0, coeficientes, sequência da calibração, mapa dos comandos) foram relidos uma segunda vez, de forma independente.

Convenção: **LIDO** = a instrução ou constante está no binário, no endereço citado. **INFERIDO** = conclusão a partir do que foi lido. **NÃO recuperado** = não achei ou depende de análise dinâmica / firmware.

Offsets `[this+...]` referem-se ao objeto `TEletro`.

---

## 1. Escala (unidades por mV)

### LIDO

**a) A calibração normaliza o degrau do aparelho para 200 unidades.** Rotina `0x46d60c` (chamada só de `0x4e33d8`, dentro da inicialização `0x4e322c`, que vem de `FormActivate` `0x4b7468`). Para cada canal c em {0, 1, 6..12}:

```
0046df01  mov  esi, [ebx+ecx*4+0x318]     ; soma de 256 quadros com o degrau (após 'U')
0046df08  mov  eax, [ebx+ecx*4+0x378]     ; soma de 256 quadros de referência (após 'C')
0046df0f  sub  esi, eax
0046df1b  sar  esi, 8                     ; delta = (somaU - somaC) / 256
0046df1e  cmp  esi, 0x190                 ; delta > 400  -> erro
0046df26  cmp  esi, 0x64                  ; delta < 100  -> erro
0046df2b  mov  dword [ebx+ecx*4+0x1c4], 0x100000   ; ganho 1,0 e [this+0x44]=0x5a
0046df41  mov  eax, 0xc800000             ; 200 << 20
0046df46  cdq
0046df47  idiv esi
0046df49  mov  [ebx+ecx*4+0x1c4], eax     ; ganho Q20 = 200 * 2^20 / delta
```

No USB (`[this+0x428]==2`) a conta do degrau muda de sinal: `delta = (-somaU - somaC)/256` (`0x46dee0`–`0x46defc`, `neg esi`). Só a conta: o caminho do monitor (`0x46e836`–`0x46e879`) não inverte a amostra, faz `((w & 0xFFF) - 0x800 - offset) * ganho / 2^20` com ganho positivo. A polaridade do traçado no aparelho fica para a bancada.

- Offset: `offset[c] = soma[c] / 256` com entrada em base (`B`), `0x46d8c4`–`0x46d9dc` (`sar 8`); os slots 2..5 copiam o offset do canal 0.
- Erro de calibração (`[this+0x44]=0x5a`) também se `offset[c] > 200` (0xC8) ou `somaC[c] > 0xC800`.
- Antes da calibração: offsets = 0, ganhos = 0x100000.

**b) Pulso de 1 mV sintético = 200 unidades.** Botão `pBotao1mVClick` (`0x4d0d70`) chama `0x46fb80`, que faz `[this+0x400]=1`. No fim de cada quadro (`0x46eb34`…) uma máquina de estados escreve em todos os canais:

```
0046ed07  mov  word ptr [ecx+eax*2], 0xc8   ; estado 1: amostra = 200
```

Estados 0 e 2 escrevem 0, estado 3 encerra (`0x46ec67`–`0x46ed35`). O estado avança a cada 780·k incrementos de `[0x7f4afc]` (13 por quadro), isto é, 60·k quadros = 200 ms.

**c) A sensibilidade é aplicada na amostra gravada no buffer.** `[this+0x3cc+4c]` (padrão 10 em `0x46ba8d`; setter `0x46f570`, getter `0x46f588`; DFM `pComboBoxSensibilidade`: '5 mm/mV', '10 mm/mV', '20 mm/mV'):

```
0046ed4d  sar  word ptr [eax+edx*2], 1     ; sensibilidade 5  -> amostra / 2
0046ed59  cmp  ecx, 0x14
0046ed6a  shl  word ptr [edx+ecx*2], 1     ; sensibilidade 20 -> amostra * 2
```

**d) Medidas em mV dividem por 200,0.** Rotina de medida em `TEletro` (≈`0x4700d0`–`0x47038b`), sobre o batimento médio `[this+0x74+4c]`. Constante float32 `[0x7f4b04]` = 200,0:

```
00470255  fild dword [ebp-0x38]
00470258  fdiv dword [0x7f4b04]     ; (máx na janela - base) / 200  -> [this+0xf4+4c]
0047026e  fdiv dword [0x7f4b04]     ; (amostra[J] - base) / 200     -> [this+0x128+4c]
0047027d  fdiv dword [0x7f4b04]     ; (amostra[J+X] - base) / 200   -> [this+0x15c+4c]
0047029c  fdiv dword [0x7f4b04]     ; fs/200 * delta / X            -> [this+0x190+4c] (inclinação)
```

Depois corrige a sensibilidade: ×2,0 (const `0x47038c`) se 5 mm/mV, ×0,5 (const `0x470390`) se 20 mm/mV (`0x4702bd`–`0x470347`). Índices: base `[this+0xb0]`, ponto J `[this+0xb4]`, X `[this+0xb8]`. X conforme o modo `[this+0xbc]`: 0 → fs·60/(16·FC), 1 → fs·60/(8·FC), 2 ou FC=0 → 24·`[struct+4]` (FC em `[this+0x404]`).

**e) Tela: 200 unidades por cm.** `TMMDCalibradorMonitor` (global `[0x8392c4]`, rotinas `0x786ab0` e `0x787692`):

- `PxPorCm_Altura [+0x3e8]` = VERTRES / (0,1 · VERTSIZE) (extended 0,1 em `0x786b94`); `PxPorCm_Largura [+0x3ec]` idem.
- `TaxaAmplitudeVideo_Amostra [+0x3dc]` = **200,0 / PxPorCm_Altura** (float 200,0 em `0x786ba0` e `0x78774c`).
- `EscalaDeDescarte [+0x3e0]` = TaxaDeAmostragem / (2,5 · PxPorCm_Largura) (float 2,5 em `0x786ba4`):

```
00786b60  fld   dword [0x786ba4]        ; 2,5
00786b66  fmul  dword [ebx+0x3ec]
00786b6c  fdivp st(1)
00786b6e  fstp  dword [ebx+0x3e0]
```

O acessor `0x43e998` devolve a taxa de amplitude; em `0x49e3fb` o desenho faz `fild amostra; fdivrp` (pixels = amostra ÷ taxa).

### INFERIDO

- **200 unidades = 1 mV = 10 mm** após ganho, na sensibilidade 10 mm/mV: **5 µV por unidade**, 20 unidades por mm de traçado. Sustentado por três leituras independentes (pulso "1mV" = 200; medidas ÷ 200,0; tela 200 unidades/cm) e pela velocidade 25 mm/s implícita no 2,5 cm/s da `EscalaDeDescarte`.
- Buffers gravados já escalados: 100 / 200 / 400 unidades por mV em 5 / 10 / 20 mm/mV.
- O degrau de calibração do aparelho (`U` − `C`) vale 1 mV. ADC bruto aceito: 100 a 400 contagens/mV (ganho 2,0 a 0,5); nominal provável 200 contagens/mV.
- `[this+0xf4]` = amplitude de R, `[0x128]` = ST no ponto J, `[0x15c]` = ST em J+X, `[0x190]` = inclinação do ST em mV/s. Os nomes dos campos não foram confirmados por RTTI/DFM.

### NÃO recuperado

- Contagens brutas do ADC por mV do hardware (depende do aparelho; o programa mede a cada ativação).
- Nomes publicados dos quatro campos de medida e o código de desenho nos demais chamadores de `0x43e998` (`0x4ad7e1`, `0x4ad811`, `0x4adf35`, `0x4af407`), não lidos em detalhe.

**Confiança:** alta para 200 unidades/mV e para a fórmula de ganho/offset; média para a nomeação das medidas.

---

## 2. Filtros

### LIDO

**Ordem no caminho de aquisição** (USB `0x46e684`; a rotina serial `0x46e0xx` tem a mesma estrutura): amostra − offset → × ganho Q20 → filtro muscular (se `[this+0x69]`) → filtro de rede/linha de base → buffer.

```
0046e221  imul dword [ebx+edx*4+0x1c4]
0046e231  sar  eax, 0x14
0046e238  mov  cl, [ebx+0x69]
0046e253  call 0x4ab128                 ; muscular, objeto [this+0x474+4c]
0046e275  call dword [edx+8]            ; rede + linha de base, objeto [this+0x440+4c]
0046e151  mov  al, [ebx+0x68]           ; 0 -> grava a 2ª saída (amostra crua atrasada)
```

**Construção** (init de `TEletro`, ≈`0x46c4d6`–`0x46c71e`), um par de objetos por canal:

| fs | rede | ctor | vtable | classe (RTTI) | processa |
|---|---|---|---|---|---|
| 300 | 60 Hz | `0x4aa898` | `0x81344c` | `TFiltro60Hz` | `0x4aa9b4` |
| 300 | 50 Hz | `0x4abd18` | `0x813c90` | `TFiltro50Hz` | `0x4abe34` |
| 600 | 60 Hz | `0x4a32b4` | `0x811200` | `TFiltro60Hz600Hz` | `0x4a33d0` |
| 600 | 50 Hz | `0x4b5fd0` | `0x816b3c` | `TFiltro50Hz600Hz` | `0x4b60ec` |

Objeto de 0x14 bytes; vtable `[+4]` = reset, `[+8]` = processa. Rede escolhida por `[[0x839e3c]+0xeb0]==0x3c` (`pRadioGroupFrequenciaRede`: '50Hz', '60Hz'). Filtro muscular: objeto de 0x6c bytes, ctor `0x4aaf3c`, coeficientes por `0x4ab074` (fs 300) ou `0x4ab0d0` (fs 600).

**Chaves:** `[this+0x68]` ← `pClientDataSetRegistrosFiltro60Hz` (FILTRO60HZ), `[this+0x69]` ← `pClientDataSetRegistrosFiltroMuscular` (`0x46f8a3`–`0x46f8cc`); ambos nascem ligados (`0x46b97d`, `0x46b984`). Interface: `pCheckBoxFiltroRede` '&Rede Elétrica e Linha de Base', `pCheckBoxFiltroMuscular` '&Muscular'; na janela de monitor 'Filtro &Rede' e 'Filtro &Musc.'.

#### 2.1 Rede + linha de base (`TFiltro*Hz`)

FIR simétrico de fase linear sobre buffer circular int16, taps espaçados de um período de rede, coeficientes Q20:

`y[n] = ( Σ c_k · x[n − k·P − d0] ) / 2^20`  (no código: `>>16` e depois `/16`)

Coeficientes extraídos por emulação da resposta ao impulso (valores inteiros Q20, de fora para dentro; cada lateral usada duas vezes):

- **60 Hz** (fs 300: P=5, atrasos 0..250, 51 taps; fs 600: P=10, atrasos 0..500):
  laterais `[-7724, -8726, -9774, -10866, -11994, -13150, -14328, -15522, -16718, -17912, -19094, -20254, -21382, -22472, -23512, -24494, -25412, -26256, -27018, -27694, -28276, -28758, -29140, -29414, -29578]`, central **1018942** (0,97174). Atraso de grupo 125 / 250 amostras = 416,7 ms; saída crua atrasada em 126 / 251.
- **50 Hz** (fs 300: P=6, atrasos 6..294, 49 taps; fs 600: P=12, atrasos 12..588):
  laterais `[-1478, -3062, -4738, -6494, -8320, -10200, -12120, -14062, -16012, -17952, -19866, -21738, -23550, -25286, -26930, -28468, -29886, -31170, -32308, -33290, -34106, -34748, -35212, -35492]`, central **1012990** (0,96606). Atraso de grupo 150 / 300 amostras = 500 ms; saída crua em 151 / 301.

Soma dos coeficientes ≈ 0 (ganho DC nulo).

**Defeito lido no original:** em `TFiltro60Hz600Hz` o tap mais novo usa `and ecx, 0xff` (`0x4a3413`) em vez de 0x1ff; em metade de cada ciclo de 512 amostras esse tap (coef. −7724/2^20) lê x[n−256] em vez de x[n]. Efeito numérico pequeno (0,7% de um tap).

#### 2.2 Muscular (`0x4ab128`)

Cascata de 4 médias móveis recursivas seguida de FIR simétrico de 10 taps:

`acc_i += ((x[n] − x[n−N_i]) << 16) / N_i ;  w_i = acc_i >> 16`
`saída = −( Σ_{k=0..9} c_k · w[n−k] ) >> 19`

| fs | N (obj +0x5c..+0x68) | c (obj +0x34..+0x58) |
|---|---|---|
| 300 | 4, 4, 3, 1 | `[5947, -46004, 140685, 350301, -713074, -713074, 350301, 140685, -46004, 5947]` |
| 600 | 8, 7, 6, 5 | `[0, 524288, -262144, 0, -524288, -524288, 0, -262144, 524288, 0]` |

Normalizados (−c/2^19): 300 Hz `[-0,01134, 0,08775, -0,26834, -0,66815, 1,36008, …simétrico]`; 600 Hz `[0, -1, 0,5, 0, 1, 1, 0, 0,5, -1, 0]`. Ganho DC = 1,0.

### INFERIDO (resposta calculada a partir dos coeficientes lidos)

- **Rede + linha de base:** passa-alta com −3 dB ≈ **1,11 Hz** (|H| 0,19 em 0,5 Hz; 0,32 em 0,67 Hz; 0,61 em 1 Hz; sobre-elevação 1,07 em 2 Hz) e entalhes em 60 e 120 Hz (ou 50, 100, 150 Hz), banda de −3 dB ≈ **58,9–61,1 Hz** (48,9–51,1). Banda de passagem ≈ 1,0. É um único filtro: desligar "Rede" desliga também a linha de base.
- **Muscular:** passa-baixa com −3 dB ≈ **37,6 Hz** (fs 300) / **35,9 Hz** (fs 600); −6 dB em 44,5 / 42,7 Hz; nulos em 75 e 100 Hz; ≈0,10 em 60 Hz; pico 1,018. Atraso de grupo 8,5 amostras (28,3 ms) / 15,5 amostras (25,8 ms).
- Passa-alta de 1,1 Hz com fase linear: distorce menos o ST que um IIR de mesmo corte, mas está acima do 0,67 Hz de fase linear recomendado para análise de ST; vale conferir contra o traçado do programa original antes de reusar medidas de ST.

### NÃO recuperado

- Opções selecionáveis de corte (35/40/100 Hz): não existem no binário; só liga/desliga.
- Filtro de linha de base separado do de rede: não encontrado.
- Onde os handlers da interface gravam `[0x68]`/`[0x69]` além da carga do registro (setters não rastreados).
- Filtros de pós-processamento/laudo fora de `TEletro` (batimento médio, impressão): não examinados.

**Confiança:** alta para classes, estrutura e coeficientes (lidos por emulação exata das rotinas); alta para as frequências calculadas; média para a ausência de outros filtros no caminho de laudo.

---

## 3. Comandos de uma letra

### LIDO

`TEletro::Comando` (`0x46d01c`–`0x46d3d8`) escreve um byte pela porta (vtable `[+0x18]`):

| código | byte | endereço | de onde é enviado |
|---|---|---|---|
| 10 | `O` | `0x46d16f` | iniciar monitor: `0x4bc800` ← FormKeyDown, `pSpeedButtonMonitorBarraSupClick`, `pSpeedButtonMonitorClick`, init (`0x4e44f3`). Também reinicia cada filtro (vtable+4) e zera buffers |
| 110 | `O` | `0x46d19d` | calibração: iniciar acúmulo de 256 quadros |
| 20 / 120 | `P` | `0x46d214` / `0x46d1c5` | parar: `0x4bc3d8` ← FormKeyDown, botões de monitor, `pMenuItemImportarExameClick`; FormCloseQuery (`0x4c2d0b`); fim de cada acúmulo na calibração |
| 130 | (`B`) + `O` | `0x46d28c` / `0x46d2bb` | método interno `0x46c174` (`0x46c34a`); reenvia `B` se `[this+0x60]` |
| 50 | `B` | `0x46d2e0` | `[this+0x60]=1`. Calibração; botão **`pSpeedButtonBase`** pressionado (`pSpeedButtonBaseClick` `0x4d0d34`) |
| 60 | `A` (USB) ou `B` | `0x46d2fa`–`0x46d31d` | `[this+0x60]=0`; `A` só se `[this+0x428]==2`. Calibração; botão Base solto |
| 70 | `S` | `0x46d330` | início e fim da calibração; init `0x4e4324` |
| 80 | `U` | `0x46d343` | calibração: antes da 2ª medida (degrau) |
| 90 | `Z` | `0x46d353` | calibração: logo após o primeiro `S` |
| 100 | `C` | `0x46d363` | **nenhum chamador passa 100**; o `C` é escrito direto na calibração (`0x46db2e`: `push 0x43; call [ecx+0x18]`) |
| 140 | `F` | `0x46d373` | fim da calibração com erro 0x5a (`0x46dfa8`) |
| 150 | `G` | `0x46d383` | fim da calibração sem erro (`0x46dfc5`) |
| 160 | `J` | `0x46d393` | thread de recepção `0x46e831`: amostra bruta 0xFFF ou palavra 0 (saturação) com contador `[0x7f4af8]`==0 → contador = 9·fs |
| 170 | `K` | `0x46d3a3` | `0x46e895`: quando o contador chega a 0 (9 s depois) |
| 180 | `L` | `0x46d3b3` | init `0x4e4519`, só se `[[0x839e3c]+0xf7c]`≠0; marca `[porta+0xc]=1`; reenviado pela rotina de reabertura USB `0x470e90` (`push 0x4c` em `0x470fee`) |

Além desses, a calibração escreve `I` (0x49) direto e espera o eco `I` (1 s; sem eco → `[this+0x44]=0x3c`).

**Sequência da calibração** (`0x46d60c`; começa zerando offsets e pondo os ganhos em 1,0; os canais conferidos são 0, 1 e 6 a 12, ou seja, DI, DII, V1 a V6 e o canal auxiliar, que portanto tem de vir no quadro): `I`/eco → `S` (500 ms) → `Z` (500 ms) → `B` (500 ms) → `O`, 256 quadros (limite 5 s), `P` → offsets → `I`/eco → `A` (500 ms) → `C` (1 s) → `O`, 256 quadros (limite 1,5 s), `P` → guarda somaC → `I`/eco → `U` (1 s) → `O`, 256 quadros, `P` → `S`, `B` (500 ms), `A` → ganhos → `F` ou `G`.

Com `[this+0x60]=1` a recepção força a amostra a zero:

```
0046e7e0  mov  edx, [ebx+0x60]
0046e7e7  mov  word ptr [ebp-0x26], 0
```

### INFERIDO

- `O` = iniciar transmissão, `P` = parar, `I` = identificação/presença.
- `B` = entrada em base (curto/isoelétrica), `A` = entrada normal (paciente).
- `Z` = zerar, `C` = referência de calibração (nível baixo), `U` = degrau de calibração (+1 mV).
- `F` / `G` = resultado da calibração devolvido ao aparelho (falha / ok; provável LED ou bip).
- `J` / `K` = início e fim de recuperação rápida de linha de base após saturação (9 s).
- `L` = modo persistente opcional, reenviado a cada reabertura da porta.
- `S` = estado inicial/padrão do aparelho (enviado antes e depois da calibração).

### NÃO recuperado

- Semântica no firmware de `S`, `Z`, `C`, `U`, `F`, `G`, `J`, `K`, `L` (só a ordem e o contexto de envio são legíveis).
- Significado do flag de configuração `[[0x839e3c]+0xf7c]` que habilita o `L`.

**Confiança:** alta para o mapa código → byte → ponto de envio; média para `B`/`A`/`U`/`C`/`J`/`K`; baixa para `S` e `L`.

---

## Para a reimplementação (`ergocdb`)

1. Ao conectar: executar a sequência de calibração e calcular `offset[c] = soma/256` e `ganho[c] = 200·2^20/delta`, rejeitando delta fora de [100, 400].
2. Amostra em µV = `((w & 0xFFF) − 0x800 − offset) · ganho / 2^20` × 5, com divisão que trunca para zero.
3. Filtros reproduzíveis bit a bit com os coeficientes acima; ordem muscular → rede/linha de base.
4. Tratar 0xFFF/0 como saturação: `J`, 9 s, `K`.

