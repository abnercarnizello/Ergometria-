"""ECG USB da Micromed (VID 14E6, PID 0004) pela SiUSBXp.dll, do jeito que o ErgoPC 13 faz (docs/protocolos.md).

NUNCA TESTADO NO APARELHO. As amostras saem cruas (12 bits, zero no meio da escala): unidades por mV e filtros do
ErgoPC não foram recuperados, então isto ainda não serve para medir ST nem para laudo.
"""
import ctypes
import ntpath
import os
import time

HZ = 600
# canal do aparelho -> derivação. Inferido: as contas que o ErgoPC faz com os canais 0 e 1 são as de DIII, aVR, aVL e aVF
CANAIS = {0: 'I', 1: 'II', 3: 'V1', 4: 'V2', 5: 'V3', 6: 'V4', 7: 'V5', 8: 'V6'}
DERIVACOES = ('I', 'II', 'III', 'aVR', 'aVL', 'aVF', 'V1', 'V2', 'V3', 'V4', 'V5', 'V6')
ULTIMO = 8        # o quadro fecha na palavra do canal 8
MAX_PALAVRAS = 16  # o ErgoPC não tem este limite; aqui evita ficar preso num quadro que nunca fecha


class Leitor:
    """Bytes do aparelho -> quadros. Quadro: 55 AA e palavras de 16 bits (byte baixo primeiro), canal nos 4 bits altos."""

    def __init__(self):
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
                self.quadro[CANAIS.get(canal, 'aux')] = ((b & 0x0F) << 8 | self.baixo) - 2048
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


def capturar(aparelho, segundos, relogio=time.monotonic, espera=time.sleep):
    """Manda 'O' (começar), lê por alguns segundos, manda 'P' (parar). Devolve (quadros, bytes descartados)."""
    leitor, quadros = Leitor(), []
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
