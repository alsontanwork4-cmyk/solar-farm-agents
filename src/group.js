// The Solar Operations group: the operator's group chat with the three agents (/agent/chat/group/messages)
// merged with what the agents tell each other while they work (/agent/feed) into one farm-time timeline.
// Pure data; agents.js renders it.
export const ROLE = {mgr: 'farm_manager', pe: 'platform_engineer', ops: 'field_ops_manager'};
export const KEY = Object.fromEntries(Object.entries(ROLE).map(([k, v]) => [v, k]));

// Who answers a group message (architecture C.1): nobody named → Farm Manager; one agent named → that agent;
// all three named → Farm Manager coordinates the specialists.
export function mentionsFor(replyTo) {
  if (replyTo === 'all') return Object.values(ROLE);
  return replyTo && replyTo !== 'mgr' && ROLE[replyTo] ? [ROLE[replyTo]] : [];
}

const at = (e) => (e.at ? Date.parse(e.at) : Infinity); // no farm time yet (a message still being sent) → last

export function timeline(turns, feed) {
  const out = [];
  // Platform events carry only farm time. At the same farm instant (a paused clock) they come first: chat is read-only
  // and never writes them, so the platform work at that instant is already done when the operator reads the room.
  const push = (when, entry, platform = false) => out.push({...entry, at: when, platform, n: out.length});
  for (const t of turns || []) {
    const r = t.request;
    if (!r) continue;
    const sentAt = t.local ? null : r.farm_time;
    push(sentAt, {who: 'you', kind: 'message', text: r.text, mentions: r.mentions || []});
    for (const c of t.consultations || []) {
      push(c.task?.started_at || sentAt, {who: KEY[c.task?.recipient_id] || null, kind: 'consult', from: KEY[c.task?.requester_id] || 'mgr',
        brief: c.task?.brief || '', answer: c.assignee_account || null, state: c.task?.state, detail: c.task?.detail});
    }
    const by = KEY[t.reply?.actor_id] || KEY[t.accepted?.recipient_id] || ((r.mentions || []).length === 1 ? KEY[r.mentions[0]] : 'mgr');
    if (t.reply) push(t.reply.farm_time, {who: by, kind: 'reply', text: t.reply.text});
    else if (['blocked', 'cancelled'].includes(t.task?.state)) push(sentAt, {who: by, kind: 'stop', text: t.task.detail || `The reply was ${t.task.state}.`});
    else push(null, {who: by, kind: 'wait', coordinating: (r.mentions || []).length > 1});
  }
  for (const i of [...(feed || [])].reverse()) {
    push(i.time, {who: i.agent, kind: i.kind, text: i.text, to: i.to, ref: i.ref, incident: i.incident_id}, true);
  }
  out.sort((a, b) => (at(a) - at(b)) || (Number(b.platform) - Number(a.platform)) || (a.n - b.n));
  // Consecutive notes by one agent become one block, and a line it repeats is shown once.
  const merged = [];
  for (const e of out) {
    const prev = merged[merged.length - 1];
    if (e.kind === 'note' && prev?.kind === 'note' && prev.who === e.who) {
      if (!prev.lines.some((l) => l.text === e.text)) prev.lines.push({at: e.at, text: e.text});
      continue;
    }
    merged.push(e.kind === 'note' ? {...e, lines: [{at: e.at, text: e.text}]} : e);
  }
  return merged;
}
