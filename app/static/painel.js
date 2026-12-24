'use strict';
const $ = (s, base = document) => base.querySelector(s);
const SVG = 'http://www.w3.org/2000/svg';
const semMovimento = matchMedia('(prefers-reduced-motion: reduce)').matches;
const TEXTOS = JSON.parse($('#textos').textContent);
const LOCAL = TEXTOS.idioma;
const t = (chave, vars = {}) => (TEXTOS[chave] ?? chave).replace(/\{(\w+)\}/g, (_, v) => vars[v]);
const quantos = (chave, n) => t(n === 1 ? `${chave}_um` : chave, { n });
const num = (v, casas = 0) => v.toLocaleString(LOCAL, { minimumFractionDigits: casas, maximumFractionDigits: casas });
const espera = (ms) => new Promise((r) => setTimeout(r, ms));

function el(tag, attrs = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  e.append(...filhos);
  return e;
}
function svg(tag, attrs = {}, texto) {
  const e = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (texto !== undefined) e.textContent = texto;
  return e;
}
function tamanho(bytes) {
  const gb = bytes / 1024 ** 3;
  if (gb >= 1000) return `${num(gb / 1024, 1)} TB`;
  if (gb >= 1) return `${num(gb, gb < 100 ? 1 : 0)} GB`;
  return `${num(bytes / 1024 ** 2)} MB`;
}
function velocidade(bytes) {
  return bytes >= 1024 ** 2 ? `${num(bytes / 1024 ** 2, 1)} MB/s` : `${num(bytes / 1024)} KB/s`;
}

// ---------- mostradores ----------
const DIAIS = [
  { id: 'cpu', nome: t('cpu'), min: 0, max: 100, zona: 85, un: '%', coluna: 1, ler: (e) => e.cpu.pct,
    nota: (e) => [e.cpu.ghz && `${num(e.cpu.ghz, 1)} GHz`, quantos('nucleos', e.cpu.nucleos.length)].filter(Boolean).join(', ') },
  { id: 'memoria', nome: t('memoria'), min: 0, max: 100, zona: 85, un: '%', coluna: 2, ler: (e) => e.memoria.pct,
    nota: (e) => t('usado_de', { a: tamanho(e.memoria.usada), b: tamanho(e.memoria.total) }) },
  { id: 'disco', nome: t('disco'), min: 0, max: 100, zona: 80, un: '%', ler: (e) => e.discos[0]?.pct ?? null,
    nota: (e) => (e.discos[0] ? t('livres', { x: tamanho(e.discos[0].livre) }) : t('sem_leitura')) },
  { id: 'temperatura', nome: t('temperatura'), min: 20, max: 100, zona: 80, un: '°C', coluna: 3, ler: (e) => e.temperatura,
    nota: (e) => (e.cooler_rpm === null ? t('sem_cooler') : e.cooler_rpm === 0 ? t('cooler_parado') : t('cooler', { n: num(e.cooler_rpm) })) },
];
const angulo = (d, v) => -135 + 270 * Math.min(1, Math.max(0, (v - d.min) / (d.max - d.min)));
const polar = (graus, r) => {
  const a = ((graus - 90) * Math.PI) / 180;
  return [100 + r * Math.cos(a), 100 + r * Math.sin(a)].map((n) => n.toFixed(2));
};

function arcoZona(d) {
  const [zx, zy] = polar(angulo(d, d.zona), 94);
  const [fx, fy] = polar(135, 94);
  return `M${zx} ${zy}A94 94 0 0 1 ${fx} ${fy}`;
}
function ajustarZona(limite) {
  const d = DIAIS.find((x) => x.id === 'temperatura');
  if (d.zona === limite) return;
  d.zona = limite;
  d.zona_el.setAttribute('d', arcoZona(d));
}
function montarMostrador(d) {
  const s = svg('svg', { viewBox: '0 0 200 200', 'aria-hidden': 'true' });
  s.append(svg('circle', { class: 'face', cx: 100, cy: 100, r: 99 }));
  const passo = (d.max - d.min) / 40;
  for (let i = 0; i <= 40; i++) {
    const v = d.min + i * passo;
    const g = angulo(d, v);
    const maior = i % 4 === 0;
    const [x1, y1] = polar(g, 90);
    const [x2, y2] = polar(g, maior ? 80 : 85);
    s.append(svg('line', { class: maior ? 'risco maior' : 'risco', x1, y1, x2, y2 }));
    if (v % 20 === 0) {
      const [x, y] = polar(g, 69);
      s.append(svg('text', { class: 'escala', x, y }, v));
    }
  }
  const zona = svg('path', { class: 'zona', d: arcoZona(d) });
  s.append(zona);
  const ponteiro = svg('g', { class: 'ponteiro' });
  ponteiro.append(svg('path', { d: 'M97.600 114 99.200 24a.8.8 0 0 1 1.600 0L102.400 114z' }));
  const valor = svg('text', { class: 'valor', x: 100, y: 168 }, '–');
  s.append(ponteiro, svg('circle', { class: 'eixo', cx: 100, cy: 100, r: 7 }), valor);
  const nota = el('span', { class: 'nota' }, '\u00a0');
  const botao = el('button', { type: 'button', class: 'mostrador', 'data-id': d.id }, s, el('strong', {}, d.nome), nota);
  botao.addEventListener('click', () => abrirDetalhe(d));
  Object.assign(d, { ponteiro, valor, nota_el: nota, botao, zona_el: zona });
  return botao;
}
const girar = (d, v) => { d.ponteiro.style.transform = `rotate(${angulo(d, v)}deg)`; };

function atualizarMostrador(d, e) {
  const v = d.ler(e);
  const nota = d.nota(e);
  d.nota_el.textContent = nota;
  girar(d, v ?? d.min);
  d.valor.replaceChildren(v === null ? '–' : num(v), svg('tspan', { class: 'unidade', dx: 2 }, v === null ? '' : d.un));
  d.botao.setAttribute('aria-label', v === null ? `${d.nome}: ${t('sem_leitura')}` : `${d.nome}: ${num(v)}${d.un}. ${nota}. ${t('ver_detalhes')}`);
}

// Ao abrir, os ponteiros vão até o fim e voltam e as luzes acendem, como ao girar a chave do carro.
async function partida() {
  if (semMovimento) return;
  $('#luzes').classList.add('partida');
  DIAIS.forEach((d) => { d.ponteiro.classList.add('partida'); });
  document.body.getBoundingClientRect();
  DIAIS.forEach((d) => girar(d, d.max));
  await espera(800);
  $('#luzes').classList.remove('partida');
  DIAIS.forEach((d) => d.ponteiro.classList.remove('partida'));
}

// ---------- hodômetro ----------
function hodometro(segundos) {
  const dias = Math.floor(segundos / 86400);
  const horas = Math.floor(segundos / 3600) % 24;
  const minutos = Math.floor(segundos / 60) % 60;
  const caixa = $('#hodometro');
  const partes = [[String(dias).padStart(3, '0'), t(dias === 1 ? 'dia' : 'dias')], [String(horas).padStart(2, '0'), t('h')], [String(minutos).padStart(2, '0'), t('min')]];
  const formato = partes.map((p) => p[0].length).join();
  if (caixa.dataset.formato !== formato) {
    caixa.dataset.formato = formato;
    caixa.replaceChildren(...partes.map(([digitos]) => el('div', { class: 'grupo' },
      el('div', { class: 'casas' }, ...[...digitos].map(() => el('div', { class: 'casa' },
        el('span', {}, ...'0123456789'.split('').map((n) => el('b', {}, n)))))), el('span', {}))));
    caixa.getBoundingClientRect();
  }
  partes.forEach(([digitos, un], i) => {
    const grupo = caixa.children[i];
    grupo.lastChild.textContent = un;
    grupo.querySelectorAll('.casa > span').forEach((fita, j) => { fita.style.transform = `translateY(${-42 * digitos[j]}px)`; });
  });
  caixa.setAttribute('aria-label', t('tempo_falado', { d: dias, h: horas, m: minutos }));
  const desde = new Date(Date.now() - segundos * 1000);
  $('#desde').textContent = t('desde', { data: desde.toLocaleDateString(LOCAL, { day: 'numeric', month: 'long' }), hora: desde.toLocaleTimeString(LOCAL, { hour: '2-digit', minute: '2-digit' }) });
}

// ---------- avisos e containers ----------
function resumo(texto, nivel = '') {
  const r = $('#resumo');
  if (r.textContent !== texto) r.textContent = texto;
  r.dataset.nivel = nivel;
}
const textoDoAviso = (a) => t(`aviso_${a.codigo}`, { alvo: a.alvo });
function avisos(lista) {
  document.querySelectorAll('#luzes li').forEach((li) => {
    const a = lista.find((x) => x.luz === li.dataset.luz);
    li.dataset.nivel = a ? a.nivel : '';
    li.title = a ? textoDoAviso(a) : t('sem_problema');
  });
  if (!lista.length) resumo(t('tudo_ok'));
  else {
    const x = textoDoAviso(lista[0]);
    resumo(lista.length === 1 ? x : t(lista.length === 2 ? 'mais_um' : 'mais', { x, n: lista.length - 1 }), lista[0].nivel);
  }
}
const ESTADOS = { reiniciando: t('reiniciando'), com_erro: t('com_erro'), pausado: t('pausado') };
function containers(lista) {
  const titulo = $('#titulo-containers');
  if (!lista) {
    titulo.textContent = t('containers');
    $('#lista').replaceChildren(el('li', {}, t('aviso_docker')));
    $('#parados').hidden = true;
    return;
  }
  const parados = lista.filter((c) => c.situacao === 'parado');
  const ativos = lista.filter((c) => c.situacao !== 'parado');
  const rodando = ativos.filter((c) => c.situacao === 'rodando').length;
  titulo.textContent = quantos('rodando', rodando);
  const nome = (c) => el('span', { class: 'n', title: c.nome }, c.nome);
  $('#lista').replaceChildren(...ativos.map((c) => (ESTADOS[c.situacao]
    ? el('li', {}, nome(c), el('span', { class: `estado ${c.situacao}` }, ESTADOS[c.situacao]))
    : el('li', {}, nome(c), el('span', { class: 'v' }, c.cpu === null ? '–' : `${num(c.cpu, 1)}%`),
      el('span', { class: 'v' }, c.memoria === null ? '–' : tamanho(c.memoria))))));
  $('#parados').hidden = !parados.length;
  $('#parados summary').textContent = quantos('parados', parados.length);
  $('#parados ul').replaceChildren(...parados.map((c) => el('li', {}, nome(c))));
}

// Apaga o botão de um serviço quando o container dele não está rodando.
function servicos(lista) {
  if (!lista) return;
  document.querySelectorAll('#servicos a').forEach((a) => {
    const c = lista.find((x) => x.nome === a.dataset.container);
    const situacao = c ? c.situacao : 'parado';
    a.classList.toggle('fora', situacao !== 'rodando');
    a.querySelector('small').textContent = situacao === 'rodando' ? '' : ESTADOS[situacao] || t('parado');
  });
}

// ---------- detalhe ao tocar no mostrador ----------
const dialogo = $('#detalhe');
let ultimo = null;
const dado = (t, v) => el('div', {}, el('dt', {}, t), el('dd', {}, v));
function barra(nome, pct, valor) {
  const i = el('i');
  i.style.transform = `scaleX(${pct / 100})`;
  return el('li', {}, el('span', {}, nome), el('span', { class: 'trilho' }, i), el('span', {}, valor));
}
const hora = (s) => new Date(s * 1000).toLocaleTimeString(LOCAL, { hour: '2-digit', minute: '2-digit' });

function grafico(d, pontos) {
  const L = Math.max(280, dialogo.clientWidth - 48), A = 220, esq = 34, base = 196, topo = 8;
  const t0 = pontos[0][0], t1 = pontos.at(-1)[0];
  const x = (seg) => esq + ((seg - t0) / Math.max(1, t1 - t0)) * (L - esq - 6);
  const y = (v) => base - ((v - d.min) / (d.max - d.min)) * (base - topo);
  const s = svg('svg', { viewBox: `0 0 ${L} ${A}`, role: 'img', 'aria-label': t('grafico_de', { x: d.nome }) });
  for (let v = d.min; v <= d.max; v += 20) {
    s.append(svg('line', { class: 'grade', x1: esq, x2: L, y1: y(v), y2: y(v) }), svg('text', { class: 'eixo-texto', x: 0, y: y(v) + 4 }, v));
  }
  s.append(svg('text', { class: 'eixo-texto', x: esq, y: A - 4 }, hora(t0)), svg('text', { class: 'eixo-texto', x: L, y: A - 4, 'text-anchor': 'end' }, hora(t1)));
  s.append(svg('polyline', { class: 'serie', points: pontos.map((p) => `${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(' ') }));
  const mira = svg('line', { class: 'mira', y1: topo, y2: base });
  const ponto = svg('circle', { class: 'ponto', r: 5 });
  const dica = el('div', { class: 'dica' });
  const caixa = el('div', { class: 'grafico' }, s, dica);
  s.append(mira, ponto);
  const mostrar = (sim) => { mira.style.display = ponto.style.display = sim ? '' : 'none'; dica.hidden = !sim; };
  mostrar(false);
  caixa.addEventListener('pointermove', (ev) => {
    const px = ev.clientX - s.getBoundingClientRect().left;
    const p = pontos.reduce((a, b) => (Math.abs(x(b[0]) - px) < Math.abs(x(a[0]) - px) ? b : a));
    mostrar(true);
    mira.setAttribute('x1', x(p[0])); mira.setAttribute('x2', x(p[0]));
    ponto.setAttribute('cx', x(p[0])); ponto.setAttribute('cy', y(p[1]));
    dica.textContent = `${hora(p[0])}  ${num(p[1])}${d.un}`;
    dica.style.transform = `translateX(${Math.min(L - dica.offsetWidth, Math.max(0, x(p[0]) - dica.offsetWidth / 2))}px)`;
  });
  caixa.addEventListener('pointerleave', () => mostrar(false));
  return caixa;
}
function tabela(d, pontos) {
  const grupos = new Map();
  for (const [quando, v] of pontos) {
    const g = Math.floor(quando / 600) * 600;
    grupos.set(g, [...(grupos.get(g) || []), v]);
  }
  return el('details', {}, el('summary', {}, t('tabela')), el('table', {}, el('tbody', {},
    ...[...grupos].map(([g, vs]) => el('tr', {}, el('th', { scope: 'row' }, hora(g)), el('td', {}, `${num(vs.reduce((a, b) => a + b) / vs.length, 1)}${d.un}`))))));
}
async function abrirDetalhe(d) {
  if (!ultimo) return;
  const e = ultimo;
  $('#detalhe-titulo').textContent = d.nome;
  const corpo = $('#detalhe-corpo');
  corpo.replaceChildren();
  dialogo.showModal();
  if (d.id === 'disco') {
    corpo.append(el('ul', { class: 'barras' }, ...e.discos.map((k) => barra(k.ponto === '/' ? t('sistema') : k.ponto, k.pct, t('usado_de', { a: tamanho(k.usado), b: tamanho(k.total) })))));
    return;
  }
  let pontos = [];
  try {
    pontos = (await (await fetch('/api/historico')).json()).pontos.map((p) => [p[0], p[d.coluna]]).filter((p) => p[1] !== null);
  } catch { /* cai no aviso abaixo */ }
  if (pontos.length > 1) {
    const vs = pontos.map((p) => p[1]);
    corpo.append(
      el('p', { class: 'nota' }, t('ultima_hora')),
      el('dl', { class: 'numeros' }, dado(t('minima'), num(Math.min(...vs)) + d.un), dado(t('media'), num(vs.reduce((a, b) => a + b) / vs.length) + d.un), dado(t('maxima'), num(Math.max(...vs)) + d.un)),
      grafico(d, pontos), tabela(d, pontos));
  } else corpo.append(el('p', { class: 'vazio' }, t('sem_grafico')));
  if (d.id === 'cpu') corpo.append(el('ul', { class: 'barras' }, ...e.cpu.nucleos.map((n, i) => barra(t('nucleo', { n: i + 1 }), n, `${num(n)}%`))));
  if (d.id === 'memoria' && e.memoria.swap_total) {
    corpo.append(el('ul', { class: 'barras' }, barra('Swap', (100 * e.memoria.swap_usada) / e.memoria.swap_total, t('usado_de', { a: tamanho(e.memoria.swap_usada), b: tamanho(e.memoria.swap_total) }))));
  }
}
$('#fechar').addEventListener('click', () => dialogo.close());
dialogo.addEventListener('click', (ev) => { if (ev.target === dialogo) dialogo.close(); });

// ---------- tema ----------
$('#tema').addEventListener('click', () => {
  const raiz = document.documentElement;
  const escuro = raiz.dataset.tema ? raiz.dataset.tema === 'escuro' : matchMedia('(prefers-color-scheme: dark)').matches;
  raiz.dataset.tema = escuro ? 'claro' : 'escuro';
  try { localStorage.setItem('tema', raiz.dataset.tema); } catch { /* vale só até recarregar */ }
});

// ---------- leitura a cada 2 segundos ----------
function mostrar(e) {
  ultimo = e;
  $('#nome').textContent = e.nome;
  document.title = e.nome;
  ajustarZona(e.limites.temp_grave);
  $('[data-luz=energia]').hidden = e.throttled === null;
  DIAIS.forEach((d) => atualizarMostrador(d, e));
  hodometro(e.ligado_ha);
  $('#recebe').textContent = velocidade(e.rede.recebe);
  $('#envia').textContent = velocidade(e.rede.envia);
  containers(e.containers);
  servicos(e.containers);
  document.body.classList.toggle('sem-leitura', e.atrasado);
  if (e.atrasado) resumo(t('parada'), 'grave');
  else avisos(e.avisos);
}
async function buscar() {
  const controle = new AbortController();
  const limite = setTimeout(() => controle.abort(), 5000);
  try {
    const r = await fetch('/api/estado', { signal: controle.signal });
    if (!r.ok) throw new Error(r.status);
    return await r.json();
  } finally { clearTimeout(limite); }
}
async function ligar() {
  $('#mostradores').append(...DIAIS.map(montarMostrador));
  let primeira = true;
  for (;;) {
    if (!document.hidden) {
      try {
        const e = await buscar();
        if (primeira) { await partida(); primeira = false; }
        mostrar(e);
      } catch (erro) {
        document.body.classList.add('sem-leitura');
        resumo(erro.message === '503' ? t('esperando') : t('sem_resposta'), 'grave');
      }
    }
    await espera(2000);
  }
}
ligar();
