// Testa as funções puras do gerador contra uma saída real do isql (banco sintético em banco_sintetico.sql).
// Rodar: node tests/teste.mjs
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const dir = new URL('.', import.meta.url);
const html = readFileSync(new URL('../gerador.html', dir), 'utf8');
const src = html.split('/*ergopc-puro*/')[1].split('/*fim-ergopc-puro*/')[0];
const {parseIsql, examPercent, examLabel, examFacts} = new Function(src + ';return {parseIsql,examPercent,examLabel,examFacts}')();

const exams = parseIsql(readFileSync(new URL('exames.isql.txt', dir), 'utf8'));
assert.equal(exams.length, 3);
assert.deepEqual(exams.map(e => e.NUMEROEXAME), ['103', '102', '101']); // mais recente primeiro
const [semMedidas, dois, um] = exams;

assert.equal(um.NOME, 'PACIENTE TESTE UM');
assert.equal(examPercent(um), '92');            // 141 de 154
assert.equal(examPercent(dois), '102');         // 172 de 169
assert.equal(examLabel(um), '11/12 09:41 · PACIENTE TESTE UM');
assert.deepEqual(Object.fromEntries(examFacts(um)), {
  'FC máx.': '141 de 154 bpm previstos (92%)', 'FC pré-esforço': '68 bpm',
  'PA pré-esforço': '130/80 mmHg', 'PA máx.': '190/85 mmHg',
  'Duração da prova': '09:12', 'Protocolo': 'Bruce', 'MET máx.': '10,1', 'VO2 máx.': '35,4 ml/kg.min',
});

// exame sem linha em ERGOMETRIAS: nada de <null> vazando, nenhum percentual inventado
assert.equal(semMedidas.FCMAXAVAL, undefined);
assert.equal(examPercent(semMedidas), '');
assert.deepEqual(examFacts(semMedidas), []);

// entradas ruins
assert.deepEqual(parseIsql(''), []);
assert.deepEqual(parseIsql('Statement failed, SQLSTATE = 08001\nI/O error'), []);
assert.equal(examPercent({FCMAXAVAL: '150', FCMAXPREV: '0'}), '');
assert.equal(parseIsql('NUMEROEXAME   7\r\nNOME          A B\r\n\r\nNUMEROEXAME   8\r\n').length, 2); // CRLF do Windows
console.log('ok: ' + exams.length + ' exames lidos, funções do gerador conferidas');
