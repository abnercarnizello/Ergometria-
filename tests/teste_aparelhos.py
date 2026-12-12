"""Esteira e ECG contra aparelhos de mentira: confere que o programa fala o que foi lido do ErgoPC (docs/protocolos.md).
Não prova que a esteira e o aparelho de ECG de verdade respondem assim; isso é o teste de bancada.

Uso: python tests/teste_aparelhos.py   (não precisa de banco, porta serial nem Windows)
"""
import csv
import math
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ergocdb import bancada, ecg, esteira  # noqa: E402


class Porta:
    def __init__(self):
        self.saiu, self.fechada = [], False

    def write(self, dados):
        self.saiu.append(bytes(dados))

    def close(self):
        self.fechada = True


# 1. Esteira KT-16: quadro A0 VV II, km/h x 15, % x 2, rampa de 1 unidade por quadro, limites, parada AA
p = Porta()
kt = esteira.EsteiraKT(p)
assert kt.velocidade(3.5) * 15 == 53 and kt.velocidade(0.2) == 0.2 and kt.inclinacao(4) == 4
for _ in range(5):
    kt.tique()
assert p.saiu == [b'\xa0\x01\x08', b'\xa0\x02\x08', b'\xa0\x03\x08', b'\xa0\x03\x08', b'\xa0\x03\x08']
assert kt.velocidade(99) == 16 and kt.alvo == 240 and kt.inclinacao(99) == 26 and kt.i == 52
assert kt.velocidade(-3) == 0 and kt.inclinacao(-1) == 0
p.saiu.clear()
kt.tique()
assert p.saiu == [b'\xa0\x02\x00']  # desce pela mesma rampa
kt.parar()
assert p.saiu[-1] == b'\xaa' and (kt.v, kt.alvo, kt.i) == (0, 0, 0)

# ligada de verdade: parada ao abrir, quadros no ritmo, parada ao sair mesmo com erro no meio
p = Porta()
esteira.TIQUE = 0.01
try:
    with esteira.EsteiraKT(p) as kt:
        kt.velocidade(1)
        while len(p.saiu) < 4:
            pass
        raise KeyboardInterrupt
except KeyboardInterrupt:
    pass
assert p.saiu[0] == b'\xaa' and p.saiu[1] == b'\xa0\x01\x00' and p.saiu[-1] == b'\xaa'
n = len(p.saiu)
assert all(len(q) == 3 and q[0] == 0xA0 for q in p.saiu[1:-1])

# bancada: sem o SIM não abre nada; com ele, comandos do teclado viram alvo e a saída manda a parada e fecha a porta
p = Porta()
bancada.testar_esteira('COM9', entrada=lambda _: 'nao', porta=p)
assert p.saiu == [] and not p.fechada
falas = iter(['sim', 'v 3,5', 'i 4', 'x', 'v abc', 'p', 's'])
bancada.testar_esteira('COM9', entrada=lambda _: next(falas), porta=p)
assert p.saiu[0] == b'\xaa' and p.saiu[-1] == b'\xaa' and p.fechada


# 2. ECG: 55 AA + palavras de 16 bits, canal nos 4 bits altos, amostra de 12 bits com zero em 2048
def palavra(canal, amostra):
    v = canal << 12 | (amostra + 2048)
    return bytes((v & 0xFF, v >> 8))


def quadro(valores):  # valores por canal do aparelho, 0 a 8
    return b'\x55\xaa' + b''.join(palavra(c, a) for c, a in enumerate(valores))


um = quadro([100, 300, 7, -1, -2, -3, 4, 5, 2047])
leitor = ecg.Leitor()
fluxo = b'\x00\x13' + um + b'\x55\x00' + quadro([-2048, 0, 0, 0, 0, 0, 0, 0, -5])
saida = []
for i in range(0, len(fluxo), 5):  # chega picado, como na USB
    saida += leitor.alimentar(fluxo[i:i + 5])
assert len(saida) == 2 and leitor.descartados == 4
q = saida[0]
assert (q['I'], q['II'], q['V1'], q['V6'], q['aux']) == (100, 300, -1, 2047, 7)
assert (q['III'], q['aVR'], q['aVL'], q['aVF']) == (200, -200, -50, 250)
assert saida[1]['I'] == -2048 and saida[1]['V6'] == -5
# quadro que nunca fecha: desiste depois de 16 palavras e volta a procurar 55 AA
leitor = ecg.Leitor()
assert leitor.alimentar(b'\x55\xaa' + palavra(0, 1) * 16 + um) == [q] and leitor.descartados == 32


class Dll:
    """SiUSBXp de mentira: um aparelho da Micromed entre dois de outro fabricante, que manda quadros depois do 'O'."""

    def __init__(self):
        self.chamadas, self.aquisicao, self.aberto = [], False, None

    def __getattr__(self, nome):
        if nome.startswith('_'):
            raise AttributeError(nome)

        def f(*a):
            self.chamadas.append((nome,) + tuple(x for x in a if isinstance(x, (int, bytes))))
            return getattr(self, '_' + nome, lambda *a: 0)(*a)
        return f

    def _SI_GetNumDevices(self, n):
        n._obj.value = 3
        return 0

    def _SI_GetProductString(self, i, buf, campo):
        buf.value = {3: b'14E6' if i == 1 else b'10c4', 4: b'0004' if i == 1 else b'ea61'}[campo]
        return 0

    def _SI_Open(self, i, h):
        self.aberto = i
        h._obj.value = 77
        return 0

    def _SI_Write(self, h, dados, n, escritos, _):
        self.aquisicao = dados == b'O'
        return 0

    def _SI_CheckRXQueue(self, h, fila, estado):
        fila._obj.value = len(um) * 3 if self.aquisicao else 0
        return 0

    def _SI_Read(self, h, buf, n, lidos, _):
        buf.raw = (um * 3)[:n]
        lidos._obj.value = n
        return 0


dll = Dll()
tique = iter(range(100))
ap = ecg.AparelhoUSB(dll=dll).abrir()
assert dll.aberto == 1
nomes = [c[0] for c in dll.chamadas]
assert nomes[-4:] == ['SI_SetFlowControl', 'SI_SetFlowControl', 'SI_SetBaudRate', 'SI_SetLineControl']
assert dll.chamadas[-4][-6:] == (0, 1, 1, 0, 0, 0) and dll.chamadas[-3][-6:] == (0, 0, 0, 0, 0, 0)
assert dll.chamadas[-2][-1] == 230400 and dll.chamadas[-1][-1] == 0x0800
quadros, fora = ecg.capturar(ap, 4, relogio=lambda: next(tique), espera=lambda s: None)
assert len(quadros) == 9 and fora == 0 and quadros[0] == q
escritas = [c[1] for c in dll.chamadas if c[0] == 'SI_Write']
assert escritas == [b'O', b'P']
ap.fechar()
assert [c[0] for c in dll.chamadas][-2:] == ['SI_FlushBuffers', 'SI_Close']

# aparelho ausente: erro claro, nada aberto
class Vazia(Dll):
    def _SI_GetProductString(self, i, buf, campo):
        buf.value = b'10c4'
        return 0
try:
    ecg.AparelhoUSB(dll=Vazia()).abrir()
    raise AssertionError('devia recusar')
except OSError as e:
    assert 'não encontrado' in str(e)

# bancada do ECG: grava o CSV com as 12 derivações e o canal auxiliar
with tempfile.TemporaryDirectory() as d:
    arq = os.path.join(d, 'c.csv')
    relogio = iter(range(100))
    real = ecg.capturar
    ecg.capturar = lambda ap, s, calib=None: real(ap, s, relogio=lambda: next(relogio), espera=lambda s: None, calib=calib)
    calibrar = ecg.calibrar
    ecg.calibrar = lambda ap: calibrar(ap, relogio=lambda: next(relogio), espera=lambda s: None)
    bancada.testar_ecg(3, arq, aparelho=ecg.AparelhoUSB(dll=Dll()))  # este aparelho não devolve o 'I': segue cru
    linhas = list(csv.reader(open(arq)))
    assert linhas[0] == list(ecg.DERIVACOES) + ['aux'] and linhas[1][:3] == ['100', '300', '200'] and len(linhas) == 7
    assert not os.path.exists(os.path.join(d, 'c_filtrado.csv'))
ecg.capturar, ecg.calibrar = real, calibrar


# 3. Calibração, escala e filtros do ECG (docs/ecg-escala-filtros.md)
assert (ecg._div(-7, 2), ecg._div(7, 2), ecg._div(-8, 2)) == (-3, 3, -4)


class Calibravel:
    """Aparelho de mentira: devolve o 'I', e depois do 'O' manda quadros no nível da última letra de modo (B, C ou U)."""
    BASE = [10, 12, 0, 14, 16, 18, 20, 22, 24]  # o que o conversor mostra com a entrada em base, por canal

    def __init__(self, c=20, u=-270):
        self.nivel, self.modo, self.fila, self.ligado, self.letras = {'B': 0, 'C': c, 'U': u, 'A': 500}, 'A', b'', False, ''

    def enviar(self, letra):
        letra = letra.decode()
        self.letras += letra
        if letra == 'I':
            self.fila += b'I'
        elif letra in self.nivel:
            self.modo = letra
        elif letra in 'OP':
            self.ligado = letra == 'O'

    def ler(self):
        dados, self.fila = self.fila, b''
        return dados + quadro([b + self.nivel[self.modo] for b in self.BASE]) * 40 if self.ligado else dados


relogio = iter(range(0, 10 ** 6))
tempo = dict(relogio=lambda: next(relogio) / 20, espera=lambda s: None)  # cada olhada no relógio anda 50 ms
ap = Calibravel()
calib = ecg.calibrar(ap, **tempo)
assert ap.letras == 'ISZBOPIACOPIUOPSBAG', ap.letras  # a ordem do ErgoPC
# degrau = -(-270) - 20 = 250 unidades cruas por mV; o ganho leva a 200
assert calib['I'] == (10, 0xC800000 // 250) and calib['V6'] == (24, 0xC800000 // 250) and set(calib) == set(ecg.MEDIDOS)
quadros, _ = ecg.capturar(ap, 1, calib=calib, **tempo)  # modo A: 500 acima da base em todo canal
# 500 x 0,7999 = 399: o ganho é truncado, como no ErgoPC
assert quadros[0]['I'] == quadros[0]['V3'] == 399 and quadros[0]['III'] == 0 and quadros[0]['aVR'] == -398
for ruim, motivo in ((Calibravel(u=-70), 'degrau 50'), (Calibravel(u=-600), 'degrau 580')):
    try:
        ecg.calibrar(ruim, **tempo)
        raise AssertionError('devia recusar')
    except OSError as e:
        assert motivo in str(e) and ruim.letras.endswith('F'), (e, ruim.letras)
mudo = Calibravel()
mudo.ler = lambda: b''
try:
    ecg.calibrar(mudo, **tempo)
    raise AssertionError('devia recusar')
except OSError as e:
    assert "'I'" in str(e) and set(mudo.letras) == {'I'}

# bancada com aparelho que calibra: CSV em 200 por mV e o filtrado ao lado
with tempfile.TemporaryDirectory() as d:
    arq = os.path.join(d, 'c.csv')
    ecg.capturar = lambda ap, s, calib=None: real(ap, s, calib=calib, **tempo)
    ecg.calibrar = lambda ap: calibrar(ap, **tempo)
    bancada.testar_ecg(3, arq, aparelho=type('Ap', (Calibravel,), {'abrir': lambda s: s, 'fechar': lambda s: None})())
    linhas = list(csv.reader(open(arq)))
    assert linhas[1][:3] == ['399', '399', '0']
    filtradas = list(csv.reader(open(os.path.join(d, 'c_filtrado.csv'))))
    assert len(filtradas) == len(linhas) and filtradas[0] == linhas[0]
ecg.capturar, ecg.calibrar = real, calibrar


def amplitude(y):
    y = y[len(y) // 2:]
    return (max(y) - min(y)) / 2


def seno(hz, n=3000):
    return [int(1000 * math.sin(2 * math.pi * hz * i / ecg.HZ)) for i in range(n)]


# filtro de rede e linha de base: tira o nível, 60 Hz e a harmônica; deixa 10 e 30 Hz; o de 50 Hz tira 50 e deixa 60
assert ecg.filtro_rede([500] * 3000)[-1] == 0 and len(ecg.filtro_rede(seno(10))) == 3000
assert amplitude(ecg.filtro_rede(seno(60))) < 2 and amplitude(ecg.filtro_rede(seno(120))) < 2
assert 950 < amplitude(ecg.filtro_rede(seno(10))) < 1050 and 950 < amplitude(ecg.filtro_rede(seno(30))) < 1050
assert amplitude(ecg.filtro_rede(seno(0.5))) < 250
assert amplitude(ecg.filtro_rede(seno(50), rede=50)) < 2 and amplitude(ecg.filtro_rede(seno(60), rede=50)) > 900
# o pico do filtro de rede sai 250 amostras depois (416,7 ms)
pulso = ecg.filtro_rede([0] * 100 + [1000] + [0] * 900)
assert pulso.index(max(pulso)) == 350
# filtro muscular: ganho 1 no nível, passa 10 Hz, zera 75 e 100 Hz, -3 dB perto de 36 Hz
assert ecg.filtro_muscular([1000] * 200)[-1] in range(995, 1001) and ecg.filtro_muscular([-1000] * 200)[-1] in range(-1000, -994)
assert 950 < amplitude(ecg.filtro_muscular(seno(10))) < 1050
assert amplitude(ecg.filtro_muscular(seno(75))) < 5 and amplitude(ecg.filtro_muscular(seno(100))) < 5
assert 650 < amplitude(ecg.filtro_muscular(seno(36))) < 760

print('ok: quadro, rampa, limites e parada da esteira KT; quadro, derivações e abertura do ECG USB; bancada; '
      'calibração, escala e filtros do ECG')
