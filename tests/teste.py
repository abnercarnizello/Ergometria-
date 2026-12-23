"""Teste do programa inteiro contra um banco inventado (tests/banco_sintetico.sql). Sem dado de paciente.

Uso: python tests/teste.py   (precisa do fdb e de um Firebird local para criar o banco temporário)
"""
import http.client
import json
import os
import sys
import tempfile
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import fdb  # noqa: E402
from ergocdb import ergopc, local, server  # noqa: E402
import banco as banco_teste  # noqa: E402  (tests/banco.py)

# 1. DBC.INI do ErgoPC -> endereços do banco
pasta = r'C:\Program Files (x86)\Micromed\ErgoPC'
assert local.dsns_do_dbc('[DataBase]\nTipo=Local\nIp=\nLocal=DB\\ERGOPC13.FDB\n', pasta) == \
    ['localhost:' + pasta + r'\DB\ERGOPC13.FDB', pasta + r'\DB\ERGOPC13.FDB']
assert local.dsns_do_dbc('[database]\r\ntipo = Local\r\nlocal = D:\\Dados\\ERGOPC13.FDB\r\n', pasta)[1] == r'D:\Dados\ERGOPC13.FDB'
assert local.dsns_do_dbc('[DataBase]\nTipo=Rede\nIp=192.168.0.9\nLocal=C:\\DB\\ERGOPC13.FDB\n') == [r'192.168.0.9:C:\DB\ERGOPC13.FDB']
assert local.dsns_do_dbc('[DataBase]\nTipo=Local\n') == []
cfg = local.configurar(local.ler_ini('[sistemas]\npacs = http://exemplo.invalid/pacs\n[servidor]\nporta=9000\nabrir_navegador = nao'))
assert (cfg['pacs'], cfg['porta'], cfg['abrir']) == ('http://exemplo.invalid/pacs', 9000, False)
assert local.configurar({})['pacs'] == local.PACS and local.configurar({})['usuario'] == 'SYSDBA'

# 2. o fdb carrega mesmo com um fbclient sem as funções que só existem do Firebird 2.5 em diante
ergopc.carregar_cliente(faltam={'fb_shutdown', 'fb_shutdown_callback'})
try:
    fdb.fbcore.api.fb_shutdown(0, 0)
    raise AssertionError('fb_shutdown deveria estar ausente')
except RuntimeError as e:
    assert 'fb_shutdown' in str(e)

with tempfile.TemporaryDirectory() as tmp:
    # 3. banco temporário com o esquema inventado
    banco = os.path.join(tmp, 'teste.fdb')
    banco_teste.criar(banco)

    # 4. servidor numa porta livre, área de transferência em arquivo
    clip = os.path.join(tmp, 'clip.rtf')
    os.environ['ERGOCDB_CLIPBOARD'] = clip
    cfg = local.configurar({'ergopc.banco': banco, 'servidor.porta': '0'})
    assert cfg['dsns'] == ['localhost:' + banco, banco]
    srv = server.criar_servidor(cfg)
    porta = srv.server_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def pedir(metodo, caminho, corpo=None, **cab):
        c = http.client.HTTPConnection('127.0.0.1', porta, timeout=20)
        cab = {k.replace('_', '-'): v for k, v in cab.items()}
        if corpo is not None:
            corpo = json.dumps(corpo).encode('utf-8')
            cab.setdefault('X-Ergo', '1')
        c.request(metodo, caminho, corpo, cab)
        r = c.getresponse()
        dados = r.read()
        c.close()
        return r.status, (json.loads(dados) if r.getheader('Content-Type', '').startswith('application/json') else dados)

    assert pedir('GET', '/ping') == (200, b'ergocdb')
    st, pagina = pedir('GET', '/')
    assert st == 200 and b'Gerador de laudos' in pagina and b'ergo-save' in pagina
    conf = pedir('GET', '/api/config')[1]
    assert conf['pacs'] == 'http://10.50.35.84/pacsswap/cgi/pswp.exe' and 'Bruce' in conf['estagios'] and conf['esteira'] == ''
    assert pedir('GET', '/api/vivo') == (200, {'fase': 'nenhum'})

    # lista: só ergometrias, a mais recente primeiro
    st, exames = pedir('GET', '/api/exames')
    assert st == 200 and [e['numeroexame'] for e in exames] == [103, 102, 101, 100], exames
    assert exames[1]['nome'] == 'PACIENTE AÇÃO DOIS' and exames[2]['data'] == '2026-12-11' and exames[2]['hora'] == '09:41:00'
    assert [e['tem_laudo'] for e in exames] == [0, 0, 0, 0]

    # exame: leitura completa
    st, ex = pedir('GET', '/api/exame/101')
    assert st == 200 and ex['nome'] == 'PACIENTE TESTE UM' and ex['sexo'] == 'Masculino' and ex['idade'] == 66
    assert (ex['fcmaxaval'], ex['fcmaxprev'], ex['psmax'], ex['pdmax'], ex['dpmaxaval']) == (141, 154, 190, 85, 26790)
    assert (ex['peso'], ex['escoreduke'], ex['respostapas'], ex['duracaodaprova'], ex['protocolo']) == (78.5, 7, 'Normal', '00:09:12', 'Bruce')
    assert [(p['estagionome'], p['tempo'], p['pas'], p['pad'], p['fc']) for p in ex['pressao']] == \
        [('Repouso', '00:00:00', 130, 80, 68), ('Estagio 1', '00:03:00', 150, 80, 102), ('Estagio 3', '00:09:00', 190, 85, 141)]
    assert ex['anamnese'] == [
        ['Indicação clínica', 'Dor torácica a esclarecer'], ['Avaliação clínica inicial', 'Assintomatico no repouso'],
        ['Medicamentos em uso', 'Farmaco de teste 50 mg'], ['Antecedentes', 'Assintomático: Não · Precordialgia: Atípica · Infarto: Não'],
        ['Fatores de risco', 'Diabete: Sim · Hipertensão: Sim · Tabagismo: Ex-Tabagista · Obesidade: Sobrepeso'],
        ['Risco familiar', 'Pai com doenca coronaria'], ['Estatura', '170 cm · IMC 27,2'], ['Condicionamento', 'Ativo'],
        ['Prontuário', 'P-0001'], ['Convênio', 'CONVENIO TESTE'], ['Solicitante', 'SOLICITANTE TESTE'],
        ['Responsável', 'MEDICO DE TESTE · CRM 00000']], ex['anamnese']
    st, ex = pedir('GET', '/api/exame/103')            # exame aberto, ainda sem ergometria
    assert st == 200 and ex['nome'] == 'PACIENTE SEM ERGOMETRIA' and 'fcmaxaval' not in ex and ex['pressao'] == []
    assert ex['anamnese'] == [] and 'anamnese_erro' not in ex
    assert pedir('GET', '/api/exame/102')[1]['anamnese'] == [['Prontuário', 'P-0002']]

    # cadastro de pacientes: sem busca, os de ergometria mais recente; busca por nome (sem ligar para maiúsculas) ou prontuário
    st, pacs = pedir('GET', '/api/pacientes')
    assert st == 200 and [(p['numero'], p['qtd'], p['ultimo']) for p in pacs] == [(2, 1, '2026-12-12'), (3, 1, '2026-12-12'), (1, 2, '2026-12-11')], pacs
    assert pacs[2] == {'numero': 1, 'nome': 'PACIENTE TESTE UM', 'datanascimento': '1960-03-15', 'sexo': 'Masculino',
                       'registroclinico': 'P-0001', 'qtd': 2, 'ultimo': '2026-12-11'}
    assert [p['numero'] for p in pedir('GET', '/api/pacientes?q=teste')[1]] == [1]
    assert [p['numero'] for p in pedir('GET', '/api/pacientes?q=A%C3%87%C3%83O')[1]] == [2]        # acento, como o ErgoPC grava
    assert [p['numero'] for p in pedir('GET', '/api/pacientes?q=acao')[1]] == [2]                  # sem acento acha o nome acentuado
    assert [p['numero'] for p in pedir('GET', '/api/pacientes?q=dois+a%C3%A7%C3%A3o')[1]] == [2]   # palavras em qualquer ordem
    assert [p['numero'] for p in pedir('GET', '/api/pacientes?q=paciente')[1]] == [2, 3, 1]        # ordem alfabética sem acento
    assert [p['numero'] for p in pedir('GET', '/api/pacientes?q=p-000')[1]] == [2, 1]              # prontuário pelo começo, sem maiúsculas
    assert [(p['numero'], p['qtd']) for p in pedir('GET', '/api/pacientes?q=cadastro+sem')[1]] == [(4, None)]  # nunca fez exame
    assert [p['numero'] for p in pedir('GET', '/api/pacientes?q=P-0002')[1]] == [2]
    assert pedir('GET', "/api/pacientes?q=x'%20or%201=1--")[1] == []                              # a busca vai como parâmetro
    st, pac = pedir('GET', '/api/paciente/1')
    assert st == 200 and pac['nome'] == 'PACIENTE TESTE UM' and pac['datanascimento'] == '1960-03-15'
    assert [(x['numeroexame'], x['data'], x['protocolo'], x['tem_laudo']) for x in pac['exames']] == \
        [(101, '2026-12-11', 'Bruce', 0), (100, '2025-06-01', 'Bruce', 0)], pac   # o exame 104 não é ergometria
    assert pedir('GET', '/api/paciente/4')[1]['exames'] == [] and pedir('GET', '/api/paciente/999')[0] == 404
    st, pagina = pedir('GET', '/pacientes')
    assert st == 200 and b'id="busca"' in pagina
    assert pedir('GET', '/api/exame/104')[0] == 404     # não é ergometria
    assert pedir('GET', '/api/exame/999')[0] == 404

    # recusas: Host de fora, gravação sem o cabeçalho da página, gravação vinda de outra origem
    rtf = '{\\rtf1\\ansi\\ansicpg1252 Laudo de teste: conclus\\\'e3o.\\par\n}'
    assert pedir('GET', '/api/exames', Host='exemplo.invalid')[0] == 403
    assert pedir('GET', '/api/exames', Host='localhost:%d' % porta)[0] == 200
    assert pedir('POST', '/api/exame/101/laudo', {'rtf': rtf}, X_Ergo='0')[0] == 403
    assert pedir('POST', '/api/exame/101/laudo', {'rtf': rtf}, Origin='http://exemplo.invalid')[0] == 403
    assert pedir('POST', '/api/clipboard', {'rtf': rtf, 'texto': 'x'}, Origin='http://exemplo.invalid')[0] == 403
    assert pedir('POST', '/api/exame/101/laudo', {'rtf': 'texto solto'})[0] == 400
    assert pedir('POST', '/api/exame/101/laudo', {'rtf': rtf[:-1]})[0] == 400
    db = ergopc.ErgoPC(banco)
    assert db.laudo(101) is None                        # nada foi gravado pelas tentativas recusadas

    # gravação e releitura do laudo
    assert pedir('POST', '/api/exame/101/laudo', {'rtf': rtf}, Origin='http://127.0.0.1:%d' % porta) == (200, {'ok': True})
    assert db.laudo(101) == rtf
    assert pedir('POST', '/api/exame/103/laudo', {'rtf': rtf})[0] == 404   # sem registro de ergometria
    assert [e['tem_laudo'] for e in pedir('GET', '/api/exames')[1]] == [0, 0, 1, 0]

    # área de transferência (em arquivo fora do Windows)
    assert pedir('POST', '/api/clipboard', {'rtf': rtf, 'texto': 'Laudo de teste'}) == (200, {'ok': True})
    assert open(clip, encoding='ascii', newline='').read() == rtf

    # banco fora do ar: o erro chega à página em vez de derrubar o servidor
    cfg2 = local.configurar({'ergopc.banco': os.path.join(tmp, 'nao_existe.fdb'), 'servidor.porta': '0'})
    srv2 = server.criar_servidor(cfg2)
    porta, antiga = srv2.server_port, porta
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    st, erro = pedir('GET', '/api/exames')
    assert st == 500 and 'Firebird não abriu o banco' in erro['erro'], erro
    assert pedir('GET', '/api/pacientes')[0] == 500 and pedir('GET', '/pacientes')[0] == 200
    srv2.shutdown()
    srv.shutdown()

print('ok: DBC.INI, lista, exame com anamnese, cadastro de pacientes, laudo gravado e relido, recusas de Host e origem, área de transferência')
