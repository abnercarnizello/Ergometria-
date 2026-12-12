"""QRS, FC, batimento médio e medidas de ST com as regras lidas do ErgoPC 13 (docs/ecg-qrs-st.md).

NUNCA CONFERIDO CONTRA TRAÇADO REAL nem contra as medidas do próprio ErgoPC. As regras são as dele; o código não é
cópia instrução a instrução: aqui o batimento só entra na média depois que as amostras de depois do pico chegaram
(o ErgoPC usa sempre o penúltimo batimento da fila).
"""
from .ecg import DERIVACOES, HZ, POR_MV


class Medidor:
    """Uma chamada de amostra() por quadro já filtrado (derivação -> valor em 200 por mV)."""

    def __init__(self, hz=HZ, derivacao='II'):
        k = self.k = hz // 300
        self.hz, self.derivacao = hz, derivacao  # derivação do QRS: DII, como o ErgoPC ao abrir
        self.tira = 2200 * k                      # tira circular de cada derivação, o mesmo tamanho do ErgoPC
        self.buf = {d: [0] * self.tira for d in DERIVACOES}
        self.n = 0                                # amostras recebidas
        # detector (0x46c810): limiar que decai, disparo por subida entre 40/k e 200/k em 2 amostras, 80 ms de retenção
        self.decai = int(0.99334716796875 ** (1.0 / k) * 131072)
        self.limiar, self.retem, self.h0, self.h1, self.h2 = 50, 0, 0, 0, 0
        self.ultimo, self.rr, self.rr_antes, self.batimentos, self.sem_qrs = None, [], 0, 0, 0
        self.fc = 0
        # batimento médio (0x46fc38): blocos de 16 batimentos, janela L com 40 % antes do pico
        self.cabe = 240 * k
        self.L, self.fila, self.somados = self.cabe, [], 0
        self.acum = {d: [0] * self.cabe for d in DERIVACOES}
        self.media, self.L_media, self.st = {}, 0, {}  # média publicada, seu comprimento e as medidas por derivação
        self.versao = 0                           # muda a cada média publicada ou apagada
        # fiduciais padrão do ErgoPC, em amostras a partir do pico do R: isoelétrico -56,7 ms, J +60 ms, Y = J + 80 ms
        self.iso, self.j, self.x = -17 * k, 18 * k, 24 * k

    def amostra(self, q):
        """Devolve True se esta amostra disparou um QRS."""
        i = self.n % self.tira
        for d in DERIVACOES:
            self.buf[d][i] = q.get(d, 0)
        self.n += 1
        disparou = self._qrs(abs(q.get(self.derivacao, 0)))
        if disparou:
            self._batimento(self.n - 1)
        elif self.batimentos >= 2:
            self.sem_qrs += 1
            if self.sem_qrs > 3 * self.hz and (self.fc or self.media):  # 3 s sem QRS: FC 0 e a média some, como no ErgoPC
                self.fc, self.media, self.st, self.somados, self.fila = 0, {}, {}, 0, []
                self.versao += 1
        self._media()
        return disparou

    def _qrs(self, x):
        self.h2, self.h1, self.h0 = self.h1, self.h0, x
        if self.retem:
            if x > self.limiar:
                self.limiar = x
            else:
                self.h0 = self.limiar
            self.retem -= 1
            return False
        self.limiar = (self.limiar * self.decai) >> 17
        if self.limiar >= x:
            self.h0 = self.limiar
            return False
        if 40 // self.k < x - self.h2 < 200 // self.k:
            self.limiar, self.retem = x, self.hz * 80 // 1000
            return True
        return False

    def _batimento(self, det):
        self.sem_qrs = 0
        if self.ultimo is None:
            self.ultimo = det
            return
        rr, self.ultimo = det - self.ultimo, det
        m = sum(self.rr) // len(self.rr) if self.rr else 900 * self.k
        if self.batimentos >= 2:
            irregular = rr > m + m // 10 or (rr < m - m // 10 and abs(self.rr_antes + rr - 2 * m) < 30)
            if not irregular and rr > 75 * self.k:
                self.fila.append(det)
        self.batimentos += 1
        self.rr_antes, self.rr = rr, (self.rr + [rr])[-8:]
        m = sum(self.rr) // len(self.rr)
        if self.batimentos >= 2 and m:
            self.fc = min(240, 60 * self.hz // m)

    def _media(self):
        antes = self.L * 10 // 25
        # espera chegar o que vem depois do pico: o resto da janela e os 10k da busca do pico
        if not self.fila or self.n - self.fila[0] < self.L - antes + 10 * self.k + 1:
            return
        det, t, k = self.fila.pop(0), self.tira, self.k
        for d in DERIVACOES:
            b = self.buf[d]
            pico, maior = det, abs(b[det % t])
            for i in range(det - 20 * k, det + 10 * k):  # cada derivação alinha no seu próprio pico positivo
                if b[i % t] > maior:
                    pico, maior = i, abs(b[i % t])
            a, ini = self.acum[d], pico - antes
            for i in range(self.L):
                a[i] += b[(ini + i) % t]
        self.somados += 1
        if self.somados < 16:
            return
        self.media = {d: [v >> 4 for v in self.acum[d][:self.L]] for d in DERIVACOES}
        self.L_media, self.somados, self.versao = self.L, 0, self.versao + 1
        self.acum = {d: [0] * self.cabe for d in DERIVACOES}
        self.L = max(0, min(self.cabe, int(k * (265.7 - 0.735 * self.fc))))
        self.st = {d: self._st(self.media[d]) for d in DERIVACOES}

    def _st(self, m):
        """AmplR, nível em J e em Y (mV) e inclinação de J a Y (mV/s), como em 0x4700a8. None se a janela não alcança."""
        p = self.L_media * 10 // 25
        r = max(range(max(p - 10, 0), min(p + 10, len(m))), key=lambda i: (m[i], -i), default=None)
        if r is None or r + self.iso < 0 or r + self.j + self.x >= len(m):
            return None
        base, vj, vy = m[r + self.iso], m[r + self.j], m[r + self.j + self.x]
        return {'i': r, 'r': (m[r] - base) / POR_MV, 'j': (vj - base) / POR_MV, 'y': (vy - base) / POR_MV,
                'incl': self.hz / POR_MV * (vy - vj) / self.x}
