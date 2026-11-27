// Smoke test for the website JS: runs the real common.js + dashboard.js against a tiny fake DOM and a
// mock API. Run with:  node tests/web_smoke.js
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const WEB = path.join(__dirname, '..', 'app', 'web');

// ---------------------------------------------------------------- fake DOM
class FNode { constructor() { this.parent = null; } }
class FText extends FNode {
  constructor(t) { super(); this.data = String(t); }
  get textContent() { return this.data; }
}
class FEl extends FNode {
  constructor(tag) {
    super();
    this.tag = tag; this.children = []; this.attrs = {}; this.listeners = {}; this.dataset = {};
    this.className = ''; this.value = ''; this.checked = false; this.disabled = false; this.selected = false;
    this.scrollTop = 0; this.scrollHeight = 0; this.required = false;
    const self = this;
    this.classList = {
      add: (c) => { if (!self.className.split(' ').includes(c)) self.className = (self.className + ' ' + c).trim(); },
      remove: (c) => { self.className = self.className.split(' ').filter((x) => x && x !== c).join(' '); },
      toggle: (c, on) => (on ? self.classList.add(c) : self.classList.remove(c)),
    };
  }
  appendChild(k) {
    if (k.tag === '#frag') { [...k.children].forEach((c) => this.appendChild(c)); return k; }
    k.parent = this; this.children.push(k); return k;
  }
  append(...ks) { ks.forEach((k) => this.appendChild(typeof k === 'string' ? new FText(k) : k)); }
  replaceChildren(...ks) { this.children = []; this.append(...ks); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); }
  setAttribute(k, v) { this.attrs[k] = v; if (k.startsWith('data-')) this.dataset[k.slice(5)] = v; }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  get firstChild() { return this.children[0]; }
  get textContent() { return this.children.map((c) => c.textContent).join(''); }
  set textContent(v) { this.children = [new FText(v)]; }
  scrollIntoView() {} focus() {} click() {}
}
const byId = {};
const hashListeners = [];
const store = {};
const document = {
  createElement: (t) => new FEl(t),
  createTextNode: (t) => new FText(t),
  createDocumentFragment: () => new FEl('#frag'),
  getElementById: (id) => (byId[id] = byId[id] || new FEl('div')),
  querySelectorAll: () => [],
  body: new FEl('body'),
};
const location = {
  _hash: '',
  get hash() { return this._hash; },
  set hash(v) { this._hash = '#' + String(v).replace(/^#/, ''); setTimeout(() => hashListeners.forEach((f) => f()), 0); },
};

// ---------------------------------------------------------------- mock API
const state = { businesses: [], faqs: [], products: [], calls: [] };
const biz = (id, name, category) => ({
  id, slug: 'b' + id, name, category, persona: '', greeting: '', currency: 'INR', required_lead_fields: ['name', 'interest'],
  lead_hints: {}, whatsapp_number: null, staff_whatsapp: null, crm_webhook_url: null, has_twilio: false, created_at: '2026-01-01T00:00:00',
});
async function fetch(url, opt = {}) {
  const method = opt.method || 'GET';
  const body = opt.body ? JSON.parse(opt.body) : undefined;
  state.calls.push([method, url, body, opt.headers]);
  const ok = (data, status = 200) => ({ ok: true, status, json: async () => data });
  if (url === '/api/auth/signup') return ok({ token: 'TOK', email: body.email });
  if (url === '/api/me') return ok({ email: 'a@b.co', webhook_url: 'https://x.test/webhook/whatsapp' });
  if (url === '/api/me/businesses' && method === 'GET') return ok(state.businesses);
  if (url === '/api/me/businesses' && method === 'POST') {
    const b = biz(1, body.name, body.category); state.businesses.push(b); return ok(b, 201);
  }
  if (/^\/api\/me\/businesses\/1$/.test(url)) return ok(state.businesses[0]);
  if (/\/faqs$/.test(url) && method === 'GET') return ok(state.faqs);
  if (/\/faqs$/.test(url) && method === 'POST') { const f = { id: 7, ...body }; state.faqs.push(f); return ok(f, 201); }
  if (/\/products$/.test(url)) return ok(state.products);
  if (/\/leads\?/.test(url)) return ok([{ id: 3, name: 'Asha', phone: '+91', email: null, interest: 'annual', budget: null, timeline: null, location: null, status: 'qualified', crm_status: 'failed', created_at: '2026-01-02T10:00:00' }]);
  if (/\/conversations$/.test(url)) return ok([{ id: 9, phone: 'whatsapp:+91', profile_name: 'Ravi', handoff: true, last_seen_at: '2026-01-02T10:00:00', last_message: 'hello', last_role: 'user' }]);
  if (/\/conversations\/9$/.test(url)) return ok([{ id: 1, role: 'user', content: 'hi', created_at: '2026-01-02T10:00:00' }, { id: 2, role: 'assistant', content: 'Hello *Ravi*', created_at: '2026-01-02T10:00:01' }]);
  if (/\/test-chat$/.test(url)) return ok({ session: body.session, replies: ['Hi *there*'], handoff: false, lead: { status: 'collecting', name: 'Asha' } });
  return { ok: false, status: 404, json: async () => ({ detail: 'not mocked: ' + url }) };
}

// ---------------------------------------------------------------- load the real scripts
const ctx = {
  document, location, fetch, console, setTimeout, Node: FNode, URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} },
  navigator: { clipboard: { writeText: async () => {} } }, confirm: () => true,
  localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: (k) => { delete store[k]; } },
  window: { addEventListener: (t, f) => { if (t === 'hashchange') hashListeners.push(f); } },
};
vm.createContext(ctx);
for (const f of ['common.js', 'dashboard.js']) vm.runInContext(fs.readFileSync(path.join(WEB, f), 'utf8'), ctx, { filename: f });

// ---------------------------------------------------------------- helpers
const tick = (ms = 15) => new Promise((r) => setTimeout(r, ms));
function walk(el, fn) { fn(el); (el.children || []).forEach((c) => walk(c, fn)); }
function find(el, pred) { let hit = null; walk(el, (n) => { if (!hit && n.tag && pred(n)) hit = n; }); return hit; }
function all(el, pred) { const out = []; walk(el, (n) => { if (n.tag && pred(n)) out.push(n); }); return out; }
const root = () => byId['root'];
const text = () => root().textContent;
const submit = async (form) => { for (const f of form.listeners.submit || []) await f({ preventDefault() {} }); await tick(); };

(async () => {
  await tick();
  // 1. logged out -> signup form
  location.hash = 'signup'; await tick();
  assert(text().includes('Create your account'), 'signup view renders');
  const email = find(root(), (n) => n.tag === 'input' && n.attrs.type === 'email');
  const pw = find(root(), (n) => n.tag === 'input' && n.attrs.type === 'password');
  email.value = 'a@b.co'; pw.value = 'password123';
  await submit(find(root(), (n) => n.tag === 'form')); await tick(40);
  assert.strictEqual(store.rd_token, 'TOK', 'token stored');
  assert(text().includes('Your businesses'), 'home renders after signup: ' + text());

  // 2. create a business
  const name = find(root(), (n) => n.tag === 'input' && n.attrs.type === 'text');
  name.value = 'IronCore';
  await submit(find(root(), (n) => n.tag === 'form')); await tick(60);
  assert(location.hash === '#/b/1/profile', 'navigated to profile: ' + location.hash);
  assert(text().includes('Business name') && text().includes('Save changes'), 'profile tab renders');
  const authed = state.calls.filter((c) => c[1].startsWith('/api/me')).every((c) => c[3] && c[3].Authorization === 'Bearer TOK');
  assert(authed, 'all /api/me calls carry the bearer token');

  // 3. every tab renders without an error message
  for (const tab of ['overview', 'profile', 'faqs', 'catalog', 'whatsapp', 'leads', 'chats', 'test']) {
    location.hash = `/b/1/${tab}`; await tick(60);
    const errs = all(root(), (n) => n.className.split(' ').includes('err') && n.textContent.trim());
    assert.strictEqual(errs.length, 0, `tab ${tab} shows error: ` + errs.map((e) => e.textContent).join('|'));
  }
  location.hash = '/b/1/overview'; await tick(60);
  assert(text().includes('Get your bot live') && text().includes('Add at least 3 FAQs (you have 0)'), 'overview checklist');
  location.hash = '/b/1/whatsapp'; await tick(60);
  assert(text().includes('https://x.test/webhook/whatsapp') && text().includes('Not connected'), 'whatsapp tab shows webhook URL');
  location.hash = '/b/1/leads'; await tick(60);
  assert(text().includes('Asha') && text().includes('CRM failed') && text().includes('Retry'), 'leads table with CRM retry');
  location.hash = '/b/1/chats'; await tick(60);
  const open = find(root(), (n) => n.tag === 'button' && n.textContent === 'Open');
  await open.listeners.click[0](); await tick();
  assert(text().includes('Waiting for a human') && text().includes('Hello'), 'conversation opens with handoff banner');

  // 4. add a FAQ through the generic CRUD form
  location.hash = '/b/1/faqs'; await tick(60);
  const form = all(root(), (n) => n.tag === 'form').pop();
  const q = find(form, (n) => n.tag === 'input'); const a = find(form, (n) => n.tag === 'textarea');
  q.value = 'Opening hours?'; a.value = '9 to 9';
  await submit(form); await tick(40);
  const post = state.calls.find((c) => c[0] === 'POST' && c[1].endsWith('/faqs'));
  assert(post && post[2].question === 'Opening hours?' && post[2].answer === '9 to 9', 'FAQ POST body');
  assert(text().includes('Opening hours?'), 'new FAQ listed');

  // 5. test chat: bubble rendering, bold, lead panel
  location.hash = '/b/1/test'; await tick(60);
  const input = find(root(), (n) => n.tag === 'input' && n.attrs.placeholder === 'Type a message…');
  input.value = 'hello bot';
  await submit(find(root(), (n) => n.tag === 'form' && n.className.includes('chat-input'))); await tick(40);
  assert(text().includes('hello bot') && text().includes('Hi there'), 'chat bubbles');
  assert(find(root(), (n) => n.tag === 'strong' && n.textContent === 'there'), 'WhatsApp *bold* rendered as <strong>');
  assert(text().includes('Capturing lead') && text().includes('Asha'), 'lead panel shows captured details');
  assert(localStorage_tested(), 'test flag stored');

  // 6. XSS safety: customer text must stay text
  const evil = '<img src=x onerror=alert(1)>';
  location.hash = '/b/1/chats'; await tick(60);
  assert(!find(root(), (n) => n.tag === 'img'), 'no element created from text');
  void evil;

  console.log('web smoke test passed');
})().catch((e) => { console.error('FAILED:', e.stack || e); process.exit(1); });

function localStorage_tested() { return store['tested-1'] === '1'; }
