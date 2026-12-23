"""ECG USB da Micromed (VID 14E6, PID 0004) pela SiUSBXp.dll, do jeito que o ErgoPC 13 faz (docs/protocolos.md).

NUNCA TESTADO NO APARELHO. Sem calibrar, as amostras saem cruas (12 bits, zero no meio da escala). Depois de
calibrar(), saem em unidades de 5 µV (200 por mV), como no ErgoPC (docs/ecg-escala-filtros.md). QRS, FC e ST ficam em medidas.py.
"""
import collections
import ctypes
import ntpath
import operator
import os
import time

HZ = 600
# canal do aparelho -> derivação. Inferido: as contas que o ErgoPC faz com os canais 0 e 1 são as de DIII, aVR, aVL e aVF
CANAIS = {0: 'I', 1: 'II', 3: 'V1', 4: 'V2', 5: 'V3', 6: 'V4', 7: 'V5', 8: 'V6'}
DERIVACOES = ('I', 'II', 'III', 'aVR', 'aVL', 'aVF', 'V1', 'V2', 'V3', 'V4', 'V5', 'V6')
ULTIMO = 8        # o quadro fecha na palavra do canal 8
MAX_PALAVRAS = 16  # o ErgoPC não tem este limite; aqui evita ficar preso num quadro que nunca fecha
POR_MV = 200       # unidades por mV depois da calibração
UM = 1 << 20       # ganho 1,0 (o ErgoPC guarda o ganho com 20 bits de fração)
MEDIDOS = ('I', 'II', 'V1', 'V2', 'V3', 'V4', 'V5', 'V6', 'aux')  # os canais que o ErgoPC calibra


def _div(a, b):
    """Divisão inteira que trunca para zero, como as do ErgoPC (b > 0)."""
    return -(-a // b) if a < 0 else a // b


class Leitor:
    """Bytes do aparelho -> quadros. Quadro: 55 AA e palavras de 16 bits (byte baixo primeiro), canal nos 4 bits altos."""

    def __init__(self, calib=None):
        self.calib = calib or {}  # derivação -> (offset, ganho), de calibrar()
        self.estado, self.baixo, self.quadro, self.palavras = 0, 0, {}, 0
        self.descartados = 0  # bytes fora de quadro: ruído, ou quadro que não é como foi lido

    def alimentar(self, dados):
        prontos = []
        for b in dados:
            if self.estado == 0:
                if b == 0x55:
                    self.estado = 1
                else:
                    self.descartados += 1
            elif self.estado == 1:
                self.estado = 2 if b == 0xAA else 0
                self.descartados += 2 * (b != 0xAA)
            elif self.estado == 2:
                self.baixo, self.estado = b, 3
            else:
                canal = b >> 4
                nome = CANAIS.get(canal, 'aux')
                offset, ganho = self.calib.get(nome, (0, UM))
                self.quadro[nome] = _div((((b & 0x0F) << 8 | self.baixo) - 2048 - offset) * ganho, UM)
                self.palavras += 1
                self.estado = 2
                if canal == ULTIMO or self.palavras >= MAX_PALAVRAS:
                    if canal == ULTIMO:
                        prontos.append(derivar(self.quadro))
                    else:
                        self.descartados += 2 * self.palavras
                    self.estado, self.quadro, self.palavras = 0, {}, 0
        return prontos


def derivar(q):
    """Junta DIII, aVR, aVL e aVF, calculadas de DI e DII com a mesma divisão inteira do ErgoPC."""
    if 'I' in q and 'II' in q:
        i, ii = q['I'], q['II']
        q.update({'III': ii - i, 'aVR': -(i >> 1) - (ii >> 1), 'aVL': i - (ii >> 1), 'aVF': ii - (i >> 1)})
    return q


class AparelhoUSB:
    """Abre o aparelho como o ErgoPC: pulso de RTS e DTR, 230400 baud, linha 0x0800. Só Windows de 32 bits (a DLL é x86)."""

    def __init__(self, dll=None, pasta_ergopc=''):
        # a DLL fica na pasta do ErgoPC ou na do Windows (posta pelo instalador do driver)
        if not dll and not hasattr(ctypes, 'WinDLL'):
            raise OSError('O ECG USB só abre no Windows.')
        perto = ntpath.join(pasta_ergopc, 'SiUSBXp.dll')
        self.si = dll or ctypes.WinDLL(perto if pasta_ergopc and os.path.isfile(perto) else 'SiUSBXp.dll')
        self.h = ctypes.c_void_p()

    def _ok(self, codigo, oque):
        if codigo:
            raise OSError('SiUSBXp: %s falhou (código %d).' % (oque, codigo))

    def abrir(self):
        si, n, texto = self.si, ctypes.c_ulong(), ctypes.create_string_buffer(256)
        self._ok(si.SI_GetNumDevices(ctypes.byref(n)), 'procurar aparelhos')
        for i in range(n.value):
            ids = []
            for campo in (3, 4):  # 3 = VID, 4 = PID
                si.SI_GetProductString(i, texto, campo)
                ids.append(texto.value.decode('ascii', 'replace').lower())
            if ids == ['14e6', '0004']:
                self._ok(si.SI_Open(i, ctypes.byref(self.h)), 'abrir o aparelho')
                break
        else:
            raise OSError('Aparelho de ECG da Micromed não encontrado na USB (%d aparelho(s) SiLabs ligado(s)).' % n.value)
        si.SI_SetFlowControl(self.h, 0, 1, 1, 0, 0, 0)
        time.sleep(0.05)
        si.SI_SetFlowControl(self.h, 0, 0, 0, 0, 0, 0)
        self._ok(si.SI_SetBaudRate(self.h, 230400), 'ajustar a velocidade')
        self._ok(si.SI_SetLineControl(self.h, 0x0800), 'ajustar a linha')
        time.sleep(0.2)
        return self

    def enviar(self, letra):
        n = ctypes.c_ulong()
        self._ok(self.si.SI_Write(self.h, letra, len(letra), ctypes.byref(n), None), 'enviar comando')

    def ler(self):
        """O que já chegou, sem esperar."""
        fila, estado, n = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_ulong()
        self._ok(self.si.SI_CheckRXQueue(self.h, ctypes.byref(fila), ctypes.byref(estado)), 'consultar a fila')
        if not fila.value:
            return b''
        buf = ctypes.create_string_buffer(fila.value)
        self._ok(self.si.SI_Read(self.h, buf, fila.value, ctypes.byref(n), None), 'ler')
        return buf.raw[:n.value]

    def fechar(self):
        if self.h:
            self.si.SI_FlushBuffers(self.h, 1, 1)
            self.si.SI_Close(self.h)
            self.h = ctypes.c_void_p()


def capturar(aparelho, segundos, relogio=time.monotonic, espera=time.sleep, calib=None):
    """Manda 'O' (começar), lê por alguns segundos, manda 'P' (parar). Devolve (quadros, bytes descartados)."""
    leitor, quadros = Leitor(calib), []
    aparelho.enviar(b'O')
    try:
        fim = relogio() + segundos
        while relogio() < fim:
            dados = aparelho.ler()
            quadros += leitor.alimentar(dados)
            if not dados:
                espera(0.005)
    finally:
        aparelho.enviar(b'P')
    return quadros, leitor.descartados


def _eco(aparelho, relogio, espera):
    fim = relogio() + 1.0
    while relogio() < fim:
        aparelho.enviar(b'I')
        espera(0.05)
        if aparelho.ler()[-1:] == b'I':
            return
    raise OSError("O aparelho de ECG não devolveu o 'I' em 1 s.")


def _somar(aparelho, calib, limite, relogio, espera):
    """Manda 'O', soma 256 quadros por canal e manda 'P'."""
    leitor, somas, n = Leitor(calib), dict.fromkeys(MEDIDOS, 0), 0
    aparelho.enviar(b'O')
    try:
        fim = relogio() + limite
        while n < 256:
            if relogio() > fim:
                raise OSError('Calibração: o aparelho mandou %d quadros em %g s; eram 256.' % (n, limite))
            dados = aparelho.ler()
            for q in leitor.alimentar(dados)[:256 - n]:
                n += 1
                for c in MEDIDOS:
                    somas[c] += q.get(c, 0)
            if not dados:
                espera(0.005)
    finally:
        aparelho.enviar(b'P')
    return somas


def calibrar(aparelho, relogio=time.monotonic, espera=time.sleep):
    """A calibração que o ErgoPC faz ao abrir o exame (0x46d60c). Devolve derivação -> (offset, ganho) para o Leitor.

    Entrada em base ('B') dá o offset; a diferença entre 'C' e o degrau 'U' (1 mV) dá o ganho que leva a 200 por mV.
    O que o aparelho faz com S, Z, C, U, F e G não está no ErgoPC: aqui só se repete a ordem e os tempos dele.
    """
    def mandar(letra, pausa):
        aparelho.enviar(letra)
        espera(pausa)

    _eco(aparelho, relogio, espera)
    mandar(b'S', 0.5)
    mandar(b'Z', 0.5)
    mandar(b'B', 0.5)
    offset = {c: _div(v, 256) for c, v in _somar(aparelho, {}, 5.0, relogio, espera).items()}
    so_offset = {c: (v, UM) for c, v in offset.items()}
    _eco(aparelho, relogio, espera)
    mandar(b'A', 0.5)
    mandar(b'C', 1.0)
    referencia = _somar(aparelho, so_offset, 1.5, relogio, espera)
    _eco(aparelho, relogio, espera)
    mandar(b'U', 1.0)
    degrau = _somar(aparelho, so_offset, 1.5, relogio, espera)
    aparelho.enviar(b'S')
    mandar(b'B', 0.5)
    aparelho.enviar(b'A')
    calib, erro = {}, ''
    for c in MEDIDOS:
        delta = _div(-degrau[c] - referencia[c], 256)  # no USB o degrau entra com o sinal trocado (0x46dee0)
        if not 100 <= delta <= 400 or offset[c] > 200 or referencia[c] > 0xC800:
            erro = 'Calibração recusada em %s: degrau %d (aceito de 100 a 400), offset %d (até 200).' % (c, delta, offset[c])
            break
        calib[c] = (offset[c], 0xC800000 // delta)
    aparelho.enviar(b'F' if erro else b'G')
    if erro:
        raise OSError(erro)
    return calib


# Coeficientes tirados das rotinas do ErgoPC (TFiltro60Hz, TFiltro50Hz), em 20 bits de fração: metade e centro
_REDE = {60: ([-7724, -8726, -9774, -10866, -11994, -13150, -14328, -15522, -16718, -17912, -19094, -20254, -21382,
               -22472, -23512, -24494, -25412, -26256, -27018, -27694, -28276, -28758, -29140, -29414, -29578], 1018942),
         50: ([-1478, -3062, -4738, -6494, -8320, -10200, -12120, -14062, -16012, -17952, -19866, -21738, -23550,
               -25286, -26930, -28468, -29886, -31170, -32308, -33290, -34106, -34748, -35212, -35492], 1012990)}
# Filtro muscular (0x4ab128) por frequência de amostragem: tamanho das 4 médias móveis e os 10 coeficientes
_MUSCULAR = {600: ((8, 7, 6, 5), (0, 524288, -262144, 0, -524288, -524288, 0, -262144, 524288, 0)),
             300: ((4, 4, 3, 1), (5947, -46004, 140685, 350301, -713074, -713074, 350301, 140685, -46004, 5947))}


class FiltroRede:
    """Rede elétrica e linha de base num filtro só, como no ErgoPC: corta abaixo de ~1,1 Hz e em 60 (ou 50) Hz e harmônicas.

    Uma amostra por chamada. Atrasa o sinal em 416,7 ms (60 Hz) ou 500 ms (50 Hz); o primeiro segundo ainda está assentando.
    O ErgoPC a 600 e 60 Hz erra o índice de um coeficiente (0x4a3413); aqui está o filtro simétrico que ele pretendia.
    """

    def __init__(self, rede=60, hz=HZ):
        metade, centro = _REDE[rede]
        self.coefs, self.passo = metade + [centro] + metade[::-1], hz // rede
        self.primeiro = 0 if rede == 60 else self.passo
        self.x = [0] * (self.primeiro + (len(self.coefs) - 1) * self.passo + 1)  # a mais nova na frente

    def __call__(self, v):
        self.x.insert(0, v)
        self.x.pop()
        return _div(sum(map(operator.mul, self.coefs, self.x[self.primeiro::self.passo])) >> 16, 16)


class FiltroMuscular:
    """Passa-baixa do ErgoPC (~36 Hz a 600 Hz): quatro médias móveis em cascata e um FIR de 10 pontos. Uma amostra por chamada."""

    def __init__(self, hz=HZ):
        tamanhos, self.coefs = _MUSCULAR[hz]
        self.medias = [[collections.deque([0] * n, n), n, 0] for n in tamanhos]  # janela, tamanho, soma
        self.s = [0] * len(self.coefs)

    def __call__(self, v):
        for m in self.medias:
            janela, n, _ = m
            m[2] += _div((v - janela[0]) << 16, n)
            janela.append(v)
            v = _div(m[2], 65536)
        self.s.insert(0, v)
        self.s.pop()
        return _div(-sum(map(operator.mul, self.coefs, self.s)), 1 << 19)


def filtro_rede(x, rede=60, hz=HZ):
    """FiltroRede numa lista inteira. A saída tem o tamanho da entrada."""
    return list(map(FiltroRede(rede, hz), x))


def filtro_muscular(x, hz=HZ):
    """FiltroMuscular numa lista inteira."""
    return list(map(FiltroMuscular(hz), x))
