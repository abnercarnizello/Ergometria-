# ErgoPC 13: formato gravado do exame (blobs do banco, arquivo .erg, tabelas)

Complemento do item 3 de [protocolos.md](protocolos.md). Só análise estática de `ErgoPC.exe` (ImageBase 0x400000). Endereços são VAs.
Convenção: **LIDO** = está no código, no DFM ou em string SQL; **INFERIDO** = dedução; **NÃO recuperado** = não achei.

Fontes e limites:
- Banco padrão do instalador (`ERGOPC13.FDB`): só uma cópia foi usada. É ODS 11 (Firebird 2.0); o `isql-fb` do Firebird 3 recusou abrir ("unsupported on-disk structure … found 11.0, support 12.2"). Portanto **tipos de coluna e subtipos de blob não foram lidos do banco**. O esquema abaixo vem do DFM do data module (`TPDATAMODULEERGOPCFIREBIRD`), das strings SQL do executável e de uma varredura só de identificadores na cópia (nomes de tabelas, índices, generators). Nenhum conteúdo de registro foi lido ou copiado.
- Nenhum exame real nem arquivo .erg real estava disponível: **nada aqui foi conferido contra dado gravado**. Relidos uma segunda vez, de forma independente: A = 2200·k e B = 240·k (ctor 0x4a2bbc), a sentinela 10000 (0x414c33), a cadência de 1 em 15 das tendências (0x4cbf58) e as strings do cabeçalho do .erg.
- Unidade das amostras: 200 por mV na sensibilidade 10 mm/mV, 100 em 5 e 400 em 20 ([ecg-escala-filtros.md](ecg-escala-filtros.md)).
- Constantes de amostragem (`TValoresProporcionaisAAmostragem`, ctor 0x4a2bbc): f = 600 Hz (aparelho tipo 2/USB) ou 300 Hz (0x4b7541–0x4b755e); k = f/300; **A = 2200·k** amostras (tira de ritmo; getter 0x4a2f84); **B = 240·k** amostras (batimento médio; getter 0x4a2f90). A 600 Hz: A = 4400 (7,33 s), B = 480 (0,8 s).
- Acesso a campos: data module em `[[0x838b38]]`; `TBlobField.LoadFromStream` = 0x5da5e4 (grava no campo), `TBlobField.SaveToStream` = 0x5da7e4 (lê do campo).

---

## 1. Blobs do banco

Resumo (todos sem cabeçalho, sem zlib, little-endian, bytes crus do buffer em memória):

| Campo | Conteúdo | Tamanho | Onde foi lido |
|---|---|---|---|
| RITMO.Ritmo_1..13 | int16[A], uma derivação por campo | 2·A bytes | 0x489477 (leitura), 0x489b0b/0x489b48 (escrita) |
| RITMO.Media_1..13 | int16[B], batimento médio por derivação | 2·B bytes | 0x48954b, 0x489bca/0x489c0c |
| REGISTROS.Amostras | int16, derivações concatenadas (N blocos) | N·2·A (aquisição) ou N·2·L (revisão) | 0x46f5c0…0x46fab5; 0x414c6a…0x414d5f |
| REGISTROS.Medias | int16, N blocos de B (+1 bloco se N=12) | N·2·B (13·2·B se N=12) | 0x46fad7; 0x414b06…0x414c22 |
| REGISTROS.NivelPTJ / InclST / NivelST / AmplR | float32[13] | 0x34 bytes | 0x46f909/0x46f96a/0x46f9cb/0x46fa2c |
| REGISTROS.Sensibilidade | uint8[13] | 13 bytes | 0x414a56–0x414a8a |
| REGISTROS.Cores | uint32[13] (TColor) | 0x34 bytes | 0x414a95–0x414ac3 |
| REGISTROSRITMO.Amostra | int16[A], um canal | 2·A bytes | 0x49f19f–0x49f239 |
| ERGOMETRIAS.AmostrasFC | int32[], 1 valor a cada 15 ticks | 4·n | 0x4cbf58–0x4cbf89, 0x4ba775 |
| ERGOMETRIAS.AmostrasST | float32[], mesma cadência | 4·n | 0x4cbf8c–0x4cbfba, 0x4ba79d |

### 1.1 RITMO (ritmo contínuo): unidade `TRitmo.cpp` (0x487b94–0x489f54)

**LIDO**
- `TRitmo::Le(this, índice)` em 0x488dac, caminho do banco: posiciona `pClientDataSetRitmo` (+0x12c), lê escalares e, para i = 0..12: `Clear; SetSize(2·A); campo = Fields[Index(Ritmo_1)+i]; SaveToStream` (0x489477); `ReadBuffer(buf[i], 2·A)`. Idem `Media_1+i` com 2·B (0x48954b). Destinos: `[this+0x170][i]` (ritmo) e `[this+0x60+4i]` (média), ambos int16.
- Gravação em 0x4895e0 ("Salvando Ritmo", chamada de 0x4d89c1): percorre os registros do arquivo temporário, `Append`, escalares por `SetAsInteger`/`SetAsFloat`, e por derivação `WriteBuffer(buf, 2·A)` (0x489b0b) → `LoadFromStream` (0x489b48); média em 0x489bca/0x489c0c.
- Arquivo temporário `RITEPC.TMP` (mesma rotina, caminho de stream): int32 inicial (NumeroExame); registros de tamanho fixo **26·A + 26·B + 0x12A** bytes em `índice·tam + 4`: 13×int16[A], 13×int16[B], float32[13] AmpR, PTJ, NivelST, InclST, int32 Fase, NumeroEstagio, float32 Velocidade, Elevacao, int32[13] Sensibilidade, int32 Minutos, Segundos, SegundosTotal, FC, 2 bytes (filtros), int32 CanalRitmo.
- Colunas escalares da linha (DFM): NumeroExame, NumeroAmostra (TAutoIncField), FC, CanalRitmo, NumeroEstagio, Velocidade, Elevacao, Sensibilidade_1..13, Minutos, Segundos, SegundosTotal, Fase, AmpR_1..13, PTJ_1..13, NivelST_1..13, InclST_1..13, FILTRO60HZ, FILTROMUSCULAR.

**INFERIDO**: cada linha de RITMO é uma tira consecutiva de A amostras (7,33 s); o sufixo _n é o índice do buffer do TEletro + 1 (ordem das derivações do item 2 de [protocolos.md](protocolos.md)).
**NÃO recuperado**: nenhum campo por exame guarda a frequência (A e B vêm da configuração da sessão que abre o exame, logo um exame gravado a 600 Hz só é lido certo numa instalação a 600 Hz).
**Confiança**: alta no layout; não conferido com dado real.

### 1.2 REGISTROS (registros impressos/eventos)

**LIDO: gravação na aquisição (TEletro, 0x46f5c0)**. N = `[[0x839f74]+0xbfc]` (NumeroDerivacoes), canal = `[[0x839f74]+0xbf4]`.
- `Amostras` (+0x228): para cada derivação, o buffer circular `[TEletro+0x43c][d]` é desenrolado em ordem cronológica: `(A−pos)·2` bytes a partir de `buf+pos·2`, depois `pos·2` bytes do início (`pos = [TEletro+0x3c0]`). N=13: d = 0..12; N=12: d = 0..11; caso 3 derivações: d = 0, 1, 6. `Clear` + `LoadFromStream` em 0x46fab5.
- `Medias` (+0x224): N=13: 13 blocos de B int16 de `[TEletro+0x74+4i]`; N=12: 12 blocos **mais um bloco extra** = média do canal de ritmo; N=3: buffers 0, 1, 6. `LoadFromStream` em 0x46fad7.
- `InclST` (+0x1f4) ← 0x34 bytes em TEletro+0x190; `NivelST` (+0x1fc) ← TEletro+0x15c; `NivelPTJ` (+0x1ec) ← TEletro+0x128; `AmplR` (+0x204) ← TEletro+0xf4. Os campos float `…Ritmo` recebem o elemento `[canal]` do mesmo vetor.
- FC ← min(`[TEletro+0x404]`, 240); filtros (+0x680/+0x684) ← bytes `[TEletro+0x69]`/`[+0x68]`; `Velocidade` ← 50 ou 25; `ComprimentoMedias` (+0x6f8) ← `[TEletro+0xa8]`.

**LIDO: gravação na revisão do ritmo (FrmRitmo, função 0x41301c)**. N = `[[0x839e3c]+0xe88]`.
- `Sensibilidade`: laço 0x414a27 copia o byte baixo de cada `Sensibilidade[i]` int32 do TRitmo (`mov al,[ecx+ebx*4+0x14]`), `Write(…, 0xd)`, `LoadFromStream` 0x414a8a → **13 bytes**.
- `Cores`: 13 dwords de `[[0x839e3c]+0xd1c+4i]`, `Write(…, 0x34)`, `LoadFromStream` 0x414ac3.
- `Medias`: mesma regra de N (3 derivações = buffers +0x60, +0x64, +0x78 → índices 0, 1, 6; N=12 acrescenta o bloco do canal `[+0xe54]`).
- `ComprimentoMedias`: índice da primeira amostra igual a **0x2710 (10000)** na média 0 (0x414c33 `cmp word ptr [edx+ebx*2], 0x2710`) → 10000 é sentinela de fim do batimento médio.
- `Amostras`: N blocos de `2·L` bytes, onde L = soma dos comprimentos das tiras selecionadas (0x4131e1, 0x413331, 0x413481) ou A (0x413592). Com N=12 grava ainda um bloco extra de **2·B** bytes do buffer do canal de ritmo (0x414cce–0x414cf9).
- `Velocidade` ← 25 (0x414ad5).

**INFERIDO**: o leitor deve deduzir L de `tamanho do blob / N`; um leitor (0x455653, impressão) usa A e divisões (`idiv` 0x4556f9), não lido até o fim.
**NÃO recuperado**: significado do valor de `TipoRegistro`; leitores de Sensibilidade/Cores (0x46c26f) não lidos.
**Confiança**: alta para tipos e tamanhos; média para a regra exata de L na leitura.

### 1.3 REGISTROSRITMO.Amostra: `TRegRitmo.cpp` (função 0x49eef8)

**LIDO**: buffer `[this+0x24]` alocado com `2·A` bytes (0x49ee69–0x49ee7b); gravação: `Clear; SetSize(2·A); Seek(0); WriteBuffer([this+0x24], 2·A)` (0x49f20b); `campo(+0x254).Clear; LoadFromStream` (0x49f239). Escalares gravados antes: FC (+0x234), +0x238, filtros (+0x690/+0x694), +0x240/+0x244/+0x248 (de `[this+0x10/0x14/0x18]`), Sensibilidade (+0x23c), CanalRitmo (+0x24c), Nota (+0x250, string).
**INFERIDO**: uma única derivação (o canal de ritmo), int16.
**Confiança**: alta no tamanho; média no "canal único".

### 1.4 ERGOMETRIAS.AmostrasFC / AmostrasST (tendências)

**LIDO**
- Função 0x4cbeec (chamada de 0x4e4ee9): se o estado `[obj+0xb64]` é 0x1e ou 0x28, incrementa `[obj+0xb84]`; quando `contador % 15 == 0`: `Write(stream [obj+0xbac], &[obj+0xb4c], 4)` (FC, usada como inteiro: `fild dword`, `imul`) e `Write(stream [obj+0xbb0], &[obj+0xbb4], 4)` com `[obj+0xbb4] = TEletro.NivelST[canal]` (float32, 0x4cbf98).
- Persistência em 0x4ba752–0x4ba79d: `AmostrasFC (+0x3a0).Clear; LoadFromStream([obj+0xbac])`; `AmostrasST (+0x3a4)` idem com `[obj+0xbb0]`.
- Leitor 0x4d8b94: `n = tamanho/4`; multiplica por extended em 0x4d90e8 = 1/12.

**INFERIDO**: 12 amostras por minuto (uma a cada 5 s; tick de 3 Hz); estados 0x1e/0x28 = esforço/recuperação.
**Confiança**: alta nos tipos (int32 e float32); média na cadência.

---

## 2. Arquivo .erg: `TSerializacaoDeExame` (0x4aa888–0x4b5ea4)

**LIDO**
- Objeto com vtable 0x816998; `[this+4]` = 0 exporta, 1 importa; despacho 0x4b00f4 → exportar 0x4b0158 / importar 0x4b10bc.
- Texto todo em **UTF-16LE**, sem BOM (`[0x814e2c]` = 2 bytes por caractere; separador `;` em 0x814e30). Sem zlib/TCompressionStream no caminho. Não é TWriter nem `ClientDataSet.SaveToStream`: é um formato próprio de texto com blobs binários embutidos.
- Constantes (init 0x4afca8): `ErgoPC`, versão `2.1`, `Registros por tabela: `, `Registros da tabela `, `\n\n\n`, `\n\n`, `Tabela`, `Campos`.
- Exportação 0x4b0158: dois TMemoryStream (cabeçalho H e corpo C); no fim `TFileStream.Create(nome, fmCreate)`, `CopyFrom(H)`, `CopyFrom(C)`.
- Cabeçalho (0x4b0734 + laço): `ErgoPC;2.1;` + `\n` + `Registros por tabela: ` e, para i = 0..9, `Registros da tabela <i>:<n>;`.
- Índice → tabela (0x4b4dd8, jump table em 0x4b4e05): **0 Pacientes** (+0x6c), **1 Exames** (+0x78), **2 Ergometrias** (+0x108), **3 Escores** (+0xcc), **4 Registros** (+0x84), **5 RegistrosPressao** (+0x138), **6 RegistrosRitmo** (+0x90), **7 Ritmo** (+0x12c), **8 Ventilometria** (+0x144), **9 ZonasErgometria** (+0x60).
- Quais registros (0x4b082c): tabelas 0–3 e 8: só o registro corrente; 4: `IndexFieldNames = 'NumeroExame;NumeroRegistro;'` e todos os registros do exame; 5, 6, 9: todos; 7: pergunta "Deseja exportar o Ritmo também?" e, se sim, todos.
- Registro (0x4b0c18): `\n\n\n` `Tabela<i>;<nº de campos>;` `\n\n`, depois para cada campo na ordem do dataset:
  - não blob: `<nome>;<nº de caracteres>;<valor AsString>;`
  - blob: `<nome>;<nº de bytes>;` + bytes crus (`SaveToStream`, 0x4b1022) + um byte 0x00 se o tamanho for ímpar + `;`
- Leitura confirma o mesmo layout: `leAteSeparador` 0x4b14f8 (lê UTF-16 até `;`), `leNumeroDeCaracteres` 0x4b16a0, `leNumeroDeBytes` 0x4b1804; no blob lê `tamanho (+1 se ímpar)` bytes (0x4b41af–0x4b41d5) e exige `;` em seguida (0x4b4205).
- Cabeçalho na importação (0x4b18c0): exige `ErgoPC`; aceita versão `2.1` ou `2.0`; confere índice e contagem das 10 tabelas; exige ≥ 1 registro em Pacientes, Exames e Ergometrias (0x4b2449, 0x4b24a1, 0x4b24f2).
- Bloco de tabela (0x4b2c38): tem de começar por `Tabela`; o número de campos tem de bater com `FieldCount` do dataset (regra diferente para `2.0`, 0x4b32ef); cada nome de campo é resolvido por `FindField` (0x4b3f18), senão erro "não corresponde a nenhum campo".
- Inserção (0x4b4310 → 0x4b4854): `Append`; não blob por `SetAsString` (vtbl+0xc8); blob por `TMemoryStream` + `LoadFromStream` (0x4b4d3d); `Post` e aplicação; erro "Violação de chaves". Os campos **`Numero`, `NumeroPaciente`, `NumeroExame`** são sobrescritos com inteiros calculados pelo importador (vtbl+0xc0), ou seja, o arquivo não impõe a numeração.

**INFERIDO**
- Os valores não blob dependem do `AsString` do Windows (separador decimal e formato de data da localidade): um .erg feito fora tem de usar a localidade da máquina de destino (pt-BR: vírgula decimal, dd/mm/aaaa).
- Para o ErgoPC aceitar o arquivo, todo registro precisa listar **todos** os campos do dataset daquela tabela, com os nomes exatos do DFM.

**NÃO recuperado**: conteúdo exato das quebras (`\n` é LF ou CRLF: não conferi os bytes das constantes); 0x4b3c88/0x4b3cf8 (saltos de separadores) não lidos; de onde vêm os novos números na importação (0x4b4ffc, casamento de paciente por `Nome;DataNascimento`, não lido em detalhe); diferenças de campos entre 2.0 e 2.1.
**Confiança**: alta na estrutura; média para gerar um arquivo aceito sem um exemplo real para comparar byte a byte.

---

## 3. Tabelas e linhas de um exame

**LIDO (DFM, SQL, índices)**
- Cadeia: `PACIENTES` (chave de dados `Nome;DataNascimento`, único `Numero`) → `EXAMES` (detalhe de Pacientes: `IndexFieldNames = NumeroPaciente`, `MasterFields = Numero`; primário `NumeroExame;TipoExame`) → detalhes por `NumeroExame`: `ERGOMETRIAS` (primário `NumeroExame`, 1:1), `ESCORES` (`NumeroExame`), `REGISTROS` (`SELECT * FROM REGISTROS ORDER BY NUMEROEXAME, NUMEROREGISTRO`; chave `NumeroExame, NumeroRegistro, TipoRegistro`), `REGISTROSRITMO`, `RITMO` (`NumeroExame;NumeroAmostra`), `REGISTROSPRESSAO` e `VENTILOMETRIA` (`NumeroExame;NumeroRegistro`); `ZONASERGOMETRIAS` (`ORDER BY ORDEM`) é detalhe de Ergometrias.
- Obrigatórios (`Required = True`): EXAMES.NumeroExame, EXAMES.TipoExame; REGISTROS.NumeroExame, NumeroRegistro, TipoRegistro; REGISTROSRITMO.NumeroExame, NumeroRegistro; RITMO.NumeroExame; ERGOMETRIAS.NumeroExame; REGISTROSPRESSAO.NumeroExame, NumeroRegistro.
- Demais colunas de EXAMES: NumeroPaciente, Data, Hora, Responsavel, CRM, Convenio, Solicitante, Numero.
- Numeração feita pelo executável, não por trigger: `SELECT GEN_ID(NUMERO_PROXIMO_EXAME, 1) AS PROXIMO_EXAME_NRO FROM RDB$DATABASE` (idem `NUMERO_PROXIMO_PACIENTE`, `NUMERO_PROXIMO_PROTOCOLO`), `SELECT MAX(NUMEROEXAME) AS NRO_ULTIMO_EXAME FROM EXAMES`, `SELECT NUMERO FROM EXAMES WHERE NUMERO = :NUMERO`, `UPDATE EXAMES SET NUMERO=NUMEROEXAME`. A varredura de identificadores na cópia achou os três generators e nenhum trigger com GEN_ID.
- Mínimo exigido pelo importador .erg: 1 Paciente, 1 Exame, 1 Ergometria (item 2).
- ERGOMETRIAS.NumeroDerivacoes define N (13, 12 ou 3) usado para interpretar Amostras/Medias.

**INFERIDO**: um exame aparece na lista com PACIENTES + EXAMES (`TipoExame = 'ERGOMETRIA'`) e abre com ERGOMETRIAS; traçado impresso vem de REGISTROS, ritmo contínuo de RITMO (opcional), pressão de REGISTROSPRESSAO. O caminho mais seguro para introduzir um exame é a importação .erg (o programa renumera e aplica as chaves), não INSERT direto.
**NÃO recuperado**: tipos e subtipos reais das colunas no FDB (ODS 11 não abriu); valores válidos de `TipoRegistro`, `Fase`; se alguma coluna de ERGOMETRIAS é exigida para abrir o exame sem erro; colunas NOT NULL no banco além das marcadas no DFM.
**Confiança**: alta no esquema e nas chaves; média no "mínimo para abrir".

