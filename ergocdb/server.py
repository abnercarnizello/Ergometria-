"""Servidor local: serve o gerador de laudos e liga a página ao ErgoPC. Atende só este computador."""
import json
import re
import sys
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import clipboard, local
from .ergopc import ErgoPC

BASE = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))  # _MEIPASS: dentro do .exe
PAGINA = BASE / 'web' / 'gerador.html'


def criar_handler(db, cfg):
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
                p = self.path.split('?')[0]
                if p == '/':
                    return self._send(200, PAGINA.read_bytes(), 'text/html; charset=utf-8')
                if p == '/ping':
                    return self._send(200, b'ergocdb', 'text/plain')
                if p == '/api/config':
                    return self._send(200, {'pacs': cfg['pacs']})
                if p == '/api/exames':
                    return self._send(200, db.exames())
                m = re.fullmatch(r'/api/exame/(\d+)', p)
                if m:
                    ex = db.exame(int(m.group(1)))
                    return self._send(200 if ex else 404, ex or {'erro': 'Exame não encontrado.'})
                self._send(404, {'erro': 'não encontrado'})
            self._try(go)

        def do_POST(self):
            def go():
                corpo = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))).decode('utf-8'))
                rtf = corpo.get('rtf', '')
                if not rtf.startswith('{\\rtf') or not rtf.rstrip().endswith('}'):
                    return self._send(400, {'erro': 'O laudo não chegou inteiro.'})
                if self.path == '/api/clipboard':
                    clipboard.copiar(rtf, corpo.get('texto', ''))
                    return self._send(200, {'ok': True})
                m = re.fullmatch(r'/api/exame/(\d+)/laudo', self.path)
                if not m:
                    return self._send(404, {'erro': 'não encontrado'})
                if db.gravar_laudo(int(m.group(1)), rtf):
                    return self._send(200, {'ok': True})
                self._send(404, {'erro': 'Este exame ainda não tem registro de ergometria no ErgoPC.'})
            self._try(go, escrita=True)

        def log_message(self, *a):
            pass

    return H


def criar_servidor(cfg):
    db = ErgoPC(cfg['dsns'], cfg['usuario'], cfg['senha'], cfg['fbclient'])
    return ThreadingHTTPServer(('127.0.0.1', cfg['porta']), criar_handler(db, cfg))


def main():
    if sys.argv[1:2] == ['bancada']:  # teste da esteira e do ECG sem paciente: ver bancada.py
        from . import bancada
        return bancada.main(sys.argv[2:])
    # ergocdb.ini é opcional: ao lado do .exe (ou da pasta do projeto), ou o caminho dado na linha de comando
    pasta = Path(sys.executable).parent if getattr(sys, 'frozen', False) else BASE
    ini = Path(sys.argv[1]) if len(sys.argv) > 1 else pasta / 'ergocdb.ini'
    cfg = local.configurar(local.ler_ini(local.ler_arquivo(ini)) if ini.is_file() else {})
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
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
