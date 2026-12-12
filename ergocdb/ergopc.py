"""Acesso à base Firebird do Micromed ErgoPC 13 (ERGOPC13.FDB)."""
import datetime as dt

import fdb

CHARSET = 'ISO8859_1'  # charset padrão da base ErgoPC


class ErgoPC:
    def __init__(self, dsn, user='SYSDBA', password='masterkey', fbclient=None):
        if fbclient:
            fdb.load_api(fbclient)
        self.args = dict(dsn=dsn, user=user, password=password, charset=CHARSET)

    def _conn(self):
        return fdb.connect(**self.args)

    def _rows(self, sql, *params):
        with self._conn() as c:
            cur = c.cursor()
            cur.execute(sql, params)
            cols = [d[0].lower() for d in cur.description]
            return [dict(zip(cols, (_val(v) for v in r))) for r in cur.fetchall()]

    def exames(self, dias=30):
        desde = dt.date.today() - dt.timedelta(days=dias)
        return self._rows(
            "select e.numeroexame, e.data, e.hora, p.nome, e.convenio,"
            " (select count(*) from ergometrias g where g.numeroexame = e.numeroexame"
            "  and g.laudo is not null) as tem_laudo"
            " from exames e left join pacientes p on p.numero = e.numeropaciente"
            " where e.data >= ? order by e.data desc, e.hora desc", desde)

    def exame(self, n):
        cab = self._rows(
            "select e.numeroexame, e.tipoexame, e.data, e.hora, e.responsavel, e.crm,"
            " e.convenio, e.solicitante, p.nome, p.datanascimento, p.sexo, p.registroclinico"
            " from exames e left join pacientes p on p.numero = e.numeropaciente"
            " where e.numeroexame = ?", n)
        if not cab:
            return None
        ex = cab[0]
        erg = self._rows(
            "select idade, peso, estatura, indicacaoclinica, medicamentos, protocolo,"
            " duracaodaprova, fcmaxaval, fcmaxprev, fcpreesf, psmax, pspreesf, pdmax, pdpreesf,"
            " dpmaxaval, metmaxaval, vo2max, aptidaocardiorespiratoria, respostapas, respostapad,"
            " velocmax, inclmax from ergometrias where numeroexame = ?", n)
        ex.update(erg[0] if erg else {})
        esc = self._rows("select escoreduke from escores where numeroexame = ?", n)
        ex['escoreduke'] = esc[0]['escoreduke'] if esc else None
        ex['pressao'] = self._rows(
            "select fase, estagionome, tempo, pas, pad, fc, dp from registrospressao"
            " where numeroexame = ? order by numeroregistro", n)
        if ex.get('fcmaxaval') and ex.get('fcmaxprev'):
            ex['fc_percent'] = round(100 * ex['fcmaxaval'] / ex['fcmaxprev'])
        return ex

    def laudo(self, n):
        r = self._rows("select laudo from ergometrias where numeroexame = ?", n)
        return r[0]['laudo'] if r else None

    def gravar_laudo(self, n, rtf):
        """Grava o laudo (RTF) no exame. Retorna False se o exame não existir."""
        dados = rtf.encode('cp1252', errors='replace') if isinstance(rtf, str) else rtf
        with self._conn() as c:
            cur = c.cursor()
            cur.execute("update ergometrias set laudo = ? where numeroexame = ?", (dados, n))
            ok = cur.rowcount == 1
            c.commit()
            return ok


def _val(v):
    if isinstance(v, bytes):
        return v.decode('cp1252', errors='replace')
    if isinstance(v, (dt.date, dt.time, dt.datetime)):
        return v.isoformat()
    if hasattr(v, 'read'):  # BlobReader
        return _val(v.read())
    return v
