// Helio's Agents tab: chat with each solar-agents agent and see what it has been doing.
// Everything comes through the team gateway: /agent/chat/<role>/messages (the operator's direct messages),
// /agent/profile/<role> (soul, playbooks, tools, memory, limits) and /agent/runs/<role> (recent platform runs).
// Agent text is shown as text: it is escaped before the few formatting marks (bold, bullets, record IDs) are applied.
import CSS from './agents.css';
import {clay} from './avatar.js';

export const AGENTS = [
  {key: 'mgr', name: 'Farm Manager', role: 'Coordinator · approvals and case closure', color: '#7c5ce0',
    asks: ['What did you approve today?', 'What are you waiting on?', 'What is it costing us?']},
  {key: 'pe', name: 'Platform Engineer', role: 'Telemetry, anomalies and incidents', color: '#1aa3c4',
    asks: ['Why is a string low?', 'Anything abnormal right now?', 'How is the plant doing vs expected?']},
  {key: 'ops', name: 'Field Ops Manager', role: 'Field tasks, crews and vendors', color: '#f08a24',
    asks: ['What field work is open?', 'Any reply from the vendor?', 'Who is on site?']},
];
const POLL_MS = 1500, REPLY_TIMEOUT_MS = 180000, REFRESH_MS = 15000;
const REASONS = {'routine.hourly': 'Hourly check', 'routine.startup': 'Startup review', 'routine.daily': 'Daily review',
  'anomaly.detected': 'New anomaly', 'approval.requested': 'Approval requested', 'task.completed': 'Task completed',
  'incident.updated': 'Incident updated', 'incident.stale': 'Stale incident check', 'handoff': 'Handoff'};
const STOPS = {MaxTurnsExceeded: 'ran out of turns', repeat_limit: 'repeat guard', UserError: 'stopped by a guard',
  workspace_limit: 'spend cap', timeout: 'time limit', tool_limit: 'tool budget'};

const S = {who: 'mgr', tab: 'activity', mounted: false, data: {}, sending: false, timer: null};
const $ = (id) => document.getElementById(id);
const agent = (key) => AGENTS.find((a) => a.key === key);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const time = (iso) => iso ? new Date(iso).toLocaleTimeString('en-GB', {timeZone: 'Asia/Kuala_Lumpur', hour: '2-digit', minute: '2-digit'}) : '';
const oneLine = (s, n = 90) => { const t = String(s || '').replace(/\s+/g, ' ').replace(/\*\*/g, '').trim(); return t.length > n ? t.slice(0, n - 1) + '…' : t; };
const ID = /\b(?:INC|T|APR|VT|ISO|CMD|RPT|ALM|ANO)-\d{3,}\b|\bINV-\d{2}(?:\.PV\d{2}(?:\.M\d{2})?)?\b/g;

// escaped text → paragraphs, bullet lists, **bold** and record-ID chips
export function rich(text) {
  const blocks = [];
  let list = null;
  for (const raw of String(text || '').split('\n')) {
    const line = raw.trimEnd();
    const bullet = /^\s*(?:[-*•]|\d+\.)\s+(.*)$/.exec(line);
    if (bullet) { (list ||= []).push(bullet[1]); continue; }
    if (list) { blocks.push({list}); list = null; }
    if (line.trim()) blocks.push({p: line});
  }
  if (list) blocks.push({list});
  const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(ID, (id) => `<span class="ag-id">${id}</span>`);
  return blocks.map((b) => b.list ? `<ul>${b.list.map((i) => `<li>${inline(i)}</li>`).join('')}</ul>` : `<p>${inline(b.p)}</p>`).join('');
}

async function json(url, options) {
  const res = await fetch(url, {cache: 'no-store', headers: {Accept: 'application/json', ...(options?.body ? {'Content-Type': 'application/json'} : {})}, ...options});
  let body = null;
  try { body = await res.json(); } catch { /* empty */ }
  if (!res.ok) {
    const detail = body && (body.detail?.message || body.detail || body.error?.message);
    const err = new Error(typeof detail === 'string' ? detail : `HTTP ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return body;
}
const chatUrl = (key, q = '') => `/agent/chat/${key}/messages${q}`;

async function loadChat(key) {
  const d = S.data[key] ||= {};
  try {
    const page = await json(chatUrl(key, '?limit=30'));
    d.turns = page.turns || []; d.epoch = page.context_epoch; d.chatError = null;
  } catch (e) { d.chatError = e.message; d.turns ||= []; }
}
async function loadProfile(key) {
  const d = S.data[key] ||= {};
  try { d.profile = await json(`/agent/profile/${key}`); d.profileError = null; } catch (e) { d.profileError = e.message; }
}
async function loadRuns(key) {
  const d = S.data[key] ||= {};
  try { d.runs = (await json(`/agent/runs/${key}?limit=20`)).runs || []; d.runsError = null; } catch (e) {
    d.runsError = e.status === 404 ? 'Run history needs the gateway route /agent/runs (coming).' : e.message;
  }
}

function msgId() { return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join(''); }

async function send(text) {
  const key = S.who, d = S.data[key] ||= {};
  text = text.trim();
  if (!text || S.sending) return;
  S.sending = true; d.sendError = null;
  const pending = {request: {text, farm_time: new Date().toISOString()}, task: {state: 'running'}, local: true};
  d.turns = [...(d.turns || []), pending];
  renderChat(); $('agInput').value = '';
  try {
    if (d.epoch == null) await loadChat(key);
    const sent = await json(chatUrl(key), {method: 'POST', body: JSON.stringify({client_message_id: msgId(), context_epoch: d.epoch, text})});
    const until = Date.now() + REPLY_TIMEOUT_MS;
    while (Date.now() < until) {
      await new Promise((r) => setTimeout(r, POLL_MS));
      const turn = ((await json(chatUrl(key, `?message_ids=${encodeURIComponent(sent.message_id)}`))).turns || [])[0];
      if (turn) d.turns = [...d.turns.filter((t) => t !== pending && t.request?.id !== turn.request?.id), turn];
      if (key === S.who) renderChat();
      if (turn?.reply || ['blocked', 'cancelled'].includes(turn?.task?.state)) break;
    }
  } catch (e) {
    d.sendError = e.message;
    d.turns = d.turns.filter((t) => t !== pending);
  } finally {
    S.sending = false;
    renderList(); if (key === S.who) renderChat();
  }
}

/* ---------- rendering ---------- */
function face(key, size) {
  const a = agent(key);
  return `<span class="ag-face" style="--ac:${a.color};width:${size}px;height:${size}px">${clay(key)}</span>`;
}
function lastReply(key) {
  const turns = S.data[key]?.turns || [];
  for (let i = turns.length - 1; i >= 0; i--) if (turns[i].reply) return turns[i].reply;
  return null;
}
function renderList() {
  $('agList').innerHTML = AGENTS.map((a) => {
    const last = lastReply(a.key), runs = S.data[a.key]?.runs || [];
    const flag = runs[0]?.status === 'failed' ? '<i class="ag-flag" title="Last run stopped"></i>' : runs[0]?.status === 'running' ? '<i class="ag-live" title="Working now"></i>' : '';
    return `<button type="button" data-agent="${a.key}" aria-current="${a.key === S.who ? 'true' : 'false'}">${face(a.key, 40)}
      <span class="ag-li"><b>${a.name}</b><small>${esc(last ? oneLine(last.text, 60) : a.role)}</small></span>
      <span class="ag-meta"><time>${esc(time(last?.farm_time))}</time>${flag}</span></button>`;
  }).join('');
}
function turnHTML(t, a) {
  let out = '';
  if (t.request) out += `<div class="ag-you"><p>${esc(t.request.text)}</p></div>`;
  if (t.reply) {
    out += `<article class="ag-card" style="--ac:${a.color}">${rich(t.reply.text)}<footer>${esc(time(t.reply.farm_time))} · ${a.name}</footer></article>`;
  } else if (['blocked', 'cancelled'].includes(t.task?.state)) {
    out += `<article class="ag-card ag-stop">${esc(t.task.detail || `The reply was ${t.task.state}.`)}</article>`;
  } else if (t.request) {
    out += `<article class="ag-card ag-wait" style="--ac:${a.color}"><span class="ag-dots"><i></i><i></i><i></i></span> ${a.name} is checking the farm…</article>`;
  }
  return out;
}
function renderChat() {
  const a = agent(S.who), d = S.data[S.who] || {};
  $('agHead').innerHTML = `${face(a.key, 28)}<b>${a.name}</b>`;
  const turns = d.turns || [];
  const intro = `<div class="ag-intro">${face(a.key, 64)}<h2>${a.name}</h2><p>${a.role}. It answers from the live platform; this chat is read-only.</p></div>`;
  const err = d.chatError ? `<p class="ag-err">Could not load the chat: ${esc(d.chatError)}</p>` : '';
  const sendErr = d.sendError ? `<p class="ag-err">Not sent: ${esc(d.sendError)}</p>` : '';
  const log = $('agLog'), atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
  log.innerHTML = intro + err + turns.map((t) => turnHTML(t, a)).join('') + sendErr;
  if (atEnd || S.sending) log.scrollTop = log.scrollHeight;
  $('agAsks').innerHTML = a.asks.map((q) => `<button type="button" data-ask="${esc(q)}">${esc(q)}</button>`).join('');
  $('agInput').placeholder = `Message ${a.name}…`;
  $('agSend').disabled = S.sending;
}
function runHTML(r) {
  const what = REASONS[r.reason] || r.reason || 'Run';
  const secs = r.finished_at ? Math.round((new Date(r.finished_at) - new Date(r.started_at)) / 1000) : null;
  const how = r.status === 'running' ? 'Working now' : r.status === 'failed' ? `Stopped · ${STOPS[r.error] || r.error || 'error'}` : 'Done';
  const bits = [how, `${r.tool_calls} tool calls`, secs != null ? `${secs} s` : null, r.cost_usd ? `$${r.cost_usd.toFixed(2)}` : null].filter(Boolean);
  return `<li class="ag-run ag-${esc(r.status)}"><time>${esc(time(r.started_at))}</time><span><b>${esc(what)}${r.incident_id ? ` · ${esc(r.incident_id)}` : ''}</b><small>${esc(bits.join(' · '))}</small></span><i></i></li>`;
}
function renderSide() {
  const a = agent(S.who), d = S.data[S.who] || {}, p = d.profile;
  const last = (d.runs || [])[0];
  const status = !last ? '' : last.status === 'running' ? '<span class="ag-pill ag-on">Working now</span>'
    : last.status === 'failed' ? `<span class="ag-pill ag-warn">Last run stopped · ${esc(STOPS[last.error] || last.error)}</span>` : '<span class="ag-pill ag-ok">Last run done</span>';
  let body;
  if (S.tab === 'activity') {
    body = d.runsError ? `<p class="ag-note">${esc(d.runsError)}</p>`
      : !d.runs ? '<p class="ag-note">Loading…</p>'
      : d.runs.length ? `<ul class="ag-runs">${d.runs.map(runHTML).join('')}</ul>` : '<p class="ag-note">No platform runs yet.</p>';
  } else {
    if (d.profileError) body = `<p class="ag-note">${esc(d.profileError)}</p>`;
    else if (!p) body = '<p class="ag-note">Loading…</p>';
    else {
      const soul = (p.soul?.text || '').replace(/^#.*\n+/, '');
      const facts = p.memory?.facts || [];
      const limits = p.limits || {};
      body = `<dl class="ag-set">
        <dt>Instructions</dt><dd><p class="ag-soul">${esc(oneLine(soul, 420))}</p></dd>
        <dt>Playbooks · ${(p.playbooks || []).length}</dt><dd>${(p.playbooks || []).map((x) => `<span class="ag-tag">${esc(x.id.replace(/^scenario:/, ''))}</span>`).join('') || '—'}</dd>
        <dt>Tools · ${(p.tools || []).length}</dt><dd>${(p.tools || []).map((x) => `<span class="ag-tag">${esc(x)}</span>`).join('')}</dd>
        <dt>Memory</dt><dd>${facts.length ? `<ul>${facts.map((f) => `<li>${esc(oneLine(f.text || f.value || JSON.stringify(f), 160))}</li>`).join('')}</ul>` : 'Nothing remembered yet.'}</dd>
        <dt>Chat limits</dt><dd>${esc(`${limits.root_turns ?? '—'} turns · ${limits.root_tools ?? '—'} tools · ${limits.root_seconds ?? '—'} s per reply`)}</dd>
      </dl>`;
    }
  }
  $('agSide').innerHTML = `<div class="ag-who">${face(a.key, 92)}<h2>${a.name}</h2><p>${a.role}</p>${status}</div>
    <div class="ag-tabs" role="tablist">${[['activity', 'Activity'], ['settings', 'Settings']].map(([k, l]) => `<button type="button" role="tab" data-side="${k}" aria-selected="${S.tab === k}">${l}</button>`).join('')}</div>
    <div class="ag-tabbody">${body}</div>`;
}
function renderAll() { renderList(); renderChat(); renderSide(); }

async function select(key) {
  S.who = key; renderAll();
  await Promise.all([loadChat(key), loadProfile(key), loadRuns(key)]);
  if (S.who === key) renderAll();
}
async function refresh() {
  if (document.body.dataset.tab !== 'agents' || S.sending) return;
  await Promise.all(AGENTS.map((a) => Promise.all([loadChat(a.key), loadRuns(a.key)])));
  renderList();
  if (!S.sending) { renderChat(); renderSide(); }
}

export function mountAgents() {
  if (!S.mounted) {
    S.mounted = true;
    const css = document.createElement('style'); css.textContent = CSS; document.head.append(css);
    document.body.insertAdjacentHTML('beforeend', `<section id="agents" aria-label="Agents">
      <div id="agList" role="navigation" aria-label="Agents"></div>
      <main class="ag-chat"><header class="ag-top"><span id="agHead" class="ag-pillhead"></span></header>
        <div id="agLog" class="ag-log" aria-live="polite"></div>
        <div id="agAsks" class="ag-asks"></div>
        <form id="agForm" class="ag-form"><textarea id="agInput" rows="2" aria-label="Message"></textarea>
          <div class="ag-formrow"><small>Answers from live platform data · read-only</small><button id="agSend" type="submit" aria-label="Send"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7"/></svg></button></div></form>
      </main>
      <aside id="agSide" class="ag-side" aria-label="Agent profile"></aside></section>`);
    $('agents').addEventListener('click', (e) => {
      const b = e.target.closest('button'); if (!b) return;
      if (b.dataset.agent) select(b.dataset.agent);
      else if (b.dataset.side) { S.tab = b.dataset.side; renderSide(); }
      else if (b.dataset.ask) send(b.dataset.ask);
    });
    $('agForm').addEventListener('submit', (e) => { e.preventDefault(); send($('agInput').value); });
    $('agInput').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send($('agInput').value); } });
    renderAll();
    Promise.all(AGENTS.map((a) => Promise.all([loadChat(a.key), loadRuns(a.key)]))).then(renderAll);
    select(S.who);
    S.timer = setInterval(refresh, REFRESH_MS);
  } else refresh();
}

// The dashboard's "Ask about this" posts {type:'vsf:ask-agent', agent, text}: select that agent and prefill the box.
export function askAgent(key, text) {
  if (!agent(key)) return;
  mountAgents();
  if (S.who !== key) select(key);
  const box = $('agInput');
  box.value = String(text || '').slice(0, 2000);
  box.focus();
}
