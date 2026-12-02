/* Renderização do painel a partir de data/briefing.json. */
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (v, c = 2, sinal = false) => v == null || isNaN(v) ? '—' :
  (sinal && v > 0 ? '+' : '') + Number(v).toLocaleString('pt-BR', { minimumFractionDigits: c, maximumFractionDigits: c });
const pts = v => fmt(v, 1);
const hhmm = iso => iso ? iso.slice(11, 16) : '—';
const SINAL = { dxy: 1, brl: 1, mxn: 1, zar: 1, clp: 1, cnh: 1, eur: -1, jpy: 1, tnx: 1, es: -1, vix: 1, brent: -1, cobre: -1 };
const ROTULO_DIR = { alta: 'Alta', baixa: 'Baixa', neutro: 'Neutro' };
let D = null;

function agoraBRT() {
  const p = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }).formatToParts(new Date());
  const o = Object.fromEntries(p.map(x => [x.type, x.value]));
  return { data: `${o.year}-${o.month}-${o.day}`, h: +o.hour % 24, m: +o.minute, s: +o.second, iso: `${o.year}-${o.month}-${o.day}T${o.hour % 24 < 10 ? '0' + (+o.hour % 24) : o.hour}:${o.minute}` };
}
const dur = seg => { seg = Math.max(0, Math.round(seg)); const h = Math.floor(seg / 3600), m = Math.floor(seg % 3600 / 60), s = seg % 60; return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s).padStart(2, '0'); };

async function carrega(primeira) {
  try {
    const r = await fetch('data/briefing.json?t=' + Date.now(), { cache: 'no-store' });
    const novo = await r.json();
    const mudou = !D || novo.atualizado !== D.atualizado;
    D = novo;
    if (mudou) { render(); if (!primeira) document.querySelectorAll('.painel').forEach(p => { p.classList.remove('flash'); void p.offsetWidth; p.classList.add('flash'); }); }
  } catch (e) { $('statusPregao').textContent = 'sem conexão com os dados'; $('pontoStatus').className = 'ponto off'; }
}

function render() {
  topo(); diagnostico(); wdo(); exterior(); fatores(); agenda(); noticias(); placar(); rodape();
  window.dispatchEvent(new CustomEvent('dados', { detail: D }));
}

function topo() {
  const n = D.narrativa || {};
  $('chipCerebro').innerHTML = 'cérebro <b>' + esc(n.cerebro === 'regras' ? 'regras' : (n.cerebro || '—')) + '</b>';
  $('atualizado').textContent = hhmm(D.atualizado);
  $('dataExtenso').textContent = D.pregao_extenso ? (D.vespera ? 'véspera do pregão de ' : 'pregão de ') + D.pregao_extenso : (D.data_extenso || '');
}

function statusPregao() {
  const t = agoraBRT(), min = t.h * 60 + t.m, seg = min * 60 + t.s;
  const relogio = String(t.h).padStart(2, '0') + ':' + String(t.m).padStart(2, '0') + ':' + String(t.s).padStart(2, '0');
  $('relogio').textContent = relogio;
  if (!D) return;
  let txt, cls = 'ponto';
  const alvo = D.pregao || D.data;
  const abre = new Date(alvo + 'T09:00:00-03:00').getTime(), falta = (abre - Date.now()) / 1000;
  const hojeTemPregao = alvo === t.data;
  if (hojeTemPregao && min >= 9 * 60 && min < 18 * 60) { txt = 'pregão aberto · fecha em <b>' + dur(18 * 3600 - seg) + '</b>'; }
  else if (falta > 0) {
    const quando = hojeTemPregao ? 'pré-abertura' : (min >= 18 * 60 && alvo > t.data ? 'pregão encerrado' : 'sem pregão hoje');
    txt = quando + ' · próximo abre em <b>' + dur(falta) + '</b>'; cls = hojeTemPregao ? 'ponto amarelo' : 'ponto off';
  } else { txt = 'pregão encerrado'; cls = 'ponto off'; }
  $('statusPregao').innerHTML = txt; $('pontoStatus').className = cls;
  // contagem do próximo evento
  const prox = document.querySelector('.agenda li.proximo');
  if (prox) {
    const q = prox.dataset.quando, alvo = new Date(q).getTime(), falta = (alvo - Date.now()) / 1000;
    const c = prox.querySelector('.contagem');
    if (c) c.textContent = falta > 0 ? 'em ' + dur(falta) : 'agora';
    if (falta < -120) agenda();
  }
}

function diagnostico() {
  const n = D.narrativa || {}, v = D.vies || {}, w = D.wdo || {}, a = D.amplitude || {}, c = D.calib || {};
  $('manchete').textContent = n.manchete || '—';
  const dir = v.direcao || 'neutro';
  $('selo').className = 'selo ' + dir;
  $('selo').innerHTML = `Viés ${ROTULO_DIR[dir]}${v.forca && v.forca !== 'neutro' ? ' ' + v.forca : ''} · ${v.score > 0 ? '+' : ''}${v.score ?? '—'} · confiança ${esc(v.confianca || '—')}`;
  const kp = [];
  if (w.pre_abertura !== false && w.abertura_estimada) kp.push(['Abertura estimada', pts(w.abertura_estimada), `gap ${fmt(v.gap_estimado_pct, 2, true)}% · acerto ${c.acerto_gap != null ? Math.round(c.acerto_gap * 100) + '%' : '—'}` + (w.abertura_offshore ? ` · offshore ${pts(w.abertura_offshore)}` : '')]);
  else if (w.ultimo) kp.push(['WDO agora', pts(w.ultimo), `${fmt(w.ultimo - (w.ajuste_anterior || w.ultimo), 1, true)} pts vs ajuste`]);
  const dataSess = w.sessao_anterior ? w.sessao_anterior.split('-').reverse().slice(0, 2).join('/') : '';
  if (!w.ajuste_ontem && w.ajuste_status === 'pendente') kp.push([w.fechado_hoje ? 'Ajuste de hoje' : 'Ajuste anterior', 'pendente', 'B3 mostra na abertura · anterior ' + pts(w.ajuste_usado_hoje || w.ajuste_anterior)]);
  else kp.push([w.fechado_hoje ? 'Ajuste de hoje' : 'Ajuste anterior', pts(w.ajuste_ontem ?? w.ajuste_anterior), (w.ajuste_status === 'oficial' || !w.ajuste_status ? 'B3' : 'B3 · ' + w.ajuste_status) + (dataSess ? ' · ' + dataSess : '')]);
  kp.push([w.fechado_hoje ? 'Fechamento de hoje' : 'Fechamento anterior', pts(w.fechamento_ontem), w.fechado_hoje ? 'máx ' + pts(w.maxima_ontem) + ' · mín ' + pts(w.minima_ontem) : dataSess]);
  kp.push(['Amplitude típica', a.pts ? fmt(a.pts, 0) + ' pts' : '—', a.fonte ? `${a.n} pregões · ${a.fonte}` : '']);
  $('kpis').innerHTML = kp.map(([l, b, s]) => `<div class="kpi"><label>${l}</label><b class="num">${b}</b><span>${esc(s)}</span></div>`).join('');
  $('leituraGlobal').textContent = n.leitura_global || '—';
  $('leituraLocal').textContent = n.leitura_local || '—';
  $('cenarios').innerHTML = (n.cenarios || []).map(x => `<div class="cenario"><b>${esc(x.nome)}</b><em>${esc(x.gatilho)}</em><p>${esc(x.descricao)}</p></div>`).join('');
}

function wdo() {
  const w = D.wdo || {};
  $('wdoContrato').textContent = w.contrato || '—';
  $('wdoCarimbo').textContent = w.carimbo ? 'B3 ' + w.carimbo.slice(11, 16) + ' · atraso até 15 min' : '';
  const ref = w.fechado_hoje ? (w.ajuste_usado_hoje || w.ajuste_anterior) : w.ajuste_anterior, ult = w.em_sessao ? w.ultimo : (w.fechamento_ontem || w.ultimo);
  $('wdoPreco').textContent = pts(ult);
  const dv = ult && ref ? ult - ref : null;
  $('wdoVar').innerHTML = dv == null ? '' : `<span class="${dv >= 0 ? 'alta' : 'baixa'}">${fmt(dv, 1, true)} pts (${fmt(dv / ref * 100, 2, true)}%)</span> <span style="color:var(--mudo);font-size:13px">vs ajuste ${pts(ref)}</span>`;
  const hoje = w.em_sessao || w.fechado_hoje;
  const cel = [
    [hoje ? 'Abertura' : 'Abertura ant.', hoje ? w.abertura : w.abertura_ontem], [hoje ? 'Máxima' : 'Máxima ant.', hoje ? w.maxima : w.maxima_ontem],
    [hoje ? 'Mínima' : 'Mínima ant.', hoje ? w.minima : w.minima_ontem], ['Preço médio', w.medio],
    ['Contratos', w.volume ? fmt(w.volume, 0) : null], ['Em aberto', w.contratos_abertos ? fmt(w.contratos_abertos, 0) : null],
  ];
  $('wdoGrade').innerHTML = cel.map(([l, v]) => `<div class="mini"><label>${l}</label><b class="num">${typeof v === 'number' ? pts(v) : (v ?? '—')}</b></div>`).join('');
  G.regua($('regua'), D.niveis || [], w.em_curso ? w.ultimo : null, (D.amplitude || {}).pts);
}

function tile(nome, valor, varTxt, cor, spark, ref, imp, alvo) {
  const d = document.createElement('div'); d.className = 'tile';
  d.innerHTML = `<header><span>${esc(nome)}</span><span class="imp" style="color:${cor}">${imp || ''}</span></header><b class="num">${valor}</b><div class="linha num"><span style="color:${cor}">${varTxt}</span></div><div class="sp"></div>`;
  if (spark) G.spark(d.querySelector('.sp'), spark, cor, ref);
  alvo.appendChild(d);
}

function exterior() {
  const at = D.ativos || {}, alvo = $('tiles'); alvo.innerHTML = '';
  $('refB3').textContent = D.ref_b3 ? 'desde ' + D.ref_b3.slice(8, 10) + '/' + D.ref_b3.slice(5, 7) + ' 18:00' : '';
  for (const k of ['dxy', 'mxn', 'zar', 'clp', 'cnh', 'eur', 'jpy', 'tnx', 'es', 'vix', 'brent', 'cobre']) {
    const a = at[k]; if (!a) continue;
    const yld = a.tipo === 'yld', dv = a.desde_b3;
    const pressao = dv == null ? 0 : Math.sign(dv) * (SINAL[k] || 0);
    const cor = pressao > 0 ? G.COR.alta : pressao < 0 ? G.COR.baixa : G.COR.neutro;
    const casas = a.ultimo < 20 ? 4 : 2;
    tile(a.nome, fmt(a.ultimo, yld ? 3 : casas), dv == null ? '—' : (yld ? fmt(dv, 1, true) + ' bps' : fmt(dv, 2, true) + '%'),
      cor, a.spark, a.na_b3, pressao > 0 ? '↑ dólar' : pressao < 0 ? '↓ dólar' : '', alvo);
  }
  const l = D.local || {}, al = $('tilesLocal'); al.innerHTML = '';
  const brl = at.brl;
  if (brl) tile('Dólar à vista', fmt(brl.ultimo, 4), fmt(brl.var_dia, 2, true) + '% no dia', brl.var_dia >= 0 ? G.COR.alta : G.COR.baixa, brl.spark, brl.na_b3, '', al);
  if (l.ptax) { const dv = l.ptax.anterior ? (l.ptax.venda / l.ptax.anterior - 1) * 100 : null; tile('PTAX ' + l.ptax.data.slice(8, 10) + '/' + l.ptax.data.slice(5, 7), fmt(l.ptax.venda, 4), dv == null ? '' : fmt(dv, 2, true) + '% vs anterior', dv >= 0 ? G.COR.alta : G.COR.baixa, null, null, '', al); }
  if (l.di && (l.di.ultimo || l.di.ajuste_anterior)) { const dv = l.di.ultimo && l.di.ajuste_anterior ? (l.di.ultimo - l.di.ajuste_anterior) * 100 : null; tile('Juro ' + l.di.contrato, fmt(l.di.ultimo || l.di.ajuste_anterior, 3) + '%', dv == null ? 'ajuste anterior' : fmt(dv, 1, true) + ' bps', dv > 0 ? G.COR.alta : G.COR.baixa, null, null, dv > 0 ? '↑ risco' : '', al); }
  if (l.win && (l.win.ultimo || l.win.ajuste_anterior)) { const dv = l.win.ultimo && l.win.ajuste_anterior ? (l.win.ultimo / l.win.ajuste_anterior - 1) * 100 : null; tile('Índice ' + l.win.contrato, fmt(l.win.ultimo || l.win.ajuste_anterior, 0), dv == null ? 'ajuste anterior' : fmt(dv, 2, true) + '%', dv < 0 ? G.COR.alta : G.COR.baixa, null, null, '', al); }
}

function fatores() {
  const v = D.vies || {}, fs = v.fatores || [];
  const mx = Math.max(.3, ...fs.map(f => Math.abs(f.contrib || 0)));
  $('fatores').innerHTML = fs.map(f => {
    const c = f.contrib || 0, w = Math.abs(c) / mx * 50, cor = c > 0 ? G.COR.alta : G.COR.baixa;
    const pos = c >= 0 ? `left:50%;width:${w}%` : `left:${50 - w}%;width:${w}%`;
    return `<div class="fator"><span>${esc(f.nome)} <small style="color:var(--mudo)">${Math.round(f.peso * 100)}%</small></span><div class="trilho"><i style="${pos};background:${cor};box-shadow:0 0 10px ${cor}"></i></div><b class="num" style="color:${cor}">${f.valor == null ? '—' : fmt(f.valor, 2, true) + '%'}</b></div>`;
  }).join('') || '<p class="vazio">Sem dados do exterior.</p>';
  const r = D.regime;
  $('regime').innerHTML = r ? [
    ['Tendência (MM20 × MM50)', `<span class="${r.tendencia === 'alta' ? 'alta' : r.tendencia === 'baixa' ? 'baixa' : 'neutro'}">${r.tendencia}</span>`],
    ['USD/BRL · MM20 · MM50 · MM200', `${fmt(r.ultimo, 4)} · ${fmt(r.mm20, 3)} · ${fmt(r.mm50, 3)} · ${fmt(r.mm200, 3)}`],
    ['Variação em 20 dias', fmt(r.var_20d, 2, true) + '%'],
    ['Volatilidade 20d (anual.)', `${fmt(r.vol20, 1)}% · percentil ${Math.round(r.vol_percentil)}`],
    ['Faixa de 20 dias', `${fmt(r.min20, 4)} – ${fmt(r.max20, 4)}`],
  ].map(([a, b]) => `<div class="stat"><span>${a}</span><b class="num">${b}</b></div>`).join('') : '<p class="vazio">—</p>';
}

function agenda() {
  const ev = D.agenda || [], agora = Date.now(), alvo = $('agenda');
  let proxMarcado = false, dia = '', html = '';
  const nomeDia = d => new Date(d + 'T12:00:00-03:00').toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' });
  for (const e of ev) {
    const d = e.quando.slice(0, 10);
    if (d !== dia) { dia = d; html += `<li class="dia-sep" style="display:block">${nomeDia(d)}</li>`; }
    const t = new Date(e.quando).getTime(), passou = !e.dia_todo && t < agora - 60000;
    let cls = passou ? 'passou' : '';
    if (!passou && !proxMarcado && !e.dia_todo && e.importancia !== 'baixa') { cls = 'proximo'; proxMarcado = true; }
    const imp = e.importancia === 'alta' ? 'alta' : e.importancia === 'média' ? 'media' : 'baixa';
    let vals = '';
    if (e.atual) {
      const sc = e.surpresa === 'acima' ? 'alta' : e.surpresa === 'abaixo' ? 'baixa' : '';
      vals = `<b class="${sc}">${esc(e.atual)}</b> · cons ${esc(e.consenso || '—')}` + (e.surpresa ? `<br><small class="${sc}">${e.surpresa} do consenso</small>` : '');
    } else if (e.consenso || e.anterior) vals = `cons ${esc(e.consenso || '—')} · ant ${esc(e.anterior || '—')}`;
    const extras = (e.extras || []).filter(x => x.atual || x.consenso).map(x => `${esc(x.original)}: ${esc(x.atual || x.consenso)}`).join(' · ');
    html += `<li class="${cls}" data-quando="${e.quando}"><span class="hora num">${e.dia_todo ? 'dia' : hhmm(e.quando)}</span><span>${e.bandeira || ''}</span>
      <div class="ev"><b>${esc(e.evento)}</b><span class="pips ${imp}"><i></i><i></i><i></i></span>${cls === 'proximo' ? '<span class="contagem"></span>' : ''}<small>${esc(e.original !== e.evento ? e.original : '')}${extras ? ' · ' + extras : ''}</small>${e.impacto && e.importancia !== 'baixa' && !passou ? `<small class="impacto">→ ${esc(e.impacto)}</small>` : ''}</div>
      <span class="vals num">${vals}</span></li>`;
  }
  alvo.innerHTML = html || '<li class="vazio">Agenda indisponível.</li>';
}

function noticias() {
  const ns = D.noticias || [];
  $('notInfo').textContent = ns.length ? `${ns.length} manchetes desde o fechamento` : '';
  $('noticias').innerHTML = ns.map(n => {
    const ef = n.efeito ? `<span class="efeito ${n.efeito === 'alta' ? 'alta' : n.efeito === 'baixa' ? 'baixa' : 'neutro'}">${n.efeito === 'alta' ? '↑ dólar' : n.efeito === 'baixa' ? '↓ dólar' : n.efeito}</span>` : '';
    const resumo = n.resumo || n.resumo_feed || '';
    return `<article class="noticia ${n.destaque ? 'destaque' : ''}"><a href="${esc(n.link)}" target="_blank" rel="noopener">${esc(n.titulo)}</a>${resumo ? `<p>${esc(resumo)}</p>` : ''}
      <footer>${(n.tags || []).map(t => `<span class="tag">${esc(t)}</span>`).join('')}<span>${esc(n.fonte)} · ${hhmm(n.quando)}</span>${ef}</footer></article>`;
  }).join('') || '<p class="vazio">Sem manchetes relevantes na janela.</p>';
}

function placar() {
  const p = D.placar || {}, c = D.calib || {};
  G.anel($('anel'), p.taxa, p.n);
  const ent = (p.entradas || []).slice(-24);
  $('placarTxt').innerHTML = `<div class="stat"><span>Acertos do viés (fechamento × ajuste)</span><b>${p.n ? p.acertos + ' / ' + p.n : 'começa hoje'}</b></div>` +
    (p.sequencia ? `<div class="stat"><span>Sequência atual</span><b>${p.sequencia} ${p.tipo_sequencia === 'acerto' ? 'acerto(s)' : 'erro(s)'}</b></div>` : '') +
    `<div class="dias">${ent.map(e => `<i class="${e.resultado || ''}" title="${e.data}: viés ${e.score ?? '—'}, fechou ${fmt(e.mov, 1, true)} pts"></i>`).join('')}</div>` +
    (D.fechamento && D.fechamento.entrada ? `<div class="stat"><span>Hoje</span><b class="${D.fechamento.entrada.resultado === 'acerto' ? 'pos' : D.fechamento.entrada.resultado === 'erro' ? 'neg' : ''}">${D.fechamento.entrada.resultado || '—'} · ${fmt(D.fechamento.entrada.mov, 1, true)} pts</b></div>` : '');
  const pc = v => v == null ? '—' : Math.round(v * 100) + '%';
  $('calib').innerHTML = c.dias ? [
    [`Direção da abertura (18h → 9h15)`, `${pc(c.acerto_gap)} <small style="color:var(--mudo)">n=${c.n_gap}</small>`],
    [`Restante do pregão (9h30 → 18h)`, `${pc(c.acerto_dia)} <small style="color:var(--mudo)">n=${c.n_dia}</small>`],
    [`Só sinais fortes, no pregão`, `${pc(c.acerto_dia_forte)} <small style="color:var(--mudo)">n=${c.n_forte}</small>`],
    [`Abertura continuou no pregão`, `${pc(c.continuidade_gap)} <small style="color:var(--mudo)">n=${c.n_cont}</small>`],
    [`Janela · sinal das ${c.hora_sinal || '—'}`, `${c.desde.split('-').reverse().join('/')} → ${c.ate.split('-').reverse().join('/')}`],
  ].map(([a, b]) => `<div class="stat"><span>${a}</span><b class="num">${b}</b></div>`).join('') : '<p class="vazio">Calibração indisponível.</p>';
  G.disperso($('disperso'), c.serie, c.beta_gap);
}

function rodape() {
  const n = D.narrativa || {}, er = D.erros || [];
  $('rodape').innerHTML = `<div>Gerado às ${hhmm(D.gerado)} (${esc(D.modo)}) · cérebro: ${esc(n.cerebro || '—')} · voz: ${esc((D.audio || {}).voz || 'navegador')}.
    Fontes: Yahoo Finance, B3 (atraso de até 15 min), BCB (PTAX), Nasdaq (agenda), Forex Factory, IBGE, Investing.com, InfoMoney, Money Times e Google Notícias.
    Os textos das manchetes pertencem aos veículos; os links levam ao original.</div>
    <div><b>Isto é informação, não recomendação de investimento.</b> Viés e níveis são estimativas estatísticas com amostra pequena.</div>
    ${er.length ? `<details><summary>${er.length} aviso(s) de coleta</summary><ul>${er.map(e => `<li>${esc(e)}</li>`).join('')}</ul></details>` : ''}`;
}

carrega(true);
setInterval(statusPregao, 1000);
setInterval(() => carrega(false), 90000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) carrega(false); });
