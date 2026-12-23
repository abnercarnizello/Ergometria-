"""Acesso ao banco Firebird do Micromed ErgoPC 13 (ERGOPC13.FDB)."""
import ctypes
import datetime as dt
import sys
import threading
import time
import unicodedata

import fdb
import fdb.ibase

from .anamnese import DA_ERGOMETRIA, linhas_anamnese

_carga = threading.Lock()
ERGOMETRIA = "e.tipoexame = 'ERGOMETRIA'"  # mesmo filtro que o ErgoPC usa; a chave de EXAMES é (numeroexame, tipoexame)
# quantos exames de ergometria cada paciente tem e a data do último
POR_PACIENTE = ("(select x.numeropaciente as np, count(*) as qtd, max(x.data) as ultimo from exames x"
                " where x.tipoexame = 'ERGOMETRIA' group by x.numeropaciente) r")
PACIENTE = "p.numero, p.nome, p.datanascimento, p.sexo, p.registroclinico"


def carregar_cliente(fbclient=None, faltam=()):
    """Carrega o fbclient para o fdb, aceitando o cliente do Firebird 2.0 do PC do exame.

    Ao carregar, o fdb exige fb_shutdown e fb_shutdown_callback, que só existem do Firebird 2.5
    em diante. Nenhuma função ausente é usada aqui: a que faltar vira uma que só acusa o nome.
    `faltam` simula a ausência nos testes.
    """
    def tolerante(dll):
        class Tolerante(dll):
            def __getattr__(self, nome):
                try:
                    if nome in faltam:
                        raise AttributeError(nome)
                    return super().__getattr__(nome)
                except AttributeError:
                    if nome.startswith('__'):
                        raise

                    def ausente(*a):
                        raise RuntimeError('O fbclient deste computador não tem a função ' + nome)
                    return ausente
        return Tolerante

    # o fdb carrega com ctypes.WinDLL no Windows e com o CDLL que ele próprio importou no resto
    alvo, nome = (ctypes, 'WinDLL') if sys.platform == 'win32' else (fdb.ibase, 'CDLL')
    with _carga:
        original = getattr(alvo, nome)
        setattr(alvo, nome, tolerante(original))
        try:
            fdb.load_api(fbclient)
        finally:
            setattr(alvo, nome, original)


class ErgoPC:
    def __init__(self, dsns, user='SYSDBA', password='masterkey', fbclient=None):
        self.dsns = [dsns] if isinstance(dsns, str) else list(dsns)
        self.user, self.password, self.fbclient = user, password, fbclient

    def _conn(self):
        if not self.dsns:
            raise RuntimeError('Banco do ErgoPC não encontrado. Informe em ergocdb.ini: [ergopc] banco=...')
        carregar_cliente(self.fbclient)
        erros = []
        for dsn in self.dsns:
            try:
                # sem charset de conexão, como o próprio ErgoPC (ServerCharSet vazio no dbxdrivers.ini):
                # o servidor entrega os bytes como o ErgoPC gravou e o fdb os lê como cp1252.
                # shortcut: _python_charset é atributo interno do fdb (versão fixa em requirements.txt)
                c = fdb.connect(dsn=dsn, user=self.user, password=self.password)
                c._python_charset = 'cp1252'
                self.dsns = [dsn]  # o que funcionou fica
                return c
            except fdb.Error as e:
                erros.append('%s: %s' % (dsn, e.args[0] if e.args else e))
        raise RuntimeError('Firebird não abriu o banco. ' + ' | '.join(erros))

    def _rows(self, sql, *params):
        c = self._conn()
        try:
            cur = c.cursor()
            cur.execute(sql, params)
            cols = [d[0].lower() for d in cur.description]
            return [dict(zip(cols, (_val(v) for v in r))) for r in cur.fetchall()]
        finally:
            c.close()

    def exames(self):
        """Os 40 exames de ergometria mais recentes."""
        return self._rows(
            "select first 40 e.numeroexame, e.data, e.hora, p.nome,"
            # shortcut: laudo vazio (não nulo) conta como laudo; o ErgoPC só grava o campo ao salvar o laudo
            " (select count(*) from ergometrias g where g.numeroexame = e.numeroexame"
            "  and g.laudo is not null) as tem_laudo"
            " from exames e left join pacientes p on p.numero = e.numeropaciente"
            " where " + ERGOMETRIA + " order by e.data desc, e.hora desc")

    def exame(self, n):
        cab = self._rows(
            "select e.numeroexame, e.data, e.hora, p.nome, p.sexo"
            " from exames e left join pacientes p on p.numero = e.numeropaciente"
            " where e.numeroexame = ? and " + ERGOMETRIA, n)
        if not cab:
            return None
        ex = cab[0]
        erg = self._rows(
            "select idade, peso, protocolo, duracaodaprova, fcmaxaval, fcmaxprev, fcpreesf,"
            " psmax, pspreesf, pdmax, pdpreesf, dpmaxaval, metmaxaval, vo2max, respostapas, respostapad"
            " from ergometrias where numeroexame = ?", n)
        ex.update(erg[0] if erg else {})
        esc = self._rows("select escoreduke from escores where numeroexame = ?", n)
        ex['escoreduke'] = esc[0]['escoreduke'] if esc else None
        ex['pressao'] = self._rows(
            "select estagionome, tempo, pas, pad, fc from registrospressao"
            " where numeroexame = ? order by numeroregistro", n)
        try:  # à parte: se o banco deste PC não tiver alguma destas colunas, o resto do exame abre do mesmo jeito
            a = self._rows(
                "select p.registroclinico, e.convenio, e.solicitante, e.responsavel, e.crm"
                " from exames e left join pacientes p on p.numero = e.numeropaciente"
                " where e.numeroexame = ? and " + ERGOMETRIA, n)[0]
            a.update((self._rows("select " + ", ".join(DA_ERGOMETRIA) + " from ergometrias where numeroexame = ?", n) or [{}])[0])
            ex['anamnese'] = linhas_anamnese(a, ex.get('peso'))
        except fdb.Error as e:
            ex['anamnese'], ex['anamnese_erro'] = [], str(e.args[0] if e.args else e)
        return ex

    def pacientes(self, busca=''):
        """Cadastro de pacientes do ErgoPC, até 50: por nome ou prontuário; sem busca, os de exame mais recente."""
        if not busca:
            return self._rows(
                "select first 50 " + PACIENTE + ", r.qtd, r.ultimo from pacientes p join " + POR_PACIENTE +
                " on r.np = p.numero order by r.ultimo desc, p.nome")
        # O CONTAINING do Firebird distingue acento ("goncalves" não acha GONÇALVES) e a ordenação do banco depende
        # do conjunto de caracteres com que ele foi criado: a comparação é feita aqui, sobre o cadastro inteiro.
        termos = sem_acento(busca).split()
        achados = sorted((sem_acento(r['nome']), r['numero']) for r in self._cadastro()
                         if all(t in sem_acento(r['nome']) for t in termos)
                         or sem_acento(r['registroclinico']).startswith(sem_acento(busca)))[:50]
        if not achados:
            return []
        ordem = {numero: i for i, (_, numero) in enumerate(achados)}
        linhas = self._rows(
            "select " + PACIENTE + ", r.qtd, r.ultimo from pacientes p left join " + POR_PACIENTE +
            " on r.np = p.numero where p.numero in (" + ", ".join("?" * len(ordem)) + ")", *ordem)
        return sorted(linhas, key=lambda r: ordem[r['numero']])

    def _cadastro(self):
        """Número, nome e prontuário de todos os pacientes; guardado por 10 s para a busca não reler a cada tecla."""
        quando, linhas = getattr(self, '_nomes', (0, None))
        if linhas is None or time.monotonic() - quando > 10:
            linhas = self._rows("select p.numero, p.nome, p.registroclinico from pacientes p")
            self._nomes = (time.monotonic(), linhas)
        return linhas

    def paciente(self, numero):
        """Um paciente do cadastro e os exames de ergometria dele, o mais recente primeiro."""
        p = self._rows("select " + PACIENTE + " from pacientes p where p.numero = ?", numero)
        if not p:
            return None
        p[0]['exames'] = self._rows(
            "select e.numeroexame, e.data, e.hora, g.protocolo,"
            " case when g.laudo is not null then 1 else 0 end as tem_laudo"
            " from exames e left join ergometrias g on g.numeroexame = e.numeroexame"
            " where e.numeropaciente = ? and " + ERGOMETRIA + " order by e.data desc, e.hora desc", numero)
        return p[0]

    def laudo(self, n):
        r = self._rows("select laudo from ergometrias where numeroexame = ?", n)
        return r[0]['laudo'] if r else None

    def gravar_laudo(self, n, rtf):
        """Grava o laudo (RTF) no exame. Devolve False se o exame não tiver registro de ergometria."""
        c = self._conn()
        try:
            cur = c.cursor()
            cur.execute("update ergometrias set laudo = ? where numeroexame = ?", (rtf.encode('cp1252', 'replace'), n))
            ok = cur.rowcount == 1
            c.commit()
            return ok
        finally:
            c.close()


def sem_acento(s):
    """Minúsculas e sem acento, para comparar nomes: 'GONÇALVES' e 'goncalves' ficam iguais."""
    return ''.join(c for c in unicodedata.normalize('NFD', str(s or '')) if not unicodedata.combining(c)).casefold()


def _val(v):
    if isinstance(v, bytes):
        return v.decode('cp1252', errors='replace')
    if isinstance(v, (dt.date, dt.time, dt.datetime)):
        return v.isoformat()
    if hasattr(v, 'read'):  # BlobReader
        return _val(v.read())
    return v
