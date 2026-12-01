/* Interações do JARVIS: abertura, núcleo que pulsa com a voz, legendas, voz do navegador e comandos. */
(() => {
  const audio = $('audio'), R = G.reator($('reatorSvg'));
  let cues = [], roteiro = [], fonteAtual = null, ctxAudio = null, analisador = null, falandoTTS = false, fila = [];
  const VEL = [1, 1.15, 1.3, 0.9];

  /* ---------- abertura ---------- */
  const boot = $('boot');
  if (sessionStorage.getItem('jarvis-boot') || matchMedia('(prefers-reduced-motion: reduce)').matches) boot.classList.add('some');
  else {
    const linhas = ['J.A.R.V.I.S. CANARINHO', 'conectando à B3 ........ <b>ok</b>', 'lendo DXY e emergentes .. <b>ok</b>', 'agenda econômica ........ <b>ok</b>', 'calibrando o viés ....... <b>ok</b>', 'pronto, senhor.'];
    let i = 0; const pre = $('bootTxt');
    const passo = () => { pre.innerHTML += (i ? '\n' : '') + linhas[i++]; if (i < linhas.length) setTimeout(passo, 170); else setTimeout(() => boot.classList.add('some'), 380); };
    passo(); sessionStorage.setItem('jarvis-boot', '1'); boot.onclick = () => boot.classList.add('some');
  }

  /* ---------- dados ---------- */
  window.addEventListener('dados', ev => {
    const d = ev.detail, v = d.vies || {};
    R.set(v.score, v.direcao, ('viés · ' + (v.direcao === 'neutro' ? 'neutro' : `${v.direcao} ${v.forca}`)).toUpperCase());
    roteiro = (d.narrativa || {}).roteiro || [];
    const a = d.audio;
    if (a && a.arquivo !== fonteAtual && audio.paused) carregaAudio(a.arquivo, a.cues, 'Briefing ' + d.data_extenso);
    if (!a) { cues = []; fonteAtual = null; }
    const f = d.fechamento && d.fechamento.audio;
    $('btnFech').hidden = !f;
    $('btnFech').onclick = () => { if (f) { carregaAudio(f.arquivo, f.cues, 'Fechamento ' + d.data_extenso); tocar(); } };
    montaSugestoes();
  });

  function carregaAudio(arq, c, titulo) {
    fonteAtual = arq; cues = c || []; audio.src = arq; audio.load();
    if ('mediaSession' in navigator) navigator.mediaSession.metadata = new MediaMetadata({ title: titulo, artist: 'J.A.R.V.I.S. Canarinho', album: 'Mini dólar', artwork: [{ src: 'icon-512.png', sizes: '512x512', type: 'image/png' }] });
  }

  /* ---------- tocar ---------- */
  function analisar() {
    if (analisador || !window.AudioContext) return;
    try {
      ctxAudio = new AudioContext();
      const src = ctxAudio.createMediaElementSource(audio);
      analisador = ctxAudio.createAnalyser(); analisador.fftSize = 512;
      src.connect(analisador); analisador.connect(ctxAudio.destination);
    } catch (e) { analisador = null; }
  }
  function tocar() {
    if (fonteAtual) {
      analisar(); if (ctxAudio && ctxAudio.state === 'suspended') ctxAudio.resume();
      audio.paused ? audio.play() : audio.pause();
    } else falarRoteiro();
  }
  $('btnPlay').onclick = tocar;
  $('reator').onclick = tocar;
  $('reator').onkeydown = e => { if (e.key === 'Enter') tocar(); };
  $('btnVel').onclick = () => { const i = (VEL.indexOf(audio.playbackRate) + 1) % VEL.length; audio.playbackRate = VEL[i]; $('btnVel').textContent = VEL[i].toString().replace('.', ',') + '×'; };
  $('barra').onclick = e => { if (audio.duration) { const r = $('barra').getBoundingClientRect(); audio.currentTime = (e.clientX - r.left) / r.width * audio.duration; } };
  audio.onplay = () => { $('reator').classList.add('falando'); $('btnPlay').textContent = '❚❚ pausar'; R.dica('❚❚ PAUSAR'); };
  audio.onpause = audio.onended = () => { $('reator').classList.remove('falando'); $('btnPlay').textContent = '▶ ouvir'; R.dica('▶ OUVIR'); R.nivel(0); };
  audio.ontimeupdate = () => {
    const t = audio.currentTime, d = audio.duration || 0;
    $('barraFill').style.width = (d ? t / d * 100 : 0) + '%';
    $('tempo').textContent = dur(t) + (d ? ' / ' + dur(d) : '');
    const i = cues.findIndex(c => t >= c.ini && t < (c.fim + .25));
    if (i >= 0) { $('legAgora').textContent = cues[i].txt; $('legDepois').textContent = (cues[i + 1] || {}).txt || ''; }
  };
  const buf = new Uint8Array(256);
  (function loop() {
    if (analisador && !audio.paused) {
      analisador.getByteTimeDomainData(buf);
      let s = 0; for (const x of buf) { const v = (x - 128) / 128; s += v * v; }
      R.nivel(Math.min(1, Math.sqrt(s / buf.length) * 4));
    } else if (falandoTTS) R.nivel(.25 + Math.random() * .5);
    requestAnimationFrame(loop);
  })();

  /* ---------- voz do navegador (reserva) ---------- */
  function voz() {
    const vs = speechSynthesis.getVoices().filter(v => /pt[-_]BR/i.test(v.lang));
    return vs.find(v => /Antonio|Felipe|Daniel|Google/i.test(v.name)) || vs[0] || null;
  }
  function falar(textos, legenda = true) {
    if (!('speechSynthesis' in window)) return;
    speechSynthesis.cancel(); audio.pause();
    fila = textos.slice();
    const prox = () => {
      if (!fila.length) { falandoTTS = false; $('reator').classList.remove('falando'); R.nivel(0); return; }
      const t = fila.shift(), u = new SpeechSynthesisUtterance(t);
      u.lang = 'pt-BR'; u.rate = 1.05; const v = voz(); if (v) u.voice = v;
      u.onstart = () => { falandoTTS = true; $('reator').classList.add('falando'); if (legenda) { $('legAgora').textContent = t; $('legDepois').textContent = fila[0] || ''; } };
      u.onend = prox; u.onerror = prox;
      speechSynthesis.speak(u);
    };
    prox();
  }
  function falarRoteiro() { if (falandoTTS) { speechSynthesis.cancel(); fila = []; falandoTTS = false; return; } falar(roteiro); }

  /* ---------- comandos ---------- */
  const norm = s => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  const p1 = v => fmt(v, 1), pc = v => v == null ? '—' : Math.round(v * 100) + '%';
  function responde(pergunta) {
    const q = norm(pergunta), d = D || {}, w = d.wdo || {}, v = d.vies || {}, c = d.calib || {};
    const fut = (d.agenda || []).filter(e => !e.dia_todo && new Date(e.quando) > new Date() && e.importancia !== 'baixa');
    if (/(toca|tocar|ouvir|briefing|play|resumo do dia)/.test(q)) { tocar(); return 'Tocando o briefing, senhor.'; }
    if (/ajuste/.test(q)) return `O ajuste do pregão anterior foi ${p1(w.ajuste_ontem ?? w.ajuste_anterior)} pontos${w.ajuste_status && w.ajuste_status !== 'oficial' ? ', ainda ' + w.ajuste_status : ''}.`;
    if (/fech/.test(q)) return `O ${w.contrato || 'WDO'} fechou o pregão anterior a ${p1(w.fechamento_ontem)} pontos.`;
    if (/abert/.test(q)) return w.abertura_estimada ? `Pelo exterior, a referência de abertura é ${p1(w.abertura_estimada)} pontos, um gap de ${fmt(v.gap_estimado_pct, 2, true)}%.` : w.abertura ? `O pregão abriu a ${p1(w.abertura)} pontos.` : 'Ainda não tenho a referência de abertura.';
    if (/(agora|preco|cotacao|quanto)/.test(q) && w.ultimo) return `O ${w.contrato} está a ${p1(w.ultimo)} pontos, ${fmt(w.ultimo - w.ajuste_anterior, 1, true)} em relação ao ajuste. Dado da B3 das ${(w.carimbo || '').slice(11, 16)}.`;
    if (/(vies|tendencia|direcao|sinal)/.test(q)) return `O viés do exterior é ${v.direcao === 'neutro' ? 'neutro' : v.direcao + ' ' + v.forca}, pontuação ${v.score}, confiança ${v.confianca}. Na calibração, acertou a abertura em ${pc(c.acerto_gap)} e o restante do pregão em ${pc(c.acerto_dia)} das vezes.`;
    if (/(agenda|evento|proximo|dado|indicador|calendario)/.test(q)) {
      if (!fut.length) return 'Não há mais eventos relevantes hoje, senhor.';
      const e = fut[0], min = Math.round((new Date(e.quando) - new Date()) / 60000);
      return `Próximo: ${e.evento} ${e.bandeira || ''} às ${e.quando.slice(11, 16)}, em ${min >= 60 ? Math.floor(min / 60) + ' hora(s) e ' + (min % 60) + ' minutos' : min + ' minutos'}.${e.consenso ? ' Consenso: ' + e.consenso + '.' : ''}${fut[1] ? ' Depois: ' + fut[1].evento + ' às ' + fut[1].quando.slice(11, 16) + '.' : ''}`;
    }
    if (/(noticia|manchete|aconteceu)/.test(q)) return (d.noticias || []).slice(0, 3).map(n => `${n.fonte}: ${n.titulo}`).join('. ') || 'Sem manchetes relevantes.';
    if (/(dxy|dolar global|indice do dolar)/.test(q)) { const a = (d.ativos || {}).dxy || {}; return `O DXY está em ${fmt(a.ultimo, 2)}, ${fmt(a.desde_b3, 2, true)}% desde o fechamento da B3.`; }
    if (/(juro|treasury|tesouro)/.test(q)) { const a = (d.ativos || {}).tnx || {}, di = (d.local || {}).di || {}; return `Treasury de 10 anos em ${fmt(a.ultimo, 3)}%, ${fmt(a.var_dia, 1, true)} pontos-base no dia.${di.contrato ? ' No Brasil, o ' + di.contrato + ' está em ' + fmt(di.ultimo || di.ajuste_anterior, 3) + '%.' : ''}`; }
    if (/(nive|suporte|resistencia|amplitude|range|regua)/.test(q)) return `Ajuste ${p1(w.ajuste_ontem ?? w.ajuste_anterior)}. Amplitude típica de ${fmt((d.amplitude || {}).pts, 0)} pontos. ` + (d.niveis || []).filter(n => n.tipo === 'amp' || n.tipo === 'ext').map(n => `${n.nome} ${p1(n.preco)}`).join('; ') + '.';
    if (/ptax/.test(q)) { const p = (d.local || {}).ptax; return p ? `A PTAX de ${p.data.split('-').reverse().join('/')} foi ${fmt(p.venda, 4)}.` : 'Sem PTAX no momento.'; }
    if (/(placar|acert|desempenho)/.test(q)) { const p = d.placar || {}; return p.n ? `São ${p.acertos} acertos em ${p.n} dias com sinal, ${pc(p.taxa)}.` : 'O placar começa a contar a partir do primeiro fechamento, senhor.'; }
    if (/(obrigad|valeu)/.test(q)) return 'Sempre às ordens, senhor.';
    if (/(oi|ola|bom dia|boa tarde|boa noite|jarvis)/.test(q)) return `${new Date().getHours() < 12 ? 'Bom dia' : new Date().getHours() < 18 ? 'Boa tarde' : 'Boa noite'}, senhor. Em que posso ajudar? Pergunte sobre ajuste, viés, agenda, notícias, níveis ou placar.`;
    return 'Ainda não sei responder isso, senhor. Pergunte sobre ajuste, fechamento, abertura, viés, próximo evento, notícias, níveis, juros, PTAX ou placar.';
  }
  function msg(txt, quem) { const m = document.createElement('div'); m.className = 'msg ' + quem; m.textContent = txt; $('msgs').appendChild(m); $('msgs').scrollTop = 1e6; }
  function pergunta(txt) { if (!txt.trim()) return; msg(txt, 'eu'); const r = responde(txt); msg(r, 'ele'); if (!/^Tocando/.test(r)) falar([r], false); }
  function montaSugestoes() {
    $('sugestoes').innerHTML = ['Qual o ajuste?', 'Próximo evento', 'Qual o viés?', 'Níveis', 'Notícias', 'Placar'].map(s => `<button type="button">${s}</button>`).join('');
    $('sugestoes').querySelectorAll('button').forEach(b => b.onclick = () => pergunta(b.textContent));
  }
  function abre(forcar) {
    const c = $('console'), aberto = forcar ?? !c.classList.contains('aberto');
    c.classList.toggle('aberto', aberto);
    if (aberto && !$('msgs').children.length) msg(responde('oi'), 'ele');
    if (aberto) $('cmd').focus();
  }
  $('fab').onclick = () => abre();
  $('formCmd').onsubmit = e => { e.preventDefault(); pergunta($('cmd').value); $('cmd').value = ''; };
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) $('btnMic').hidden = true;
  $('btnMic').onclick = () => {
    const r = new SR(); r.lang = 'pt-BR'; r.interimResults = false;
    $('fab').classList.add('ouvindo');
    r.onresult = e => pergunta(e.results[0][0].transcript);
    r.onend = () => $('fab').classList.remove('ouvindo');
    r.start();
  };
  document.addEventListener('keydown', e => {
    if (e.target.tagName === 'INPUT') { if (e.key === 'Escape') abre(false); return; }
    if (e.code === 'Space') { e.preventDefault(); tocar(); }
    if (e.key === 'j' || e.key === 'J') { e.preventDefault(); abre(true); }
    if (e.key === 'Escape') abre(false);
  });
})();
