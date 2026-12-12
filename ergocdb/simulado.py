"""Aparelhos de mentira para abrir o programa sem esteira e sem ECG: treino da tela, demonstração e teste.

O ECG falso fala o mesmo protocolo do aparelho USB (calibração e quadros 55 AA), então o programa passa pelo mesmo
caminho do exame de verdade. O traçado é sintético: NÃO É DE NINGUÉM e não serve para avaliar nada.
"""
import math
import random
import time

from .ecg import HZ
from .esteira import POR_CENTO, POR_KMH

POR_MV_CRU = 250  # unidades do conversor por mV neste aparelho falso; a calibração leva a 200
BASE = 12         # o que o conversor falso mostra com a entrada em zero
# derivação -> amplitude em mV das ondas P, Q, R, S e T
ONDAS = {'I': (.10, -.05, .80, -.10, .20), 'II': (.15, -.08, 1.20, -.15, .30), 'V1': (.05, 0, .20, -1.00, -.10),
         'V2': (.06, 0, .40, -1.40, .50), 'V3': (.07, 0, .80, -1.00, .50), 'V4': (.08, -.05, 1.40, -.50, .45),
         'V5': (.08, -.06, 1.30, -.25, .35), 'V6': (.08, -.05, 1.00, -.15, .25)}
CANAL = {0: 'I', 1: 'II', 3: 'V1', 4: 'V2', 5: 'V3', 6: 'V4', 7: 'V5', 8: 'V6'}


class EcgSimulado:
    """Mesma interface do AparelhoUSB (enviar, ler, fechar). fc_alvo: função que diz a FC para onde o traçado vai."""

    def __init__(self, fc_alvo=lambda: 70, relogio=time.monotonic, semente=1):
        self.fc_alvo, self.relogio, self.acaso = fc_alvo, relogio, random.Random(semente)
        self.fila, self.modo, self.ligado, self.t, self.n = b'', 'A', False, None, 0
        self.fc, self.batimento, self.rr = 70.0, 0.0, 60 / 70.0  # início do batimento corrente (s) e sua duração

    def abrir(self):
        return self

    def fechar(self):
        self.ligado = False

    def enviar(self, letra):
        letra = letra.decode()
        if letra == 'I':
            self.fila += b'I'
        elif letra in 'BCUA':
            self.modo = letra
        elif letra in 'OP':
            self.ligado, self.t = letra == 'O', self.relogio()

    def ler(self):
        dados, self.fila = self.fila, b''
        if not self.ligado:
            return dados
        agora = self.relogio()
        devidos = min(int((agora - self.t) * HZ), HZ // 2)  # no máximo meio segundo de uma vez
        self.t += devidos / HZ if devidos < HZ // 2 else agora - self.t
        return dados + b''.join(self._quadro() for _ in range(devidos))

    def _quadro(self):
        t = self.n / HZ
        self.n += 1
        if self.modo != 'A':  # calibração: base, referência e degrau de 1 mV (no USB o degrau entra com o sinal trocado)
            nivel = {'B': 0, 'C': 0, 'U': -POR_MV_CRU}[self.modo]
            return _empacotar({c: BASE + nivel for c in range(9)})
        if t - self.batimento >= self.rr:
            self.batimento += self.rr
            self.fc += (self.fc_alvo() - self.fc) * min(1.0, self.rr / 12)  # a FC chega ao alvo em uns 30 s
            self.rr = 60 / self.fc * (1 + self.acaso.uniform(-.02, .02))
        fase, raiz = t - self.batimento, math.sqrt(self.rr)
        esforco = max(0.0, (self.fc - 70) / 100)
        vaga = .08 * (1 + 3 * esforco) * math.sin(2 * math.pi * .25 * t) + .03 * math.sin(2 * math.pi * 60 * t)
        cru = {2: BASE}
        for canal, nome in CANAL.items():
            p, q, r, s, onda_t = ONDAS[nome]
            mv = (p * _sino(fase, self.rr - .16 * raiz, .022) + q * _sino(fase, self.rr - .028, .008) + r * _sino(fase, self.rr, .011)
                  + r * _sino(fase, 0, .011) + s * _sino(fase, .028, .010) + onda_t * _sino(fase, .28 * raiz, .045 * raiz)
                  + vaga + self.acaso.gauss(0, .012 * (1 + 2 * esforco)))
            cru[canal] = BASE + int(round(mv * POR_MV_CRU))
        return _empacotar(cru)


def _sino(t, centro, largura):
    x = (t - centro) / largura
    return math.exp(-x * x / 2) if -5 < x < 5 else 0.0


def _empacotar(cru):
    """Quadro do aparelho: 55 AA e uma palavra por canal (12 bits com o zero em 2048, canal nos 4 bits altos)."""
    b = bytearray(b'\x55\xaa')
    for canal in range(9):
        v = min(max(cru[canal] + 2048, 0), 4095)
        b += bytes((v & 0xFF, canal << 4 | v >> 8))
    return bytes(b)


class PortaSimulada:
    """No lugar da serial da esteira: guarda o último quadro para a tela mostrar o que a esteira estaria fazendo."""

    def __init__(self):
        self.kmh = self.pct = 0.0
        self.paradas = 0

    def write(self, dados):
        if dados[:1] == b'\xa0' and len(dados) == 3:
            self.kmh, self.pct = dados[1] / POR_KMH, dados[2] / POR_CENTO
        elif dados == b'\xaa':
            self.kmh, self.pct, self.paradas = 0.0, 0.0, self.paradas + 1

    def close(self):
        pass
