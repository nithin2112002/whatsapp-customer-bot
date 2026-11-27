/* Shared helpers. Everything is built with DOM APIs (never innerHTML) so customer-supplied text can't inject markup. */
'use strict';

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'text') el.textContent = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else if (k === 'checked' || k === 'disabled' || k === 'selected') el[k] = !!v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  const add = (kid) => {
    if (kid === null || kid === undefined || kid === false) return;
    if (Array.isArray(kid)) kid.forEach(add);
    else el.appendChild(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  };
  kids.forEach(add);
  return el;
}

/* WhatsApp-style *bold* rendered safely as <strong> nodes. */
function waText(text) {
  const frag = document.createDocumentFragment();
  String(text).split(/(\*[^*\n]+\*)/g).forEach((part) => {
    if (/^\*[^*\n]+\*$/.test(part)) frag.appendChild(h('strong', { text: part.slice(1, -1) }));
    else if (part) frag.appendChild(document.createTextNode(part));
  });
  return frag;
}

function errorText(data, status) {
  const d = data && data.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) return d.map((e) => (e.msg || '').replace(/^Value error, /, '')).join('; ');
  return `Request failed (${status})`;
}

async function request(method, path, body, token) {
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers['Authorization'] = 'Bearer ' + token;
  const res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  let data = null;
  if (res.status !== 204) {
    try { data = await res.json(); } catch (_) { data = null; }
  }
  if (!res.ok) {
    const err = new Error(errorText(data, res.status));
    err.status = res.status;
    throw err;
  }
  return data;
}

const LEAD_LABELS = { name: 'Name', email: 'Email', interest: 'Interested in', budget: 'Budget', timeline: 'Timeline', location: 'Location', notes: 'Notes' };

/* A reusable chat panel. send(text) must resolve to {replies, lead, handoff}. */
function chatPanel({ title, subtitle, send, onReset, greeting }) {
  const body = h('div', { class: 'chat-body' });
  const leadBox = h('div', { class: 'leadbox hidden' });
  const input = h('input', { type: 'text', placeholder: 'Type a message…', maxlength: '1000', 'aria-label': 'Message' });
  const sendBtn = h('button', { class: 'btn', type: 'submit' }, 'Send');
  let busy = false;

  function bubble(kind, text) {
    const b = h('div', { class: 'bubble ' + kind });
    b.appendChild(kind === 'bot' ? waText(text) : document.createTextNode(text));
    body.appendChild(b);
    body.scrollTop = body.scrollHeight;
    return b;
  }

  function showLead(lead) {
    leadBox.replaceChildren();
    if (!lead) { leadBox.classList.add('hidden'); return; }
    leadBox.classList.remove('hidden');
    const dl = h('dl');
    Object.entries(lead).forEach(([k, v]) => {
      if (k === 'status') return;
      dl.append(h('dt', { text: LEAD_LABELS[k] || k }), h('dd', { text: v }));
    });
    leadBox.append(
      h('strong', { text: lead.status === 'qualified' ? '✅ Lead captured' : '📝 Capturing lead…' }),
      h('div', { class: 'small muted', text: lead.status === 'qualified' ? 'This is what your team would receive (and your CRM).' : 'Details saved as the customer shares them.' }),
      dl,
    );
  }

  async function submit(text) {
    if (busy || !text.trim()) return;
    busy = true; sendBtn.disabled = true; input.value = '';
    bubble('user', text);
    const typing = bubble('bot typing', 'typing…');
    try {
      const out = await send(text);
      typing.remove();
      out.replies.forEach((r) => bubble('bot', r));
      if (out.handoff) bubble('sys', 'A human teammate would take over here.');
      showLead(out.lead);
    } catch (e) {
      typing.remove();
      bubble('sys', e.message || 'Something went wrong');
    } finally {
      busy = false; sendBtn.disabled = false; input.focus();
    }
  }

  const form = h('form', { class: 'chat-input', onsubmit: (e) => { e.preventDefault(); submit(input.value); } }, input, sendBtn);
  const head = h('div', { class: 'chat-head' }, h('div', {}, h('div', { text: title }), h('small', { text: subtitle || 'online' })));
  if (onReset) head.appendChild(h('button', { class: 'btn small secondary', type: 'button', onclick: () => { body.replaceChildren(); showLead(null); onReset(); if (greeting) bubble('sys', greeting); } }, 'Reset'));
  if (greeting) bubble('sys', greeting);
  const root = h('div', {}, h('div', { class: 'chat' }, head, body, form), leadBox);
  return { el: root, submit, reset() { body.replaceChildren(); showLead(null); if (greeting) bubble('sys', greeting); } };
}
