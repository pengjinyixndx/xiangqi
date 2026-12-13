/* ============================================================
   棋弈·观察室 —— 前端
   对局流程：你走红方 → 引擎自动回手（带可视化）
   ============================================================ */
'use strict';

const START_FEN = 'rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1';
const RED_CHAR = { k: '帅', a: '仕', b: '相', n: '马', r: '车', c: '炮', p: '兵' };
const BLK_CHAR = { k: '将', a: '士', b: '象', n: '马', r: '车', c: '炮', p: '卒' };

const B = { cell: 56, ox: 42, oy: 42 };
let FLIP = false;
const sx = (x) => B.ox + (FLIP ? 8 - x : x) * B.cell;
const sy = (y) => B.oy + (FLIP ? y : 9 - y) * B.cell;

const ROW_H = 74;
const STEP_X = 26;

const $ = (id) => document.getElementById(id);
const fmt = (n) => (n === undefined || n === null ? '0' : Number(n).toLocaleString('en-US'));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ---------------------------------------------------------- 状态 */
const state = {
  moves: [],
  fen: START_FEN,
  side: 'red',
  legal: [],
  pieces: [],
  selected: null,
  lastMove: null,
  lastCn: '',
  evalScore: 0,
  inCheck: false,
  status: null,
  autoReply: true,
  demo: false,
  busy: false,          // 正在搜索并播放动画
  moving: false,        // 正在落子
  final: null,
  resolve: null,
  queue: [],
  searchDone: true,
  traceLimit: 9000,
  traced: 0,
  nodes: new Map(),
  roots: [],
  lastNode: null,
  dirty: true,
  speed: 80,
  depth: 4,
  cam: { x: 0, y: 0, zoom: 1, tx: 0, ty: 0, tzoom: 1 },
  follow: true,
  pauseUntil: 0,
  cutPaused: false,
  maxPly: 0,
  suggestion: null,
  pv: [],
  stats: { depth: 0, nodes: 0, cutEvents: 0, cutMoves: 0, tt: 0, time: 0, nps: 0 },
};

/* ---------------------------------------------------------- 棋盘 */
const svg = $('board');

function buildBoard() {
  const parts = [];
  parts.push(`<defs>
    <radialGradient id="wood" cx="42%" cy="30%" r="85%">
      <stop offset="0%" stop-color="#e3cfa6"/><stop offset="55%" stop-color="#d3ba8c"/>
      <stop offset="100%" stop-color="#b99a68"/>
    </radialGradient>
    <radialGradient id="pcRed" cx="35%" cy="30%" r="75%">
      <stop offset="0%" stop-color="#fbf3e2"/><stop offset="70%" stop-color="#efe2c8"/>
      <stop offset="100%" stop-color="#dcc9a4"/>
    </radialGradient>
    <radialGradient id="pcBlk" cx="35%" cy="30%" r="75%">
      <stop offset="0%" stop-color="#f4ecd9"/><stop offset="70%" stop-color="#e4d6ba"/>
      <stop offset="100%" stop-color="#cfbc9a"/>
    </radialGradient>
    <filter id="soft" x="-40%" y="-40%" width="180%" height="180%">
      <feDropShadow dx="0" dy="2" stdDeviation="2.2" flood-color="#2a1c0c" flood-opacity=".38"/>
    </filter>
  </defs>`);
  parts.push(`<rect x="0" y="0" width="532" height="588" fill="url(#wood)"/>`);
  parts.push(`<rect x="1" y="1" width="530" height="586" fill="none" stroke="rgba(70,45,20,.55)" stroke-width="2"/>`);
  parts.push(`<rect x="28" y="28" width="476" height="532" fill="none" stroke="rgba(70,45,20,.45)" stroke-width="1.2"/>`);

  const line = (x1, y1, x2, y2, w = 1) =>
    `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="rgba(64,42,18,.62)" stroke-width="${w}"/>`;

  for (let y = 0; y <= 9; y++) parts.push(line(sx(0), sy(y), sx(8), sy(y)));
  parts.push(line(sx(0), sy(0), sx(0), sy(9)));
  parts.push(line(sx(8), sy(0), sx(8), sy(9)));
  for (let x = 1; x <= 7; x++) {
    parts.push(line(sx(x), sy(0), sx(x), sy(4)));
    parts.push(line(sx(x), sy(5), sx(x), sy(9)));
  }
  parts.push(line(sx(3), sy(0), sx(5), sy(2)));
  parts.push(line(sx(5), sy(0), sx(3), sy(2)));
  parts.push(line(sx(3), sy(9), sx(5), sy(7)));
  parts.push(line(sx(5), sy(9), sx(3), sy(7)));

  const marks = [[0, 3], [2, 3], [4, 3], [6, 3], [8, 3], [0, 6], [2, 6], [4, 6], [6, 6], [8, 6],
                 [1, 2], [7, 2], [1, 7], [7, 7]];
  for (const [mx, my] of marks) {
    const cx = sx(mx), cy = sy(my);
    for (const [dx, dy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
      if ((mx === 0 && dx < 0) || (mx === 8 && dx > 0)) continue;
      const px = cx + dx * 9, py = cy + dy * 9;
      parts.push(line(px, py, px - dx * 6, py));
      parts.push(line(px, py, px, py - dy * 6));
    }
  }

  const midY = (sy(4) + sy(5)) / 2 + 5;
  parts.push(`<text x="${sx(2.05)}" y="${midY}" text-anchor="middle" font-family="Songti SC, STSong, Noto Serif SC, serif" font-size="25" fill="rgba(90,58,26,.5)" letter-spacing="4">楚河</text>`);
  parts.push(`<text x="${sx(6.0)}" y="${midY}" text-anchor="middle" font-family="Songti SC, STSong, Noto Serif SC, serif" font-size="25" fill="rgba(90,58,26,.5)" letter-spacing="4">汉界</text>`);

  parts.push(`<g id="hl-layer"></g><g id="pc-layer"></g>`);
  svg.innerHTML = parts.join('');
}

function parseFen(fen) {
  const rows = fen.split(' ')[0].split('/');
  const out = [];
  for (let i = 0; i < 10; i++) {
    const y = 9 - i;
    let x = 0;
    for (const ch of rows[i]) {
      if (ch >= '1' && ch <= '9') { x += +ch; continue; }
      out.push({ ch, x, y, red: ch === ch.toUpperCase(), kind: ch.toLowerCase() });
      x++;
    }
  }
  return out;
}

function renderBoard() {
  const layer = $('pc-layer');
  const hl = $('hl-layer');
  layer.innerHTML = '';
  hl.innerHTML = '';

  if (state.lastMove) {
    const f = state.lastMove.slice(0, 2), t = state.lastMove.slice(2);
    for (const sq of [f, t]) {
      const x = sq.charCodeAt(0) - 97, y = +sq[1];
      hl.innerHTML += `<rect x="${sx(x) - 26}" y="${sy(y) - 26}" width="52" height="52" rx="3"
        fill="rgba(200,69,47,.14)" stroke="rgba(200,69,47,.4)" stroke-width="1"/>`;
    }
  }

  if (state.selected) {
    const x = state.selected.x, y = state.selected.y;
    hl.innerHTML += `<circle cx="${sx(x)}" cy="${sy(y)}" r="28" fill="none"
      stroke="rgba(200,69,47,.9)" stroke-width="2.4"/>`;
  }

  const targets = state.legal
    .filter((m) => state.selected && m.slice(0, 2) === sqName(state.selected))
    .map((m) => m.slice(2));
  for (const t of targets) {
    const x = t.charCodeAt(0) - 97, y = +t[1];
    const occupied = state.pieces.some((p) => p.x === x && p.y === y);
    hl.innerHTML += occupied
      ? `<circle cx="${sx(x)}" cy="${sy(y)}" r="27" fill="rgba(79,157,134,.16)" stroke="rgba(79,157,134,.9)" stroke-width="2.6"/>`
      : `<circle cx="${sx(x)}" cy="${sy(y)}" r="9" fill="rgba(79,157,134,.85)" stroke="rgba(20,40,34,.5)" stroke-width="1"/>`;
  }

  const arriving = state.lastMove ? state.lastMove.slice(2) : null;
  for (const p of state.pieces) {
    const isArrive = arriving && sqName(p) === arriving;
    const char = (p.red ? RED_CHAR : BLK_CHAR)[p.kind];
    const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
    g.setAttribute('class', 'pc' + (isArrive ? ' arrive' : ''));
    g.setAttribute('transform', `translate(${sx(p.x)},${sy(p.y)})`);
    g.innerHTML = `
      <circle r="23" fill="url(#${p.red ? 'pcRed' : 'pcBlk'})" filter="url(#soft)"
        stroke="${p.red ? 'rgba(168,52,36,.75)' : 'rgba(40,32,20,.7)'}" stroke-width="1.6"/>
      <circle r="19.5" fill="none" stroke="${p.red ? 'rgba(168,52,36,.35)' : 'rgba(40,32,20,.3)'}" stroke-width=".9"/>
      <text x="0" y="8.5" text-anchor="middle" font-size="24" font-weight="600"
        font-family="Songti SC, STSong, Noto Serif SC, serif" fill="${p.red ? '#b03423' : '#241d14'}">${char}</text>`;
    layer.appendChild(g);
  }
}

function sqName(p) { return String.fromCharCode(97 + p.x) + p.y; }

/* ---------------------------------------------------------- 服务端 */
function movesParam() { return encodeURIComponent(state.moves.join(',')); }

async function fetchState() {
  const res = await fetch(`/api/state?moves=${movesParam()}`);
  return res.json();
}

function applyState(st) {
  if (st.error) { say('出错了', st.error, 'cut'); return; }
  state.fen = st.fen;
  state.side = st.side;
  state.legal = st.legal;
  state.evalScore = st.eval;
  state.inCheck = st.in_check;
  state.status = st.status;
  state.lastCn = st.last_cn || '';
  state.pieces = parseFen(st.fen);
  state.selected = null;
  state.movesCn = st.moves_cn || [];
  renderBoard();
  renderMoves(state.movesCn);
  updateEvalBar(st.eval);
  updateTurnUI();
  if (st.status) say('棋局结束', st.status, 'cut');
}

function renderMoves(list) {
  const el = $('move-list');
  const count = $('move-count');
  if (!list || !list.length) {
    el.innerHTML = '<li class="moves-empty">还没有走子</li>';
    count.textContent = '0 手';
    return;
  }
  let html = '';
  for (let i = 0; i < list.length; i += 2) {
    html += `<li class="mv-no">${i / 2 + 1}.</li>`;
    html += `<li class="mv-r">${list[i] || ''}</li>`;
    html += `<li class="mv-b">${list[i + 1] || ''}</li>`;
  }
  el.innerHTML = html;
  count.textContent = `${list.length} 手`;
  el.scrollTop = el.scrollHeight;
}

function updateEvalBar(score) {
  const fill = $('eval-fill');
  const clamped = Math.max(-800, Math.min(800, score));
  const pct = Math.abs(clamped) / 800 * 50;
  if (clamped >= 0) {
    fill.style.left = '50%'; fill.style.width = pct + '%';
    fill.classList.remove('neg');
  } else {
    fill.style.left = (50 - pct) + '%'; fill.style.width = pct + '%';
    fill.classList.add('neg');
  }
  $('eval-text').textContent = (score > 0 ? '+' : '') + (score / 100).toFixed(1);
}

function updateTurnUI() {
  const pill = $('turn-pill');
  pill.classList.remove('engine', 'thinking');
  if (state.busy) {
    pill.textContent = '引擎思考中…';
    pill.classList.add('thinking');
  } else if (state.status) {
    pill.textContent = '已结束';
  } else if (state.side === 'red') {
    pill.textContent = '轮到你走';
  } else {
    pill.textContent = '引擎回合';
    pill.classList.add('engine');
  }
  $('last-cn').textContent = state.lastCn || '开局';
}

/* ---------------------------------------------------------- 落子 */
async function playMove(mv) {
  if (state.moving) return;
  state.moving = true;
  state.moves.push(mv);
  state.lastMove = mv;
  state.selected = null;
  const st = await fetchState();
  applyState(st);
  state.moving = false;
  $('btn-suggest').disabled = true;
  if (state.autoReply && !state.demo && state.side === 'black' && !state.status) {
    await sleep(220);
    await engineTurn();
  }
}

/* ---------------------------------------------------------- 搜索 */
function resetTree() {
  state.nodes.clear();
  state.roots = [];
  state.queue = [];
  state.final = null;
  state.traced = 0;
  state.lastNode = null;
  state.dirty = true;
  state.cutPaused = false;
  state.pauseUntil = 0;
  state.stats = { depth: 0, nodes: 0, cutEvents: 0, cutMoves: 0, tt: 0, time: 0, nps: 0 };
  state.cam = { x: 0, y: 0, zoom: 1, tx: 0, ty: 0, tzoom: 1 };
  $('tree-empty').classList.add('hidden');
  $('pause-card').classList.remove('show');
  $('pv-list').innerHTML = '<li class="pv-empty">—</li>';
  $('rank-list').innerHTML = '<div class="cut-empty">尚未搜索</div>';
  $('cut-body').innerHTML = '<div class="cut-empty">还没有发生剪枝</div>';
  $('best-move').textContent = '—';
  $('best-score').textContent = '—';
  $('best-mate').textContent = '';
  updateStatsDom();
}

async function streamSearch() {
  const depth = Math.max(2, Math.min(6, state.depth | 0));
  const res = await fetch(`/api/analyze?moves=${movesParam()}&depth=${depth}&limit=${state.traceLimit}`);
  if (!res.ok || !res.body) throw new Error('分析失败');
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, idx);
      buf = buf.slice(idx + 1);
      if (!line.trim()) continue;
      let ev;
      try { ev = JSON.parse(line); } catch { continue; }
      if (ev.t === 'final') state.final = ev;
      state.queue.push(ev);
    }
  }
  state.searchDone = true;
}

function think() {
  if (state.busy) return Promise.resolve(null);
  resetTree();
  state.busy = true;
  state.searchDone = false;
  updateTurnUI();
  return new Promise((resolve) => {
    state.resolve = resolve;
    streamSearch().catch((err) => {
      say('连接失败', String(err && err.message || err), 'cut');
      state.searchDone = true;
    });
  });
}

async function engineTurn() {
  if (state.busy || state.moving) return;
  if (state.status || state.side !== 'black') return;
  const final = await think();
  if (!final || !final.best) { state.busy = false; updateTurnUI(); return; }
  await sleep(260);
  await playMove(final.best);
  state.busy = false;
  updateTurnUI();
}

/* ---------------------------------------------------------- 自动演示 */
async function demoStep() {
  if (!state.demo || state.busy || state.moving) return;
  if (state.status) { state.demo = false; syncDemoBtn(); say('演示结束', state.status); return; }
  const final = await think();
  if (!state.demo) return;
  if (!final || !final.best) { state.demo = false; syncDemoBtn(); return; }
  await sleep(300);
  await playMove(final.best);
  setTimeout(demoStep, 700);
}

function syncDemoBtn() {
  $('btn-demo').textContent = state.demo ? '停止演示' : '自动演示';
  $('btn-demo').classList.toggle('primary', state.demo);
}

/* ---------------------------------------------------------- 事件 */
function applyEvent(ev, now) {
  switch (ev.t) {
    case 'start':
      state.stats.depth = 0;
      if (ev.book && ev.book.length) {
        say('开局阶段',
            `按定式先只考虑 ${ev.book.length} 个候选着法，这样棋不会乱走`, '');
      } else {
        say('开始思考',
            `${ev.side === 'red' ? '红方' : '黑方'}有 ${ev.legal.length} 种走法，引擎会一个一个试`, '');
      }
      break;
    case 'iter':
      state.stats.depth = ev.d;
      say(`第 ${ev.d} 层`, '先试最可能好的着法；一旦找到足够好的，后面的就不用算了');
      state.nodes.clear();
      state.roots = [];
      state.lastNode = null;
      state.focusNode = null;
      state.maxPly = 0;
      state.dirty = true;
      break;
    case 'n': {
      state.stats.nodes++;
      state.traced++;
      const n = {
        id: ev.i, parentId: ev.p, ply: ev.l, move: ev.m, cn: ev.cn || '',
        score: null, best: '', cut: 0, cutMoves: [], tt: false,
        x: 0, y: ev.l * ROW_H, rx: 0, ry: ev.l * ROW_H,
        children: [], born: performance.now(), open: true,
      };
      state.nodes.set(n.id, n);
      const parent = state.nodes.get(n.parentId);
      if (parent) parent.children.push(n);
      else state.roots.push(n);
      state.lastNode = n;
      state.maxPly = Math.max(state.maxPly, ev.l);
      if (n.ply === 1) state.focusNode = n;
      state.dirty = true;
      if (n.ply === 1 && n.cn) {
        say(`正在验证「${n.cn}」`, '假设走这一步，再看对手怎么应');
      }
      break;
    }
    case 's': {
      const n = state.nodes.get(ev.i);
      if (n) { n.score = ev.v; n.best = ev.m; n.open = false; }
      break;
    }
    case 'h': {
      const n = state.nodes.get(ev.i);
      if (n) { n.tt = true; state.stats.tt++; }
      break;
    }
    case 'c': {
      const n = state.nodes.get(ev.i);
      state.stats.cutEvents++;
      state.stats.cutMoves += ev.n;
      if (n) { n.cut = ev.n; n.cutMoves = ev.m || []; }
      const label = n && n.cn ? n.cn : '这一步';
      say(`「${label}」走不通`, `剩下 ${ev.n} 种应对不用再算了 —— 这就是剪枝`, 'cut');
      showCut(n, ev);
      if (!state.cutPaused) {
        state.cutPaused = true;
        state.pauseUntil = performance.now() + 1800;
        showPauseCard(ev);
      }
      break;
    }
    case 'iter_done': {
      state.pv = ev.pv || [];
      state.pvCn = ev.pv_cn || [];
      renderPv();
      markPvPath();
      const bestCn = findCnByCoord(ev.m);
      say(`第 ${ev.d} 层算完`, bestCn ? `目前最好的是「${bestCn}」（${fmtScore(ev.v)}）` : '继续加深');
      break;
    }
    case 'final': {
      state.stats.time = ev.time;
      state.stats.nps = ev.nps;
      state.stats.nodes = ev.nodes;
      if (ev.pv && ev.pv.length) {
        state.pv = ev.pv;
        state.pvCn = ev.pv_cn || [];
        renderPv();
      }
      showBest(ev);
      renderRank(ev.root || []);
      state.suggestion = ev.best;
      if (ev.best) {
        say(`它选了「${ev.best_cn || ev.best}」`,
            `评估 ${fmtScore(ev.score)} · 共看了 ${fmt(ev.nodes)} 个局面`);
      }
      break;
    }
    case 'error':
      say('搜索出错', ev.msg, 'cut');
      break;
  }
}

function findCnByCoord(coord) {
  if (!coord) return '';
  for (const n of state.nodes.values()) {
    if (n.ply === 1 && n.move === coord && n.cn) return n.cn;
  }
  return '';
}

function fmtScore(v) {
  return (v > 0 ? '+' : '') + (v / 100).toFixed(2);
}

function showPauseCard(ev) {
  const card = $('pause-card');
  $('pause-main').textContent = `× ${ev.n}`;
  card.classList.add('show');
  setTimeout(() => card.classList.remove('show'), 1600);
}

function showBest(ev) {
  $('best-move').textContent = ev.best_cn || ev.best || '—';
  $('best-score').textContent = fmtScore(ev.score);
  $('best-mate').textContent = Math.abs(ev.score) > 29000 ? '将死' : '';
  if (ev.best && state.side === 'red') $('btn-suggest').disabled = false;
}

function renderPv() {
  const el = $('pv-list');
  if (!state.pv || !state.pv.length) { el.innerHTML = '<li class="pv-empty">—</li>'; return; }
  const cns = state.pvCn || [];
  el.innerHTML = state.pv.map((m, i) => `<li>${cns[i] || findCnByCoord(m) || m}</li>`).join('');
}

function renderRank(list) {
  const el = $('rank-list');
  if (!list.length) { el.innerHTML = '<div class="cut-empty">尚未搜索</div>'; return; }
  const top = list.slice(0, 6);
  const max = Math.max(...top.map((x) => Math.abs(x[2])), 1);
  el.innerHTML = top.map(([cn, mv, s], i) => `
    <div class="rank-row ${i === 0 ? 'best' : ''}">
      <span>${cn || mv}</span>
      <span class="rank-bar"><i style="width:${Math.min(100, Math.abs(s) / max * 100)}%"></i></span>
      <span class="rank-val">${fmtScore(s)}</span>
    </div>`).join('');
}

function showCut(node, ev) {
  const body = $('cut-body');
  const tags = (ev.m || []).slice(0, 8).map((m) => `<span class="cut-tag">${m}</span>`).join('');
  const more = ev.n > 8 ? `<span class="cut-count">+${ev.n - 8}</span>` : '';
  const where = node && node.cn ? `「${node.cn}」之后，` : '';
  body.innerHTML = `<div style="width:100%;font-family:var(--mono);font-size:10px;color:var(--paper-mute);margin-bottom:2px">
      ${where}剩余 <b style="color:var(--cinnabar-soft)">${ev.n}</b> 着无需再算
    </div>${tags}${more}`;
  const flash = $('cut-flash');
  if (node) {
    const p = worldToScreen(node.x, node.y);
    flash.style.setProperty('--fx', p.x + 'px');
    flash.style.setProperty('--fy', p.y + 'px');
  }
  flash.classList.remove('on');
  void flash.offsetWidth;
  flash.classList.add('on');
}

/* ---------------------------------------------------------- 旁白 */
const SAY_DEFAULT = ['准备好了', '点棋盘上的红子再点绿点走棋，或者按「引擎思考」看它算棋。'];
let sayTimer = null;
let lastRootSay = 0;
function say(title, sub, kind) {
  const t = $('narr-title');
  t.textContent = title;
  t.classList.toggle('cut', kind === 'cut');
  if (sub !== undefined) $('narr-sub').textContent = sub;
  clearTimeout(sayTimer);
  if (kind === 'cut') {
    sayTimer = setTimeout(() => t.classList.remove('cut'), 2500);
  }
}

/* ---------------------------------------------------------- 搜索树绘制 */
const canvas = $('tree');
const ctx = canvas.getContext('2d');
let viewW = 0, viewH = 0, dpr = 1;

function resizeCanvas() {
  const rect = canvas.parentElement.getBoundingClientRect();
  dpr = Math.min(window.devicePixelRatio || 1, 2);
  viewW = rect.width;
  viewH = rect.height;
  canvas.width = Math.round(viewW * dpr);
  canvas.height = Math.round(viewH * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  state.dirty = true;
}

function layoutTree() {
  let leaf = 0;
  const place = (n) => {
    if (!n.children.length) { n.x = leaf++ * STEP_X; return n.x; }
    let sum = 0;
    for (const c of n.children) sum += place(c);
    n.x = sum / n.children.length;
    return n.x;
  };
  for (const r of state.roots) place(r);
  state.dirty = false;
}

function worldToScreen(wx, wy) {
  const cam = state.cam;
  return { x: (wx - cam.x) * cam.zoom + viewW / 2, y: (wy - cam.y) * cam.zoom + viewH / 2 };
}

function drawTree(now) {
  ctx.clearRect(0, 0, viewW, viewH);
  if (!state.roots.length) return;
  const cam = state.cam;
  if (state.follow) {
    // 纵向：把整棵树的高度塞进画布；横向：跟着当前正在验证的那一步走
    const focus = state.focusNode || state.lastNode;
    if (focus) cam.tx = focus.x;
    const depth = Math.max(1, state.maxPly);
    const treeH = depth * ROW_H;
    cam.tzoom = Math.max(0.42, Math.min(1.9, (viewH - 96) / treeH));
    cam.ty = treeH / 2;
  }
  cam.x += (cam.tx - cam.x) * 0.12;
  cam.y += (cam.ty - cam.y) * 0.12;
  cam.zoom += (cam.tzoom - cam.zoom) * 0.12;

  const z = cam.zoom;
  const left = cam.x - viewW / 2 / z - 60;
  const right = cam.x + viewW / 2 / z + 60;

  for (const n of state.nodes.values()) {
    if (!n.parentId) continue;
    if (n.x < left || n.x > right) continue;
    const p = state.nodes.get(n.parentId);
    if (!p) continue;
    const a = worldToScreen(p.x, p.y);
    const b = worldToScreen(n.x, n.y);
    if (n.pv) { ctx.strokeStyle = 'rgba(214,164,86,.9)'; ctx.lineWidth = 2; }
    else {
      ctx.strokeStyle = n.cut ? 'rgba(200,69,47,.28)' : (n.open ? 'rgba(233,223,201,.15)' : 'rgba(233,223,201,.08)');
      ctx.lineWidth = 1;
    }
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
  }

  for (const n of state.nodes.values()) {
    if (n.x < left || n.x > right) continue;
    const p = worldToScreen(n.x, n.y);
    if (p.y < -30 || p.y > viewH + 30) continue;
    drawNode(n, p, z, now);
  }
}

function nodeColor(n) {
  if (n.score === null) return 'rgba(233,223,201,.3)';
  const red = n.score * (n.ply % 2 === 0 ? 1 : -1);
  if (red > 40) return 'rgba(79,157,134,.95)';
  if (red < -40) return 'rgba(200,69,47,.95)';
  return 'rgba(176,141,87,.95)';
}

function drawNode(n, p, z, now) {
  const isRoot = !n.parentId;
  let r = (isRoot ? 9 : 4.0) * Math.max(0.8, Math.min(1.6, z));
  if (n.cut) r *= 1.2;
  const age = Math.min(1, (now - n.born) / 240);
  const pop = 0.45 + 0.55 * age;

  if (n.cut) {
    ctx.beginPath();
    ctx.arc(p.x, p.y, r * 4, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(200,69,47,.10)';
    ctx.fill();
  }
  if (n === state.lastNode) {
    ctx.beginPath();
    ctx.arc(p.x, p.y, r * 2.1, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(233,223,201,.35)';
    ctx.lineWidth = 1;
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.arc(p.x, p.y, r * pop, 0, Math.PI * 2);
  ctx.fillStyle = nodeColor(n);
  ctx.fill();

  if (n.tt) {
    ctx.beginPath();
    ctx.arc(p.x, p.y, r * pop + 2.4, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(79,157,134,.55)';
    ctx.stroke();
  }
  if (n.pv) {
    ctx.beginPath();
    ctx.arc(p.x, p.y, r * pop + 3.2, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(214,164,86,.95)';
    ctx.lineWidth = 1.6;
    ctx.stroke();
  }

  if (n.cut) {
    const count = Math.min(n.cutMoves.length || Math.min(n.cut, 6), 8);
    const gap = 9 * Math.min(1.4, z);
    for (let i = 0; i < count; i++) {
      const gx = p.x + r + 6 + i * gap;
      const gy = p.y + r + 5;
      const s = 2.4;
      ctx.strokeStyle = `rgba(200,69,47,${0.65 - i * 0.06})`;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(gx - s, gy - s); ctx.lineTo(gx + s, gy + s);
      ctx.moveTo(gx + s, gy - s); ctx.lineTo(gx - s, gy + s);
      ctx.stroke();
    }
  }

  // 中文着法标注
  if (n.cn && n.ply >= 1 && n.ply <= 2 && z >= 0.85) {
    ctx.font = `${Math.round(9 * Math.min(1.4, z))}px "Songti SC", "STSong", serif`;
    ctx.fillStyle = n.cut ? 'rgba(224,100,76,.8)' : 'rgba(233,223,201,.55)';
    ctx.textAlign = 'center';
    ctx.fillText(n.cn, p.x, p.y + r + 13);
  }
}

function markPvPath() {
  for (const n of state.nodes.values()) n.pv = false;
  let node = state.roots[0];
  let guard = 0;
  while (node && guard++ < 32) {
    node.pv = true;
    const best = node.best;
    if (!best) break;
    node = node.children.find((c) => c.move === best);
  }
}

/* ---------------------------------------------------------- 仪表 */
function updateStatsDom() {
  const s = state.stats;
  $('m-nodes').textContent = fmt(s.nodes);
  $('m-cut').textContent = fmt(s.cutEvents);
  $('m-cutmoves').textContent = fmt(s.cutMoves);
  $('m-depth').textContent = s.depth || 0;
  $('m-time').textContent = (s.time || 0).toFixed(2);
  $('m-nps').textContent = fmt(s.nps);
  $('trace-info').textContent = state.traced
    ? `已画 ${fmt(state.traced)} 个局面${state.traced >= state.traceLimit ? '（已达上限）' : ''}`
    : '尚未开始';
}

/* ---------------------------------------------------------- 主循环 */
function tick(now) {
  const paused = now < state.pauseUntil;
  let n = paused ? 0 : state.speed;
  let consumed = false;
  while (n-- > 0) {
    const ev = state.queue.shift();
    if (!ev) break;
    applyEvent(ev, now);
    consumed = true;
  }
  if (state.queue.length === 0 && state.searchDone && state.busy) {
    state.busy = false;
    state.searchDone = false;
    const r = state.resolve;
    state.resolve = null;
    updateStatsDom();
    updateTurnUI();
    if (r) r(state.final);
  }
  if (state.dirty) layoutTree();
  drawTree(now);
  if (consumed) updateStatsDom();
  requestAnimationFrame(tick);
}

/* ---------------------------------------------------------- 控件 */
async function onThink() {
  if (state.busy) return;
  const engineTurnNow = state.side === 'black' && !state.status;
  $('btn-think').disabled = true;
  const final = await think();
  $('btn-think').disabled = false;
  if (engineTurnNow && final && final.best) {
    await sleep(250);
    await playMove(final.best);
    state.busy = false;
    updateTurnUI();
  } else if (final && final.best) {
    say('分析完成', `建议走「${final.best_cn || final.best}」；想让它走就点右边的「按建议走棋」`);
    updateTurnUI();
  }
}

async function onSuggest() {
  if (!state.suggestion || state.busy) return;
  await playMove(state.suggestion);
}

function newGame() {
  if (state.busy) return;
  state.demo = false;
  syncDemoBtn();
  state.moves = [];
  state.lastMove = null;
  state.lastCn = '';
  state.suggestion = null;
  resetTree();
  $('tree-empty').classList.remove('hidden');
  $('pause-card').classList.remove('show');
  fetchState().then(applyState);
  say(...SAY_DEFAULT);
}

async function undo() {
  if (state.busy || !state.moves.length) return;
  state.demo = false;
  syncDemoBtn();
  // 退回到“轮到你走”的局面：偶数手数时撤销一整回合，奇数手数时只撤一手
  const back = state.moves.length % 2 === 0 ? 2 : 1;
  state.moves.splice(Math.max(0, state.moves.length - back), back);
  state.lastMove = state.moves[state.moves.length - 1] || null;
  applyState(await fetchState());
}

function toggleFlip() {
  FLIP = !FLIP;
  buildBoard();
  renderBoard();
}

async function compare() {
  const modal = $('compare-modal');
  modal.classList.add('show');
  const body = $('compare-body');
  body.innerHTML = '<div class="compare-loading">正在统计，请稍候…</div>';
  try {
    const res = await fetch(`/api/compare?moves=${movesParam()}&depth=3`);
    const d = await res.json();
    if (d.error) { body.innerHTML = `<div class="compare-loading">${d.error}</div>`; return; }
    const max = Math.max(d.full, d.pruned, 1);
    body.innerHTML = `
      <div class="cmp-row">
        <span class="cmp-label">不剪枝</span>
        <span class="cmp-bar full"><i data-w="${d.full / max * 100}"></i></span>
        <span class="cmp-num">${fmt(d.full)}</span>
      </div>
      <div class="cmp-row">
        <span class="cmp-label">alpha-beta</span>
        <span class="cmp-bar pruned"><i data-w="${d.pruned / max * 100}"></i></span>
        <span class="cmp-num">${fmt(d.pruned)}</span>
      </div>
      <div class="cmp-verdict">同样的深度，少算了 <b>${(d.ratio * 100).toFixed(1)}%</b> 的局面</div>`;
    requestAnimationFrame(() => {
      body.querySelectorAll('.cmp-bar i').forEach((el) => { el.style.width = el.dataset.w + '%'; });
    });
    $('compare-note').textContent =
      `深度 ${d.depth}：不剪枝要遍历完整博弈树（${fmt(d.full)} 个局面），` +
      `开了 alpha-beta 只访问 ${fmt(d.pruned)} 个。深度每加一层，这个差距还会拉大。`;
  } catch (err) {
    body.innerHTML = `<div class="compare-loading">统计失败：${err.message}</div>`;
  }
}

/* ---------------------------------------------------------- 棋盘交互 */
function onBoardClick(e) {
  if (state.busy || state.moving) return;
  const pt = svg.createSVGPoint();
  pt.x = e.clientX;
  pt.y = e.clientY;
  const local = pt.matrixTransform(svg.getScreenCTM().inverse());
  let x = Math.round((local.x - B.ox) / B.cell);
  let y = Math.round((local.y - B.oy) / B.cell);
  if (FLIP) { x = 8 - x; } else { y = 9 - y; }
  if (x < 0 || x > 8 || y < 0 || y > 9) return;
  if (state.side !== 'red') { say('等一下', '现在轮到引擎走，可以让它先走完'); return; }

  const target = sqName({ x, y });
  const piece = state.pieces.find((p) => p.x === x && p.y === y);

  if (state.selected) {
    const mv = sqName(state.selected) + target;
    if (state.legal.includes(mv)) { playMove(mv); return; }
  }
  if (piece && piece.red) {
    state.selected = { x, y };
    renderBoard();
    const cnt = state.legal.filter((m) => m.slice(0, 2) === target).length;
    say(`选中「${(RED_CHAR[piece.kind])}」`, cnt ? `有 ${cnt} 个绿点可以走` : '这个子暂时没有可走的点', '');
  } else {
    state.selected = null;
    renderBoard();
  }
}

/* ---------------------------------------------------------- 绑定 */
function bind() {
  $('btn-think').addEventListener('click', onThink);
  $('btn-suggest').addEventListener('click', onSuggest);
  $('btn-new').addEventListener('click', newGame);
  $('btn-undo').addEventListener('click', undo);
  $('btn-flip').addEventListener('click', toggleFlip);
  $('btn-compare').addEventListener('click', compare);
  $('btn-demo').addEventListener('click', () => {
    state.demo = !state.demo;
    syncDemoBtn();
    if (state.demo) { say('自动演示', '引擎自己下自己，上面会一直解释它在想什么'); demoStep(); }
    else say('已停止演示', '');
  });
  $('btn-help').addEventListener('click', () => $('help-modal').classList.add('show'));
  $('btn-start').addEventListener('click', () => $('help-modal').classList.remove('show'));
  $('compare-close').addEventListener('click', () => $('compare-modal').classList.remove('show'));
  $('compare-modal').addEventListener('click', (e) => {
    if (e.target === $('compare-modal')) $('compare-modal').classList.remove('show');
  });

  $('depth').addEventListener('input', (e) => {
    state.depth = +e.target.value;
    $('depth-val').textContent = state.depth;
  });
  $('speed').addEventListener('input', (e) => {
    state.speed = +e.target.value;
    $('speed-val').textContent = state.speed;
  });
  $('auto-reply').addEventListener('change', (e) => {
    state.autoReply = e.target.checked;
  });

  svg.addEventListener('click', onBoardClick);
  canvas.addEventListener('wheel', (e) => {
    e.preventDefault();
    state.follow = false;
    state.cam.tzoom = Math.max(0.12, Math.min(2.6, state.cam.tzoom * Math.exp(-e.deltaY * 0.0015)));
  }, { passive: false });

  let drag = null;
  canvas.addEventListener('pointerdown', (e) => {
    drag = { x: e.clientX, y: e.clientY, cx: state.cam.tx, cy: state.cam.ty };
    state.follow = false;
    canvas.classList.add('dragging');
  });
  window.addEventListener('pointermove', (e) => {
    if (!drag) return;
    state.cam.tx = drag.cx - (e.clientX - drag.x) / state.cam.tzoom;
    state.cam.ty = drag.cy - (e.clientY - drag.y) / state.cam.tzoom;
  });
  window.addEventListener('pointerup', () => { drag = null; canvas.classList.remove('dragging'); });
  canvas.addEventListener('dblclick', () => { state.follow = true; state.cam.tzoom = 1; });
  window.addEventListener('keydown', (e) => {
    if (e.code === 'Space') { e.preventDefault(); onThink(); }
  });
  window.addEventListener('resize', resizeCanvas);
}

/* ---------------------------------------------------------- 启动 */
function init() {
  if (new URLSearchParams(location.search).get("intro") === "0") {
    $("help-modal").classList.remove("show");
  }
  buildBoard();
  state.pieces = parseFen(START_FEN);
  resizeCanvas();
  bind();
  syncDemoBtn();
  say(...SAY_DEFAULT);
  renderBoard();
  fetchState().then((st) => { applyState(st); });
  requestAnimationFrame(tick);
}

init();
