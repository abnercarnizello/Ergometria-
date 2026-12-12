// Integração ErgoPC: injetado pelo servidor local (ergocdb) no Gerador de laudos.
(function () {
  'use strict';
  let atual = null;
  const num = v => v === null || v === undefined || v === '' ? '—' : String(v).replace('.', ',');
  const dec = (v, d) => v === null || v === undefined ? '—' : Number(v).toFixed(d).replace('.', ',');
  const api = async (url, opt) => {
    const r = await fetch(url, opt);
    const j = await r.json();
    if (!r.ok) throw Error(j.erro || r.statusText);
    return j;
  };

  const bar = document.createElement('div');
  bar.className = 'chooser';
  bar.innerHTML = '<label for="ergo-exame">Exame no ErgoPC</label>' +
    '<div class="model-row" style="display:flex;gap:8px"><select id="ergo-exame" style="flex:1"><option value="">Carregando…</option></select>' +
    '<button id="ergo-reload" title="Atualizar lista">↻</button></div>' +
    '<div id="ergo-resumo" style="margin-top:10px;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:#fff;font-size:13px;line-height:1.45;white-space:pre-line" hidden></div>';
  const panel = document.querySelector('.form-panel');
  panel.insertBefore(bar, panel.firstChild);

  async function listar() {
    const sel = $('ergo-exame');
    try {
      const xs = await api('/api/exames?dias=30');
      sel.innerHTML = '<option value="">Selecione (' + xs.length + ' nos últimos 30 dias)</option>' + xs.map(x =>
        '<option value="' + x.numeroexame + '">' + esc(x.data.split('-').reverse().join('/') + ' ' + (x.hora || '').slice(0, 5) +
        ' · nº ' + x.numeroexame + ' · ' + (x.nome || '?') + (x.tem_laudo ? ' · com laudo' : '')) + '</option>').join('');
    } catch (e) {
      sel.innerHTML = '<option value="">ErgoPC indisponível: ' + esc(e.message) + '</option>';
    }
  }

  function resumo(x) {
    const pa = x.pressao || [];
    const tab = pa.map(p => (p.estagionome || ('fase ' + p.fase)) + ' ' + (p.tempo || '').slice(3, 8) +
      ': PA ' + num(p.pas) + '/' + num(p.pad) + ' · FC ' + num(p.fc)).join('\n');
    return 'Nº ' + x.numeroexame + ' · ' + (x.nome || '') + ' · ' + num(x.idade) + ' anos · ' + (x.sexo || '') +
      '\nProtocolo ' + (x.protocolo || '—') + ' · duração ' + (x.duracaodaprova || '—').slice(0, 8) +
      '\nFC ' + num(x.fcpreesf) + ' → ' + num(x.fcmaxaval) + ' bpm (' + num(x.fc_percent) + '% da prevista ' + num(x.fcmaxprev) + ')' +
      '\nPA ' + num(x.pspreesf) + '/' + num(x.pdpreesf) + ' → ' + num(x.psmax) + '/' + num(x.pdmax) + ' mmHg · DP máx ' + num(x.dpmaxaval) +
      '\nMETs ' + dec(x.metmaxaval, 1) + ' · VO2 ' + dec(x.vo2max, 1) + ' · Duke ' + num(x.escoreduke) +
      (x.respostapas ? '\nPAS: ' + x.respostapas : '') + (x.respostapad ? '\nPAD: ' + x.respostapad : '') +
      (tab ? '\n\n' + tab : '');
  }

  async function carregar() {
    const n = $('ergo-exame').value, box = $('ergo-resumo');
    atual = null; box.hidden = true;
    if (!n) return;
    try {
      const x = await api('/api/exame/' + n);
      atual = x;
      state.patient = x.nome || ''; $('patient').value = state.patient;
      state.date = x.data || ''; $('exam-date').value = state.date;
      if (x.fc_percent) state.percent = String(x.fc_percent);
      renderForm(); update();
      box.textContent = resumo(x); box.hidden = false;
      notify('Exame ' + n + ' carregado do ErgoPC.');
    } catch (e) { notify('Erro ao ler o ErgoPC: ' + e.message); }
  }

  async function gravar() {
    if (!atual) { notify('Selecione o exame do ErgoPC antes de gravar.'); return; }
    if (!canExport()) return;
    const n = atual.numeroexame;
    if (!confirm('Gravar o laudo no exame nº ' + n + ' (' + (atual.nome || '') + ') do ErgoPC?\n' +
      'Se já houver laudo nesse exame, ele será substituído. Mantenha o exame FECHADO no ErgoPC.')) return;
    try {
      await api('/api/exame/' + n + '/laudo', { method: 'POST', headers: { 'Content-Type': 'text/plain; charset=utf-8' }, body: reportRTF() });
      dirty = false;
      notify('Laudo gravado no ErgoPC (exame ' + n + '). Abra o exame no ErgoPC e imprima.');
      listar();
    } catch (e) { notify('Falha ao gravar: ' + e.message); }
  }

  const old = $('micromed'), btn = old.cloneNode(true);
  btn.textContent = 'Gravar no ErgoPC';
  btn.title = 'Ctrl+Shift+Enter · grava o laudo direto no exame selecionado';
  old.replaceWith(btn);
  btn.addEventListener('click', gravar);
  sendMicromed = gravar; // atalho Ctrl+Shift+Enter
  $('ergo-exame').addEventListener('change', carregar);
  $('ergo-reload').addEventListener('click', listar);
  listar();
})();
