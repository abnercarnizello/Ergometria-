"""O que o programa descobre sozinho no PC do exame: ErgoPC, banco, fbclient.dll e ergocdb.ini."""
import glob
import ntpath
import os
import re
import subprocess
import sys

PACS = 'http://10.50.35.84/pacsswap/cgi/pswp.exe'  # PACS Swap do CDB (rede interna); [sistemas] pacs= troca
PORTA = 8765


def ler_ini(texto):
    """INI simples -> {'secao.chave': valor}, tudo em minúsculas. Serve ao ergocdb.ini e ao DBC.INI do ErgoPC."""
    ini, sec = {}, ''
    for linha in texto.splitlines():
        m = re.match(r'\s*\[(.+?)\]\s*$', linha)
        if m:
            sec = m.group(1).lower()
            continue
        m = re.match(r'\s*([^=;#]+?)\s*=\s*(.*?)\s*$', linha)
        if m:
            ini[sec + '.' + m.group(1).lower()] = m.group(2)
    return ini


def ler_arquivo(caminho):
    with open(caminho, 'rb') as f:
        dados = f.read()
    try:
        return dados.decode('utf-8-sig')
    except UnicodeDecodeError:
        return dados.decode('cp1252', 'replace')


def dsns_do_dbc(texto, pasta_ergopc=''):
    """DBC.INI do ErgoPC ([DataBase] Tipo=Local|Rede, Ip=, Local=caminho) -> endereços do banco a tentar."""
    d = ler_ini(texto)
    banco = d.get('database.local', '')
    if not banco:
        return []
    if d.get('database.tipo', '').lower() == 'rede':
        return [d.get('database.ip', '') + ':' + banco]
    if not ntpath.isabs(banco) and pasta_ergopc:
        banco = ntpath.join(pasta_ergopc, banco)
    return dsns_locais(banco)


def dsns_locais(banco):
    """Caminho sem servidor: tenta pelo servidor Firebird da própria máquina e, se não der, direto."""
    return [banco] if re.match(r'[^:\\/]{2,}:', banco) else ['localhost:' + banco, banco]


def _existentes(candidatos):
    return [c for c in candidatos if c and os.path.isfile(c)]


def _program_files(*resto):
    achados = []
    for var in ('ProgramFiles(x86)', 'ProgramFiles'):
        if os.environ.get(var):
            achados += glob.glob(ntpath.join(os.environ[var], *resto))
    return achados


def achar_ergopc(ini):
    achados = _existentes([ini.get('ergopc.exe')] + _program_files('Micromed', 'ErgoPC', 'ErgoPC.exe'))
    return achados[0] if achados else None


def achar_fbclient(ini, exe=None):
    """fbclient.dll: o do ini, o que fica ao lado do ErgoPC.exe, o do Firebird instalado. None deixa o fdb procurar."""
    cand = [ini.get('ergopc.fbclient'), exe and ntpath.join(ntpath.dirname(exe), 'fbclient.dll')]
    if sys.platform == 'win32':
        import winreg
        for vista in (0, winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Firebird Project\Firebird Server\Instances',
                                    0, winreg.KEY_READ | vista) as k:
                    cand.append(ntpath.join(winreg.QueryValueEx(k, 'DefaultInstance')[0], 'bin', 'fbclient.dll'))
            except OSError:
                pass
    achados = _existentes(cand + _program_files('Firebird', '*', 'bin', 'fbclient.dll'))
    return achados[0] if achados else None


def achar_banco(ini, exe=None):
    if ini.get('ergopc.banco'):
        return dsns_locais(ini['ergopc.banco'])
    dbc = ntpath.join(os.environ.get('PUBLIC', ''), 'Micromed', 'ErgoPC', 'DBC.INI')
    if not os.path.isfile(dbc):
        return []
    return dsns_do_dbc(ler_arquivo(dbc), ntpath.dirname(exe) if exe else '')


def formulas_vo2(texto):
    """WinEPC.ini do ErgoPC -> (fórmula do Bruce, fórmula dos outros protocolos) escolhidas em Configurar VO2.

    Assim o VO2 e o MET do exame feito aqui saem pela mesma fórmula que o ErgoPC deste PC usa. Sem a chave, a de fábrica.
    NUNCA CONFERIDO com um WinEPC.ini de verdade: seção e chaves vêm do carregador de configuração do ErgoPC.exe.
    """
    d = ler_ini(texto)

    def opcao(chave, maior):
        v = d.get('protocolo.' + chave, '').strip()
        return int(v) if v.isdigit() and int(v) <= maior else 0
    return opcao('formulavo2bruce', 3), opcao('formulavo2outros', 2)


def configurar(ini):
    """Junta o que o ergocdb.ini (opcional) diz com o que foi encontrado no computador."""
    exe = achar_ergopc(ini)
    winepc = ntpath.join(os.environ.get('PUBLIC', ''), 'Micromed', 'ErgoPC', 'WinEPC.ini')
    return {
        'vo2': formulas_vo2(ler_arquivo(winepc)) if os.path.isfile(winepc) else (0, 0),
        'exe': exe,
        'dsns': achar_banco(ini, exe),
        'usuario': ini.get('ergopc.usuario') or 'SYSDBA',  # usuário e senha padrão do Firebird, os que o ErgoPC usa
        'senha': ini.get('ergopc.senha') or 'masterkey',
        'fbclient': achar_fbclient(ini, exe),
        'pacs': ini.get('sistemas.pacs') or PACS,
        'esteira': ini.get('aparelhos.esteira') or '',  # porta serial da esteira; vazio: o exame roda sem comandar esteira
        'exames': ini.get('aparelhos.exames') or '',    # pasta dos exames feitos aqui; vazio: "exames" ao lado do programa
        'porta': int(ini.get('servidor.porta') or PORTA),
        'abrir': (ini.get('servidor.abrir_navegador') or 'sim').lower() in ('sim', 's', '1'),
    }


def abrir_ergopc(exe):
    """Abre o ErgoPC se ele ainda não estiver aberto. Só no Windows."""
    if not exe or sys.platform != 'win32':
        return
    lista = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ' + ntpath.basename(exe), '/NH'],
                           capture_output=True, text=True, errors='replace').stdout
    if ntpath.basename(exe).lower() not in lista.lower():
        subprocess.Popen([exe], cwd=ntpath.dirname(exe))
