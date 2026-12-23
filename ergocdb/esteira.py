"""Esteira Inbramed KT-10, KT-12 e KT-16 pela serial, do jeito que o ErgoPC 13 faz (docs/protocolos.md).

NUNCA TESTADO NUMA ESTEIRA. Primeiro teste sempre sem ninguém em cima: ErgoCDB bancada esteira COMn.
"""
import threading

TIQUE = 0.165  # s entre quadros; o ErgoPC anda 1 unidade de velocidade por quadro (cerca de 0,4 km/h por segundo)
POR_KMH = 15   # unidades de velocidade por km/h nos KT-10/12/16
POR_CENTO = 2  # unidades de inclinação por 1 %
PARAR = b'\xaa'


def quadro(velocidade, inclinacao):
    return bytes((0xA0, velocidade, inclinacao))


def abrir_porta(nome):
    """9600 8N1, sem controle de fluxo, DTR e RTS desligados, como o ErgoPC abre."""
    import serial  # pyserial; só a bancada e o exame precisam dele
    porta = serial.Serial()
    porta.port, porta.baudrate, porta.write_timeout = nome, 9600, 1
    porta.dtr = porta.rts = False
    porta.open()
    return porta


class EsteiraKT:
    """porta: qualquer objeto com write(bytes). Os limites são os do ErgoPC para cada modelo (KT-16: 16 km/h, 26 %)."""

    def __init__(self, porta, vmax=16.0, imax=26.0):
        self.porta = porta
        self.vmax, self.imax = int(vmax * POR_KMH), int(imax * POR_CENTO)
        self.v = self.alvo = self.i = 0  # valores brutos: o que está indo no quadro e para onde a velocidade vai
        self.erro = None
        self._trava, self._fim, self._fio = threading.Lock(), threading.Event(), None

    def velocidade(self, kmh):
        with self._trava:
            self.alvo = min(max(int(kmh * POR_KMH + 0.5), 0), self.vmax)
        return self.alvo / POR_KMH

    def inclinacao(self, pct):
        with self._trava:
            self.i = min(max(int(pct * POR_CENTO + 0.5), 0), self.imax)
        return self.i / POR_CENTO

    def tique(self):
        with self._trava:
            self.v += (self.alvo > self.v) - (self.alvo < self.v)
            self.porta.write(quadro(self.v, self.i))

    def ligar(self):
        self.porta.write(PARAR)  # o ErgoPC manda a parada logo depois de abrir a porta
        self._fim.clear()
        self._fio = threading.Thread(target=self._laco, daemon=True)
        self._fio.start()

    def _laco(self):
        try:
            while not self._fim.wait(TIQUE):
                self.tique()
        except Exception as e:  # cabo solto, porta fechada: guarda o erro para quem comanda ver
            self.erro = e

    def parar(self):
        """Para de mandar quadros e manda a parada. Sem rampa de descida: é o que o ErgoPC faz ao encerrar."""
        self._fim.set()
        if self._fio:
            self._fio.join(2)
        with self._trava:
            self.v = self.alvo = self.i = 0
            self.porta.write(PARAR)

    def __enter__(self):
        self.ligar()
        return self

    def __exit__(self, *_):
        self.parar()
