/* Gráficos em SVG puro: núcleo (reator), minigráficos, régua de níveis, anel do placar e dispersão. */
const G = (() => {
  const NS = 'http://www.w3.org/2000/svg';
  const COR = { alta: '#ffd400', baixa: '#46b4ff', neutro: '#8fb3a6', verde: '#19d68a', vermelho: '#ff5c6c', mudo: '#52677f', txt: '#e6f1ff', txt2: '#93a8c4' };

  function el(tag, attrs = {}, pai) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (pai) pai.appendChild(e);
    return e;
  }
  function svg(w, h, pai) {
    pai.innerHTML = '';
    return el('svg', { viewBox: `0 0 ${w} ${h}`, preserveAspectRatio: 'xMidYMid meet' }, pai);
  }
  // ângulo 0 = topo, sentido horário
  function ponto(cx, cy, r, a) { const t = (a - 90) * Math.PI / 180; return [cx + r * Math.cos(t), cy + r * Math.sin(t)]; }
  function arco(cx, cy, r, a0, a1) {
    if (Math.abs(a1 - a0) < 0.01) a1 = a0 + 0.01;
    const [x0, y0] = ponto(cx, cy, r, Math.min(a0, a1)), [x1, y1] = ponto(cx, cy, r, Math.max(a0, a1));
    const grande = Math.abs(a1 - a0) > 180 ? 1 : 0;
    return `M${x0} ${y0} A${r} ${r} 0 ${grande} 1 ${x1} ${y1}`;
  }

  function reator(s) {
    s.innerHTML = '';
    const defs = el('defs', {}, s);
    const rg = el('radialGradient', { id: 'gMiolo' }, defs);
    el('stop', { offset: '0%', 'stop-color': '#fff7c2', 'stop-opacity': '.95' }, rg);
    el('stop', { offset: '35%', 'stop-color': '#ffd400', 'stop-opacity': '.55' }, rg);
    el('stop', { offset: '70%', 'stop-color': '#19d68a', 'stop-opacity': '.12' }, rg);
    el('stop', { offset: '100%', 'stop-color': '#04090f', 'stop-opacity': '0' }, rg);
    const f = el('filter', { id: 'brilho', x: '-50%', y: '-50%', width: '200%', height: '200%' }, defs);
    el('feGaussianBlur', { stdDeviation: '4', result: 'b' }, f);
    const m = el('feMerge', {}, f); el('feMergeNode', { in: 'b' }, m); el('feMergeNode', { in: 'SourceGraphic' }, m);

    const g1 = el('g', { class: 'gira' }, s);
    for (let i = 0; i < 72; i++) {
      const a = i * 5, longo = i % 6 === 0;
      const [x0, y0] = ponto(200, 200, longo ? 178 : 183, a), [x1, y1] = ponto(200, 200, 190, a);
      el('line', { x1: x0, y1: y0, x2: x1, y2: y1, stroke: longo ? 'rgba(255,212,0,.55)' : 'rgba(120,200,255,.28)', 'stroke-width': longo ? 2 : 1 }, g1);
    }
    el('circle', { cx: 200, cy: 200, r: 172, fill: 'none', stroke: 'rgba(120,200,255,.12)' }, s);
    el('path', { d: arco(200, 200, 158, -135, 135), fill: 'none', stroke: 'rgba(255,255,255,.07)', 'stroke-width': 12, 'stroke-linecap': 'round' }, s);
    for (const v of [-100, -50, 0, 50, 100]) {
      const a = v * 1.35, [x0, y0] = ponto(200, 200, 147, a), [x1, y1] = ponto(200, 200, 168, a);
      el('line', { x1: x0, y1: y0, x2: x1, y2: y1, stroke: 'rgba(255,255,255,.25)', 'stroke-width': v === 0 ? 2 : 1 }, s);
    }
    const fill = el('path', { d: arco(200, 200, 158, 0, 0.1), fill: 'none', stroke: COR.neutro, 'stroke-width': 12, 'stroke-linecap': 'round', filter: 'url(#brilho)' }, s);
    const [bx, by] = ponto(200, 200, 158, -135), [ax, ay] = ponto(200, 200, 158, 135);
    el('text', { x: bx - 6, y: by + 26, 'text-anchor': 'middle', class: 'rotulo', fill: COR.baixa }, s).textContent = 'BAIXA';
    el('text', { x: ax + 6, y: ay + 26, 'text-anchor': 'middle', class: 'rotulo', fill: COR.alta }, s).textContent = 'ALTA';
    const g2 = el('g', { class: 'gira2' }, s);
    el('circle', { cx: 200, cy: 200, r: 134, fill: 'none', stroke: 'rgba(25,214,138,.55)', 'stroke-width': 3, 'stroke-dasharray': '38 14 6 14' }, g2);
    const g3 = el('g', { class: 'gira3' }, s);
    el('circle', { cx: 200, cy: 200, r: 118, fill: 'none', stroke: 'rgba(255,212,0,.5)', 'stroke-width': 1.5, 'stroke-dasharray': '2 7' }, g3);
    el('circle', { cx: 200, cy: 200, r: 104, fill: 'rgba(4,9,15,.85)', stroke: 'rgba(255,212,0,.35)' }, s);
    const miolo = el('g', { class: 'miolo' }, s);
    const glow = el('circle', { cx: 200, cy: 200, r: 100, fill: 'url(#gMiolo)', opacity: '.35' }, miolo);
    const score = el('text', { x: 200, y: 212, 'text-anchor': 'middle', class: 'score', fill: COR.txt }, s);
    const sub = el('text', { x: 200, y: 242, 'text-anchor': 'middle', class: 'sub' }, s);
    const dica = el('text', { x: 200, y: 168, 'text-anchor': 'middle', class: 'sub', fill: COR.alta }, s);
    dica.textContent = '▶ OUVIR';
    return {
      set(scoreV, direcao, rotulo) {
        const cor = COR[direcao] || COR.neutro;
        fill.setAttribute('d', arco(200, 200, 158, 0, (scoreV || 0) * 1.35));
        fill.setAttribute('stroke', cor);
        score.textContent = scoreV == null ? '—' : (scoreV > 0 ? '+' : '') + scoreV;
        score.setAttribute('fill', cor);
        sub.textContent = rotulo;
      },
      nivel(v) { miolo.style.transform = `scale(${1 + v * .22})`; glow.setAttribute('opacity', (.35 + v * .65).toFixed(2)); },
      dica(t) { dica.textContent = t; },
    };
  }

  function spark(pai, pts, cor, ref) {
    const s = svg(150, 34, pai);
    if (!pts || pts.length < 2) return;
    const ys = pts.map(p => p[1]), mn = Math.min(...ys, ref ?? Infinity), mx = Math.max(...ys, ref ?? -Infinity);
    const t0 = pts[0][0], t1 = pts[pts.length - 1][0];
    const X = t => (t - t0) / ((t1 - t0) || 1) * 148 + 1, Y = v => 32 - (v - mn) / ((mx - mn) || 1) * 30;
    if (ref != null) el('line', { x1: 0, x2: 150, y1: Y(ref), y2: Y(ref), stroke: 'rgba(255,255,255,.18)', 'stroke-dasharray': '3 3' }, s);
    const d = pts.map((p, i) => `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`).join('');
    el('path', { d: d + `L149 34L1 34Z`, fill: cor, opacity: '.10' }, s);
    el('path', { d, fill: 'none', stroke: cor, 'stroke-width': 1.6 }, s);
  }

  const COR_NIVEL = { ajuste: '#ffd400', amp: '#46b4ff', fech: '#e6f1ff', ext: '#93a8c4', est: '#19d68a', ptax: '#b48cff', lim: '#ff5c6c' };
  function regua(pai, niveis, atual, amp) {
    const W = 460, linha = 26;
    let nv = niveis.filter(n => n.tipo !== 'lim' || !amp || Math.abs(n.preco - (niveis.find(x => x.tipo === 'ajuste') || n).preco) < amp * 2.2);
    if (!nv.length) { pai.innerHTML = '<p class="vazio">Sem níveis ainda.</p>'; return; }
    const precos = nv.map(n => n.preco).concat(atual ? [atual] : []);
    const mx = Math.max(...precos), mn = Math.min(...precos), pad = (mx - mn) * .06 || 5;
    const H = Math.max(240, nv.length * linha + 30), topo = 14, base = H - 14;
    const Y = p => topo + (mx + pad - p) / ((mx - mn) + 2 * pad) * (base - topo);
    const s = svg(W, H, pai);
    el('line', { x1: 150, x2: 150, y1: topo, y2: base, stroke: 'rgba(255,255,255,.12)' }, s);
    // posiciona rótulos sem sobreposição
    const itens = nv.map(n => ({ ...n, y: Y(n.preco), ly: Y(n.preco) })).sort((a, b) => a.y - b.y);
    for (let k = 0; k < 6; k++) for (let i = 1; i < itens.length; i++) if (itens[i].ly - itens[i - 1].ly < 18) itens[i].ly = itens[i - 1].ly + 18;
    for (const n of itens) {
      const cor = COR_NIVEL[n.tipo] || '#93a8c4', forte = n.tipo === 'ajuste';
      el('line', { x1: 150, x2: W - 92, y1: n.y, y2: n.y, stroke: cor, 'stroke-width': forte ? 2 : 1, 'stroke-dasharray': ['amp', 'est', 'ptax'].includes(n.tipo) ? '5 4' : '', opacity: forte ? 1 : .7 }, s);
      el('path', { d: `M142 ${n.ly} L150 ${n.y}`, stroke: cor, opacity: .4, fill: 'none' }, s);
      el('text', { x: 138, y: n.ly + 4, 'text-anchor': 'end', fill: cor }, s).textContent = n.nome;
      el('text', { x: W - 4, y: n.ly + 4, 'text-anchor': 'end', fill: cor }, s).textContent = n.preco.toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    }
    if (atual) {
      const y = Y(atual);
      el('rect', { x: 150, y: y - 1.5, width: W - 242, height: 3, fill: '#ffd400', opacity: .25 }, s);
      el('path', { d: `M${W - 92} ${y} l10 -7 v14 z`, fill: '#ffd400', filter: 'url(#brilho)' }, s);
      const t = el('text', { x: (150 + W - 92) / 2, y: y - 7, 'text-anchor': 'middle', fill: '#ffd400' }, s);
      t.textContent = 'agora ' + atual.toLocaleString('pt-BR', { minimumFractionDigits: 1 });
    }
  }

  function anel(pai, taxa, n) {
    const s = svg(130, 130, pai);
    el('circle', { cx: 65, cy: 65, r: 54, fill: 'none', stroke: 'rgba(255,255,255,.07)', 'stroke-width': 10 }, s);
    if (taxa != null) el('path', { d: arco(65, 65, 54, 0, Math.max(1, taxa * 359.9)), fill: 'none', stroke: taxa >= .5 ? COR.verde : COR.vermelho, 'stroke-width': 10, 'stroke-linecap': 'round' }, s);
    el('text', { x: 65, y: 70, 'text-anchor': 'middle', fill: COR.txt, style: 'font:700 30px Rajdhani,sans-serif' }, s).textContent = taxa == null ? '—' : Math.round(taxa * 100) + '%';
    el('text', { x: 65, y: 90, 'text-anchor': 'middle', fill: COR.mudo, style: 'font:600 11px Rajdhani,sans-serif;letter-spacing:.14em' }, s).textContent = n ? `${n} DIAS` : 'SEM DADOS';
  }

  function disperso(pai, serie, beta) {
    const W = 460, H = 170, s = svg(W, H, pai);
    if (!serie || serie.length < 5) return;
    const xs = serie.map(p => p.c), ys = serie.map(p => p.gap);
    const q = (arr, p) => { const a = arr.map(Math.abs).sort((x, y) => x - y); return a[Math.min(a.length - 1, Math.floor(a.length * p))]; };
    const mx = Math.max(.8, q(xs, .95)) * 1.15, my = Math.max(.05, q(ys, .9)) * 1.3;
    const lim = (v, m) => Math.max(-m, Math.min(m, v));
    const X = v => W / 2 + v / mx * (W / 2 - 16), Y = v => H / 2 - v / my * (H / 2 - 14);
    el('line', { x1: 0, x2: W, y1: H / 2, y2: H / 2, stroke: 'rgba(255,255,255,.12)' }, s);
    el('line', { x1: W / 2, x2: W / 2, y1: 0, y2: H, stroke: 'rgba(255,255,255,.12)' }, s);
    el('text', { x: W - 4, y: H / 2 - 6, 'text-anchor': 'end' }, s).textContent = 'SINAL → ALTA';
    el('text', { x: W / 2 + 6, y: 12 }, s).textContent = 'DÓLAR SUBIU NA ABERTURA';
    if (beta) el('line', { x1: X(-mx), y1: Y(-mx * beta), x2: X(mx), y2: Y(mx * beta), stroke: '#ffd400', 'stroke-dasharray': '4 4', opacity: .6 }, s);
    for (const p of serie) {
      const ok = (p.c > 0) === (p.gap > 0);
      const c = el('circle', { cx: X(lim(p.c, mx)), cy: Y(lim(p.gap, my)), r: 4, fill: Math.abs(p.c) < .25 ? COR.mudo : ok ? COR.verde : COR.vermelho, opacity: .8 }, s);
      el('title', {}, c).textContent = `${p.data}: sinal ${p.c.toFixed(2)}, abertura ${p.gap.toFixed(2)}%`;
    }
  }

  return { el, svg, reator, spark, regua, anel, disperso, COR };
})();
