"""Teste de bancada da esteira e do ECG, sem paciente: é o que diz se o que foi lido do ErgoPC vale no aparelho.

  ErgoCDB bancada esteira COM3           comanda a esteira pelo teclado
  ErgoCDB bancada ecg 10 captura.csv     calibra o ECG, captura 10 s e grava as amostras (200 por mV) e a versão filtrada
"""
import csv
import ntpath
import statistics
import sys

from . import ecg, esteira, local


def testar_esteira(nome_porta, entrada=input, porta=None):
    if entrada('ESTEIRA SEM NINGUÉM EM CIMA. Nunca testado numa esteira de verdade. Digite SIM para continuar: ').strip().upper() != 'SIM':
        return
    porta = porta or esteira.abrir_porta(nome_porta)
    try:
        with esteira.EsteiraKT(porta) as kt:
            print('v 3.5 = velocidade em km/h | i 4 = inclinação em % | p = parar | s = sair. A velocidade sobe aos poucos.')
            while True:
                partes = entrada('> ').replace(',', '.').split()
                if kt.erro:
                    raise kt.erro
                if not partes:
                    continue
                if partes[0] == 's':
                    break
                if partes[0] == 'p':
                    kt.velocidade(0)
                    kt.inclinacao(0)
                elif partes[0] in ('v', 'i') and len(partes) == 2:
                    try:
                        valor = float(partes[1])
                    except ValueError:
                        print('Número inválido.')
                        continue
                    print('indo para %.1f %s' % ((kt.velocidade(valor), 'km/h') if partes[0] == 'v' else (kt.inclinacao(valor), '%')))
                else:
                    print('Não entendi.')
    finally:
        porta.close()
    print('Parada enviada e porta fechada.')


def gravar(arquivo, colunas, linhas):
    with open(arquivo, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(colunas)
        w.writerows(linhas)


def testar_ecg(segundos=10.0, saida='ecg_bancada.csv', aparelho=None):
    exe = local.achar_ergopc({})
    aparelho = aparelho or ecg.AparelhoUSB(pasta_ergopc=ntpath.dirname(exe) if exe else '')
    aparelho.abrir()
    try:
        try:
            calib = ecg.calibrar(aparelho)
        except OSError as e:
            calib = None
            print('Calibração não passou: %s A captura segue crua.' % e)
        quadros, descartados = ecg.capturar(aparelho, segundos, calib=calib)
    finally:
        aparelho.fechar()
    print('%d quadros em %.0f s (esperado perto de %d por segundo); %d bytes fora de quadro.'
          % (len(quadros), segundos, ecg.HZ, descartados))
    if not quadros:
        print('Nenhum quadro: o aparelho não respondeu ao comando ou o formato não é o que foi lido do ErgoPC.')
        return
    colunas = list(ecg.DERIVACOES) + ['aux']
    gravar(saida, colunas, [[q.get(c, '') for c in colunas] for q in quadros])
    if calib:
        print('Calibrado. Ganho por canal (1,0 = nominal):', ', '.join('%s %.3f' % (c, g / ecg.UM) for c, (_, g) in calib.items()))
        if all(c in q for q in quadros for c in colunas):  # os filtros precisam do traçado sem buracos
            filtrado, saida_f = [ecg.filtro_rede(ecg.filtro_muscular([q[c] for q in quadros])) for c in colunas], saida[:-4] + '_filtrado.csv'
            gravar(saida_f, colunas, zip(*filtrado))
            print('Com o filtro muscular e o de rede (60 Hz) do ErgoPC em', saida_f, '(atrasa 0,4 s; o primeiro segundo ainda assenta).')
    print('derivação: média, mínimo, máximo (%s)' % ('200 unidades = 1 mV' if calib else 'unidades cruas do conversor'))
    for c in colunas:
        v = [q[c] for q in quadros if c in q]
        if v:
            print('%4s: %7.1f %6d %6d' % (c, statistics.fmean(v), min(v), max(v)))
    print('Amostras em', saida, '(sem nome de paciente; ainda assim é traçado de alguém se houver alguém ligado).')


def main(args):
    try:
        if len(args) == 2 and args[0] == 'esteira':
            testar_esteira(args[1])
        elif args and args[0] == 'ecg':
            testar_ecg(float(args[1]) if len(args) > 1 else 10.0, *args[2:3])
        else:
            sys.exit(__doc__)
    except ValueError:
        sys.exit(__doc__)
    except KeyboardInterrupt:
        sys.exit('Interrompido.')
    except OSError as e:  # porta que não abre, DLL ou aparelho ausente, cabo solto
        sys.exit('Não deu: %s' % e)
