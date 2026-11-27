'use strict';

const CATEGORIES = { gym: 'Gym / fitness', real_estate: 'Real estate', study_abroad: 'Study abroad', retail: 'Retail / shop', other: 'Other' };
const LEAD_FIELD_LIST = ['name', 'email', 'interest', 'budget', 'timeline', 'location', 'notes'];
const LEAD_STATUSES = ['collecting', 'qualified', 'contacted', 'won', 'lost'];

const S = { token: null, email: '', me: null, businesses: [] };
try { S.token = localStorage.getItem('rd_token'); S.email = localStorage.getItem('rd_email') || ''; } catch (_) { /* storage blocked */ }

const root = document.getElementById('root');
const nav = document.getElementById('nav');
const mount = (el) => root.replaceChildren(el);

function setSession(r) {
  S.token = r ? r.token : null;
  S.email = r ? r.email : '';
  try {
    if (r) { localStorage.setItem('rd_token', r.token); localStorage.setItem('rd_email', r.email); }
    else { localStorage.removeItem('rd_token'); localStorage.removeItem('rd_email'); }
  } catch (_) { /* ignore */ }
}

function go(path) {
  if (location.hash === '#' + path) route(); else location.hash = path;
}

function logout() { setSession(null); S.me = null; go('login'); }

const api = (method, path, body) =>
  request(method, path, body, S.token).catch((e) => {
    if (e.status === 401 && S.token) { logout(); }
    throw e;
  });

function fmtDate(s) {
  if (!s) return '';
  const d = new Date(/[zZ]$|[+-]\d\d:?\d\d$/.test(s) ? s : s + 'Z');
  return d.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
}

function money(v, currency) {
  if (v === null || v === undefined) return 'price on request';
  return `${currency || ''} ${Number(v).toLocaleString()}`.trim();
}

function select(options, value, attrs) {
  const el = h('select', attrs || {});
  Object.entries(options).forEach(([k, label]) => el.appendChild(h('option', { value: k, selected: k === value }, label)));
  return el;
}

function renderNav() {
  nav.replaceChildren();
  if (S.token) {
    nav.append(
      h('a', { href: '#/' }, 'My businesses'),
      h('span', { class: 'muted small', text: S.email }),
      h('button', { class: 'btn small secondary', type: 'button', onclick: logout }, 'Log out'),
    );
  } else {
    nav.append(h('a', { href: '/' }, 'Home'));
  }
}

/* ------------------------------------------------------------------ auth */

function renderAuth(mode) {
  const err = h('p', { class: 'err' });
  const email = h('input', { type: 'email', required: true, autocomplete: 'email' });
  const pw = h('input', { type: 'password', required: true, minlength: '8', autocomplete: mode === 'signup' ? 'new-password' : 'current-password' });
  const btn = h('button', { class: 'btn', type: 'submit' }, mode === 'signup' ? 'Create account' : 'Log in');
  const form = h('form', {
    onsubmit: async (e) => {
      e.preventDefault();
      err.textContent = '';
      btn.disabled = true;
      try {
        setSession(await request('POST', '/api/auth/' + mode, { email: email.value, password: pw.value }));
        go('/');
      } catch (ex) {
        err.textContent = ex.message;
      } finally {
        btn.disabled = false;
      }
    },
  },
  h('label', { text: 'Email' }), email,
  h('label', { text: mode === 'signup' ? 'Password (8+ characters)' : 'Password' }), pw,
  err, h('div', { class: 'mt14' }, btn));

  mount(h('div', { class: 'card authbox' },
    h('h2', { text: mode === 'signup' ? 'Create your account' : 'Welcome back' }),
    form,
    h('p', { class: 'small muted mt14' },
      mode === 'signup' ? 'Already have an account? ' : 'New here? ',
      h('a', { href: mode === 'signup' ? '#login' : '#signup' }, mode === 'signup' ? 'Log in' : 'Create an account')),
  ));
}

/* ------------------------------------------------------------------ home */

async function renderHome() {
  mount(h('p', { class: 'muted', text: 'Loading…' }));
  const [me, businesses] = await Promise.all([api('GET', '/api/me'), api('GET', '/api/me/businesses')]);
  S.me = me; S.businesses = businesses;

  const err = h('p', { class: 'err' });
  const name = h('input', { type: 'text', required: true, maxlength: '120', placeholder: 'e.g. IronCore Fitness' });
  const cat = select(CATEGORIES, 'gym');
  const form = h('form', {
    onsubmit: async (e) => {
      e.preventDefault();
      err.textContent = '';
      try {
        const b = await api('POST', '/api/me/businesses', { name: name.value, category: cat.value });
        go(`/b/${b.id}/profile`);
      } catch (ex) { err.textContent = ex.message; }
    },
  },
  h('div', { class: 'row' }, h('div', {}, h('label', { text: 'Business name' }), name), h('div', {}, h('label', { text: 'Type of business' }), cat)),
  err, h('div', { class: 'mt14' }, h('button', { class: 'btn', type: 'submit' }, 'Create business')));

  const cards = businesses.map((b) => h('a', { class: 'card', href: `#/b/${b.id}` },
    h('h3', { text: b.name }),
    h('p', { class: 'muted small', text: CATEGORIES[b.category] || b.category }),
    h('span', { class: 'badge ' + (b.has_twilio ? '' : 'warn'), text: b.has_twilio ? 'WhatsApp connected' : 'Not connected yet' }),
  ));

  mount(h('div', {},
    h('h2', { text: 'Your businesses' }),
    cards.length ? h('div', { class: 'grid' }, cards) : h('p', { class: 'muted', text: 'No businesses yet. Create your first one below.' }),
    h('div', { class: 'card mt20' }, h('h3', { text: 'Add a business' }), form),
  ));
}

/* ------------------------------------------------------------------ business shell */

const TABS = [
  ['overview', 'Overview'], ['profile', 'Profile'], ['faqs', 'FAQs'], ['catalog', 'Catalog'],
  ['whatsapp', 'WhatsApp'], ['leads', 'Leads'], ['chats', 'Chats'], ['test', 'Test your bot'],
];

async function renderBusiness(id, tab) {
  mount(h('p', { class: 'muted', text: 'Loading…' }));
  if (!S.me) S.me = await api('GET', '/api/me');
  const b = await api('GET', `/api/me/businesses/${id}`);
  const content = h('div', {}, h('p', { class: 'muted', text: 'Loading…' }));
  const tabs = h('div', { class: 'dtabs' }, TABS.map(([key, label]) =>
    h('button', { class: 'dtab' + (key === tab ? ' active' : ''), type: 'button', onclick: () => go(`/b/${id}/${key}`) }, label)));

  mount(h('div', {},
    h('p', { class: 'small' }, h('a', { href: '#/' }, '← All businesses')),
    h('h2', { text: b.name }),
    h('span', { class: 'badge gray', text: CATEGORIES[b.category] || b.category }),
    tabs, content));

  const builders = { overview: tabOverview, profile: tabProfile, faqs: tabFaqs, catalog: tabCatalog, whatsapp: tabWhatsapp, leads: tabLeads, chats: tabChats, test: tabTest };
  try {
    content.replaceChildren(await (builders[tab] || tabOverview)(b));
  } catch (e) {
    content.replaceChildren(h('p', { class: 'err', text: e.message }));
  }
}

/* ------------------------------------------------------------------ overview */

async function tabOverview(b) {
  const base = `/api/me/businesses/${b.id}`;
  const [faqs, products, leads] = await Promise.all([api('GET', `${base}/faqs`), api('GET', `${base}/products`), api('GET', `${base}/leads?limit=500`)]);
  let tested = false;
  try { tested = localStorage.getItem('tested-' + b.id) === '1'; } catch (_) { /* ignore */ }

  const items = [
    [(b.persona || '').trim().length >= 40, 'Describe your business (hours, location, policies)', 'profile'],
    [faqs.length >= 3, `Add at least 3 FAQs (you have ${faqs.length})`, 'faqs'],
    [products.length >= 1, `Add your plans, products or listings (${products.length} so far, optional but recommended)`, 'catalog'],
    [tested, 'Chat with your bot in the test panel', 'test'],
    [b.has_twilio, 'Connect your WhatsApp number', 'whatsapp'],
  ];
  const byStatus = {};
  leads.forEach((l) => { byStatus[l.status] = (byStatus[l.status] || 0) + 1; });

  return h('div', { class: 'split' },
    h('div', { class: 'card' }, h('h3', { text: 'Get your bot live' }),
      h('ul', { class: 'checklist' }, items.map(([done, label, tab]) =>
        h('li', {}, h('span', { class: 'tick' + (done ? ' done' : ''), text: done ? '✓' : '' }), h('a', { href: `#/b/${b.id}/${tab}`, text: label })))),
    ),
    h('div', { class: 'card' }, h('h3', { text: 'Leads' }),
      leads.length
        ? h('div', {}, LEAD_STATUSES.filter((s) => byStatus[s]).map((s) => h('p', {}, h('span', { class: 'badge', text: s }), ` ${byStatus[s]}`)))
        : h('p', { class: 'muted', text: 'No leads yet. They appear here as customers share their details.' }),
      h('a', { class: 'btn small secondary', href: `#/b/${b.id}/leads` }, 'View leads'),
    ),
  );
}

/* ------------------------------------------------------------------ profile */

async function tabProfile(b) {
  const err = h('p', { class: 'err' });
  const ok = h('span', { class: 'ok' });
  const name = h('input', { type: 'text', required: true, maxlength: '120', value: b.name });
  const cat = select(CATEGORIES, b.category);
  const greeting = h('input', { type: 'text', maxlength: '600', value: b.greeting, placeholder: 'Hi! Welcome to … How can I help?' });
  const persona = h('textarea', { maxlength: '6000', rows: '9', placeholder: 'Hours, address, services, prices policy, offers, anything the bot may say. It will not invent facts beyond this and your FAQs/catalog.' });
  persona.value = b.persona;
  const currency = h('input', { type: 'text', maxlength: '8', value: b.currency });
  const staff = h('input', { type: 'text', value: b.staff_whatsapp || '', placeholder: '+919876543210 (gets handoff alerts)' });
  const crm = h('input', { type: 'url', value: b.crm_webhook_url || '', placeholder: 'https://hooks.example.com/… (optional)' });
  const boxes = LEAD_FIELD_LIST.map((f) => h('label', { class: 'check' }, h('input', { type: 'checkbox', value: f, checked: b.required_lead_fields.includes(f) }), f));

  const form = h('form', {
    onsubmit: async (e) => {
      e.preventDefault();
      err.textContent = ''; ok.textContent = '';
      const fields = boxes.map((l) => l.firstChild).filter((c) => c.checked).map((c) => c.value);
      try {
        await api('PUT', `/api/me/businesses/${b.id}`, {
          name: name.value, category: cat.value, greeting: greeting.value, persona: persona.value,
          currency: currency.value || 'INR', staff_whatsapp: staff.value.trim() || null,
          crm_webhook_url: crm.value.trim() || null,
          required_lead_fields: fields.length ? fields : null,
          lead_hints: cat.value === b.category ? b.lead_hints : null,
        });
        ok.textContent = 'Saved ✓';
      } catch (ex) { err.textContent = ex.message; }
    },
  },
  h('div', { class: 'row' }, h('div', {}, h('label', { text: 'Business name' }), name), h('div', {}, h('label', { text: 'Type' }), cat), h('div', {}, h('label', { text: 'Currency' }), currency)),
  h('label', { text: 'Greeting for first-time customers' }), greeting,
  h('label', { text: 'About your business' }), persona,
  h('label', { text: 'Details to collect before a lead counts as qualified' }), h('div', {}, boxes),
  h('div', { class: 'row' }, h('div', {}, h('label', { text: 'Staff WhatsApp for handoff alerts' }), staff), h('div', {}, h('label', { text: 'CRM webhook URL' }), crm)),
  err, h('div', { class: 'mt14' }, h('button', { class: 'btn', type: 'submit' }, 'Save changes'), ' ', ok));

  const del = h('button', {
    class: 'btn danger small', type: 'button',
    onclick: async () => {
      if (!confirm(`Delete "${b.name}" and all its FAQs, leads and chats? This cannot be undone.`)) return;
      try { await api('DELETE', `/api/me/businesses/${b.id}`); go('/'); } catch (ex) { err.textContent = ex.message; }
    },
  }, 'Delete this business');

  return h('div', {}, h('div', { class: 'card' }, form), h('p', { class: 'mt20' }, del));
}

/* ------------------------------------------------------------------ FAQs & catalog (generic CRUD list) */

async function resourceTab(b, kind, noun, fields, summarize, emptyText) {
  const base = `/api/me/businesses/${b.id}/${kind}`;
  const listBox = h('div');
  const formBox = h('div', { class: 'card mt20' });
  let editing = null;

  function buildForm(item) {
    const err = h('p', { class: 'err' });
    const inputs = {};
    const form = h('form', {
      onsubmit: async (e) => {
        e.preventDefault();
        err.textContent = '';
        const body = {};
        fields.forEach((f) => {
          const el = inputs[f.key];
          if (f.type === 'checkbox') body[f.key] = el.checked;
          else if (f.type === 'number') body[f.key] = el.value === '' ? null : Number(el.value);
          else body[f.key] = el.value.trim() === '' && f.nullable ? null : el.value.trim();
        });
        try {
          if (item) await api('PUT', `${base}/${item.id}`, body); else await api('POST', base, body);
          editing = null;
          await load();
        } catch (ex) { err.textContent = ex.message; }
      },
    });
    fields.forEach((f) => {
      let el;
      if (f.type === 'textarea') { el = h('textarea', { rows: '3', placeholder: f.placeholder || null }); el.value = item ? (item[f.key] || '') : ''; }
      else if (f.type === 'checkbox') { el = h('input', { type: 'checkbox', checked: item ? item[f.key] : true }); }
      else {
        el = h('input', { type: f.type === 'number' ? 'number' : 'text', step: f.type === 'number' ? 'any' : null, min: f.type === 'number' ? '0' : null, placeholder: f.placeholder || null });
        el.value = item && item[f.key] !== null && item[f.key] !== undefined ? item[f.key] : '';
      }
      if (f.required) el.required = true;
      inputs[f.key] = el;
      if (f.type === 'checkbox') form.appendChild(h('label', { class: 'check' }, el, f.label));
      else form.append(h('label', { text: f.label }), el);
    });
    form.append(err, h('div', { class: 'mt14' },
      h('button', { class: 'btn', type: 'submit' }, item ? 'Save' : `Add ${noun}`), ' ',
      item ? h('button', { class: 'btn secondary', type: 'button', onclick: () => { editing = null; drawForm(); } }, 'Cancel') : null));
    return form;
  }

  function drawForm() {
    formBox.replaceChildren(h('h3', { text: editing ? `Edit ${noun}` : `Add a ${noun}` }), buildForm(editing));
  }

  async function load() {
    const items = await api('GET', base);
    listBox.replaceChildren(...(items.length ? items.map((it) => h('div', { class: 'list-item' },
      h('div', {}, summarize(it)),
      h('div', { class: 'actions' },
        h('button', { class: 'btn small secondary', type: 'button', onclick: () => { editing = it; drawForm(); formBox.scrollIntoView({ behavior: 'smooth' }); } }, 'Edit'),
        h('button', { class: 'btn small danger', type: 'button', onclick: async () => { if (confirm(`Delete this ${noun}?`)) { await api('DELETE', `${base}/${it.id}`); await load(); } } }, 'Delete'),
      ))) : [h('p', { class: 'muted', text: emptyText })]));
    drawForm();
  }

  await load();
  return h('div', {}, listBox, formBox);
}

const tabFaqs = (b) => resourceTab(b, 'faqs', 'FAQ', [
  { key: 'question', label: 'Question customers ask', type: 'text', required: true, placeholder: 'What are your opening hours?' },
  { key: 'answer', label: 'Your answer', type: 'textarea', required: true },
  { key: 'keywords', label: 'Other words customers might use (optional)', type: 'text', placeholder: 'timings, open, close' },
], (f) => [h('strong', { text: f.question }), h('div', { class: 'muted small pre', text: f.answer })],
'No FAQs yet. Add the questions you answer most often. Exact matches are answered instantly without AI.');

const tabCatalog = (b) => resourceTab(b, 'products', 'item', [
  { key: 'name', label: 'Name', type: 'text', required: true, placeholder: 'Annual Membership / 2BHK in Kondapur / Canada MS package' },
  { key: 'description', label: 'Description', type: 'textarea' },
  { key: 'category', label: 'Category (optional)', type: 'text', placeholder: 'membership' },
  { key: 'tags', label: 'Search words (optional)', type: 'text', placeholder: 'yearly, best value' },
  { key: 'price', label: `Price (${b.currency})`, type: 'number' },
  { key: 'url', label: 'Link (optional)', type: 'text', nullable: true },
  { key: 'available', label: 'Available', type: 'checkbox' },
], (p) => [
  h('strong', { text: p.name }), ' ', h('span', { class: 'badge' + (p.available ? '' : ' gray'), text: p.available ? money(p.price, b.currency) : 'unavailable' }),
  h('div', { class: 'muted small', text: [p.category, p.description].filter(Boolean).join(' · ') }),
], 'Nothing here yet. The bot recommends only what is listed here, with these prices.');

/* ------------------------------------------------------------------ WhatsApp connection */

async function tabWhatsapp(b) {
  const err = h('p', { class: 'err' });
  const sid = h('input', { type: 'text', placeholder: 'ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx', autocomplete: 'off', required: true });
  const token = h('input', { type: 'password', autocomplete: 'off', required: true });
  const number = h('input', { type: 'text', placeholder: '+14155238886 (your Twilio WhatsApp number)', value: (b.whatsapp_number || '').replace('whatsapp:', ''), required: true });
  const copied = h('span', { class: 'ok small' });
  const url = S.me.webhook_url;

  const form = h('form', {
    onsubmit: async (e) => {
      e.preventDefault();
      err.textContent = '';
      try {
        await api('PUT', `/api/me/businesses/${b.id}/twilio`, { account_sid: sid.value, auth_token: token.value, whatsapp_number: number.value });
        go(`/b/${b.id}/whatsapp`);
      } catch (ex) { err.textContent = ex.message; }
    },
  },
  h('label', { text: 'Twilio Account SID' }), sid,
  h('label', { text: 'Twilio Auth Token' }), token,
  h('label', { text: 'WhatsApp number' }), number,
  err, h('div', { class: 'mt14' }, h('button', { class: 'btn', type: 'submit' }, b.has_twilio ? 'Update connection' : 'Connect')));

  return h('div', { class: 'split' },
    h('div', { class: 'card' },
      h('h3', { text: 'Connection' }),
      h('p', {}, h('span', { class: 'badge ' + (b.has_twilio ? '' : 'warn'), text: b.has_twilio ? 'Connected: ' + b.whatsapp_number.replace('whatsapp:', '') : 'Not connected' })),
      form,
      b.has_twilio ? h('p', { class: 'mt14' }, h('button', {
        class: 'btn danger small', type: 'button',
        onclick: async () => { if (confirm('Disconnect WhatsApp? Your bot will stop replying.')) { await api('DELETE', `/api/me/businesses/${b.id}/twilio`); go(`/b/${b.id}/whatsapp`); } },
      }, 'Disconnect')) : null,
      h('p', { class: 'small muted mt14', text: 'Your auth token is encrypted at rest and is only used to verify and send your WhatsApp messages.' }),
    ),
    h('div', { class: 'card' },
      h('h3', { text: 'Set up in Twilio' }),
      h('ol', { class: 'small' },
        h('li', { text: 'In the Twilio Console, open Messaging → Try it out → Send a WhatsApp message (sandbox), or use your approved WhatsApp sender.' }),
        h('li', { text: 'Copy your Account SID and Auth Token (Console home) and enter them here with the WhatsApp number.' }),
        h('li', {}, 'Set the sender\'s "When a message comes in" webhook (HTTP POST) to:'),
      ),
      h('p', {}, h('code', { text: url })),
      h('button', { class: 'btn small secondary', type: 'button', onclick: async () => { try { await navigator.clipboard.writeText(url); copied.textContent = ' Copied'; } catch (_) { copied.textContent = ' Select and copy manually'; } } }, 'Copy URL'), copied,
      h('p', { class: 'small muted mt14', text: 'Then message the number from your phone. Test first in the "Test your bot" tab.' }),
    ),
  );
}

/* ------------------------------------------------------------------ leads */

async function downloadCsv(b) {
  const res = await fetch(`/api/me/businesses/${b.id}/leads.csv`, { headers: { Authorization: 'Bearer ' + S.token } });
  if (!res.ok) throw new Error('Export failed');
  const url = URL.createObjectURL(await res.blob());
  const a = h('a', { href: url, download: `leads-${b.slug}.csv` });
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}

async function tabLeads(b) {
  const base = `/api/me/businesses/${b.id}`;
  const body = h('tbody');
  const err = h('p', { class: 'err' });
  const filter = select({ '': 'All statuses', ...Object.fromEntries(LEAD_STATUSES.map((s) => [s, s])) }, '');

  async function load() {
    const leads = await api('GET', `${base}/leads?limit=200${filter.value ? '&status=' + filter.value : ''}`);
    body.replaceChildren(...(leads.length ? leads.map((l) => {
      const st = select(Object.fromEntries(LEAD_STATUSES.map((s) => [s, s])), l.status);
      st.addEventListener('change', async () => { try { await api('PATCH', `${base}/leads/${l.id}`, { status: st.value }); } catch (ex) { err.textContent = ex.message; } });
      const crm = l.crm_status === 'failed'
        ? h('div', {}, h('span', { class: 'badge bad', text: 'CRM failed' }), ' ', h('button', { class: 'btn small secondary', type: 'button', onclick: async () => { try { await api('POST', `${base}/leads/${l.id}/sync`); await load(); } catch (ex) { err.textContent = ex.message; } } }, 'Retry'))
        : h('span', { class: 'badge ' + (l.crm_status === 'synced' ? '' : 'gray'), text: 'CRM: ' + l.crm_status });
      return h('tr', {},
        h('td', { text: fmtDate(l.created_at) }),
        h('td', {}, h('strong', { text: l.name || '(no name yet)' }), h('div', { class: 'muted small', text: [l.phone, l.email].filter(Boolean).join(' · ') })),
        h('td', { text: l.interest || '' }),
        h('td', { class: 'small', text: [l.budget && 'Budget: ' + l.budget, l.timeline && 'When: ' + l.timeline, l.location && 'Where: ' + l.location].filter(Boolean).join(' | ') }),
        h('td', {}, st), h('td', {}, crm));
    }) : [h('tr', {}, h('td', { colspan: '6', class: 'muted', text: 'No leads yet.' }))]));
  }
  filter.addEventListener('change', load);
  await load();

  return h('div', { class: 'card' },
    h('div', { class: 'tabs' }, filter, h('button', { class: 'btn secondary right', type: 'button', onclick: async () => { try { await downloadCsv(b); } catch (ex) { err.textContent = ex.message; } } }, 'Export CSV')),
    err,
    h('div', { class: 'tablewrap' }, h('table', {}, h('thead', {}, h('tr', {}, ['When', 'Customer', 'Interested in', 'Details', 'Status', 'CRM'].map((t) => h('th', { text: t })))), body)),
  );
}

/* ------------------------------------------------------------------ chats */

async function tabChats(b) {
  const base = `/api/me/businesses/${b.id}`;
  const convos = await api('GET', `${base}/conversations`);
  const pane = h('div', { class: 'card' }, h('p', { class: 'muted', text: 'Select a conversation.' }));

  async function open(c) {
    const msgs = await api('GET', `${base}/conversations/${c.id}`);
    const bubbles = h('div', { class: 'chat-body chat' }, msgs.map((m) => h('div', { class: 'bubble ' + (m.role === 'user' ? 'user' : 'bot') }, m.role === 'user' ? m.content : waText(m.content))));
    pane.replaceChildren(
      h('h3', { text: c.profile_name || c.phone }),
      c.handoff ? h('p', {}, h('span', { class: 'badge warn', text: 'Waiting for a human' }), ' ',
        h('button', { class: 'btn small', type: 'button', onclick: async () => { await api('POST', `${base}/customers/${c.id}/resume`); go(`/b/${b.id}/chats`); } }, 'Hand back to bot')) : null,
      bubbles);
    bubbles.scrollTop = bubbles.scrollHeight;
  }

  const list = h('div', {}, convos.length ? convos.map((c) => h('div', { class: 'list-item' },
    h('div', {}, h('strong', { text: c.profile_name || c.phone }), ' ', c.handoff ? h('span', { class: 'badge warn', text: 'needs human' }) : null,
      h('div', { class: 'muted small', text: c.last_message }), h('div', { class: 'muted small', text: fmtDate(c.last_seen_at) })),
    h('div', { class: 'actions' }, h('button', { class: 'btn small secondary', type: 'button', onclick: () => open(c) }, 'Open')))) : [h('p', { class: 'muted', text: 'No customer conversations yet.' })]);

  return h('div', { class: 'split' }, list, pane);
}

/* ------------------------------------------------------------------ test chat */

async function tabTest(b) {
  const key = 'test-session-' + b.id;
  const fresh = () => Math.random().toString(36).slice(2, 12);
  let session = fresh();
  const panel = chatPanel({
    title: b.name, subtitle: 'test mode: nothing is sent via WhatsApp or to your CRM',
    greeting: 'Test chat. Message your bot like a customer would.',
    send: async (text) => {
      try { localStorage.setItem('tested-' + b.id, '1'); } catch (_) { /* ignore */ }
      return api('POST', `/api/me/businesses/${b.id}/test-chat`, { message: text, session });
    },
    onReset: () => { session = fresh(); },
  });
  void key;
  return h('div', { class: 'split' },
    panel.el,
    h('div', { class: 'card' }, h('h3', { text: 'Tips' }),
      h('ul', { class: 'small muted' },
        h('li', { text: 'Ask a question from your FAQs, then ask something that is not covered. The bot should say it doesn\'t know.' }),
        h('li', { text: 'Ask for a recommendation to check it only suggests items from your catalog.' }),
        h('li', { text: 'Say you\'d like to sign up and answer its questions: the lead panel shows what your team would receive.' }),
        h('li', { text: 'Test chats never appear in your Leads list.' }))),
  );
}

/* ------------------------------------------------------------------ router */

async function route() {
  renderNav();
  const hash = location.hash.replace(/^#/, '');
  try {
    if (!S.token) { renderAuth(hash === 'signup' ? 'signup' : 'login'); return; }
    const m = hash.match(/^\/b\/(\d+)(?:\/(\w+))?$/);
    if (m) await renderBusiness(Number(m[1]), m[2] || 'overview');
    else await renderHome();
  } catch (e) {
    if (e.status === 401) return;
    mount(h('div', { class: 'card' }, h('p', { class: 'err', text: e.message || 'Something went wrong' })));
  }
}

window.addEventListener('hashchange', route);
route();
