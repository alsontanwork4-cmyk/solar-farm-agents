// Gateway: platform calls get the operator token; chat calls go to the agents' backend without it.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import { createGateway } from '../gateway.mjs';

const TOKEN = 'operator-secret';
const seen = { platform: [], agents: [] };

function fake(name, reply) {
  const server = http.createServer((req, res) => {
    let body = '';
    req.on('data', (c) => { body += c; });
    req.on('end', () => {
      seen[name].push({ method: req.method, url: req.url, auth: req.headers.authorization, body });
      res.writeHead(200, { 'content-type': 'application/json' });
      res.end(JSON.stringify(reply));
    });
  });
  return new Promise((r) => server.listen(0, '127.0.0.1', () => r(server)));
}
const url = (server) => `http://127.0.0.1:${server.address().port}`;

let platform, agents, gateway, base, deadGateway, deadBase;
before(async () => {
  platform = await fake('platform', { ok: true, data: {} });
  agents = await fake('agents', { turns: [] });
  gateway = createGateway({ backend: url(platform), agents: url(agents), token: TOKEN });
  await new Promise((r) => gateway.listen(0, '127.0.0.1', r));
  base = url(gateway);
  // agents' backend not running: nothing listens on this port
  const spare = http.createServer();
  await new Promise((r) => spare.listen(0, '127.0.0.1', r));
  const port = spare.address().port; await new Promise((r) => spare.close(r));
  deadGateway = createGateway({ backend: url(platform), agents: `http://127.0.0.1:${port}`, token: TOKEN });
  await new Promise((r) => deadGateway.listen(0, '127.0.0.1', r));
  deadBase = url(deadGateway);
});
after(() => { for (const s of [platform, agents, gateway, deadGateway]) s.close(); });
const reset = () => { seen.platform.length = 0; seen.agents.length = 0; };

test('platform calls carry the operator token', async () => {
  reset();
  const r = await fetch(`${base}/api/v1/plants/plant-a/realtime`);
  assert.equal(r.status, 200);
  assert.equal(seen.platform[0].auth, `Bearer ${TOKEN}`);
});

test('reading the Farm Manager chat goes to the agents backend as operator Alice, without the platform token', async () => {
  reset();
  const r = await fetch(`${base}/agent/chat/mgr/messages?limit=1`);
  assert.equal(r.status, 200);
  assert.equal(seen.platform.length, 0);
  assert.equal(seen.agents.length, 1);
  const { method, url: path, auth } = seen.agents[0];
  assert.equal(method, 'GET');
  assert.equal(path, '/api/conversations/dm-alice-farm_manager/messages?limit=1&demo_persona_id=alice');
  assert.equal(auth, undefined);
});

test('sending a chat message forwards the JSON body', async () => {
  reset();
  const body = JSON.stringify({ client_message_id: 'abc', context_epoch: 1, text: 'How is INV-09?' });
  const r = await fetch(`${base}/agent/chat/pe/messages`, { method: 'POST', headers: { 'content-type': 'application/json' }, body });
  assert.equal(r.status, 200);
  assert.equal(seen.agents[0].method, 'POST');
  assert.equal(seen.agents[0].url, '/api/conversations/dm-alice-platform_engineer/messages?demo_persona_id=alice');
  assert.equal(seen.agents[0].body, body);
});

test('the page cannot pick another persona', async () => {
  reset();
  await fetch(`${base}/agent/chat/ops/messages?demo_persona_id=bob`);
  assert.equal(seen.agents[0].url, '/api/conversations/dm-alice-field_ops_manager/messages?demo_persona_id=alice');
});

test("reading an agent's profile goes to the agents backend as operator Alice", async () => {
  reset();
  const r = await fetch(`${base}/agent/profile/ops?demo_persona_id=bob`);
  assert.equal(r.status, 200);
  assert.equal(seen.agents[0].method, 'GET');
  assert.equal(seen.agents[0].url, '/api/agents/field_ops_manager/profile?demo_persona_id=alice');
  assert.equal(seen.agents[0].auth, undefined);
});

test("an agent's run history goes to the agents backend, read-only, with only the limit passed on", async () => {
  reset();
  const r = await fetch(`${base}/agent/runs/pe?limit=20&demo_persona_id=bob&role_id=farm_manager`);
  assert.equal(r.status, 200);
  assert.equal(seen.agents[0].method, 'GET');
  assert.equal(seen.agents[0].url, '/api/agents/platform_engineer/runs?limit=20&demo_persona_id=alice');
  assert.equal(seen.agents[0].auth, undefined);
  reset();
  await fetch(`${base}/agent/runs/mgr`);
  assert.equal(seen.agents[0].url, '/api/agents/farm_manager/runs?demo_persona_id=alice');
  reset();
  for (const [p, m] of [['/agent/runs/mgr', 'POST'], ['/agent/runs/boss', 'GET'], ['/agent/runs/mgr?limit=abc', 'GET']]) {
    assert.equal((await fetch(`${base}${p}`, { method: m, body: m === 'POST' ? '{}' : undefined })).status, 404, `${m} ${p}`);
  }
  assert.equal(seen.agents.length, 0);
});

test('the Solar Operations group chat reads and sends as operator Alice, body unchanged', async () => {
  reset();
  await fetch(`${base}/agent/chat/group/messages?message_ids=m1&demo_persona_id=bob`);
  assert.equal(seen.agents[0].url, '/api/conversations/solar-operations/messages?message_ids=m1&demo_persona_id=alice');
  reset();
  const body = JSON.stringify({ client_message_id: 'c1', context_epoch: 1, text: 'Status?', mentions: ['platform_engineer'] });
  await fetch(`${base}/agent/chat/group/messages`, { method: 'POST', headers: { 'content-type': 'application/json' }, body });
  assert.equal(seen.agents[0].method, 'POST');
  assert.equal(seen.agents[0].url, '/api/conversations/solar-operations/messages?demo_persona_id=alice');
  assert.equal(seen.agents[0].body, body);
  assert.equal(seen.agents[0].auth, undefined);
});

test('the agents feed is read-only and passes on only a numeric limit and before', async () => {
  reset();
  await fetch(`${base}/agent/feed?limit=50&before=1234&role_id=x`);
  assert.equal(seen.agents[0].method, 'GET');
  assert.equal(seen.agents[0].url, '/api/agents/feed?limit=50&before=1234&demo_persona_id=alice');
  reset();
  await fetch(`${base}/agent/feed`);
  assert.equal(seen.agents[0].url, '/api/agents/feed?demo_persona_id=alice');
  reset();
  for (const [p, m] of [['/agent/feed', 'POST'], ['/agent/feed?limit=x', 'GET'], ['/agent/feed?before=-1', 'GET'], ['/agent/chat/group/messages', 'DELETE']]) {
    assert.equal((await fetch(`${base}${p}`, { method: m, body: m === 'POST' ? '{}' : undefined })).status, 404, `${m} ${p}`);
  }
  assert.equal(seen.agents.length, 0);
});

test('profiles are read-only', async () => {
  reset();
  const r = await fetch(`${base}/agent/profile/mgr`, { method: 'POST', body: '{}' });
  assert.equal(r.status, 404);
  assert.equal(seen.agents.length, 0);
});

test('only the chat routes reach the agents backend', async () => {
  reset();
  for (const p of ['/agent/vsf/admin/clock', '/agent/agents/farm_manager/settings', '/agent/profile/boss', '/agent/chat/boss/messages', '/agent/chat/mgr/messages/../tasks', '/agent/conversations/solar-operations/messages']) {
    const r = await fetch(`${base}${p}`, { method: 'POST', body: '{}' });
    assert.equal(r.status, 404, p);
  }
  assert.equal(seen.agents.length, 0);
});

test('an agents backend that is down answers 502 with the platform error shape', async () => {
  const r = await fetch(`${deadBase}/agent/chat/mgr/messages`);
  assert.equal(r.status, 502);
  const j = await r.json();
  assert.equal(j.ok, false);
  assert.equal(j.error.code, 'agents_unavailable');
});
