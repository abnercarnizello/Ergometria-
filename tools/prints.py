"""Tira os prints das telas com um exame em simulação (pacientes inventados, traçado sintético).

Uso: python tools/prints.py pasta    (precisa de: pip install playwright; playwright install chromium; Firebird local)
Leva uns 6 minutos: o exame simulado anda em tempo real. O cadastro de pacientes vem do banco de teste (tests/banco_sintetico.sql).
"""
import os
import sys
import tempfile
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ / 'tests')]

from playwright.sync_api import sync_playwright  # noqa: E402

import banco as banco_teste  # noqa: E402  (tests/banco.py)
from ergocdb import local, server  # noqa: E402


def main(pasta):
    pasta = Path(pasta)
    pasta.mkdir(exist_ok=True)
    banco = os.path.join(tempfile.mkdtemp(), 'teste.fdb')
    banco_teste.criar(banco)
    os.environ['ERGOCDB_CLIPBOARD'] = os.path.join(os.path.dirname(banco), 'clip.rtf')  # fora do Windows a cópia vai para arquivo
    srv = server.criar_servidor(dict(local.configurar({'servidor.porta': '8766', 'ergopc.banco': banco}), exames=''))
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
            # do cadastro do ErgoPC (banco de teste) para o exame novo, com a anamnese preenchida
            pg.goto(url + '/pacientes')
            pg.locator('#lista tbody tr').first.wait_for(timeout=15000)
            pg.fill('#busca', 'teste um')
            pg.locator('#situacao', has_text='1 paciente').wait_for(timeout=15000)
            pg.click('#lista tbody button')
            pg.locator('#anamnese dt').first.wait_for(timeout=15000)
            foto('0-pacientes.png')
            pg.click('#novo')
            pg.wait_for_selector('#inicio:not([hidden])', timeout=15000)
            for _ in range(100):
                if pg.input_value('#nome'):
                    break
                pg.wait_for_timeout(100)
            assert pg.input_value('#nome') == 'PACIENTE TESTE UM' and pg.input_value('#idade') and pg.input_value('#prontuario') == 'P-0001'
            pg.fill('#peso', '80')
            pg.fill('#estatura', '172')
            pg.fill('#a-indicacaoclinica', 'Dor torácica a esclarecer')
            for campo, valor in (('assintomatico', 'Não'), ('precordialgia', 'Atípica'), ('infarto', 'Não'), ('hipertensao', 'Sim'),
                                 ('diabetes', 'Não'), ('dislipdemia', 'Sim'), ('tabagismo', 'Ex-Tabagista')):
                pg.select_option('#a-' + campo, valor)
            pg.fill('#a-medicamentos', 'Medicação de demonstração 50 mg')
            pg.select_option('#cond', 'Sedentário')
            pg.fill('#a-responsavel', 'Médico de demonstração')
            pg.fill('#a-crm', '00000')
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
            pg.wait_for_timeout(50000)  # estágio 2
            pg.click('#injecao')  # radiofármaco injetado: a FC deste momento vai para o laudo
            pg.locator('#inj', has_text='bpm').wait_for(timeout=15000)
            pg.wait_for_timeout(8000)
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
            # Fazer o laudo abre o Laudo já no exame feito aqui, em Medicina nuclear, com a FC da injeção: pronto para copiar
            pg.click('#laudar')
            pg.locator('#ergo-anamnese-body dt', has_text='Indicação clínica').wait_for(timeout=15000)  # a anamnese do exame feito aqui
            assert 'Feito aqui' in pg.locator('#ergo-exam option:checked').inner_text()
            assert pg.input_value('#mode') == 'NM' and int(pg.input_value('#fc')) > 90 and pg.input_value('#fcPercent')
            pg.locator('#status', has_text='Pronto para conferir').wait_for(timeout=15000)
            pg.click('#micromed')  # nada pendente: a cópia para o ErgoPC passa
            pg.locator('#toast', has_text='Laudo copiado').wait_for(timeout=15000)
            pg.wait_for_timeout(5000)  # o aviso some
            foto('6-laudo.png')
            # um exame do banco do ErgoPC aberto no laudo a partir da ficha do paciente
            pg.goto(url + '/pacientes')
            pg.fill('#busca', 'P-0001')
            pg.locator('#situacao', has_text='1 paciente').wait_for(timeout=15000)
            pg.click('#lista tbody button')
            pg.locator('#anamnese dt').first.wait_for(timeout=15000)
            pg.click('#no-laudo')
            pg.locator('#ergo-anamnese-body dd', has_text='CONVENIO TESTE').wait_for(timeout=15000)
            assert not pg.input_value('#fc')  # exame do ErgoPC: a FC da injeção não é conhecida
            pg.click('#copy')
            pg.locator('#toast', has_text='Falta a FC na injeção').wait_for(timeout=15000)
            pg.select_option('#mode', 'TE')
            pg.locator('#status', has_text='Pronto para conferir').wait_for(timeout=15000)
            pg.reload()  # o tipo escolhido fica para a próxima vez
            pg.locator('#ergo-anamnese-body dd', has_text='CONVENIO TESTE').wait_for(timeout=15000)
            assert pg.input_value('#mode') == 'TE'
            pg.keyboard.press('Control+Home')  # volta ao topo para o print
            pg.wait_for_timeout(1500)
            foto('7-laudo-do-ergopc.png')
            # exame do ErgoPC em que a tabela de PA tem FC acima da FC máx. gravada: o laudo avisa antes de copiar
            pg.goto(url + '/?exame=102')
            pg.locator('#review-message', has_text='A tabela de PA e FC tem 178 bpm').wait_for(timeout=15000)
            pg.locator('#percent-src', has_text='Maior FC da tabela: 178 bpm').wait_for(timeout=15000)
            foto('8-aviso-fc.png')
        except Exception as e:
            erros.append('parou em: %s' % e)
            foto('erro.png')
    if erros:
        sys.exit('Erros na página:\n' + '\n'.join(erros))


if __name__ == '__main__':
    main(*sys.argv[1:2] or ['prints'])
