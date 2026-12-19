"""O exame ao vivo: lê o ECG, mede, anda pelos estágios do protocolo, comanda a esteira e guarda registros e pressões.

A sequência é a que foi lida do ErgoPC 13 (docs/exame-sequencia.md): repouso, esforço por estágios, recuperação.
NUNCA TESTADO COM ESTEIRA, ECG OU PACIENTE. Ficaram de fora: pré-esforço com manobras, treino, rampa, bicicleta,
medidor de pressão automático e gravação do exame no banco do ErgoPC (o exame fica em arquivos desta pasta).
"""
import array
import collections
import datetime
import json
import os
import threading
import time

from . import anamnese, ecg, medidas
from .esteira import POR_CENTO, POR_KMH

MPH = 1.60934
GRAVADAS = ('I', 'II', 'V1', 'V2', 'V3', 'V4', 'V5', 'V6')  # as medidas; as outras quatro saem de DI e DII


def _tabela(fins_min, mph, pct):
    return [(int(f * 60), round(v * MPH, 1), g) for f, v, g in zip(fins_min, mph, pct)]


def _de(n, passo):
    return [passo * (i + 1) for i in range(n)]


# Protocolos de esteira de fábrica do ErgoPC (tabelas PROTOCOLOS e ESTAGIOS do banco padrão): fim do estágio em s, km/h, %
PROTOCOLOS = {
    'Bruce': _tabela(_de(8, 3), [1.7, 2.5, 3.4, 4.2, 5.0, 5.5, 6.0, 6.5], [10, 12, 14, 16, 18, 20, 22, 24]),
    'Bruce Modificado': _tabela(_de(9, 3), [1.7, 1.7, 1.7, 2.5, 3.4, 4.2, 5.0, 5.5, 6.0], [0, 5, 10, 12, 14, 16, 18, 20, 22]),
    'Mini Bruce': _tabela(_de(8, 3), [1.7, 1.7, 2.5, 3.4, 4.2, 5.0, 5.5, 6.0], [0, 10, 12, 14, 16, 18, 20, 22]),
    'Ellestad': _tabela([3, 5, 7, 10, 12, 14, 16, 18], [1.7, 3.0, 4.0, 5.0, 5.0, 6.0, 7.0, 8.0], [10, 10, 10, 10, 15, 15, 15, 15]),
    'Naughton': _tabela(_de(8, 3), [1.0] + [2.0] * 7, [0, 0, 3.5, 7, 10.5, 14, 17.5, 21]),
    'Balke': _tabela(_de(8, 2), [1.5] + [2.0] * 7, [0, 0, 5, 10, 15, 20, 25, 25]),
    'Balke - Ware': _tabela(_de(8, 2), [3.4] * 8, _de(8, 2)),
    'Astrand': _tabela(_de(8, 2), [7.0] * 8, [2.5 * i for i in range(8)]),
    'Kattus': _tabela(_de(8, 3), [1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.0, 4.0], [10] * 6 + [14, 18]),
    'Stanford': _tabela(_de(10, 3), [3.0] * 10, [2.5 * i for i in range(10)]),
    'Stanford Modificado': _tabela(_de(5, 3), [2.0] * 5, [3.5, 7, 10.5, 14, 17.5]),
    'Cooper': _tabela(_de(39, 1), [5.3] * 25 + [5.6, 5.9, 6.2, 6.6, 6.9, 7.2, 7.5, 7.8, 8.2, 8.5, 8.8, 9.1, 9.4, 9.7],
                      [0] + list(range(2, 26)) + [25] * 14),
    'Mader Masculino': _tabela(_de(8, 3), [6.7, 7.8, 8.9, 10.1, 11.2, 11.2, 11.2, 11.2], [1.0] * 8),
    'Mader Feminino': _tabela(_de(8, 3), [5.6, 6.7, 7.8, 8.9, 10.1, 11.2, 11.2, 11.2], [1.0] * 8),
}
RECUPERACAO_KMH = 3.0  # recuperação fixa de fábrica do ErgoPC: 3,0 km/h e 0 %
PEDIR_PA = 40          # s antes do fim do estágio em que o ErgoPC dispara a medida da pressão
SEM_TELA = 5           # s sem a tela consultar: o protocolo deixa de subir a carga


# As fórmulas de VO2 que o ErgoPC oferece em Configurar VO2, na ordem das opções dele (docs/exame-sequencia.md, seção 5)
FORMULAS_BRUCE = ('Bruce, pelo tempo de esforço', 'McConnell e Clark, pelo tempo de esforço', 'ACSM corrida', 'ACSM caminhada')
FORMULAS_OUTROS = ('Balke', 'ACSM corrida', 'ACSM caminhada')


def vo2(protocolo, minutos, kmh, pct, sexo='', condicionamento='', formulas=(0, 0)):
    """ml/kg/min como o ErgoPC calcula (0x444bb4). formulas: as opções de Configurar VO2 (Bruce, outros); 0 é a de fábrica.

    No Bruce de fábrica o VO2 sai do tempo de esforço e do perfil, não da carga: cresce dentro do estágio.
    shortcut: os fatores de correção que o ErgoPC aplica às fórmulas ACSM não entram (de fábrica não mudam o resultado).
    """
    vm, g = kmh * 1000 / 60, pct / 100
    acsm = (0.2 * vm + 0.9 * vm * g + 3.5, 0.1 * vm + 1.8 * vm * g + 3.5)  # corrida, caminhada
    if protocolo == 'Bruce':
        f = formulas[0]
        if f == 1:
            return 2.282 * minutos + 8.545
        if f in (2, 3):
            return acsm[f - 2]
        if condicionamento == 'Cardiopata':
            return 2.33 * minutos + 9.48
        if sexo == 'F':
            return 3.36 * minutos + 1.06
        return 3.29 * minutos + 4.07 if condicionamento == 'Sedentário' else 3.78 * minutos + 0.19
    return acsm[formulas[1] - 1] if formulas[1] in (1, 2) else (g + 0.073) * vm * 1.8


def _relogio(s):
    s = int(s)
    return '%02d:%02d:%02d' % (s // 3600, s // 60 % 60, s % 60)


class Exame:
    """aparelho: enviar(letra), ler(), fechar(). esteira: EsteiraKT ou None (sem comando de esteira)."""

    def __init__(self, aparelho, esteira, paciente, protocolo, pasta=None, simulado=False, relogio=time.monotonic, espera=time.sleep, formulas=(0, 0)):
        self.ap, self.kt, self.paciente, self.protocolo = aparelho, esteira, dict(paciente), protocolo
        self.estagios, self.simulado, self.relogio, self.espera = PROTOCOLOS[protocolo], simulado, relogio, espera
        self.quando = datetime.datetime.now()
        self.formulas, self.injecao = formulas, None  # injeção do radiofármaco: momento e FC, quando marcada
        self.fase, self.aviso, self.erro = 'preparo', '', ''
        self.med = medidas.Medidor()
        self.rede, self.muscular = True, True
        self.f_rede = {d: ecg.FiltroRede() for d in GRAVADAS}
        self.f_musc = {d: ecg.FiltroMuscular() for d in GRAVADAS}
        self.tela, self.n_tela = collections.deque(maxlen=300 * 8), 0  # 8 s do traçado filtrado, a 300 por segundo
        self.trava, self._fim, self._fio = threading.RLock(), threading.Event(), None
        self.t_fase = self.t0 = self.t_prot = self.duracao = 0.0  # início da fase e do esforço; relógio do protocolo; duração do esforço
        self.estagio, self.congelado, self.esteira_parada = 0, False, esteira is None
        self.visto = self._antes = relogio()
        self.registros, self.pressoes, self.tendencia = [], [], []
        self.fc_pre = self.fc_max = 0
        self.met_max = 0.0
        self._auto_rec, self._tend = 0, 0.0
        self.laudo = ''
        # arquivos do exame: traçado cru calibrado (int16, 8 derivações intercaladas, 600 por segundo) e um .json
        self.base = None
        if pasta and not simulado:
            os.makedirs(pasta, exist_ok=True)
            self.base = os.path.join(pasta, self.quando.strftime('%Y%m%d-%H%M%S'))
        self._arq, self._pend = None, array.array('h')

    # --- laço ---------------------------------------------------------------------------------------------------

    def iniciar(self):
        self._fio = threading.Thread(target=self._laco, daemon=True)
        self._fio.start()

    def _preparar(self):
        try:
            calib = ecg.calibrar(self.ap, self.relogio, self.espera)
        except OSError as e:
            calib, self.aviso = {}, 'A calibração do ECG não passou: %s O traçado está sem escala em mV.' % e
        self.leitor = ecg.Leitor(calib)
        if self.base:
            self._arq = open(self.base + '.ecg', 'ab')
        self.ap.enviar(b'O')
        if self.kt:
            self.kt.ligar()
        with self.trava:
            self.fase, self.t_fase, self._antes, self.visto = 'repouso', self.relogio(), self.relogio(), self.relogio()

    def _volta(self):
        """Lê o que chegou do ECG, mede e anda o relógio do exame. Devolve False se não chegou nada."""
        dados = b''
        if self.ap:
            try:
                dados = self.ap.ler()
            except Exception as e:  # o ECG caiu: a esteira segue como está e a decisão fica com quem opera
                self.erro, self.ap = 'O ECG parou de responder: %s' % e, None
        for q in self.leitor.alimentar(dados):
            self._amostra(q)
        self.passo()
        return bool(dados)

    def _laco(self):
        try:
            self._preparar()
            while not self._fim.is_set():
                if not self._volta():
                    self._fim.wait(0.005)
        except Exception as e:
            self.erro = 'O exame parou: %s' % e
        finally:
            self._fechar()

    def _amostra(self, q):
        self._pend.extend(max(-32768, min(32767, q.get(d, 0))) for d in GRAVADAS)
        f = {}
        for d in GRAVADAS:
            v = self.f_musc[d](q.get(d, 0)) if self.muscular else q.get(d, 0)
            f[d] = self.f_rede[d](v) if self.rede else v
        ecg.derivar(f)
        self.med.amostra(f)
        if self.med.n % 2 == 0:
            with self.trava:
                self.tela.append([f[d] for d in ecg.DERIVACOES])
                self.n_tela += 1
        if len(self._pend) >= 8 * ecg.HZ:
            self._descarregar()

    def _descarregar(self):
        if self._arq:
            self._arq.write(self._pend.tobytes())  # shortcut: ordem de bytes da máquina (x86, little-endian)
            self._arq.flush()
        self._pend = array.array('h')

    def passo(self):
        """Anda o relógio do exame: estágios, registros automáticos e alvo da esteira. O laço chama a cada volta."""
        with self.trava:
            agora = self.relogio()
            dt, self._antes = agora - self._antes, agora
            fc = self.med.fc
            if self.kt and self.kt.erro and not self.erro:
                self.erro = 'A esteira parou de responder: %s' % self.kt.erro
            if self.fase in ('esforco', 'recuperacao') and agora - self._tend >= 5:
                self._tend = agora
                st = (self.med.st.get('V5') or {}).get('y')
                self.tendencia.append([int(agora - self.t0), fc, st])
            if self.fase == 'esforco':
                self.fc_max = max(self.fc_max, fc)
                self.congelado = agora - self.visto > SEM_TELA
                if not self.congelado:
                    self.t_prot += dt
                self.met_max = max(self.met_max, self.met())
                if self.t_prot >= self.estagios[self.estagio][0]:
                    self._registro('fim do estágio')
                    if self.estagio == len(self.estagios) - 1:
                        return self._recuperar()
                    self.estagio += 1
                    self._alvo(*self.estagios[self.estagio][1:])
            elif self.fase == 'recuperacao':
                t = int(agora - self.t_fase)
                marca = 60 if t < 120 else t // 120 * 120  # aos 60 s e depois a cada 2 min, como no ErgoPC
                if t >= marca > self._auto_rec:
                    self._auto_rec = marca
                    self._registro('recuperação')

    def _alvo(self, kmh, pct):
        if self.kt and not self.esteira_parada:
            self.kt.velocidade(kmh)
            self.kt.inclinacao(pct)

    def _carga(self):
        """(km/h, %) que estão indo para a esteira agora."""
        if not self.kt or self.esteira_parada:
            return 0.0, 0.0
        return self.kt.v / POR_KMH, self.kt.i / POR_CENTO

    def fc_simulada(self):
        """Para onde vai a FC do ECG de mentira: sobe com a carga, cai na recuperação."""
        if self.fase == 'esforco':
            return min(195, 78 + 11 * self.met())
        return 100 if self.fase == 'recuperacao' else 72

    def met(self):
        if self.fase != 'esforco':
            return 0.0
        kmh, pct = self.estagios[self.estagio][1:]
        p = self.paciente
        return vo2(self.protocolo, (self.relogio() - self.t_fase) / 60, kmh, pct, p.get('sexo', ''), p.get('condicionamento', ''), self.formulas) / 3.5

    def formula(self):
        """O nome da fórmula de VO2 em uso neste exame, para a tela dizer de onde sai o MET."""
        return FORMULAS_BRUCE[self.formulas[0]] if self.protocolo == 'Bruce' else FORMULAS_OUTROS[self.formulas[1]]

    # --- comandos de quem opera -------------------------------------------------------------------------------------

    def esforco(self):
        with self.trava:
            if self.fase != 'repouso':
                return
            if not self.registros:
                self._registro('repouso')
            self.fc_pre = self.med.fc
            self.fase, self.t_fase, self.t0, self.t_prot, self.estagio = 'esforco', self.relogio(), self.relogio(), 0.0, 0
            self._tend = 0.0
            self._alvo(*self.estagios[0][1:])

    def proximo(self):
        with self.trava:
            if self.fase == 'esforco':
                self.t_prot = float(self.estagios[self.estagio][0])  # o passo seguinte registra e troca

    def recuperacao(self):
        with self.trava:
            if self.fase == 'esforco':
                self._registro('pico')
                self._recuperar()

    def _recuperar(self):
        self.duracao = self.relogio() - self.t_fase
        self.fase, self.t_fase, self._auto_rec = 'recuperacao', self.relogio(), 0
        self._alvo(min(RECUPERACAO_KMH, self._carga()[0]), 0)

    def parar_esteira(self):
        """Parada imediata: o mesmo byte que o ErgoPC manda. Sem rampa de descida."""
        with self.trava:
            if self.kt and not self.esteira_parada:
                self.esteira_parada = True
                self.kt.parar()
            if self.fase == 'esforco':
                self._registro('parada')
                self._recuperar()

    def velocidade(self, kmh):
        with self.trava:
            if self.fase == 'recuperacao' and self.kt and not self.esteira_parada:
                self.kt.velocidade(min(max(0.0, kmh), 6.0))  # na recuperação só caminhada

    def pressao(self, pas, pad):
        with self.trava:
            if not 40 <= pas <= 320 or not 20 <= pad <= 200 or pad >= pas:
                raise ValueError('Pressão fora do possível: %s/%s.' % (pas, pad))
            fc = self.med.fc
            self.pressoes.append({'fase': self.fase, 'estagio': self._nome_estagio(), 't': self._t(), 'pas': pas, 'pad': pad,
                                  'fc': fc, 'dp': pas * fc})
            self._salvar()

    def registrar(self):
        with self.trava:
            if self.fase in ('repouso', 'esforco', 'recuperacao'):
                self._registro('manual')

    def marcar_injecao(self):
        """Radiofármaco injetado agora: guarda o momento e a FC e faz um registro de ECG. Marcar de novo substitui."""
        with self.trava:
            if self.fase != 'esforco':
                raise ValueError('A injeção é marcada durante o esforço.')
            self.injecao = {'t': self._t(), 'estagio': self._nome_estagio(), 'fc': self.med.fc}
            self._registro('injeção')

    def filtros(self, rede, muscular):
        self.rede, self.muscular = bool(rede), bool(muscular)

    def encerrar(self):
        with self.trava:
            if self.fase == 'esforco':
                self._registro('pico')
                self.duracao = self.relogio() - self.t_fase
            self.fase = 'fim'
        self._fim.set()
        if self._fio and self._fio is not threading.current_thread():
            self._fio.join(3)
        else:
            self._fechar()

    def _fechar(self):
        with self.trava:
            if self.fase != 'fim':  # saiu do laço sem ninguém encerrar
                self.erro = self.erro or 'O exame parou.'
                if self.fase == 'esforco':
                    self.duracao = self.relogio() - self.t_fase
                self.fase = 'fim'
            if self.kt:
                try:
                    if not self.esteira_parada:
                        self.esteira_parada = True
                        self.kt.parar()
                    self.kt.porta.close()
                except Exception as e:
                    self.erro = self.erro or 'A parada não chegou à esteira: %s' % e
                self.kt = None
            if self.ap:
                try:
                    self.ap.enviar(b'P')
                    self.ap.fechar()
                except Exception:
                    pass
                self.ap = None
            self._descarregar()
            if self._arq:
                self._arq.close()
                self._arq = None
            self._salvar()

    # --- o que fica guardado ----------------------------------------------------------------------------------------

    def _t(self):
        return int(self.relogio() - self.t_fase)

    def _nome_estagio(self):
        return {'repouso': 'Repouso', 'recuperacao': 'Recuperação'}.get(self.fase) or 'Estágio %d' % (self.estagio + 1)

    def _registro(self, motivo):
        kmh, pct = self.estagios[self.estagio][1:] if self.fase == 'esforco' else self._carga()
        self.registros.append({
            'n': len(self.registros) + 1, 'motivo': motivo, 'fase': self.fase, 'estagio': self._nome_estagio(), 't': self._t(),
            'fc': self.med.fc, 'kmh': kmh, 'pct': pct, 'met': round(self.met(), 1), 'amostra': self.med.n,
            'st': {d: [round(m['j'], 2), round(m['y'], 2), round(m['incl'], 2)] for d, m in self.med.st.items() if m}})
        self._salvar()

    def _salvar(self):
        if not self.base:
            return
        dados = {'programa': 'ErgoCDB', 'quando': self.quando.isoformat(timespec='seconds'), 'paciente': self.paciente,
                 'protocolo': self.protocolo, 'estagios': self.estagios, 'aviso': self.aviso, 'erro': self.erro,
                 'tracado': {'arquivo': os.path.basename(self.base) + '.ecg', 'hz': ecg.HZ, 'derivacoes': GRAVADAS,
                             'por_mv': ecg.POR_MV, 'formato': 'int16 little-endian, derivações intercaladas, sem filtro'},
                 'registros': self.registros, 'pressoes': self.pressoes, 'injecao': self.injecao, 'tendencia': self.tendencia,
                 'formula_vo2': self.formula(), 'resumo': self.resumo()}
        with open(self.base + '.json.tmp', 'w', encoding='utf-8') as f:
            json.dump(dados, f, ensure_ascii=False, indent=1)
        os.replace(self.base + '.json.tmp', self.base + '.json')

    def resumo(self):
        """O exame com os nomes de coluna do ErgoPC, para o gerador de laudos ler igual a um exame do banco."""
        p = self.paciente
        idade = int(p.get('idade') or 0)
        esf = [x for x in self.pressoes if x['fase'] != 'repouso']
        rep = [x for x in self.pressoes if x['fase'] == 'repouso']
        pico = max(esf, key=lambda x: x['pas'], default={})
        return {'numeroexame': 0, 'local': True, 'simulado': self.simulado, 'tem_laudo': int(bool(self.laudo)),
                'data': self.quando.date().isoformat(), 'hora': self.quando.strftime('%H:%M:%S'),
                'nome': p.get('nome', ''), 'sexo': p.get('sexo', ''), 'idade': idade, 'peso': p.get('peso') or 0,
                'protocolo': self.protocolo, 'duracaodaprova': _relogio(self.duracao),
                'fcmaxaval': self.fc_max, 'fcmaxprev': 220 - idade if idade else 0, 'fcpreesf': self.fc_pre,
                'pspreesf': rep[-1]['pas'] if rep else 0, 'pdpreesf': rep[-1]['pad'] if rep else 0,
                'psmax': pico.get('pas', 0), 'pdmax': pico.get('pad', 0),
                'dpmaxaval': max((x['dp'] for x in esf), default=0),
                'metmaxaval': round(self.met_max, 1), 'vo2max': round(self.met_max * 3.5, 1),
                'escoreduke': None, 'respostapas': '', 'respostapad': '',
                'fc_injecao': self.injecao['fc'] if self.injecao else 0,
                'anamnese': anamnese.linhas_anamnese(dict(p.get('anamnese') or {}, estatura=p.get('estatura'),
                                                        condicionamento=p.get('condicionamento'),
                                                        registroclinico=p.get('prontuario')), p.get('peso')),
                'pressao': [{'estagionome': x['estagio'], 'tempo': _relogio(x['t']), 'pas': x['pas'], 'pad': x['pad'], 'fc': x['fc']}
                            for x in self.pressoes]}

    # --- o que a tela vê ----------------------------------------------------------------------------------------------

    def estado(self, desde=0, media=-1):
        """desde: quantas amostras da tela o navegador já tem. media: a versão do batimento médio que ele já tem."""
        with self.trava:
            self.visto = self.relogio()
            novas = min(self.n_tela - desde, len(self.tela)) if 0 <= desde <= self.n_tela else len(self.tela)
            pedaco = list(self.tela)[len(self.tela) - novas:] if novas else []
            kmh, pct = self._carga()
            fim = self.estagios[self.estagio][0]
            idade = int(self.paciente.get('idade') or 0)
            na_fase = [x for x in self.pressoes if x['fase'] == self.fase and (self.fase != 'esforco' or x['estagio'] == self._nome_estagio())]
            e = {'fase': self.fase, 'simulado': self.simulado, 'aviso': self.aviso, 'erro': self.erro,
                 'paciente': self.paciente, 'protocolo': self.protocolo, 'estagios': self.estagios,
                 't': self._t() if self.fase in ('repouso', 'esforco', 'recuperacao') else 0,
                 'estagio': self.estagio, 't_estagio': int(self.t_prot - (self.estagios[self.estagio - 1][0] if self.estagio else 0)),
                 'falta': int(fim - self.t_prot), 'duracao': int(self.duracao),
                 'fc': self.med.fc, 'fc_max': self.fc_max, 'fc_prev': 220 - idade if idade else 0,
                 'kmh': round(kmh, 1), 'pct': round(pct, 1), 'alvo_kmh': round(self.kt.alvo / POR_KMH, 1) if self.kt and not self.esteira_parada else 0,
                 'met': round(self.met(), 1), 'met_max': round(self.met_max, 1), 'formula': self.formula(), 'injecao': self.injecao,
                 'pedir_pa': self.fase == 'esforco' and fim - self.t_prot <= PEDIR_PA and not na_fase,
                 'congelado': self.congelado, 'esteira': self.kt is not None, 'esteira_parada': self.esteira_parada,
                 'rede': self.rede, 'muscular': self.muscular,
                 'registros': [{k: r[k] for k in ('n', 'motivo', 'estagio', 't', 'fc', 'met')} for r in self.registros],
                 'pressoes': self.pressoes, 'tendencia': self.tendencia,
                 'st': {d: [round(m['j'], 2), round(m['y'], 2), round(m['incl'], 1), m['i'] // 2] for d, m in self.med.st.items() if m},
                 'n': self.n_tela, 'ecg': {d: [a[i] for a in pedaco] for i, d in enumerate(ecg.DERIVACOES)},
                 'v_media': self.med.versao}
            if e['v_media'] != media:  # batimento médio a 300 por segundo, com os pontos de medida em amostras a partir do R
                e['media'] = {d: m[::2] for d, m in self.med.media.items()}
                e['pontos'] = [self.med.iso // 2, self.med.j // 2, (self.med.j + self.med.x) // 2]
            return e


def abrir(cfg, paciente, protocolo, simulado):
    """Monta o exame com os aparelhos de verdade ou com os de mentira. cfg: o de local.configurar()."""
    from . import esteira
    if protocolo not in PROTOCOLOS:
        raise ValueError('Protocolo desconhecido: %s.' % protocolo)
    if simulado:
        from . import simulado as falso
        ex = Exame(None, esteira.EsteiraKT(falso.PortaSimulada()), paciente, protocolo, simulado=True, formulas=cfg.get('vo2', (0, 0)))
        ex.ap = falso.EcgSimulado(ex.fc_simulada)
    else:
        import ntpath
        ap = ecg.AparelhoUSB(pasta_ergopc=ntpath.dirname(cfg['exe']) if cfg.get('exe') else '').abrir()
        try:
            kt = esteira.EsteiraKT(esteira.abrir_porta(cfg['esteira'])) if cfg.get('esteira') else None
        except Exception:
            ap.fechar()
            raise
        ex = Exame(ap, kt, paciente, protocolo, pasta=cfg.get('exames'), formulas=cfg.get('vo2', (0, 0)))
    ex.iniciar()
    return ex
