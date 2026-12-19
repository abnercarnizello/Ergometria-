# O exame feito pelo próprio ErgoCDB

Tela **Exame** (`/exame`), no mesmo programa do gerador de laudos. **Nada disto rodou em esteira, aparelho de ECG ou paciente**: tudo o que está abaixo foi conferido só contra aparelhos simulados (`tests/teste_exame.py`) e no modo Simulação da própria tela. Antes de paciente: bancada da esteira e do ECG ([README](../README.md)), depois um exame inteiro sem ninguém na esteira e com simulador de ECG.

## O que a tela faz

1. **Novo exame**: paciente, prontuário, idade, sexo, peso, estatura, protocolo, a **anamnese** com os campos e as opções da tela de anamnese do ErgoPC (tudo opcional) e o modo (Simulação ou aparelhos de verdade). Vindo da tela **Pacientes**, nome, sexo, idade (pela data de nascimento) e prontuário chegam do cadastro do ErgoPC; a anamnese de exames anteriores não é copiada. Em Simulação o ECG é sintético e a esteira é de mentira, pelos mesmos caminhos do código dos aparelhos; nada é gravado.
2. **Preparo**: calibra o ECG como o ErgoPC faz ao abrir o exame ([ecg-escala-filtros.md](ecg-escala-filtros.md)). Se a calibração não passa, o exame segue com aviso de que o traçado está sem escala em mV.
3. **Repouso → Esforço → Recuperação → Encerrado**, com as 12 derivações correndo (25 mm/s, 10 mm/mV, 1 mm = 4 pontos da tela), FC, batimento médio de 16 batimentos com ST por derivação, estágios do protocolo, velocidade e inclinação que estão indo para a esteira, MET, pressão anotada à mão e registros.
4. **Parar esteira** está sempre na tela durante o exame: manda na hora o byte de parada que o ErgoPC manda (sem rampa de descida) e, se for no esforço, passa para a recuperação.
5. Encerrado o exame, **Fazer o laudo** abre o Laudo já no exame feito aqui, com FC, PA, duplo produto, duração, protocolo, MET, a anamnese e, se a injeção foi marcada, a FC na injeção preenchida.

## Regras seguidas (as do ErgoPC, lidas do executável)

| Parte | Regra | Onde foi lida |
|---|---|---|
| Filtros | muscular e de rede/linha de base do ErgoPC, ligados por padrão; a tela desliga cada um | [ecg-escala-filtros.md](ecg-escala-filtros.md) |
| QRS e FC | limiar que decai sobre DII filtrada, FC = 60·fs / média dos 8 últimos RR, teto de 240, zera com 3 s sem QRS | [ecg-qrs-st.md](ecg-qrs-st.md) |
| Batimento médio | 16 batimentos regulares, cada derivação alinhada no próprio pico | idem |
| ST | pontos fixos a partir do R: base −56,7 ms, J +60 ms, ST 80 ms depois do J; inclinação de J ao ST | idem |
| Protocolos | 14 protocolos de esteira de fábrica (Bruce, Bruce Modificado, Mini Bruce, Ellestad, Naughton, Balke, Balke-Ware, Astrand, Kattus, Stanford, Stanford Modificado, Cooper, Mader masc. e fem.) | [exame-sequencia.md](exame-sequencia.md) |
| Estágios | troca no fim do tempo do estágio; fim do último estágio leva à recuperação; nenhuma troca por FC | idem |
| Registros automáticos | fim de cada estágio; recuperação aos 60 s e depois a cada 2 min | idem |
| Recuperação | 3,0 km/h e 0 %, sem tempo fixo | idem |
| VO2 e MET | a fórmula escolhida em Configurar VO2 do ErgoPC deste PC (lida do `WinEPC.ini`); de fábrica, Bruce pelo tempo de esforço e perfil, os outros por velocidade e inclinação; MET = VO2 / 3,5. A tela diz qual fórmula está valendo | idem |
| Duplo produto | PAS × FC | idem |

## Onde o ErgoCDB difere do ErgoPC, de propósito

- **FC máxima prevista = 220 − idade.** A fórmula do ErgoPC não foi achada no executável.
- **FC máxima do exame = a maior FC medida no esforço.** No ErgoPC é a FC do último registro de ECG do esforço ([exame-sequencia.md](exame-sequencia.md), seção 5).
- **MET no Bruce cresce dentro do estágio** quando vale a fórmula de fábrica do ErgoPC (Bruce, pelo tempo de esforço: aos 3:32, homem não sedentário, 3,9 MET). É o que o ErgoPC faz. Com "ACSM Caminhada" escolhida no ErgoPC, o MET passa a ser o da carga do estágio (4,6 no estágio 1 do Bruce, 7,0 no 2). Os fatores de correção que o ErgoPC aplica às fórmulas ACSM não entram.
- **Marcar injeção** (botão no esforço): guarda o momento e a FC da injeção do radiofármaco e faz um registro de ECG. O ErgoPC não tem isso. A FC vai para o laudo de medicina nuclear.
- **A tela sumiu, a carga não sobe.** Se a tela fica mais de 5 s sem consultar o programa durante o esforço, o relógio do protocolo espera (a esteira segue como está) e a tela avisa quando volta.
- **Recuperação nunca acelera a esteira**: vai a 3,0 km/h ou fica na velocidade em que estava, a que for menor. Os botões − e + mudam de 0,5 em 0,5 km/h, até 6 km/h.
- **Registro "pico"** ao passar para a recuperação pela mão e **"parada"** ao parar a esteira no esforço. O ErgoPC não tem registro de pico automático.
- **Batimento médio**: o batimento entra na média quando as amostras depois do pico já chegaram; o ErgoPC usa sempre o penúltimo batimento da fila. A regra de aceitação é a mesma.
- **Filtro de rede a 600 Hz**: o ErgoPC erra o índice de um coeficiente; aqui está o filtro simétrico ([ecg-escala-filtros.md](ecg-escala-filtros.md)).
- **Encerrar** pede dois toques em 4 s. Fechar a janela preta com exame aberto tenta mandar a parada para a esteira (não testado).

## O que fica gravado

Só com aparelhos de verdade, na pasta `exames` ao lado do programa (ou a de `[aparelhos] exames=` no `ergocdb.ini`), com data e hora no nome:

- `.ecg`: traçado calibrado **sem filtro**, int16 little-endian, 8 derivações intercaladas (I, II, V1 a V6), 600 por segundo, 200 unidades por mV;
- `.json`: paciente com a anamnese, protocolo, registros (com o número da amostra e o ST de cada derivação), pressões, tendência de FC e o resumo;
- `.rtf`: o laudo, quando gravado pelo gerador.

**Esses arquivos têm nome de paciente e traçado: ficam no PC do exame.** A pasta `exames/` está no `.gitignore`. O exame **não é gravado no banco do ErgoPC**; o laudo chega ao ErgoPC por "Copiar p/ Micromed".

## O que não foi feito

- Exame gravado no banco do ErgoPC e impressão do traçado (o formato dos blobs foi lido em [formato-gravado.md](formato-gravado.md), sem conferência contra exame real).
- Tango+ (pressão automática): os comandos foram lidos, a resposta só em parte.
- Fases de pré-esforço com manobras e de treino; protocolos de rampa, de bicicleta e os que o usuário cria no ErgoPC.
- Anamnese: não dá para corrigir depois de aberto o exame; FC submáxima e VVM da tela do ErgoPC não entram; nada da anamnese nem do paciente é gravado no banco do ErgoPC (paciente novo continua sendo cadastrado no ErgoPC). O condicionamento só muda o VO2 no Bruce, e só Sedentário e Cardiopata; Ativo e Atleta usam a fórmula padrão.
- Outros modelos de esteira além da família KT.
- Detecção de arritmia, alarme de FC e qualquer interpretação automática do ST: a tela só mostra as medidas.

## O que só o aparelho responde

- Se a esteira obedece ao quadro, às escalas e à parada, e o que ela faz se o programa para de mandar quadros.
- Se o aparelho de ECG aceita a calibração, e a polaridade e a escala do traçado contra um sinal conhecido.
- Se FC e ST batem com o ErgoPC no mesmo traçado (simulador de ECG nos dois).
- Se o PC do exame dá conta: aqui o processamento gastou cerca de 50 µs por amostra (3 % de um núcleo a 600 Hz).
