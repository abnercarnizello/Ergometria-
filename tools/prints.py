"""Tira os prints das telas com um exame em simulação (paciente inventado, traçado sintético).

Uso: python tools/prints.py pasta    (precisa de: pip install playwright; playwright install chromium)
Leva uns 6 minutos: o exame simulado anda em tempo real.
"""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from playwright.sync_api import sync_playwright  # noqa: E402

from ergocdb import local, server  # noqa: E402


def main(pasta):
    pasta = Path(pasta)
    pasta.mkdir(exist_ok=True)
    srv = server.criar_servidor(dict(local.configurar({'servidor.porta': '8766'}), exames=''))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url, erros = 'http://127.0.0.1:8766', []

    with sync_playwright() as p:
        pg = p.chromium.launch().new_page(viewport={'width': 1440, 'height': 900})
        pg.on('console', lambda m: erros.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: erros.append(str(e)))

        def foto(nome):
            pg.screenshot(path=str(pasta / nome))
            print(nome, flush=True)

        def pressao(pas, pad):
            pg.fill('#pas', str(pas))
            pg.fill('#pad', str(pad))
            pg.press('#pad', 'Enter')

        def fase(nome):
            pg.locator('#fase', has_text=nome).wait_for(timeout=30000)  # sem wait_for_function: a CSP da página barra eval

        try:
            pg.goto(url + '/exame')
            pg.fill('#nome', 'Paciente de demonstração')
            pg.fill('#idade', '58')
            pg.fill('#peso', '80')
            foto('1-novo-exame.png')
            pg.click('#comecar')
            fase('Repouso')
            pg.wait_for_timeout(22000)  # 16 batimentos para sair o batimento médio
            pressao(120, 80)
            foto('2-repouso.png')
            pg.click('#principal')
            fase('Esforço')
            pg.wait_for_timeout(150000)
            pressao(140, 80)
            pg.wait_for_timeout(58000)  # estágio 2
            foto('3-esforco.png')
            pg.set_viewport_size({'width': 1366, 'height': 660})  # monitor pequeno, com a moldura do navegador
            pg.select_option('#ganho', '20')  # 5 mm/mV, para as derivações não se cruzarem na tela baixa
            pg.wait_for_timeout(6000)
            foto('3b-esforco-1366.png')
            pg.set_viewport_size({'width': 1440, 'height': 900})
            pg.select_option('#ganho', '40')
            pg.click('#principal')
            fase('Recuperação')
            pg.wait_for_timeout(66000)
            pressao(130, 80)
            foto('4-recuperacao.png')
            pg.click('#principal')
            pg.click('#principal')  # encerrar pede dois toques
            fase('Encerrado')
            pg.wait_for_timeout(1500)
            foto('5-encerrado.png')
            pg.click('#laudar')
            pg.wait_for_selector('#ergo-exam option[value="0"]', state='attached', timeout=15000)
            pg.select_option('#ergo-exam', '0')
            pg.select_option('#mode', 'TE')
            pg.wait_for_timeout(1500)
            foto('6-laudo.png')
        except Exception as e:
            erros.append('parou em: %s' % e)
            foto('erro.png')
    if erros:
        sys.exit('Erros na página:\n' + '\n'.join(erros))


if __name__ == '__main__':
    main(*sys.argv[1:2] or ['prints'])
