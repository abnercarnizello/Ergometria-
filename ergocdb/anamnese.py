"""A anamnese do exame, com os campos e os rótulos da tela de anamnese do ErgoPC 13. Sem banco: serve aos dois lados."""

# Anamnese do ErgoPC (formulário TpFrmAnamnese): coluna -> rótulo. As colunas são de ERGOMETRIAS.
ANTECEDENTES = (('assintomatico', 'Assintomático'), ('precordialgia', 'Precordialgia'), ('infarto', 'Infarto'),
                ('revascularizacao', 'Revascularização'), ('valvopatia', 'Valvopatia'), ('cinecoronariografia', 'Cinecoronariografia'))
RISCOS = (('diabetes', 'Diabete'), ('hipertensao', 'Hipertensão'), ('dislipdemia', 'Dislipidemia'), ('tabagismo', 'Tabagismo'),
          ('obesidade', 'Obesidade'), ('estresse', 'Estresse'))
TEXTOS = ('indicacaoclinica', 'avaliacaoinicial', 'medicamentos', 'fatoresfamiliares')
DA_ERGOMETRIA = ('estatura', 'condicionamento') + TEXTOS + tuple(c for c, _ in ANTECEDENTES + RISCOS)


def linhas_anamnese(a, peso=0):
    """A anamnese como pares (rótulo, texto), só com o que foi preenchido. `a`: colunas do ErgoPC em minúsculas."""
    def t(c):
        return str(a.get(c) or '').strip()

    def grupo(campos):
        return ' · '.join('%s: %s' % (rot, t(c)) for c, rot in campos if t(c))
    try:
        cm = float(a.get('estatura') or 0)
    except (TypeError, ValueError):
        cm = 0
    corpo = ('%g cm' % cm) if cm > 0 else ''
    if cm > 0 and peso and float(peso) > 0:
        corpo += ' · IMC ' + ('%.1f' % (float(peso) / (cm / 100) ** 2)).replace('.', ',')
    quem = ' · '.join(x for x in (t('responsavel'), t('crm') and 'CRM ' + t('crm')) if x)
    pares = (('Indicação clínica', t('indicacaoclinica')), ('Avaliação clínica inicial', t('avaliacaoinicial')),
             ('Medicamentos em uso', t('medicamentos')), ('Antecedentes', grupo(ANTECEDENTES)),
             ('Fatores de risco', grupo(RISCOS)), ('Risco familiar', t('fatoresfamiliares')),
             ('Estatura', corpo), ('Condicionamento', t('condicionamento')), ('Prontuário', t('registroclinico')),
             ('Convênio', t('convenio')), ('Solicitante', t('solicitante')), ('Responsável', quem))
    return [[k, v] for k, v in pares if v]
