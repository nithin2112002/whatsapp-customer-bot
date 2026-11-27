'use strict';

const PROMPTS = {
  gym: ['What are your opening hours?', 'Do you offer a free trial?', "I want to lose weight, which plan is best?", 'I want to join, my name is Ravi'],
  real_estate: ['Do you charge brokerage?', "I'm looking for a 2BHK to buy under 90 lakh", 'Can I schedule a site visit?', 'Show me rentals in Miyapur'],
  study_abroad: ['Is the first counselling session free?', 'I want to do an MS in Canada', 'Do you help with IELTS?', "I'm Priya, Fall 2027 intake"],
  retail: ['What is your return policy?', 'Show me a casual shirt for summer', 'Do you have cash on delivery?', 'Which jacket would you suggest?'],
};

const state = { demos: [], active: null, chat: null };

function sessionFor(slug) {
  const key = 'demo-session-' + slug;
  let s = null;
  try { s = sessionStorage.getItem(key); } catch (_) { /* storage blocked */ }
  if (!s) {
    s = Math.random().toString(36).slice(2, 12);
    try { sessionStorage.setItem(key, s); } catch (_) { /* ignore */ }
  }
  return s;
}

function newSession(slug) {
  try { sessionStorage.removeItem('demo-session-' + slug); } catch (_) { /* ignore */ }
}

function selectDemo(demo) {
  state.active = demo;
  document.querySelectorAll('#demo-tabs .chip').forEach((el) => el.classList.toggle('active', el.dataset.slug === demo.slug));
  document.getElementById('demo-title').textContent = demo.name;
  document.getElementById('demo-about').textContent = demo.greeting || 'Ask anything a customer would.';

  state.chat = chatPanel({
    title: demo.name,
    subtitle: 'sample business',
    send: async (text) => {
      document.getElementById('demo-err').textContent = '';
      return request('POST', `/api/public/demos/${encodeURIComponent(demo.slug)}/chat`, { message: text, session: sessionFor(demo.slug) });
    },
    onReset: () => newSession(demo.slug),
  });
  document.getElementById('demo-chat').replaceChildren(state.chat.el);

  const chips = document.getElementById('demo-chips');
  chips.replaceChildren(...(PROMPTS[demo.category] || PROMPTS.retail).map((p) => h('button', { class: 'chip', type: 'button', onclick: () => state.chat.submit(p) }, p)));
}

async function init() {
  const tabs = document.getElementById('demo-tabs');
  try {
    const cfg = await request('GET', '/api/public/config');
    if (!cfg.signup_enabled) document.querySelectorAll('a[href="/app#signup"]').forEach((a) => { a.href = '/app'; });
    state.demos = await request('GET', '/api/public/demos');
  } catch (e) {
    state.demos = [];
  }
  if (!state.demos.length) {
    tabs.replaceChildren(h('p', { class: 'muted', text: 'The live demo is not available right now.' }));
    return;
  }
  tabs.replaceChildren(...state.demos.map((d) => h('button', { class: 'chip', type: 'button', 'data-slug': d.slug, onclick: () => selectDemo(d) }, d.name)));
  selectDemo(state.demos[0]);
}

init();
