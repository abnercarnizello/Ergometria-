"""Servidor local: serve a tela do exame e o gerador de laudos e liga as duas ao ErgoPC e aos aparelhos. Atende só este computador."""
import json
import re
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import clipboard, exame, local
from .ergopc import ErgoPC

BASE = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))  # _MEIPASS: dentro do .exe
PAGINA = BASE / 'web' / 'gerador.html'
TELA_EXAME = BASE / 'web' / 'exame.html'
TELA_PACIENTES = BASE / 'web' / 'pacientes.html'
COMANDOS = ('esforco', 'proximo', 'recuperacao', 'parar_esteira', 'registrar', 'marcar_injecao', 'encerrar')


SIM_NAO = ('Sim', 'Não')
# Anamnese do exame feito aqui: as opções da tela de anamnese do ErgoPC; número = texto livre com esse tamanho máximo
# (indicação, avaliação, medicamentos e familiares com o tamanho que o ErgoPC dá a esses campos)
ANAMNESE = {'convenio': 60, 'solicitante': 60, 'responsavel': 60, 'crm': 15, 'indicacaoclinica': 80,
            'avaliacaoinicial': 160, 'medicamentos': 160, 'fatoresfamiliares': 160,
            'assintomatico': SIM_NAO, 'precordialgia': ('Nenhuma', 'Atípica', 'Típica'), 'infarto': SIM_NAO,
            'revascularizacao': SIM_NAO, 'valvopatia': SIM_NAO, 'cinecoronariografia': SIM_NAO,
            'diabetes': SIM_NAO, 'hipertensao': SIM_NAO, 'dislipdemia': SIM_NAO, 'estresse': SIM_NAO,
            'tabagismo': ('Tabagista', 'Ex-Tabagista', 'Não'), 'obesidade': ('Obesidade', 'Sobrepeso', 'Não')}


def _paciente(p):
    """O que a tela mandou, já no tipo certo e sem nada além do esperado."""
    idade, peso, estatura = int(p.get('idade') or 0), float(p.get('peso') or 0), float(p.get('estatura') or 0)
    if not 0 <= idade <= 120 or not 0 <= peso <= 400 or not 0 <= estatura <= 250:
        raise ValueError('Idade, peso ou estatura fora do possível.')
    a = p.get('anamnese') if isinstance(p.get('anamnese'), dict) else {}
    anamnese = {}
    for campo, regra in ANAMNESE.items():
        v = ' '.join(str(a.get(campo) or '').split())
        if v and (v in regra if isinstance(regra, tuple) else True):
            anamnese[campo] = v if isinstance(regra, tuple) else v[:regra]
    nasc = str(p.get('nascimento') or '')
    return {'nome': str(p.get('nome') or '').strip()[:80], 'idade': idade, 'peso': peso, 'estatura': estatura,
            'sexo': p.get('sexo') if p.get('sexo') in ('M', 'F') else '',
            'condicionamento': p.get('condicionamento') if p.get('condicionamento') in ('Sedentário', 'Ativo', 'Atleta', 'Cardiopata') else '',
            'prontuario': str(p.get('prontuario') or '').strip()[:15],
            'nascimento': nasc if re.fullmatch(r'\d{4}-\d\d-\d\d', nasc) else '',
            'numero': int(p.get('numero') or 0),  # número do paciente no cadastro do ErgoPC, quando veio de lá
            'anamnese': anamnese}


def criar_handler(db, cfg, vivo):
    def comando(c):
        cmd = c.get('cmd')
        with vivo['trava']:
            ex = vivo['ex']
            if cmd == 'novo':
                if ex and ex.fase != 'fim':
                    raise ValueError('Já há um exame aberto. Encerre antes de começar outro.')
                vivo['ex'] = exame.abrir(cfg, _paciente(c.get('paciente') or {}), c.get('protocolo'), bool(c.get('simulado')))
                return
        if not ex:
            raise ValueError('Nenhum exame aberto.')
        if cmd == 'pressao':
            ex.pressao(int(c['pas']), int(c['pad']))
        elif cmd == 'velocidade':
            ex.velocidade(float(c['kmh']))
        elif cmd == 'filtros':
            ex.filtros(c.get('rede'), c.get('muscular'))
        elif cmd in COMANDOS:
            getattr(ex, cmd)()
        else:
            raise ValueError('Comando desconhecido.')

    def feito_aqui():
        """O exame feito neste programa, quando já tem o que laudar."""
        ex = vivo['ex']
        return ex if ex and ex.fase in ('recuperacao', 'fim') else None

    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype='application/json; charset=utf-8'):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _daqui(self, escrita=False):
            """Só atende pedidos feitos a este endereço local; gravações, só os da própria página."""
            porta = self.server.server_port
            locais = ['%s:%d' % (h, porta) for h in ('127.0.0.1', 'localhost')]
            if self.headers.get('Host') not in locais:
                return False
            if not escrita:
                return True
            # o cabeçalho X-Ergo impede que outra página aberta no navegador grave algo por formulário
            return self.headers.get('X-Ergo') == '1' and self.headers.get('Origin', '') in [''] + ['http://' + h for h in locais]

        def _try(self, fn, escrita=False):
            try:
                if not self._daqui(escrita):
                    return self._send(403, {'erro': 'origem recusada'})
                fn()
            except Exception as e:  # erro do banco vai para a tela, não derruba o servidor
                self._send(500, {'erro': str(e)})

        def do_GET(self):
            def go():
                p, _, consulta = self.path.partition('?')
                if p == '/':
                    return self._send(200, PAGINA.read_bytes(), 'text/html; charset=utf-8')
                if p == '/exame':
                    return self._send(200, TELA_EXAME.read_bytes(), 'text/html; charset=utf-8')
                if p == '/pacientes':
                    return self._send(200, TELA_PACIENTES.read_bytes(), 'text/html; charset=utf-8')
                if p == '/api/pacientes':
                    busca = ' '.join(urllib.parse.parse_qs(consulta).get('q', [''])[0].split())[:60]
                    return self._send(200, db.pacientes(busca))
                m = re.fullmatch(r'/api/paciente/(\d+)', p)
                if m:
                    pac = db.paciente(int(m.group(1)))
                    return self._send(200 if pac else 404, pac or {'erro': 'Paciente não encontrado.'})
                if p == '/api/vivo':
                    ex, q = vivo['ex'], dict(par.split('=', 1) for par in consulta.split('&') if '=' in par)
                    return self._send(200, ex.estado(int(q.get('desde', 0)), int(q.get('media', -1))) if ex else {'fase': 'nenhum'})
                if p == '/ping':
                    return self._send(200, b'ergocdb', 'text/plain')
                if p == '/api/config':
                    return self._send(200, {'pacs': cfg['pacs'], 'estagios': exame.PROTOCOLOS, 'esteira': cfg.get('esteira') or '',
                                            'windows': sys.platform == 'win32'})
                if p == '/api/exames':
                    aqui = [feito_aqui().resumo()] if feito_aqui() else []
                    try:
                        return self._send(200, aqui + db.exames())
                    except Exception:
                        if not aqui:  # sem banco do ErgoPC ainda dá para laudar o exame feito aqui
                            raise
                        return self._send(200, aqui)
                m = re.fullmatch(r'/api/exame/(\d+)', p)
                if m:
                    ex = feito_aqui().resumo() if m.group(1) == '0' and feito_aqui() else db.exame(int(m.group(1)))
                    return self._send(200 if ex else 404, ex or {'erro': 'Exame não encontrado.'})
                self._send(404, {'erro': 'não encontrado'})
            self._try(go)

        def do_POST(self):
            def go():
                corpo = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))).decode('utf-8'))
                if self.path == '/api/vivo':
                    try:
                        comando(corpo)
                    except (ValueError, KeyError, TypeError, OSError) as e:  # dado ruim ou aparelho que não abriu
                        return self._send(400, {'erro': str(e) or 'Pedido incompleto.'})
                    return self._send(200, {'ok': True})
                rtf = corpo.get('rtf', '')
                if not rtf.startswith('{\\rtf') or not rtf.rstrip().endswith('}'):
                    return self._send(400, {'erro': 'O laudo não chegou inteiro.'})
                if self.path == '/api/clipboard':
                    clipboard.copiar(rtf, corpo.get('texto', ''))
                    return self._send(200, {'ok': True})
                m = re.fullmatch(r'/api/exame/(\d+)/laudo', self.path)
                if not m:
                    return self._send(404, {'erro': 'não encontrado'})
                if m.group(1) == '0':  # exame feito aqui: o laudo fica ao lado do traçado, não no banco do ErgoPC
                    ex = feito_aqui()
                    if not ex or not ex.base:
                        return self._send(400, {'erro': 'Exame de simulação: não há onde gravar o laudo.'})
                    Path(ex.base + '.rtf').write_text(rtf, encoding='utf-8')
                    ex.laudo = ex.base + '.rtf'
                    return self._send(200, {'ok': True})
                if db.gravar_laudo(int(m.group(1)), rtf):
                    return self._send(200, {'ok': True})
                self._send(404, {'erro': 'Este exame ainda não tem registro de ergometria no ErgoPC.'})
            self._try(go, escrita=True)

        def log_message(self, *a):
            pass

    return H


def criar_servidor(cfg):
    db = ErgoPC(cfg['dsns'], cfg['usuario'], cfg['senha'], cfg['fbclient'])
    vivo = {'ex': None, 'trava': threading.Lock()}
    srv = ThreadingHTTPServer(('127.0.0.1', cfg['porta']), criar_handler(db, cfg, vivo))
    srv.vivo = vivo
    return srv


def _ao_fechar_a_janela(parar):
    """Janela preta fechada ou Windows desligando com exame aberto: manda a parada para a esteira antes de sair.

    NUNCA TESTADO: no build só se confere que o programa abre com isto ligado.
    """
    if sys.platform != 'win32':
        return None
    import ctypes

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
    def tratar(_):
        parar()
        return 0  # 0: o Windows segue com o tratamento padrão, que encerra o programa

    ctypes.windll.kernel32.SetConsoleCtrlHandler(tratar, 1)
    return tratar  # quem chama guarda: se o Python recolher a função, o Windows chama um endereço morto


def main():
    if sys.argv[1:2] == ['bancada']:  # teste da esteira e do ECG sem paciente: ver bancada.py
        from . import bancada
        return bancada.main(sys.argv[2:])
    # ergocdb.ini é opcional: ao lado do .exe (ou da pasta do projeto), ou o caminho dado na linha de comando
    pasta = Path(sys.executable).parent if getattr(sys, 'frozen', False) else BASE
    ini = Path(sys.argv[1]) if len(sys.argv) > 1 else pasta / 'ergocdb.ini'
    cfg = local.configurar(local.ler_ini(local.ler_arquivo(ini)) if ini.is_file() else {})
    cfg['exames'] = cfg['exames'] or str(pasta / 'exames')
    url = 'http://127.0.0.1:%d/' % cfg['porta']
    try:
        srv = criar_servidor(cfg)
    except OSError as e:
        try:  # porta ocupada por outra cópia deste programa: só abre a página
            ja_aberto = urllib.request.urlopen(url + 'ping', timeout=3).read() == b'ergocdb'
        except OSError:
            ja_aberto = False
        if ja_aberto:
            webbrowser.open(url)
            return
        sys.exit('Não foi possível abrir a porta %d: %s. Troque em ergocdb.ini: [servidor] porta=...' % (cfg['porta'], e))
    print('Ergometria CDB em', url)
    print('ErgoPC:', cfg['exe'] or 'não encontrado', '| banco:', ' ou '.join(cfg['dsns']) or 'não encontrado',
          '| fbclient:', cfg['fbclient'] or 'o do sistema')
    print('Deixe esta janela aberta. Feche para encerrar.')
    local.abrir_ergopc(cfg['exe'])
    if cfg['abrir']:
        threading.Timer(0.5, webbrowser.open, [url]).start()

    def parar():
        if srv.vivo['ex']:
            srv.vivo['ex'].encerrar()

    guardado = _ao_fechar_a_janela(parar)  # noqa: F841
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        parar()
