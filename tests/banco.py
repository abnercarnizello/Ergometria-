"""Cria o banco de teste (tests/banco_sintetico.sql) num arquivo Firebird local. Só dados inventados."""
from pathlib import Path

import fdb


def criar(banco):
    con = fdb.create_database(dsn=banco, user='SYSDBA', password='masterkey')
    for comando in (Path(__file__).resolve().parent / 'banco_sintetico.sql').read_text(encoding='utf-8').split(';'):
        comando = '\n'.join(l for l in comando.splitlines() if not l.startswith('--')).strip()
        if comando.upper() == 'COMMIT':
            con.commit()
        elif comando:
            con.cursor().execute(comando)
    # textos com acento gravados em bytes cp1252, como o ErgoPC grava (conexão sem charset)
    con.cursor().execute('update pacientes set nome = ? where numero = 2', ('PACIENTE AÇÃO DOIS'.encode('cp1252'),))
    con.cursor().execute('update ergometrias set assintomatico = ?, precordialgia = ?, infarto = ?, indicacaoclinica = ? where numeroexame = 101',
                         [x.encode('cp1252') for x in ('Não', 'Atípica', 'Não', 'Dor torácica a esclarecer')])
    con.commit()
    con.close()
