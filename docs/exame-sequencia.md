# Sequência do exame no ErgoPC 13 (leitura por desmontagem)

Lido por desmontagem direta em 12/12/2026, com conferência por amostragem dos endereços principais. Nada foi conferido em aparelho nem contra exame gravado.

Fonte: `ErgoPC.exe` (PE32, base 0x400000), banco padrão do instalador `ERGOPC13.FDB` (cópia de trabalho, só tabelas de configuração) e DFM extraídos. Nenhum dado de paciente foi lido. Marcação usada: **[lido]** = visto direto na instrução ou no dado citado; **[inferido]** = deduzido do contexto; **[aberto]** = não fechado, com o endereço onde um descompilador deve olhar.

Objetos globais usados abaixo:

| Ponteiro | O que é | Como foi identificado |
|---|---|---|
| `[0x839f74]` / `ebx` nos handlers | formulário principal do exame (tabela de campos publicados `@822666`) | [lido] nomes RTTI |
| `[[0x838b38]]` | módulo de dados (tabela `@7fb026`: datasets e campos) | [lido] nomes RTTI |
| `[0x839e3c]` | diálogo de configurações gerais (tabela `@7dc38e`), guarda a configuração em memória | [lido] |
| `[0x839eec]` | formulário de recuperação (guarda os parâmetros de recuperação) | [lido] offsets, nome [inferido] |
| `[0x839f14]` | formulário do protocolo de rampa | [inferido] pelo uso |
| `[form+0xb10]` | objeto da esteira (TEsteira) | [lido] chamadas a 0x41b878 e 0x41ba50 |
| `[form+0xafc]` | objeto do medidor de pressão (TTango) | [lido] |

## 1. Protocolos

**Origem: banco de dados.** [lido]

- Tabelas `PROTOCOLOS` e `ESTAGIOS` (editáveis) e `PROTOCOLOSDEF` e `ESTAGIOSDEF` (cópia de fábrica, usada no botão de restaurar padrão, `pBotaoDefaultProtocolosClick` 0x433168). No módulo de dados: `SELECT * FROM PROTOCOLOS ORDER BY NOME`, `SELECT * FROM ESTAGIOS ORDER BY NUMEROESTAGIO`, com ESTAGIOS como detalhe de PROTOCOLOS por `NumeroProtocolo = Numero` (DFM `TPDATAMODULEERGOPCFIREBIRD`).
- No banco padrão as duas cópias têm o mesmo conteúdo (18 protocolos; a tabela DEF tem ainda linhas órfãs de estágios dos números 12 a 21). [lido] comparação com leitor próprio das páginas do banco.
- Não há tabela de estágios dentro do executável nem em arquivo da pasta. [lido] as rotinas de estágio leem sempre os campos do dataset (ver seção 2).

**Estrutura.** [lido] catálogo `RDB$RELATION_FIELDS` e DFM

- `PROTOCOLOS`: `Nome` (20), `Numero` (int, chave), `Ergometro` ('Esteira' ou 'Bicicleta'), `Tipo` ('Estágios' ou 'Rampa'; 'Manual' existe como tipo escolhido na tela, sem linha de fábrica), `Tipo_Velocidade` ('mph' em todas as linhas de fábrica).
- `ESTAGIOS`: `NumeroProtocolo`, `NumeroEstagio`, `Tempo` (texto `MM:SS`), `Velocidade` (double), `Elevacao` (double, %), `TempoRampaProva` (texto `MM:SS`).
- **`Tempo` é o tempo acumulado de fim do estágio**, não a duração. [lido] 0x4e2a98: duração = fim atual `[form+0xba4]` menos fim anterior `[form+0xb94]`, ambos como inteiro MMSS convertido por `/100*60 + %100`.
- Velocidade na unidade de `Tipo_Velocidade`. Quando é 'mph' o programa multiplica por 1,60934 antes de mandar à esteira. [lido] 0x4c7b16 `fmul qword [0x4c97b4]` (1.60934), idem 0x4db63f.
- Degrau: velocidade e inclinação mudam de uma vez na troca de estágio. Rampa: ver seção 2.6.
- Bicicleta: `Velocidade` guarda a carga em W. [inferido] pelos rótulos "Carga" e " W" em 0x4c66bc e 0x4c855e.

**Protocolos de esteira de fábrica** (fim do estágio; velocidade em mph; inclinação em %). [lido] do banco padrão

| Protocolo | Estágios (fim) | Velocidade mph | Inclinação % |
|---|---|---|---|
| Bruce | 3 em 3 min até 24:00 (8) | 1.7, 2.5, 3.4, 4.2, 5.0, 5.5, 6.0, 6.5 | 10, 12, 14, 16, 18, 20, 22, 24 |
| Bruce Modificado | 3 em 3 min até 27:00 (9) | 1.7, 1.7, 1.7, 2.5, 3.4, 4.2, 5.0, 5.5, 6.0 | 0, 5, 10, 12, 14, 16, 18, 20, 22 |
| Mini Bruce | 3 em 3 min até 24:00 (8) | 1.7, 1.7, 2.5, 3.4, 4.2, 5.0, 5.5, 6.0 | 0, 10, 12, 14, 16, 18, 20, 22 |
| Ellestad | 03:00, 05:00, 07:00, 10:00, 12:00, 14:00, 16:00, 18:00 | 1.7, 3.0, 4.0, 5.0, 5.0, 6.0, 7.0, 8.0 | 10, 10, 10, 10, 15, 15, 15, 15 |
| Naughton | 3 em 3 min até 24:00 (8) | 1.0, depois 2.0 em todos | 0, 0, 3.5, 7, 10.5, 14, 17.5, 21 |
| Balke | 2 em 2 min até 16:00 (8) | 1.5, depois 2.0 em todos | 0, 0, 5, 10, 15, 20, 25, 25 |
| Balke - Ware | 2 em 2 min até 16:00 (8) | 3.4 fixa | 2, 4, 6, 8, 10, 12, 14, 16 |
| Astrand | 2 em 2 min até 16:00 (8) | 7.0 fixa | 0, 2.5, 5, 7.5, 10, 12.5, 15, 17.5 |
| Kattus | 3 em 3 min até 24:00 (8) | 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.0, 4.0 | 10 nos seis primeiros, 14, 18 |
| Stanford | 3 em 3 min até 30:00 (10) | 3.0 fixa | 0 a 22.5 de 2.5 em 2.5 |
| Stanford Modificado | 3 em 3 min até 15:00 (5) | 2.0 fixa | 3.5, 7, 10.5, 14, 17.5 |
| Cooper | 1 em 1 min até 39:00 (39) | 5.3 nos estágios 1 a 25; depois 5.6, 5.9, 6.2, 6.6, 6.9, 7.2, 7.5, 7.8, 8.2, 8.5, 8.8, 9.1, 9.4, 9.7 | 0 no estágio 1; 2 a 25 de 1 em 1 nos estágios 2 a 25; 25 do 26 ao 39 |
| Mader Masculino | 3 em 3 min até 24:00 (8) | 6.7, 7.8, 8.9, 10.1, 11.2, 11.2, 11.2, 11.2 | 1.0 fixa |
| Mader Feminino | 3 em 3 min até 24:00 (8) | 5.6, 6.7, 7.8, 8.9, 10.1, 11.2, 11.2, 11.2 | 1.0 fixa |
| Rampa (tipo Rampa) | uma linha: Tempo 02:00, TempoRampaProva 08:00 | 2.5 | 0 |

Bicicleta de fábrica: Astrand (3 min, 25 a 200 W de 25 em 25), Balke feminino (2 min, 25 a 200 W), Balke masculino (2 min, 50 a 225 W).

**Chaves de configuração ligadas ao exame** (carregador em 0x42046c; seção, chave, padrão, onde fica). [lido] mapa das chaves tirado do carregador

| Seção / chave | Padrão | Destino |
|---|---|---|
| Ergometro / TipoErgometro | 0 | `[cfg+0xe8c]` (0 esteira; 1 bicicleta [inferido]) |
| Ergometro / Modelo | 0 | `[cfg+0xe90]` |
| Ergometro / PortaSerial | 3 | `[cfg+0xe98]` (valor menos 1) |
| Ergometro / ControleAutomatico | 0 | `[cfg+0xec7]` |
| MedidorPressao / UsarMedidorPressao | 0 | checkbox `[cfg+0xc04]` |
| MedidorPressao / ControleAutomatico | 0 | checkbox `[cfg+0xc08]` |
| MedidorPressao / Modelo, PortaSerial | 0, 4 | controles `[cfg+0xc14]` e seguinte |
| MedidorPressao / TempoFimEstagio | 40 (0x28) | edit `[cfg+0xc00]` (segundos antes do fim do estágio) |
| Protocolo / UtilizarTreinamento | 0 | `[cfg+0xed5]` |
| Protocolo / RecuperacaoFixa | 1 | `[[0x839eec]+0x3d0]` |
| Protocolo / VelocRecuperacao | 3000 | milésimos: 3,0 (fator 0.001 em 0x428538); destino `[rec+0x3b8]` [inferido] |
| Protocolo / InclRecuperacao | 0 | milésimos; destino `[rec+0x3c0]` [inferido] |
| Protocolo / PercVelocRecuperacao | 40000 | milésimos: 40 %; destino `[rec+0x3bc]` [inferido] |
| Protocolo / PercInclRecuperacao | 0 | milésimos; destino `[rec+0x3c4]` [inferido] |
| Protocolo / CargaRecuperacao, PercCargaRecuperacao | 0, 0 | milésimos |
| Protocolo / TempoEntreRegistrosRecuperacao | 2 | `[[0x839eec]+0x3d4]` (minutos) |
| Protocolo / ProtocoloAtivoEsteira, ProtocoloAtivoBicicleta | -1, -1 | `[cfg+0xe7c]`, `[cfg+0xe78]` |
| Protocolo / FormulaVO2Rampa, FatorCorrecaoRampa1, 2 | 0 | `[cfg+0xf30]`, `[cfg+0xf34]`, `[cfg+0xf38]` |
| Protocolo / FormulaVO2Bruce, FatorCorrecaoVO2BruceTermo1, 2 | 0 | `[cfg+0xf3c]`, `[cfg+0xf40]`, `[cfg+0xf44]` |
| Protocolo / FormulaVO2Outros, FatorCorrecaoVO2OutrosTermo1, 2 | 0 | `[cfg+0xf48]`, `[cfg+0xf4c]`, `[cfg+0xf50]` |
| Protocolo / FormulaVO2Cicloergometro | 0 | `[cfg+0xf54]` |
| Protocolo / ApresentarAlertaDeMedicaoDePressao | 0 | lido por 0x43d200 |
| Protocolo / SegundosParaAlertaDeMedicaoDePressaoAntesDoEstagio | 40 | `[cfg+0xce5]`, lido por 0x43d210 |
| Protocolo / SegundosParaAlertaDeMedicaoDePressaoDepoisDoEstagio | 19 | `[cfg+0xce6]`, lido por 0x43d220 |
| Unidades / UnidadeVelocidade | 0 | `[cfg+0xea4]` (0 mostra mph, outro valor km/h; só exibição) |

Os offsets `+0x3b8` a `+0x3c4` do formulário de recuperação foram ligados às quatro chaves pela ordem de uso em 0x4c8c57 a 0x4c8fb1; a gravação exata de cada um está em 0x4262dd a 0x42666a. [aberto] confirmar ali qual chave cai em qual offset.

## 2. Máquina de estados

### 2.1 Estado e fases

Estado em `[form+0xb64]`, trocado só pela rotina **0x4c5e90(form, novoEstado)**. [lido] 0x4c5ee6 `mov [ebx+0xb64], esi` e o switch em 0x4c5ef2 a 0x4c5f25.

| Valor | Fase | Texto que a rotina põe na tela | Entrada no switch |
|---|---|---|---|
| 0 | inicial (sem exame correndo) | limpa arquivo de intervalos R-R | 0x4c5f30 |
| 5 | Repouso, com lista de manobras | "Manobra", "Repouso" | 0x4c60eb |
| 10 | Pré-esforço | "Manobra", "Pré-Esforço" | 0x4c627f |
| 20 | Treino (aquecimento com velocidade livre) | "Treino", "Velocidade", "Carga" | 0x4c63d6 |
| 30 | Esforço | "Estágio", "Esforço" | 0x4c67e9 |
| 40 | Recuperação | "Recuperação", "Pós-Esforço" | 0x4c87ad |

O mesmo valor é gravado no campo `Fase` dos registros (seção 3). [lido] 0x4cec55.

Outros campos do formulário usados pela sequência: [lido] salvo indicação

- `[+0xb74]`: precisa ser 10 para o tique e as rotinas de estágio agirem (monitor ativo [inferido]).
- `[+0xb80]`, `[+0xb7c]`, `[+0xb7e]` (words): horas, minutos, segundos do cronômetro da fase. Segundos decorridos = `h*3600 + m*60 + s` (0x4c87c2, 0x4dbf04).
- `[+0xb84]`: contador de segundos totais, gravado em `SegundosTotal`.
- `[+0xb54]`: índice do estágio; `[+0xba4]`: fim do estágio atual (MMSS); `[+0xb94]`: fim do anterior; `[+0xb8c]`, `[+0xb90]`, `[+0xb88]`: fim em segundos, duração e relógio do estágio.
- `[+0xb04]`: cronômetro; byte `+0x40` = correndo. `[+0x984]` `pTimerCronoEstagios`. `[+0xb08]` e `[+0xb0c]`: timers da rampa (velocidade e inclinação).
- `[+0xbcc]`, `[+0xbd0]`: velocidade e inclinação correntes da rampa. `[+0xbbc]`, `[+0xbc0]`: alvo no modo manual. `[+0xbc4]`, `[+0xbc8]`: alvo de recuperação. `[+0xbd4]`: carga da bicicleta.
- `[+0xbd8]`: texto do estado da esteira: "Ativa", "Parada", "Par Ex", "Limit.", "V.Rep.".
- `[+0xbec]`: duração do esforço em segundos, guardada ao entrar na recuperação (0x4c87fb).
- `[+0xb4c]`: FC atual. `[+0xb68]`, `[+0xb6c]`: PAS e PAD correntes. `[+0xc14]`: pressão pendente de gravação.

### 2.2 O que muda de fase

- **Botão de fase** `pBotaoFaseClick` 0x4c5a38. [lido]
  - Estado 10: exige peso, estatura e VVM positivos (mensagem "O peso do paciente deve ter um valor positivo." e abertura da anamnese 0x4c3e0c). Se ainda não há registro, faz um registro automático (curto 0x4ce7f8 se `[cfg+0xe9c]==0` ou `[form+0xbfc]==3`, senão longo 0x4ce8e8). Depois: com `UtilizarTreinamento` e esteira com controle automático (ou bicicleta) vai a 20; senão vai a 30.
  - Estado 20: vai a 30 (na rampa com cronômetro correndo, antes desliga os timers e chama 0x4e4c1c(form, 1)).
  - Estado 30: se a esteira está em "Par Ex" chama `pBotaoIniciaParaCronoClick` 0x4ccc34; vai a 40.
- **Fim do último estágio** (protocolo de estágios): no tique, quando os segundos decorridos chegam ao fim do estágio, se o estágio atual é o último (`RecNo == RecordCount`, 0x4cc826 a 0x4cc852) chama 0x4c5e90(form, 0x28); senão 0x4db39c(form, 0) (próximo estágio). [lido]
- **Entrada no esforço já além do último estágio**: 0x4dbee0 devolve 0x28 e a rotina chama a si mesma com 0x28 (0x4c7888 a 0x4c78b5). [lido]
- **FC**: não foi vista troca de fase por frequência cardíaca nas rotinas lidas. [lido] nas rotinas 0x4c5a38, 0x4cbeec, 0x4db39c, 0x4dbee0; [aberto] para o resto do formulário.
- Parar a recuperação: `pBotaoPararRecuperacaoClick` 0x4dbe8c, habilitado ao entrar em 40 (0x4c8b7a). [aberto] corpo não lido.

### 2.3 Entrada no esforço (estado 30), protocolo de estágios

[lido] 0x4c787b a 0x4c7cd3

1. `[form+0xb54]` recebe o índice inicial e 0x4dbee0(form) posiciona o dataset de estágios: lê `Tempo` do último estágio; se já passou devolve 40; senão percorre do primeiro em diante até achar o primeiro estágio cujo fim é maior que o tempo decorrido, guardando o fim em `[form+0xba4]`.
2. Se esteira (`TipoErgometro == 0`) com `ControleAutomatico`: com cronômetro correndo, `[+0xb74]==10` e esteira em modo automático (`[esteira+0x68]`): velocidade = campo `ESTAGIOS.Velocidade` (vezes 1,60934 se `PROTOCOLOS.Tipo_Velocidade == "mph"`), inclinação = `ESTAGIOS.Elevacao`; chama **0x41b878(esteira, velocidade km/h)** e **0x41ba50(esteira, inclinação %)**; estado da esteira "Ativa". Caso contrário "Parada".
3. Chama 0x4ca448(form, 1, 1, 1, 0, 0) (atualização da tela [inferido]).

A entrada no esforço zera o cronômetro (`pBotaoZeraCronoClick` 0x4cd658 em 0x4c697f); se vinha do estado 10 com cronômetro correndo, antes chama 0x4ccc34. [lido]

### 2.4 Troca de estágio

**0x4db39c(form, flag)**, chamada pelo tique (flag 0), pelo botão de próximo estágio `pBotaoProximoEstagioClick` 0x4d7908 (flag 1, só no estado 30) e por 0x449274 e 0x49ebc0 (botões equivalentes de outras telas). [lido]

- Só age com `[+0xb74]==10` e estado 30.
- `[+0xb94] = [+0xba4]` (fim anterior), `[+0xb54]++`, avança o dataset, lê o novo `Tempo` em `[+0xba4]`, marca `[+0xb98]=1`.
- Com esteira e controle automático: velocidade do novo estágio (vezes 1,60934 se mph) para 0x41b878 e elevação para 0x41ba50; depois 0x4ca448.
- Atualiza os textos (" mph  ", " Km/h  ", " %", " W") e, se chegou ao último estágio, desabilita o botão de próximo.
- No fim chama 0x4d0440(form, valor do campo `[dm+0x5e8]`). [aberto] papel de 0x4d0440 (também chamada no tique em 0x4cbfff e 0x4cc49c).
- Nos estados 5 e 10 o botão de próximo estágio só anda na lista de manobras (`[+0xb50]`, lista em `[+0xac0]`). [lido] 0x4d7932.

Relógio do estágio: `pTimerCronoEstagiosTimer` 0x4e2a98 calcula fim e duração do estágio a partir de `[+0xba4]` e `[+0xb94]`; conforme a opção `[[cfg+0xbf0]+0x270]` conta regressivo (decrementa `[+0xb88]`; ao zerar chama 0x4e2664, que zera os campos e mostra "00:00") ou progressivo. [lido] É só o mostrador; quem troca o estágio é o tique.

### 2.5 Do alvo ao quadro A0 VV II

- **0x41b878(esteira, v)**: v <= 0 vira 0; limita ao máximo `[esteira+0x44]` e ao mínimo `[esteira+0x5c]`; grava o alvo em `[esteira+0x54]`; despacha por modelo `[esteira+0x38]` (6, 7, 8, 9, 10). [lido] 0x41b87f a 0x41b976
- **0x41ba50(esteira, i)**: limita ao máximo `[esteira+0x48]` e ao mínimo `[esteira+0x60]`; grava em `[esteira+0x58]`; despacha por modelo. [lido]
- A rotina do quadro 0x41bb30 monta o byte 0xA0 (0x41bb4d) e trabalha com `[esteira+0x4c]` (velocidade corrente) e `[esteira+0x50] = [esteira+0x58]` (0x41bbcb). [lido] A leitura de `[esteira+0x54]` como origem de VV não foi conferida instrução a instrução nesta passada. [inferido]
- Unidade interna do alvo: km/h e %. [lido] pelas conversões de mph em todos os chamadores.

### 2.6 Rampa

[lido] 0x4c6a3c a 0x4c73c0, 0x4dd790, 0x4dd8fc, 0x4b6aef a 0x4b6b45

- Ao entrar no esforço com tipo "Rampa" o programa abre o formulário de rampa (`[0x839f14]`, `ShowModal` em 0x4c6d3b). Se vinha do treino, passa a velocidade e a inclinação atuais como ponto de partida (`[rampa+0x40c]`, `[rampa+0x414]`); senão passa -1.
- Campos do formulário de rampa: `+0x40c` velocidade inicial, `+0x410` velocidade final, `+0x414` inclinação inicial, `+0x418` inclinação final, `+0x434` intervalo do passo de velocidade (s), `+0x438` intervalo do passo de inclinação (s); bicicleta: `+0x428` carga inicial, `+0x42c` carga final, `+0x43c` intervalo (s). [lido] offsets; nomes [inferido] pelo uso.
- Dois timers criados em tempo de execução: `[form+0xb08]` (handler 0x4dd790) e `[form+0xb0c]` (handler 0x4dd8fc); intervalos = campo vezes 1000 ms (0x4c6eec, 0x4c6f12).
- Passo de velocidade (0x4dd790): enquanto `final - atual > 0.099`, `atual += 0.1` km/h e chama 0x41b878. Depois do final, se a opção `[rampa+0x448]` está ligada, segue subindo até o limite `[rampa+0xebc]`. Bicicleta: passos de 5 W até a carga final (limite 800 W).
- Passo de inclinação (0x4dd8fc): enquanto `final - atual > 0.499`, `atual += 0.5` % e chama 0x41ba50; mesma extensão opcional com `[rampa+0x44c]` e limite `[rampa+0xec0]`.
- Na rampa o `Tempo` da única linha do protocolo (02:00 de fábrica) vira `[form+0xbe4]` e serve de **intervalo entre registros automáticos** (seção 3). `TempoRampaProva` (08:00) é a duração prevista da prova.
- [aberto] Como o formulário calcula velocidade final, inclinação final e os dois intervalos a partir do VO2 previsto e de `TempoRampaProva`: classe do formulário de rampa, handlers em 0x44c3f0 a 0x44c8c8 e vizinhança; rotina 0x4e4bac (chamada antes de abrir) e 0x4dd5b8 (VO2 máximo previsto, seção 5).

### 2.7 Manual

[lido] 0x4c749d a 0x4c786c. Velocidade e inclinação vêm dos campos `pEditVelocidade` e `pEditInclinacao` (convertendo de mph se a unidade de exibição é mph) e dos botões de mais e menos (`pBitBtnAumentaVelocidadeClick` 0x4e2304 etc.); o alvo fica em `[form+0xbbc]` e `[form+0xbc0]`. Só existe para esteira com controle automático (mensagem "O protocolo manual só pode ser escolhido...").

### 2.8 Recuperação (estado 40)

[lido] 0x4c87ad a 0x4c977b

1. Desliga `pTimerCronoEstagios`, chama 0x4e2664, guarda a duração do esforço em `[form+0xbec]`, zera o cronômetro (0x4cd658 em 0x4c8a92). O cronômetro da recuperação recomeça de zero.
2. Na rampa de esteira, ou na bicicleta, chama 0x4dd758 antes (rotina curta que consulta os dois timers da rampa). [aberto] efeito exato.
3. Esteira com controle automático: calcula o alvo de recuperação.
   - `RecuperacaoFixa` ligada: velocidade = `[rec+0x3b8]`, inclinação = `[rec+0x3c0]` (valores absolutos; padrão 3,0 e 0).
   - Senão, percentual do último valor do esforço, com fator 0.01 (0x4c97c8): rampa usa `[form+0xbcc]` e `[form+0xbd0]`; manual usa `[form+0xbbc]` e `[form+0xbc0]`; estágios usam `Velocidade` (vezes 1,60934 se mph) e `Elevacao` do estágio atual. Percentuais em `[rec+0x3bc]` (velocidade) e `[rec+0x3c4]` (inclinação).
   - Limita aos mínimos e máximos da esteira e grava em `[form+0xbc4]` e `[form+0xbc8]`.
   - Se a esteira está em automático: com cronômetro correndo chama 0x41b878 com o alvo de velocidade; chama 0x41ba50 com o alvo de inclinação (0x4c931c a 0x4c9340).
   - A velocidade de recuperação fixa é tratada como km/h (vai direto ao setter, sem conversão). [lido] ausência de `fmul 1.60934` nesse ramo.
4. Tela: "Recuperação", "Pós-Esforço", habilita `pBotaoPararRecuperacao`, os edits de velocidade e inclinação ficam editáveis.
5. Não há tempo fixo de recuperação nas rotinas lidas; ela dura até o operador parar. [lido] no tique; [aberto] 0x4dbe8c.

**Parada da esteira**: o quadro de parada `AA` e a rampa de desaceleração ficam no objeto da esteira (já documentado). Na sequência do exame a parada vem de `pBotaoIniciaParaCronoClick` 0x4ccc34 (para o cronômetro e chama 0x41b878 em 0x4ccd74 e 0x4cceab) e de 0x4dbe8c. [aberto] valores exatos passados em 0x4ccc34 e 0x4dbe8c.

## 3. Registros

**Rotina única: 0x4ceaac(form, tipo)**. [lido]

- `pBotaoRegistroCurtoClick` 0x4ce7f8 chama com 0; `pBotaoRegistroLongoClick` 0x4ce8e8 com 1; `pBotaoRegistroDeRepousoClick` 0x4ce9d8 com 2. Logo **`TipoRegistro`: 0 curto, 1 longo, 2 repouso**.
- **`Fase` = valor do estado** (5, 10, 20, 30, 40). 0x4cec55.

Campos gravados em `REGISTROS` (0x4ceb4a a 0x4cefa9): [lido]

| Campo | Origem |
|---|---|
| NumeroExame | campo do exame corrente |
| NumeroRegistro | `RecordCount + 1` |
| TipoRegistro | parâmetro (0, 1, 2) |
| Minutos, Segundos | `[form+0xb7c]`, `[form+0xb7e]` |
| Tempo | hora montada de `[+0xb80]`, `[+0xb7c]`, `[+0xb7e]` (0x7a1ee0) |
| SegundosTotal | `[form+0xb84]` |
| Fase | `[form+0xb64]` |
| VelocidadeErgometro, ElevacaoErgometro | 0x4cf998(form, &v, &i) |
| Estagio | 0x4cf04c(form) |
| EstagioNome | 0x4cf164(form, estagio, v, i) |
| Vo2, Met | só na fase 30: VO2 = 0x444bb4(tempo em minutos, v, i); MET = VO2 vezes 0.285714 (1/3,5) |
| CanalRitmo | 1 no registro de repouso; senão `[form+0xbf4]` |
| Imprime | 1 |
| Nota | texto do campo de nota de `[0x839f40]` |
| Sensibilidade | blob de 13 bytes (um por canal, de `[cfg+0xd1c + 4*i]` via 0x46f588) |
| Cores | blob de 0x34 bytes |
| Medias, Amostras, Fc, níveis de ST | preenchidos depois de 0x4cefb5 (chamadas 0x46f59c e seguintes) |

[aberto] 0x4cefb5 a 0x4cf032 e 0x4cf998, 0x4cf04c, 0x4cf164: quantidade de amostras por tipo de registro (curto e longo), origem da FC gravada e numeração do estágio fora do esforço. Leitores citados (0x455653 e 0x46c26f) não foram relidos nesta passada.

Se `[cfg+0xed1]` está ligado, cada registro chama antes `pBotaoRegistroPressaoClick` 0x4ce470 (grava a pressão junto). [lido] 0x4ceaf2.

**Registros automáticos** (tique 0x4cbeec, sempre condicionados a `pCheckBoxRegistroAutomatico` marcado e ao botão de registro habilitado; curto se `[cfg+0xe9c]==0` ou `[form+0xbfc]==3`, senão longo). [lido]

| Quando | Endereço |
|---|---|
| Ao sair do pré-esforço pelo botão de fase, se ainda não há registro | 0x4c5a38 |
| Esforço, estágios: no segundo em que o tempo decorrido iguala o fim do estágio (desde que `[form+0xbdd]` e `[form+0xbde]` sejam 0), antes de trocar de estágio ou ir à recuperação | 0x4cc74c a 0x4cc869 |
| Esforço, rampa: a cada múltiplo do intervalo `[form+0xbe4]` (02:00 de fábrica) | 0x4cc3a9 a 0x4cc455 |
| Recuperação: aos 60 s e a cada `TempoEntreRegistrosRecuperacao` minutos (`[rec+0x3d4]` vezes 60 s) | 0x4cca8a a 0x4ccb27 |

Não foi visto registro automático de pico separado: o registro do fim do último estágio (ou o manual) faz esse papel. [inferido] `[form+0xbdd]` é ligado com o estado "Limit." e `[form+0xbde]` com "V.Rep." em 0x4de22d e 0x4de3ab (limite da esteira atingido e velocidade repetida [inferido]); nesses casos o tique pula o registro e a troca de estágio.

Tendência a cada 15 tiques nos estados 30 e 40: grava FC (`[+0xb4c]`) e o ST do canal de ritmo em dois streams (`[+0xbac]`, `[+0xbb0]`) e chama 0x4d91cc. [lido] 0x4cbf58 a 0x4cbfd8. No estado 30 acumula `[+0xbe8] += velocidade alvo / 3600` (distância em km). [lido] 0x4cc016, constante 0.000277778.

## 4. Pressão

**Disparo.** [lido]

- Manual: `pButtonMedirPressaoClick` 0x4e2ef0.
- Automático: o tique chama o mesmo handler quando `(fim do estágio ou intervalo) - tempo decorrido == TempoFimEstagio` (texto do edit `[cfg+0xc00]`, padrão 40 s), desde que o checkbox `[cfg+0xc08]` (medidor em controle automático) e `pCheckBoxRegistroAutomatico` estejam marcados. Estágios: 0x4cc9c0 a 0x4cca3d. Rampa: 0x4cc4c4 a 0x4cc53d.
- Recuperação: aos `60 - TempoFimEstagio` segundos, e depois quando `segundos % (TempoEntreRegistrosRecuperacao*60 - TempoFimEstagio) == 0` (assim está no código, 0x4ccb3c a 0x4ccc0f).

**Comando.** [lido] 0x4e2ef0, 0x65a240, 0x65a30c

- `[form+0xabe]`: medição em curso (ignora novo clique). `[form+0xabd]`: medidor iniciado. `[form+0xabc]`: medidor presente.
- Se já iniciado: botão mostra "Medindo...", envia **`STRT\n\r`** (0x65a30c). Se não: envia **`INIT\n\r`** (0x65a240); a resposta `INITR\n\r` dispara `pTangoTangoPronto` 0x4e2ec8, que chama 0x4d9c74 (segue para a medição [inferido]).
- Outros comandos na classe: `ENDD\n\r`, `DATA\n\r`, `STOP\n\r`, `CLRR\n\r` (cadeias em 0x82a665 a 0x82a68d).

**Resposta e parser.** [lido] 0x659e24 a 0x65a0df

- Linhas terminadas em `\n\r` (0x0a 0x0d). Modelos de linha na imagem: `INITR\n\r`, três linhas `00000\n\r` e o marcador `0000T`.
- Estado do objeto em `[tango+0x38]` (2 pronto, 3 iniciado).
- Resultado: três linhas de 5 caracteres; de cada uma o programa tira `SubString(3, 3)` (0x43f6e4 com edx=3, ecx=3) e converte com `StrToInt` (0x7a15c8), em 0x659f16, 0x659f5a, 0x659f9e. Os três inteiros vão ao evento `[tango+0x48]` (0x65a0df).
- `pTangoMedidaPronta` 0x4e2ce8 põe o primeiro valor em `pEditPAS` e o segundo em `pEditPAD`, volta o botão para "Medir" e zera `[form+0xabe]`. [lido] O terceiro valor não é usado pelo handler. [lido] Que a ordem das linhas seja sistólica, diastólica e pulso é [inferido] pelo destino dos dois primeiros.
- [aberto] quem pede o resultado (`DATA\n\r`) e quando: 0x65a39c e a parte do parser antes de 0x659e24 (contadores em 0x82a5cc, 0x82a5d4, 0x82a5d8).

**O que vai para `REGISTROSPRESSAO`** (`pBotaoRegistroPressaoClick` 0x4ce470). [lido]

| Campo | Origem |
|---|---|
| NumeroExame, NumeroRegistro | exame corrente, sequência |
| Fase | `[form+0xb64]` |
| Estagio, EstagioNome | 0x4cf04c, 0x4cf164 |
| Tempo, SegundosTotal | cronômetro, `[form+0xb84]` |
| Pas, Pad | `[form+0xb68]`, `[form+0xb6c]` |
| Dp | `Pas * FC` (`imul edx, [eax+0xb4c]` em 0x4ce6c5) |
| Fc | `[form+0xb4c]`, limitada a 240 (0x4ce6ea `cmp eax, 0xf0`) |

Gravação automática: o registro automático liga `[form+0xc14]`; quando o tempo passa `SegundosParaAlerta...DepoisDoEstagio` (padrão 19 s) do fim do estágio e o alerta de pressão está habilitado (0x43d200), o tique grava a linha com o conteúdo de `pEditPAS` e `pEditPAD` (0x4cc2c8 a 0x4cc39c, 0x4cc8df a 0x4cc9b3) e zera a pendência. O alerta visual troca as cores de `LabelPAS` e `LabelPAD` entre `antes` segundos do fim e `depois` segundos após. [lido]

## 5. Fórmulas

**VO2 no registro** (ml/kg/min), despacho em 0x444bb4. [lido] constantes nos endereços citados

Sejam t = tempo de esforço em minutos, v = velocidade em km/h, G = inclinação em %, vm = v*1000/60 (m/min).

As opções abaixo são as de **Configurar VO2** do ErgoPC (formulário `TpFrmConfigurarVO2`): no Bruce, "Bruce", "McConnel TR e Clark BA", "ACSM Corrida", "ACSM Caminhada"; nos outros, "Balke", "ACSM Corrida", "ACSM Caminhada". Ficam em `%PUBLIC%\Micromed\ErgoPC\WinEPC.ini` (caminho nas strings do executável; seção `Protocolo`, chaves do carregador 0x42046c). [lido] nomes e chaves; o arquivo em si nunca foi visto.

- Esteira, tipo Estágios, protocolo de nome "Bruce": rotina 0x444e64, seletor `FormulaVO2Bruce` (`[cfg+0xf3c]`):
  - 0: por tempo e perfil. Condicionamento "Cardiopata": `2.33*t + 9.48`. Sexo masculino e "Sedentário": `3.29*t + 4.07`. Masculino não sedentário: `3.78*t + 0.19`. Feminino: `3.36*t + 1.06`.
  - 1: `2.282*t + 8.545`.
  - 2: `(0.2*vm + 0.9*vm*G/100 + 3.5) * fator1 + fator2` (`[cfg+0xf40]`, `[cfg+0xf44]`).
  - 3: `0.1*vm + 1.8*vm*G/100 + 3.5`, com os mesmos fatores [inferido] (final do ramo em 0x445133 não listado).
- Esteira, Estágios com outro nome, ou tipo Manual: rotina 0x4451e4, seletor `FormulaVO2Outros` (`[cfg+0xf48]`):
  - 0: `(G/100 + 0.073) * vm * 1.8`.
  - 1: `(0.2*vm + 0.9*vm*G/100 + 3.5) * fator1 + fator2` (`[cfg+0xf4c]`, `[cfg+0xf50]`).
  - 2: `(0.1*vm + 1.8*vm*G/100 + 3.5) * fator1 + fator2`.
- Esteira, Rampa: rotina 0x4452f4:
  - v > 7 km/h: `3.333*v + 0.15*v*G + 3.5`; senão `1.667*v + 0.3*v*G + 3.5`; resultado vezes `[cfg+0xf34]` mais `[cfg+0xf38]`.
- Bicicleta: rotina 0x445384, W = carga, P = peso (kg), seletor `[cfg+0xf54]`:
  - 0: `(11.4*W + 260)/P + 3.5`; 1: `(12*W + 300)/P`; outro: `10.8*W/P + 7`.

**MET** = VO2 / 3,5 (0x4cedd3, constante 0.285714). [lido]

**VO2 máximo previsto** (0x4dd5b8, guarda em `[form+0xbe0]`): masculino `60 - 0.55*idade`; feminino `48 - 0.37*idade`; na esteira o resultado é multiplicado por 1.11. [lido] constantes 0.55, 60, 0.37, 48, 1.11; que a variável seja a idade é [inferido].

**Duplo produto** = PAS vezes FC (seção 4). [lido]

**FC máxima alcançada** (`ERGOMETRIAS.FCMaxAval`, `[dm+0x330]`): a rotina em 0x4bc126 a 0x4bc2a7 percorre os registros de ECG do exame (tabela `REGISTROS`) e, a cada registro com `Fase` = 30 (esforço) e `Estagio` > 0, copia o `Fc` do registro para `FCMaxAval`, a velocidade para `[dm+0x3b4]` e a inclinação para `[dm+0x3b8]`; para no primeiro registro de fase maior que 30. Sem registro de esforço, zera os três. [lido] Ou seja: a "FC máx." do ErgoPC é a **FC do último registro de ECG feito no esforço**, não o maior valor visto no exame nem a FC anotada com a pressão (`REGISTROSPRESSAO`). Sem registro de ECG no pico, ela fica abaixo da FC de pico. O campo é editável na tela Cálculos do ErgoPC (`pDBEditFCMaxEditavel`). O primeiro registro, quando é de fase menor que 30, dá a FC de `[dm+0x3b0]` (pré-esforço [inferido]).

**Duração da prova** (`ERGOMETRIAS.DuracaoDaProva`, `[dm+0x700]`): gravada em 0x4ba7d3 a 0x4ba86f a partir de `[form+0xbec]`, os segundos de esforço guardados ao entrar na recuperação (seção 2). [lido] É o tempo de esforço, não o tempo do último registro nem da última pressão.

**FC máxima prevista**: não localizada. [aberto] Campo `ERGOMETRIAS.FCMaxPrev` em `[dm+0x334]`; acessos em 0x44e350, 0x46d949, 0x46dc51, 0x474ca3, 0x48b0b5, 0x48d9bd; campo de tela `pDBEditFCMaxPrevista` (formulário `@7e21ce`, offset 0x4c8, usos em 0x454a38, 0x4704e6, 0x493c25) e `pEditFCSubmaxPrevista`. Procurar ali a constante 220 como imediato inteiro.

## 6. Em aberto, para um descompilador

| Ponto | Onde olhar |
|---|---|
| Cálculo da rampa (finais e intervalos a partir do VO2 previsto e de TempoRampaProva) | classe do formulário de rampa, 0x44c3f0 a 0x44c8c8; 0x4e4bac; 0x4e4c1c |
| Parada: valores enviados à esteira ao parar o cronômetro e ao parar a recuperação | 0x4ccc34 (chamadas em 0x4ccd74, 0x4cceab, 0x4cd30d, 0x4cd37c); 0x4dbe8c |
| Papel de 0x4d0440, 0x4d91cc, 0x4ca448, 0x4df348, 0x4d8b94 | as próprias rotinas |
| Fim da rotina de registro: amostras, médias, FC, ST por tipo de registro | 0x4cefb5 a 0x4cf032; 0x46f59c; 0x4cf998; 0x4cf04c; 0x4cf164 |
| Leitores de TipoRegistro e Fase na revisão e no laudo | 0x455653, 0x46c26f |
| Fases 0, 5, 10 e 20 por dentro (manobras, treino) | 0x4c5f30, 0x4c60eb, 0x4c627f, 0x4c63d6 |
| Sentido exato de `[form+0xbdd]`, `[form+0xbde]`, `[form+0xbdc]` | 0x4de1c0 (rotina que escreve "Limit.", "V.Rep.", "Par Ex") |
| Pedido e leitura do resultado do medidor de pressão | 0x65a39c (`DATA`), parser 0x659877 a 0x659e24 |
| Qual chave de recuperação cai em cada offset `+0x3b8` a `+0x3c4` | 0x4262dd a 0x42666a |
| FC máxima prevista | endereços da seção 5 |
| FormActivate 0x4b7468 e inicialização 0x4e322c | não relidos nesta passada; os timers da rampa são criados em 0x4b6aef a 0x4b6b45 |
