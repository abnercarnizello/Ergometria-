"""Servidor local: serve o Gerador de laudos com a integração ErgoPC e expõe uma API JSON."""
import configparser
import json
import re
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .ergopc import ErgoPC

BASE = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
WEB = BASE / 'web'


def pagina():
    html = (WEB / 'gerador.html').read_text(encoding='utf-8')
    html = html.replace("connect-src 'none'", "connect-src 'self'")
    js = (WEB / 'integracao.js').read_text(encoding='utf-8')
    return html.replace('</body>', '<script>\n' + js + '\n</script></body>').encode('utf-8')


def criar_handler(db):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype='application/json; charset=utf-8'):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False, default=str).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _try(self, fn):
            try:
                fn()
            except Exception as e:  # erro da base vai para a tela, não derruba o servidor
                self._send(500, {'erro': str(e)})

        def do_GET(self):
            def go():
                p = self.path.split('?')[0]
                if p == '/':
                    return self._send(200, pagina(), 'text/html; charset=utf-8')
                if p == '/api/exames':
                    dias = re.search(r'dias=(\d+)', self.path)
                    return self._send(200, db.exames(int(dias.group(1)) if dias else 30))
                m = re.fullmatch(r'/api/exame/(\d+)', p)
                if m:
                    ex = db.exame(int(m.group(1)))
                    return self._send(200 if ex else 404, ex or {'erro': 'Exame não encontrado'})
                self._send(404, {'erro': 'não encontrado'})
            self._try(go)

        def do_POST(self):
            def go():
                m = re.fullmatch(r'/api/exame/(\d+)/laudo', self.path)
                if not m:
                    return self._send(404, {'erro': 'não encontrado'})
                if self.headers.get('Origin', '') not in ('', 'http://127.0.0.1:%d' % self.server.server_port):
                    return self._send(403, {'erro': 'origem recusada'})
                n = int(self.headers.get('Content-Length', 0))
                rtf = self.rfile.read(n).decode('utf-8')
                if not rtf.startswith('{\\rtf'):
                    return self._send(400, {'erro': 'laudo não é RTF'})
                ok = db.gravar_laudo(int(m.group(1)), rtf)
                self._send(200 if ok else 404, {'ok': ok})
            self._try(go)

        def log_message(self, *a):
            pass

    return H


def main():
    cfg = configparser.ConfigParser()
    ini = Path(sys.argv[1] if len(sys.argv) > 1 else Path(sys.executable if getattr(sys, 'frozen', False) else BASE).parent / 'ergocdb.ini')
    if not cfg.read(ini, encoding='utf-8'):
        sys.exit('Configuração não encontrada: %s (copie ergocdb.ini.exemplo)' % ini)
    e = cfg['ergopc']
    db = ErgoPC(e['dsn'], e.get('usuario', 'SYSDBA'), e.get('senha', 'masterkey'), e.get('fbclient') or None)
    porta = cfg.getint('servidor', 'porta', fallback=8765)
    srv = ThreadingHTTPServer(('127.0.0.1', porta), criar_handler(db))
    url = 'http://127.0.0.1:%d/' % porta
    print('Gerador de laudos + ErgoPC em', url, '(feche esta janela para encerrar)')
    if cfg.get('servidor', 'abrir_navegador', fallback='sim').strip().lower() in ('sim', 's', '1', 'true', 'yes'):
        threading.Timer(0.5, webbrowser.open, [url]).start()
    srv.serve_forever()
