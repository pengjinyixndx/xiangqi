/* 象棋前端冒烟测试：用最小 DOM 桩跑 web/app.js，抓运行时错误。
   用法： node tools/dom_smoke.cjs   （需要先启动 python app.py） */
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const BASE = 'http://127.0.0.1:8619';
const html = fs.readFileSync(path.join(__dirname, '..', 'web', 'index.html'), 'utf8');
const ids = new Set([...html.matchAll(/id="([^"]+)"/g)].map((m) => m[1]));
['pc-layer', 'hl-layer'].forEach((x) => ids.add(x));

const errors = [];
const els = new Map();

class ClassList {
  constructor() { this.s = new Set(); }
  add(...c) { c.forEach((x) => this.s.add(x)); }
  remove(...c) { c.forEach((x) => this.s.delete(x)); }
  contains(c) { return this.s.has(c); }
  toggle(c, force) {
    const on = force === undefined ? !this.s.has(c) : !!force;
    on ? this.s.add(c) : this.s.delete(c);
    return on;
  }
}

class El {
  constructor(tag = 'div', id = '') {
    this.tagName = tag; this.id = id; this.classList = new ClassList();
    this.style = new Proxy({}, {
      get: (t, k) => (k === 'setProperty' ? () => {} : t[k]),
      set: (t, k, v) => { t[k] = v; return true; },
    });
    this.dataset = {}; this._html = ''; this.textContent = '';
    this.children = []; this.handlers = {};
    this.width = 900; this.height = 620; this.offsetWidth = 900;
    this.value = ''; this.checked = false; this.disabled = false;
  }
  set innerHTML(v) { this._html = v; }
  get innerHTML() { return this._html; }
  addEventListener(t, fn) { (this.handlers[t] ||= []).push(fn); }
  appendChild(c) { this.children.push(c); return c; }
  setAttribute(k, v) { this[k] = v; }
  removeAttribute(k) { delete this[k]; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
  getBoundingClientRect() { return { width: 900, height: 620, left: 0, top: 0, right: 0, bottom: 0 }; }
  getContext() { return ctxStub; }
  createSVGPoint() { const p = { x: 0, y: 0, matrixTransform: () => ({ x: p.x, y: p.y }) }; return p; }
  getScreenCTM() { return { inverse: () => ({}) }; }
  get parentElement() { return this._parent || (this._parent = new El()); }
  set parentElement(v) { this._parent = v; }
}

const ctxStub = new Proxy({
  createRadialGradient: () => ({ addColorStop() {} }),
  measureText: () => ({ width: 10 }),
  setTransform() {}, clearRect() {}, beginPath() {}, arc() {}, fill() {}, stroke() {},
  moveTo() {}, lineTo() {}, fillText() {},
}, { get: (t, k) => (k in t ? t[k] : () => {}), set: (t, k, v) => { t[k] = v; return true; } });

const doc = {
  getElementById: (id) => {
    if (!ids.has(id)) return null;
    if (!els.has(id)) els.set(id, new El('div', id));
    return els.get(id);
  },
  createElementNS: (_n, t) => new El(t),
  createElement: (t) => new El(t),
  addEventListener() {},
  body: new El('body'),
};

const rafQueue = [];
let now = 0;
const win = {
  devicePixelRatio: 1,
  addEventListener() {},
  requestAnimationFrame: (cb) => { rafQueue.push(cb); return 0; },
};

const sandbox = {
  document: doc, window: win, fetch: (u, o) => fetch(BASE + u, o), TextDecoder,
  performance: { now: () => now }, requestAnimationFrame: win.requestAnimationFrame,
  console, setTimeout, clearTimeout,
  URL, URLSearchParams, JSON, Math, Date, Promise, Set, Map, Error, Object, Array, Number, String,
  location: { search: '' },
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
process.on('unhandledRejection', (e) => errors.push('rejection: ' + (e && e.stack || e)));

async function frames(n) {
  for (let i = 0; i < n; i++) {
    now += 16;
    const cb = rafQueue.shift();
    if (!cb) break;
    try { cb(now); } catch (e) { errors.push('tick: ' + e.stack); break; }
    await new Promise((r) => setTimeout(r, 0));
  }
}

const $ = (id) => doc.getElementById(id);

(async () => {
  try {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'web', 'app.js'), 'utf8'),
                    sandbox, { filename: 'app.js' });
  } catch (e) {
    errors.push('load: ' + e.stack);
  }
  await new Promise((r) => setTimeout(r, 600));
  await frames(20);
  console.log('[1] 首屏渲染:', errors.length ? '失败' : 'OK');
  console.log('    回合提示:', $('turn-pill').textContent);

  $('depth').handlers.input[0]({ target: { value: '2' } });
  console.log('[2] 棋谱初始:', $('move-list').innerHTML.slice(0, 30));

  $('btn-think').handlers.click[0]();

  for (let i = 0; i < 300; i++) {
    await new Promise((r) => setTimeout(r, 30));
    await frames(10);
    if ($('turn-pill').textContent !== '引擎思考中…' && $('m-nodes').textContent !== '') break;
  }
  console.log('[3] 思考后状态:', $('turn-pill').textContent);
  console.log('    推荐:', $('best-move').textContent, '| 指标:', $('m-nodes').textContent,
              '节点 | 剪掉', $('m-cutmoves').textContent, '着');
  console.log('    台词:', $('narr-title').textContent);

  console.log(errors.length ? 'ERRORS:\n' + errors.join('\n---\n') : '[OK] 无运行时错误');
})().catch((e) => { console.log('FATAL', (e && e.stack) || e); process.exitCode = 1; });
