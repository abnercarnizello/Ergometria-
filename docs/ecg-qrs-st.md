# ErgoPC.exe: detecção de QRS, FC, batimento médio e medidas de ST

Lido por desmontagem direta em 12/12/2026, com conferência por amostragem dos endereços principais. Nada foi conferido em aparelho nem contra exame gravado.

Fonte: desmontagem de `ErgoPC.exe` (PE32, base 0x400000), classe `TEletro` (objeto `this`).
Nenhum exame, banco ou dado de paciente foi aberto. Nada aqui foi conferido contra sinal real.

Convenções:

- **LIDO** = está na instrução citada. **INFERIDO** = interpretação minha do que a instrução faz.
- fs = 300 ou 600 Hz; k = fs/300 (1 ou 2). A = 2200·k (tira circular), B = 240·k (batimento médio).
- Escala: 200 unidades = 1 mV (float 200.0 em `[0x7f4b04]`, bytes `00 00 48 43`).
- `buf[c]` = tira circular int16 da derivação c (`[this+0x43c]`, 13 ponteiros), índice de escrita `[this+0x4c]`.
- Ordem dos slots: 0 I, 1 II, 2 III, 3 aVR, 4 aVL, 5 aVF, 6 a 11 V1 a V6, 12 auxiliar.

## 0. Encadeamento das rotinas

| Rotina | Papel | Chamada por |
|---|---|---|
| 0x46eb34 | fim de quadro: derivadas, pulso de 1 mV, sensibilidade, gravação | 0x46e426 (serial), 0x46e941 (USB) |
| 0x46c810 a 0x46ce4b | **detector de QRS e FC**, uma vez por amostra | só 0x46f49f (dentro de 0x46eb34) |
| 0x46fc38 a 0x47009f | **batimento médio** | 0x46cdcc (após cada QRS), 0x46ce35 (3 s sem QRS) |
| 0x4700a8 a 0x47038b | **medidas de ST** | 0x46fcdb (sem QRS), 0x47004d (média nova) |
| 0x470394 a 0x4704a9 | zera médias e repõe fiduciais padrão | 0x46c594 (construção), 0x46f4b6 (flag `[this+0xac]`) |
| 0x4704ac a 0x470746 | enfileira o registro da média (0x154 bytes em `this+0x4c0`) | 0x470076 |

LIDO: 0x46eb34 **não** é o detector. O detector é 0x46c810, chamado em 0x46f49f logo depois de `[this+0x4c]++` com volta em A (0x46f48e a 0x46f49a).

## 1. Detecção de QRS e FC (0x46c810)

### 1.1 Sinal de entrada

- LIDO 0x46c893 a 0x46c8a4: `x = abs([this + 0x318 + 4·[this+0x58]])`. É o **valor mais recente de uma única derivação**, em módulo. Não há combinação de derivações nem filtro próprio do detector.
- LIDO 0x46b9e5 (construtor): `[this+0x58] = 1`, ou seja, slot 1 (DII) por padrão.
- LIDO (leitura anterior, 0x46e8e7 e 0x46ed4d a 0x46ed6e): `[this+0x318+4c]` recebe a saída do filtro de rede e depois é dividido por 2 (sensibilidade 5) ou multiplicado por 2 (sensibilidade 20). Logo o detector vê o sinal **depois dos filtros e depois da sensibilidade**.
- Histórico de 3 valores: `[0x408] = [0x40c]; [0x40c] = [0x410]; [0x410] = x` (0x46c87b a 0x46c8a4).

### 1.2 Limiar adaptativo e critério de disparo

Estado: limiar `T = [this+0x54]` (inicial 50, 0x46b9ef), contador de retenção `H = [this+0x5c]` (inicial 0, 0x46ba1c).

Fora da retenção (`H == 0`, 0x46c8b5 em diante):

1. LIDO 0x46c8c2 a 0x46c8ca: `T = (T · D) >> 17` (imul, sar 0x11), com `D = VP[0x14]`.
2. LIDO 0x46c8d3: se `T >= x`: `[0x410] = T` (0x46c9ae) e nada mais. O histórico guarda o limiar, não a amostra.
3. Se `T < x`: `inclinação = x - [0x408]` (0x46c8db a 0x46c8e3), isto é, x atual menos o valor guardado **duas amostras antes** (que pode ser amostra ou limiar, ver item 2).
4. LIDO 0x46c94c a 0x46c95c: dispara se `40/k < inclinação < 200/k` (jle e jge, limites estritos). As constantes 0x28 e 0xc8 são divididas por k em 0x46c8fe a 0x46c909 e 0x46c928 a 0x46c933.
5. No disparo (0x46c95e a 0x46c9a6): `T = x`; `H = fs·80/1000`; bip opcional (`0x448b34`, se `[this+0x438]` e `[this+0x4a8]`); `g_det = [this+0x4c]` (global 0x7f4ae4, índice da tira).

Em retenção (`H != 0`, 0x46c9b9 a 0x46c9d6): se `x > T` então `T = x`, senão `[0x410] = T`; `H--`. Não há disparo possível.

Constante de decaimento D (construtor de `ValoresProporcionais`, 0x4a2c1f a 0x4a2c48): `D = trunc( pow(0.99334716796875, 1/k) · 131072 )`.
LIDO: double `0x3FEFC98000000000`, float 131072.0 em 0x4a2c64, `0x79b124` trunca (`or cw, 0xc01` em 0x79b133).

| Grandeza | Expressão | 300 Hz | 600 Hz |
|---|---|---|---|
| D | ver acima | **130200** | **130635** |
| fator por amostra | D/131072 | 0,993347 | 0,996666 |
| fator por segundo | | 0,135 | 0,135 |
| inclinação mínima | 40/k | 40 (0,2 mV em 6,7 ms) | 20 (0,1 mV em 3,3 ms) |
| inclinação máxima | 200/k | 200 (1 mV) | 100 (0,5 mV) |
| retenção (refratário absoluto) | fs·80/1000 | 24 amostras | 48 amostras |
| limiar inicial | 0x32 | 50 (0,25 mV) | 50 |

INFERIDO: a inclinação equivale a 30 mV/s (mínimo) e 150 mV/s (máximo) nas duas taxas. O teto serve para rejeitar degrau ou artefato. A constante de tempo do limiar é cerca de 0,5 s.
INFERIDO (consequência do `>> 17` inteiro): com T abaixo de 150 (300 Hz) ou 300 (600 Hz) o limiar cai 1 unidade por amostra, até 0.
Refratário: só os 80 ms de retenção. Depois disso o que segura o redisparo é o limiar ter subido até o pico do QRS.

### 1.3 RR, ritmo e FC

No disparo (`g_det >= 0`, 0x46c9e0 em diante):

- LIDO 0x46c9f2 a 0x46ca25: `RR = g_det - [this+0x41c]`, somando A se negativo; `rr[[0x414]] = RR` em `[this+0x34c+4i]`; `[0x41c] = g_det`; `[this+0x48] = 0`; contador sem QRS (0x7f4ad0) = 0.
- LIDO 0x46cc37 a 0x46cce0, se o contador de batimentos (0x7f4ad8) >= 2, com M = média de RR anterior (0x7f4adc):
  - `RR > M + M/10`: `[this+0x50] = 1` (0x46cc58, 0x46cc8c).
  - `RR < M - M/10` **e** `abs(RRanterior + RR - 2·M) < 30`: `[this+0x50] = 1` (0x46cc70 a 0x46cc8a). O 30 (0x1e) **não** é escalado por k.
  - caso contrário `[this+0x50] = 0` e, se `RR > 75·k` (250 ms; 0x46cc9e a 0x46ccb0), o índice do batimento entra na fila da média: `[0x27c]++` (volta 9 para 0), `fila[[0x27c]] = g_det` em `[this+0x280+4i]` (0x46ccb2 a 0x46ccd7).
  - Se o contador < 2: só incrementa o contador (0x46cce0).
- LIDO 0x46cce6 a 0x46cd4e: `RRanterior = RR`; `g_det = -1`; `M = soma(rr[0..n]) / (n+1)` com divisão inteira, `n = [this+0x418]`; `[0x414] = ([0x414]+1) mod 8`; n cresce até 7. **Média simples dos últimos 8 RR**, sem excluir os irregulares nem o primeiro intervalo.
- LIDO 0x46cd54 a 0x46cda0, se contador >= 2: `FC = (60·fs) / M` (idiv, trunca; 0 se M = 0), **teto 240** (0xf0), guardada em `[this+0x404]`; `PostMessage(0x81f4, 0xfe, FC)`.
- LIDO 0x46cdcc: `call 0x46fc38` depois de todo QRS.
- Sem QRS (0x46cdd4 a 0x46ce35): com contador >= 2, incrementa 0x7f4ad0; ao passar de `3·fs` (3 s): `[this+0x48] = 1`, `FC = 0`, PostMessage, `call 0x46fc38`.
- LIDO 0x46c857 a 0x46c86f: na primeira chamada M = 900·k.

INFERIDO: `[this+0x50] = 1` marca batimento irregular (pausa, ou prematuro com pausa compensadora), que não entra na média. `[this+0x48]` é o estado "sem QRS".

## 2. Batimento médio (0x46fc38)

### 2.1 Estado

| Campo | Significado | Valor após 0x470394 |
|---|---|---|
| `[this+0x74+4c]` | média publicada, int16[B] | zeros |
| `[this+0x248+4c]` | acumulador, int16[B] | zeros |
| `[this+0x2a8]` | L = comprimento da janela em acumulação | B |
| `[this+0x2b0]` | amostras antes do pico = L·10/25 | 96·k |
| `[this+0x2ac]` | batimentos já somados | 0 |
| `[this+0x2b4]` | índice de leitura da fila | 0 |
| `[this+0x27c]` | índice de escrita da fila (9 posições em `[this+0x280]`) | 0 |
| `[this+0xa8]` | comprimento válido da média publicada | B |
| `[this+0xc0+4c]` | posição do R na média, por derivação | (não zerado ali) |

### 2.2 Algoritmo (LIDO)

Se `[this+0x48] != 0` (sem QRS, 0x46fc53 a 0x46fce1): zera as 13 médias (B amostras), `[0x2ac] = 0`, `[0x2a8] = [0xa8] = B`, `PostMessage(0x81f4, 0xfd, 0)`, `call 0x4700a8`, retorna. O acumulador `[0x248]` **não** é zerado nesse ramo.

Senão, enquanto `[0x2b4] != [0x27c]` e nenhuma média foi fechada nesta chamada (0x47007c a 0x470093):

1. `det = fila[[0x2b4]]`; início da busca `i0 = det - 20·k`, mais A se negativo (0x46fceb a 0x46fd56).
2. Para cada derivação c: `pos[c] = det`, `max[c] = abs(buf[c][det])` (0x46fd66 a 0x46fd9f). `[0x2b4]++` com volta 9 para 0.
3. Para 30·k amostras a partir de i0 (0x46fdc1 a 0x46fe3b): se `buf[c][i] > max[c]` (comparação com sinal) então `pos[c] = i`, `max[c] = abs(buf[c][i])`.
   Janela de busca: de det menos 20·k até det mais 10·k menos 1 (66,7 ms antes a 33 ms depois). **Alinhamento por derivação**, cada uma no seu próprio pico positivo.
4. `ini[c] = pos[c] - [0x2b0]`, mais A se negativo (0x46fe4b a 0x46fe8e).
5. Para i de 0 a L-1 e cada c: `acum[c][i] += buf[c][ini[c]]` (soma em 16 bits, `add word ptr`, 0x46fec5), avançando `ini[c]` com volta em A.
6. `[0x2ac]++`. Se diferente de **16** (0x10, 0x46ff0d), continua o laço.
7. Ao completar 16 (0x46ff16 a 0x46ff9c): para i < L, `media[c][i] = acum[c][i] >> 4` (sar, com sinal) e `acum = 0`; para L <= i < B, `media[c][i] = 0x2710` (**sentinela 10000**) e `acum = 0`.
8. `[0xa8] = L` (0x46ffa4). Novo L (0x46ffaa a 0x47000d): `L = trunc( k · (265.7 - 0.735·FC) )`, limitado a [0, B]. Floats em 0x4700a4 (`9a d9 84 43`) e 0x4700a0 (`f6 28 3c 3f`).
9. `[0x2b0] = L·10/25` (0x470013 a 0x470026). PostMessage 0xfd, `call 0x4700a8` (medidas).
10. Se o estado do exame `[form+0xb64]` >= 0x14 ou == 5: `call 0x4704ac` (enfileira média, comprimento, fiducial e as 4 medidas).

Resumo:

- **Média simples em blocos de 16 batimentos** (soma e deslocamento de 4 bits). Não é recursiva nem deslizante. Uma média nova sai a cada 16 batimentos aceitos.
- Janela: L amostras, 40% antes do pico e 60% depois. L depende da FC no momento em que o bloco **anterior** fechou.
- Rejeição: os critérios são os do item 1.3 (não entra na fila se RR fora de ±10% com as condições descritas, ou RR <= 250 ms). Não há teste de morfologia, correlação nem de ruído.
- INFERIDO: como a escrita pré-incrementa `[0x27c]` e a leitura pós-incrementa `[0x2b4]`, a média consome sempre o batimento **anterior** ao último enfileirado. Isso garante que as amostras pós-pico já estejam na tira. Efeito colateral: a primeira entrada lida após a reposição é `fila[0]`, que não foi escrita por nenhum QRS.

Comprimento L e divisão antes/depois do pico:

| FC | L (300 Hz) | antes | depois | L (600 Hz) | antes | depois |
|---|---|---|---|---|---|---|
| até 34 | 240 | 96 | 144 | 480 | 192 | 288 |
| 60 | 221 | 88 | 133 | 443 | 177 | 266 |
| 100 | 192 | 76 | 116 | 384 | 153 | 231 |
| 150 | 155 | 62 | 93 | 310 | 124 | 186 |
| 200 | 118 | 47 | 71 | 237 | 94 | 143 |
| 240 | 89 | 35 | 54 | 178 | 71 | 107 |

### 2.3 Relação com o bloco Media gravado

- LIDO 0x46ee30 a 0x46ee61: ao gravar um registro de ritmo, cada `Media_c` é `memcpy` de 2·B bytes de `[this+0x74+4c]`. É a média publicada naquele instante, sem reprocessar.
- Portanto cada bloco de B = 240·k int16 contém: L amostras válidas, pico do R perto do índice `L·10/25`, e **10000** de L até B-1. `ComprimentoMedias` gravado = `[this+0xa8]` = L (conforme `docs/formato-gravado.md`).
- Bloco todo zero com L = B: estado sem QRS (3 s) ou antes da primeira média.
- As derivações não estão sincronizadas entre si no bloco: cada uma foi alinhada no próprio pico.

## 3. Medidas de ST (0x4700a8)

A função começa em 0x4700a8 (o intervalo 0x4700d0 a 0x47038b é o corpo dela).

### 3.1 Pontos fiduciais

São **deslocamentos em amostras relativos ao pico do R**, não detectados automaticamente:

| Campo | Significado | Padrão (0x470394) | Em ms |
|---|---|---|---|
| `[this+0xb0]` | ponto isoelétrico (PQ) | `-17·k` (0x4703ef a 0x4703f8) | -56,7 |
| `[this+0xb4]` | ponto J | `18·k` (0x470405 a 0x47040c) | +60 |
| `[this+0xb8]` | distância X de J ao ponto Y | `24·k` (0x470418 a 0x47041f) | 80 |
| `[this+0xbc]` | modo da distância X | 2 (0x4703de) | |

Modo (LIDO 0x4700df a 0x4701b8), recalculado a cada execução com a FC corrente:

- 0: `X = (60·fs) / (16·FC)` (idiv), isto é, RR/16. Se FC = 0: `24·k`.
- 1: `X = (60·fs) / (8·FC)`, isto é, RR/8. Se FC = 0: `24·k`.
- 2: `X = 24·k` (80 ms fixos).

LIDO: os campos têm acessores simples (0x46bee4 a 0x46bf2f para escrever, 0x46bf80 a 0x46bfbd para ler), chamados só pelo formulário `pFrmAjusteFiduciais` (0x4d7263 a 0x4d7fd8) e por 0x4e31de. O DFM desse formulário tem "Ponto isoelétrico a ... ms do pico da onda R", "Ponto J a ... ms do pico da onda R", "Ponto Y a ... ms do ponto J" e o grupo "Distância J-Y" com 'R-R sobre 16', 'R-R sobre 8', '80 ms' (ItemIndex 2). O formulário só aceita modo < 3 (0x47d909).
INFERIDO: o operador ajusta os pontos à mão sobre a média (título do formulário cita CM5); sem ajuste valem os padrões acima.

### 3.2 Cálculo por derivação (LIDO 0x4701be a 0x470359)

Com `P = [this+0xa8]·10/25` (0x4700be a 0x4700d1) e `m = media[c]`:

1. `R = argmax m[i]` para i de `P-10` a `P+9` (0x4701cc a 0x470200). O ±10 **não** é escalado por k. Guardado em `[this+0xc0+4c]`.
2. `base = m[R + [0xb0]]`; `vJ = m[R + [0xb4]]`; `vY = m[R + [0xb4] + [0xb8]]` (0x47020d a 0x47024c).
3. `[this+0xf4+4c] = (m[R] - base) / 200.0` (0x470255 a 0x47025e)
4. `[this+0x128+4c] = (vJ - base) / 200.0` (0x470261 a 0x470274)
5. `[this+0x15c+4c] = (vY - base) / 200.0` (0x470277 a 0x470283)
6. `[this+0x190+4c] = (fs / 200.0) · (vY - vJ) / X` (0x470289 a 0x4702b7)
7. Correção de sensibilidade `[this+0x3cc+4c]` (0x4702bd a 0x470347): se 5, multiplica os quatro por 2.0 (0x47038c); se 20, por 0.5 (0x470390).
8. Ao final `PostMessage(0x81f4, 0xfc, 0)`.

### 3.3 Nomes, unidades e sinais

Correspondência com as colunas (lida em `docs/formato-gravado.md`: `AmplR` de +0xf4, `NivelPTJ` de +0x128, `NivelST` de +0x15c, `InclST` de +0x190):

| Coluna | Definição | Unidade | Sinal |
|---|---|---|---|
| AmplR | R menos linha de base | mV | positivo = R acima da base |
| NivelPTJ | nível no ponto J menos base | mV | positivo = supra, negativo = infra |
| NivelST | nível em J+X (ponto Y) menos base | mV | idem |
| InclST | (nível em Y menos nível em J) / (X/fs) | **mV/s** | positivo = ascendente |

A unidade mV vale se a calibração de ganho entrega 200 unidades por mV (premissa das notas anteriores). A correção do passo 7 desfaz a sensibilidade, então os valores independem de 5, 10 ou 20 mm/mV.

## 4. Esboço para reimplementação (Python)

```python
def consts(fs):
    k = fs // 300
    return dict(k=k, A=2200*k, B=240*k,
                D=int((0.99334716796875 ** (1.0/k)) * 131072),   # 130200 / 130635
                smin=40//k, smax=200//k, hold=fs*80//1000,
                rr_min=75*k, sem_qrs=3*fs)

# por amostra, x = abs(valor filtrado da derivação escolhida, já com sensibilidade)
def passo_qrs(s, x, c):
    s.h2, s.h1 = s.h1, s.h0
    s.h0 = x
    if s.H == 0:
        s.T = (s.T * c['D']) >> 17
        if s.T < x:
            d = x - s.h2
            if c['smin'] < d < c['smax']:
                s.T = x; s.H = c['hold']; return True
        else:
            s.h0 = s.T
    else:
        if x > s.T: s.T = x
        else: s.h0 = s.T
        s.H -= 1
    return False

# no disparo: RR em amostras (com volta em A)
#   irregular = RR > M + M//10  or  (RR < M - M//10 and abs(RRant + RR - 2*M) < 30)
#   aceito para a média se não irregular e RR > 75*k
#   M = soma(últimos até 8 RR) // n ;  FC = min(240, 60*fs // M)

# média: a cada 16 batimentos aceitos (usando o penúltimo enfileirado)
#   pos[c] = índice do maior valor positivo em [det-20k, det+10k), se exceder abs(buf[c][det]); senão det
#   acum[c][0:L] += buf[c][pos[c]-pre : pos[c]-pre+L]      (pre = L*10//25)
#   media = acum >> 4 ; media[L:B] = 10000
#   L_novo = max(0, min(B, int(k*(265.7 - 0.735*FC))))

def medidas(m, Lpub, fs, iso, j, X, sens=10):
    P = Lpub*10//25
    R = max(range(P-10, P+10), key=lambda i: (m[i], -i))   # primeiro máximo
    base = m[R+iso]; vJ = m[R+j]; vY = m[R+j+X]
    f = {5: 2.0, 20: 0.5}.get(sens, 1.0)
    return dict(AmplR=(m[R]-base)/200*f, NivelPTJ=(vJ-base)/200*f,
                NivelST=(vY-base)/200*f, InclST=fs/200*(vY-vJ)/X*f)
```

## 5. Em aberto e onde um descompilador deveria olhar

1. **Quem escreve `[this+0x58]`** (derivação usada no QRS). Em `TEletro` só o construtor (0x46b9e5, valor 1). Procurar escrita direta no campo a partir do formulário principal (objeto em `[0x839f74]`), sobretudo no caminho de cabo de 3 derivações (CM5).
2. **`[this+0x318+4c]` no caminho serial** (0x46e426): reli só o caminho USB (0x46e8e7). Confirmar que o valor é o pós-filtro também ali.
3. **Quem liga `[this+0xac]`** (pedido de reposição que chama 0x470394 em 0x46f4b6): escrita fora de `TEletro`.
4. **Unidade interna dos campos do formulário de fiduciais** (`[form+0x404]`, `+0x408`, `+0x40c`): amostras em `TEletro`; a conversão para ms na tela e o botão Default (`pBotaoDefaultClick`) não foram lidos. Olhar 0x47c918 a 0x47d8f8.
5. **Primeira entrada da fila** após reposição (`fila[0]` não escrita) e o **acumulador não zerado** no ramo sem QRS (0x46fc5e a 0x46fce1): li as instruções, mas o efeito prático (primeiro bloco de 16 contaminado) é inferência e pede confirmação em execução ou descompilação.
6. **Índices fora da parte válida**: nada impede `R + J + X` de cair na região da sentinela 10000 quando L é curto e os fiduciais foram alargados; não há teste de limite em 0x47020d a 0x47024c.
7. **Estouro de 16 bits no acumulador**: soma de 16 amostras int16 (0x46fec5); estoura acima de cerca de ±2047 unidades (10 mV). Não há saturação.
8. **0x4704ac**: o que é `[this+0x4c0]` (vem de uma chamada virtual via `[0x838b38]`) e o consumidor da fila `[this+0x4bc]` (0x403bfc) não foram seguidos.
9. Tudo o que está aqui é leitura estática. Falta conferir contra um traçado real: posição do pico em `L·10/25`, valor de L gravado e os quatro campos de medida.
