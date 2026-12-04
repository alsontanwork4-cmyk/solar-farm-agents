// The Solar Operations timeline (src/group.js): pure data, no browser.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mentionsFor, timeline} from '../src/group.js';

const turn = (id, at, reply) => ({accepted: {recipient_id: 'farm_manager'}, request: {id, text: 'Status?', mentions: [], farm_time: at},
  task: {state: 'done'}, reply: {actor_id: 'farm_manager', text: reply, farm_time: at}});
const item = (seq, at, kind, agent, text) => ({id: `evt-${seq}`, seq, time: at, incident_id: 'INC-0001', kind, agent, to: null, text, ref: null});

test('with the clock paused, the agents\' platform work comes before chat at the same farm minute', () => {
  // live 2026-12-04: at a paused 09:45 the operator's question sorted above the agents' 09:45 startup work
  const order = timeline([turn('g1', '2026-12-05T01:45:00Z', 'All quiet.')],
    [item(3, '2026-12-05T09:45:00+08:00', 'handoff', 'pe', 'Inspect M14.'), item(2, '2026-12-05T09:45:00+08:00', 'decision', 'pe', 'Inconclusive.')])
    .map((e) => `${e.who}:${e.kind}`);
  assert.deepEqual(order, ['pe:decision', 'pe:handoff', 'you:message', 'mgr:reply']);
});

test('a later farm time still wins over a platform event', () => {
  const order = timeline([turn('g1', '2026-12-05T01:44:00Z', 'Fine.')], [item(2, '2026-12-05T09:45:00+08:00', 'decision', 'pe', 'Later.')])
    .map((e) => `${e.who}:${e.kind}`);
  assert.deepEqual(order, ['you:message', 'mgr:reply', 'pe:decision']);
});

test('Replies maps to the mentions the backend routes on', () => {
  assert.deepEqual(mentionsFor('mgr'), []);
  assert.deepEqual(mentionsFor('pe'), ['platform_engineer']);
  assert.deepEqual(mentionsFor('all'), ['farm_manager', 'platform_engineer', 'field_ops_manager']);
});
