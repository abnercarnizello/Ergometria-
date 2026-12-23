"""O exame inteiro contra aparelhos de mentira e relógio de mentira: calibração, FC, estágios, esteira, registros, pressão.
Confere a lógica do programa. Não prova nada sobre a esteira, o aparelho de ECG ou as medidas num traçado de verdade.

Uso: python tests/teste_exame.py   (não precisa de banco, porta serial nem Windows)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ergocdb import esteira, exame, local, simulado  # noqa: E402


class Tempo:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


class KT(esteira.EsteiraKT):
    def ligar(self):  # sem a thread: o teste dá os tiques
        self.porta.write(esteira.PARAR)


def novo(protocolo='Bruce', **paciente):
    tempo, porta = Tempo(), simulado.PortaSimulada()
    ex = exame.Exame(None, KT(porta), dict({'nome': 'Teste', 'idade': 50, 'sexo': 'M'}, **paciente), protocolo,
                     simulado=True, relogio=tempo, espera=tempo.dormir)
    ex.ap = simulado.EcgSimulado(ex.fc_simulada, tempo)
    ex._preparar()
    return ex, tempo, porta


def andar(ex, tempo, segundos, olhando=True):
    for _ in range(int(segundos * 10)):
        tempo.dormir(0.1)
        ex._volta()
        if ex.kt:
            ex.kt.tique()
        if olhando:
            ex.estado(ex.n_tela)


# 1. Repouso: calibra, mede a FC do traçado de mentira, a esteira fica parada
ex, tempo, porta = novo()
assert ex.fase == 'repouso' and not ex.aviso and ex.leitor.calib['II'][0] == simulado.BASE
andar(ex, tempo, 25)
assert 66 <= ex.med.fc <= 74, ex.med.fc
assert porta.kmh == 0 and porta.paradas == 1
e = ex.estado()
assert e['fase'] == 'repouso' and len(e['ecg']['V5']) == 300 * 8 and e['fc_prev'] == 170 and e['media']['II']
assert ex.estado(e['n'], e['v_media']).get('media') is None and not ex.estado(e['n'])['ecg']['II']
ex.pressao(120, 80)
for ruim in ((300, 400), (80, 90), (500, 80)):
    try:
        ex.pressao(*ruim)
        raise AssertionError(ruim)
    except ValueError:
        pass

# 2. Esforço: Bruce estágio 1 = 1,7 mph e 10 %; a esteira sobe pela rampa; registro e troca aos 3 min
ex.esforco()
assert ex.registros[0]['motivo'] == 'repouso' and ex.fc_pre == ex.med.fc
andar(ex, tempo, 10)
assert (round(porta.kmh, 1), porta.pct) == (2.7, 10), (porta.kmh, porta.pct)
andar(ex, tempo, 135)
assert ex.estado()['pedir_pa'] and ex.estagio == 0
ex.pressao(150, 80)
assert not ex.estado()['pedir_pa']
andar(ex, tempo, 40)
assert ex.estagio == 1 and ex.registros[-1]['motivo'] == 'fim do estágio' and ex.registros[-1]['estagio'] == 'Estágio 1'
assert (round(porta.kmh, 1), porta.pct) == (4.0, 12), (porta.kmh, porta.pct)
assert ex.med.fc > 95 and ex.fc_max >= ex.med.fc - 2 and ex.pressoes[-1]['dp'] == 150 * ex.pressoes[-1]['fc']
# injeção do radiofármaco: guarda o momento e a FC, faz um registro; marcar de novo substitui
assert ex.estado()['injecao'] is None and ex.resumo()['fc_injecao'] == 0
ex.marcar_injecao()
assert ex.injecao == {'t': ex._t(), 'estagio': 'Estágio 2', 'fc': ex.med.fc} and ex.registros[-1]['motivo'] == 'injeção'
assert ex.estado()['injecao']['fc'] == ex.resumo()['fc_injecao'] == ex.med.fc > 95
assert ex.estado()['formula'] == 'Bruce, pelo tempo de esforço'

# 3. A tela parou de consultar: a carga não sobe; quando volta, o protocolo segue de onde estava
antes = ex.t_prot
andar(ex, tempo, 20, olhando=False)
assert ex.congelado and antes + 4 < ex.t_prot < antes + 7
ex.estado()
andar(ex, tempo, 2)
assert not ex.congelado

# 4. Próximo estágio na mão, recuperação com registro de pico, registros aos 60 s e depois a cada 2 min
ex.proximo()
andar(ex, tempo, 1)
assert ex.estagio == 2 and ex.registros[-1]['estagio'] == 'Estágio 2'
ex.recuperacao()
assert ex.fase == 'recuperacao' and ex.registros[-1]['motivo'] == 'pico' and 200 < ex.duracao < 260
andar(ex, tempo, 30)
assert (porta.kmh, porta.pct) == (3.0, 0)
ex.velocidade(2)
andar(ex, tempo, 215)
assert porta.kmh == 2.0 and [r['t'] for r in ex.registros if r['motivo'] == 'recuperação'] == [60, 120, 240]
ex.pressao(140, 80)
try:
    ex.marcar_injecao()
    raise AssertionError('injeção fora do esforço')
except ValueError:
    pass
ex.encerrar()
assert ex.fase == 'fim' and porta.paradas == 2 and ex.kt is None and not ex.erro
r = ex.resumo()
assert r['duracaodaprova'].startswith('00:0') and r['psmax'] == 150 and r['pspreesf'] == 120 and r['fcmaxprev'] == 170
assert r['fcmaxaval'] == ex.fc_max > r['fcpreesf'] and r['metmaxaval'] > 2 and len(r['pressao']) == 3
assert r['pressao'][1]['estagionome'] == 'Estágio 1' and r['local'] and r['numeroexame'] == 0

# 5. Fim do último estágio leva à recuperação sozinho; parar a esteira no esforço manda AA na hora e também leva
ex, tempo, porta = novo('Stanford Modificado')
andar(ex, tempo, 12)
ex.esforco()
for _ in range(5):
    ex.proximo()
    andar(ex, tempo, 1)
assert ex.fase == 'recuperacao' and len([r for r in ex.registros if r['motivo'] == 'fim do estágio']) == 5
ex.encerrar()

ex, tempo, porta = novo()
andar(ex, tempo, 12)
ex.esforco()
andar(ex, tempo, 10)
ex.parar_esteira()
assert porta.paradas == 2 and porta.kmh == 0 and ex.fase == 'recuperacao' and ex.registros[-1]['motivo'] == 'parada'
andar(ex, tempo, 5)
assert porta.kmh == 0 and ex.estado()['esteira_parada']
ex.encerrar()
assert porta.paradas == 2

# 6. VO2 pelas fórmulas padrão do ErgoPC
assert abs(exame.vo2('Bruce', 9, 0, 0, 'M', '') - 34.21) < 0.01 and abs(exame.vo2('Bruce', 9, 0, 0, 'F', '') - 31.3) < 0.01
assert abs(exame.vo2('Bruce', 9, 0, 0, 'M', 'Cardiopata') - 30.45) < 0.01
assert abs(exame.vo2('Ellestad', 0, 6.0, 10) - (0.1 + 0.073) * 100 * 1.8) < 0.01
assert all(e[i][0] < e[i + 1][0] for e in exame.PROTOCOLOS.values() for i in range(len(e) - 1))
# as outras opções de Configurar VO2 do ErgoPC: ACSM caminhada dá 4,6 MET no estágio 1 do Bruce e 7,0 no 2, sem crescer no estágio
assert abs(exame.vo2('Bruce', 1, 2.7, 10, formulas=(3, 0)) / 3.5 - 4.6) < 0.05
assert exame.vo2('Bruce', 1, 2.7, 10, formulas=(3, 0)) == exame.vo2('Bruce', 2.9, 2.7, 10, formulas=(3, 0))
assert abs(exame.vo2('Bruce', 4, 4.0, 12, formulas=(3, 0)) / 3.5 - 7.0) < 0.05 and abs(exame.vo2('Bruce', 9, 0, 0, formulas=(1, 0)) - 29.083) < 0.01
assert abs(exame.vo2('Bruce', 4, 4.0, 12, formulas=(2, 0)) - (0.2 * 66.667 + 0.9 * 66.667 * 0.12 + 3.5)) < 0.01
assert abs(exame.vo2('Ellestad', 0, 6.0, 10, formulas=(0, 2)) - (0.1 * 100 + 1.8 * 100 * 0.1 + 3.5)) < 0.01
# a opção vem do WinEPC.ini do ErgoPC; valor fora das opções ou arquivo sem a chave: a de fábrica
assert local.formulas_vo2('[Protocolo]\r\nFormulaVO2Bruce=3\r\nFormulaVO2Outros=1\r\n') == (3, 1)
assert local.formulas_vo2('[Protocolo]\nFormulaVO2Bruce=7\nFormulaVO2Outros=x\n') == (0, 0) == local.formulas_vo2('')
ex, tempo, porta = novo()
ex.formulas = (3, 0)
andar(ex, tempo, 12)
ex.esforco()
andar(ex, tempo, 30)
assert abs(ex.met() - 4.6) < 0.05 and ex.estado()['formula'] == 'ACSM caminhada'
ex.encerrar()

# 7. Anamnese: o servidor só aceita as opções da tela do ErgoPC e ela sai no resumo do exame feito aqui
from ergocdb import server  # noqa: E402
p = server._paciente({'nome': ' Teste ', 'idade': '50', 'peso': '80', 'estatura': '170', 'sexo': 'M', 'condicionamento': 'Atleta',
                      'prontuario': 'P-1', 'nascimento': '1976-01-02', 'numero': '7',
                      'anamnese': {'indicacaoclinica': ' Dor  torácica ', 'precordialgia': 'Típica', 'diabetes': 'talvez',
                                   'tabagismo': 'Ex-Tabagista', 'crm': '12345', 'responsavel': 'Médico', 'fora': 'x',
                                   'medicamentos': 'm' * 500}})
assert p['anamnese'] == {'indicacaoclinica': 'Dor torácica', 'precordialgia': 'Típica', 'tabagismo': 'Ex-Tabagista', 'crm': '12345',
                         'responsavel': 'Médico', 'medicamentos': 'm' * 160}, p
assert (p['nome'], p['estatura'], p['condicionamento'], p['prontuario'], p['nascimento'], p['numero']) == ('Teste', 170, 'Atleta', 'P-1', '1976-01-02', 7)
assert server._paciente({'idade': 50, 'condicionamento': 'Outro', 'nascimento': '02/01/1976', 'anamnese': 'x'})['anamnese'] == {}
for ruim in ({'idade': 50, 'estatura': 300}, {'idade': 130}):
    try:
        server._paciente(ruim)
        raise AssertionError('deveria recusar %r' % ruim)
    except ValueError:
        pass
ex, tempo, porta = novo(**{k: v for k, v in p.items() if k not in ('nome', 'idade', 'sexo')})
andar(ex, tempo, 12)
ex.encerrar()
assert ex.resumo()['anamnese'] == [
    ['Indicação clínica', 'Dor torácica'], ['Medicamentos em uso', 'm' * 160], ['Antecedentes', 'Precordialgia: Típica'],
    ['Fatores de risco', 'Tabagismo: Ex-Tabagista'], ['Estatura', '170 cm · IMC 27,7'], ['Condicionamento', 'Atleta'],
    ['Prontuário', 'P-1'], ['Responsável', 'Médico · CRM 12345']], ex.resumo()['anamnese']

print('ok: calibração e FC no ECG simulado, estágios e carga na esteira, registros automáticos, pressão, tela ausente, '
      'parada, recuperação, resumo do exame e anamnese')
