// Helio's Agents tab against a stand-in gateway: the live platform's /health, and the agent routes
// /agent/chat/<role>/messages, /agent/profile/<role> and /agent/runs/<role>. Needs a built out/index.html (npm run build).
import {test, before, after} from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {chromium} from 'playwright';

const HELIO = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'out', 'index.html');
const turn = (id, text, reply) => ({
  request: {id, text, farm_time: '2026-12-05T06:20:00Z'},
  task: {state: reply ? 'done' : 'running'},
  reply: reply && {id: `${id}:reply`, text: reply, farm_time: '2026-12-05T06:21:00Z'},
});
const RUNS = {
  mgr: [{run_id: 'r2', reason: 'routine.startup', incident_id: null, started_at: '2026-12-05T06:25:49Z', finished_at: '2026-12-05T06:27:02Z',
    status: 'failed', error: 'repeat_limit', tool_calls: 17, cost_usd: 2.66},
  {run_id: 'r1', reason: 'approval.requested', incident_id: 'INC-0002', started_at: '2026-12-05T02:50:34Z', finished_at: '2026-12-05T02:51:10Z',
    status: 'done', error: null, tool_calls: 6, cost_usd: 0.5}],
  pe: [], ops: [],
};

let server, base, browser, posted, runsRoute;
const chats = {};
before(async () => {
  assert.ok(fs.existsSync(HELIO), 'out/index.html missing: run npm run build');
  server = http.createServer((req, res) => {
    const u = new URL(req.url, 'http://x');
    const send = (status, body) => { res.writeHead(status, {'content-type': 'application/json'}); res.end(JSON.stringify(body)); };
    if (u.pathname === '/helio.html') { res.writeHead(200, {'content-type': 'text/html'}); return res.end(fs.readFileSync(HELIO)); }
    if (u.pathname === '/index.html' || u.pathname === '/dashboard.html') { res.writeHead(200, {'content-type': 'text/html'}); return res.end('<!doctype html><title>stub</title>'); }
    if (u.pathname === '/health') return send(200, {ok: true, playback: {paused: true, speed: 1}});
    let m = /^\/agent\/chat\/(pe|ops|mgr)\/messages$/.exec(u.pathname);
    if (m) {
      const list = chats[m[1]] ||= [];
      if (req.method === 'POST') {
        let body = '';
        req.on('data', (c) => { body += c; });
        return req.on('end', () => {
          const sent = JSON.parse(body); posted = {role: m[1], ...sent};
          const id = `msg_${list.length + 1}`;
          list.push(turn(id, sent.text, null));
          setTimeout(() => { list[list.length - 1] = turn(id, sent.text, 'Plant healthy. **INC-0001** stays open; waiting on VT-0001.\n- No new work\n- Recheck at 15:06'); }, 600);
          send(202, {message_id: id});
        });
      }
      const ids = u.searchParams.getAll('message_ids');
      return send(200, {context_epoch: 3, turns: ids.length ? list.filter((t) => ids.includes(t.request.id)) : list});
    }
    m = /^\/agent\/profile\/(pe|ops|mgr)$/.exec(u.pathname);
    if (m) return send(200, {soul: {text: '# Role\nYou coordinate the investigation.'}, playbooks: [{id: 'scenario:soiling'}], tools: ['get_incident', 'list_approvals'],
      memory: {facts: []}, limits: {root_turns: 12, root_tools: 24, root_seconds: 300}});
    m = /^\/agent\/runs\/(pe|ops|mgr)$/.exec(u.pathname);
    if (m) return runsRoute ? send(200, {runs: RUNS[m[1]]}) : send(404, {ok: false, error: {code: 'not_found', message: 'Not an agent route.'}});
    send(404, {});
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  base = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch();
});
after(async () => { await browser?.close(); server?.close(); });

async function openAgents() {
  const page = await browser.newPage({viewport: {width: 1440, height: 900}});
  page.errors = []; page.on('pageerror', (e) => page.errors.push(e.message));
  await page.goto(`${base}/helio.html`);
  await page.locator('#boot').waitFor({state: 'detached', timeout: 15000});
  await page.click('#sbtog');
  await page.click('#tabs button[data-tab=agents]');
  await page.locator('#agents').waitFor({state: 'visible'});
  return page;
}

test('the Agents tab lists the three agents and shows a run that stopped', async () => {
  runsRoute = true;
  chats.mgr = [turn('msg_0', 'Why is INC-0001 still open?', 'The evidence cannot name the fault yet.')];
  const page = await openAgents();
  assert.deepEqual(await page.locator('#agList button b').allTextContents(), ['Farm Manager', 'Platform Engineer', 'Field Ops Manager']);
  await page.locator('#agLog').getByText('The evidence cannot name the fault yet.').waitFor();
  assert.equal(await page.locator('#tabs button[data-tab=agents]').getAttribute('aria-current'), 'page');
  await page.getByText('Stopped · repeat guard').first().waitFor();
  assert.match(await page.locator('.ag-runs').innerText(), /Startup review[\s\S]*17 tool calls[\s\S]*Approval requested · INC-0002/);
  assert.deepEqual(page.errors, []);
  await page.close();
});

test('a message goes to the agent and its reply shows with record IDs marked', async () => {
  runsRoute = true; chats.pe = [];
  const page = await openAgents();
  await page.click('#agList button[data-agent=pe]');
  await page.fill('#agInput', 'Anything abnormal right now?');
  await page.press('#agInput', 'Enter');
  await page.locator('#agLog').getByText('Recheck at 15:06').waitFor({timeout: 10000});
  assert.equal(posted.role, 'pe');
  assert.equal(posted.text, 'Anything abnormal right now?');
  assert.equal(posted.context_epoch, 3);
  assert.match(posted.client_message_id, /^[0-9a-f]{32}$/);
  assert.deepEqual(await page.locator('.ag-card .ag-id').allTextContents(), ['INC-0001', 'VT-0001']);
  assert.equal(await page.locator('.ag-card b').first().innerText(), 'INC-0001');
  assert.deepEqual(page.errors, []);
  await page.close();
});

test('agent text is shown as text, never as markup', async () => {
  runsRoute = true;
  chats.ops = [turn('msg_x', 'hi', '<img src=x onerror="window.__owned=1"> <b>not bold</b>')];
  const page = await openAgents();
  await page.click('#agList button[data-agent=ops]');
  await page.locator('#agLog').getByText('<img src=x onerror="window.__owned=1"> <b>not bold</b>').waitFor();
  assert.equal(await page.locator('#agLog img').count(), 0);
  assert.equal(await page.evaluate(() => window.__owned), undefined);
  await page.close();
});

test('without the runs route the Activity panel says so instead of failing', async () => {
  runsRoute = false;
  const page = await openAgents();
  await page.getByText('Run history needs the gateway route').waitFor();
  assert.deepEqual(page.errors, []);
  await page.close();
});

test("the dashboard's Ask about this opens the agent with the question in the box", async () => {
  runsRoute = true;
  const page = await browser.newPage({viewport: {width: 1440, height: 900}});
  await page.goto(`${base}/helio.html`);
  await page.locator('#boot').waitFor({state: 'detached', timeout: 15000});
  await page.evaluate(() => window.postMessage({type: 'vsf:ask-agent', agent: 'pe', text: "What's going on with INV-09.PV07?"}, location.origin));
  await page.locator('#agents').waitFor({state: 'visible'});
  assert.equal(await page.inputValue('#agInput'), "What's going on with INV-09.PV07?");
  assert.equal(await page.locator('#agList button[aria-current=true] b').innerText(), 'Platform Engineer');
  await page.evaluate(() => window.postMessage({type: 'vsf:ask-agent', agent: 'nobody', text: 'x'}, location.origin));
  assert.equal(await page.locator('#agList button[aria-current=true] b').innerText(), 'Platform Engineer');
  await page.close();
});

test('the list, chat and profile sit side by side, left to right, in the window', async () => {
  // Live 2026-12-04: Helio's own nav rules pinned the agent list to the bottom right and pushed the chat off screen.
  runsRoute = true;
  const page = await openAgents();
  await page.click('#sbtog'); // hide the sidebar, as when the tab is in use
  await page.waitForFunction(() => document.getElementById('agList').getBoundingClientRect().x === 0);
  const box = async (sel) => page.locator(sel).boundingBox();
  const [list, chat, side] = [await box('#agList'), await box('.ag-chat'), await box('#agSide')];
  assert.equal(list.x, 0); assert.equal(list.y, 0); assert.equal(list.height, 900);
  assert.equal(chat.x, list.x + list.width); assert.ok(chat.width >= 560, `chat is ${chat.width}px wide`);
  assert.equal(side.x, chat.x + chat.width); assert.equal(Math.round(side.x + side.width), 1440);
  await page.close();
});

test('with the sidebar open the agent list moves aside instead of hiding under it', async () => {
  runsRoute = true;
  const page = await openAgents(); // sidebar still open
  await page.waitForTimeout(400);
  const list = await page.locator('#agList').boundingBox();
  assert.equal(list.x, 280);
  await page.click('#agList button[data-agent=ops]');
  assert.equal(await page.locator('#agList button[aria-current=true] b').innerText(), 'Field Ops Manager');
  await page.close();
});

test('Settings is a grouped list whose rows open the soul, memory, tools and playbooks', async () => {
  runsRoute = true;
  const page = await openAgents();
  await page.click('.ag-tabs button[data-side=settings]');
  const set = page.locator('.ag-set');
  assert.deepEqual(await set.locator('h3').allTextContents(), ['Agent', 'Wakes up on', 'Limits', 'Soul and memory', 'Access']);
  const value = async (label) => (await set.locator(`.ag-row:has(.ag-row-l:text-is("${label}")) .ag-row-v`).innerText()).trim();
  assert.equal(await value('Chat'), 'Read-only');
  assert.equal(await value('Last run'), 'Stopped · 14:27');
  assert.equal(await value('Chat reply'), '12 turns · 24 tools');
  assert.equal(await value('Memory'), '0 notes');
  assert.equal(await value('Tools'), '2');
  assert.equal(await value('Playbooks'), '1');
  assert.ok((await set.locator('.ag-row-l').allTextContents()).includes('Approval requested'));
  // rows with more behind them open a page in the panel, with a way back
  await set.locator('button.ag-row:has-text("Soul")').click();
  assert.equal(await page.locator('.ag-sub-h').innerText(), 'Farm Manager / Soul');
  assert.match(await page.locator('.ag-sub').innerText(), /You coordinate the investigation\./);
  await page.click('.ag-back');
  await set.locator('button.ag-row:has-text("Tools")').click();
  assert.deepEqual(await page.locator('.ag-sub .ag-row-l').allTextContents(), ['get_incident', 'list_approvals']);
  await page.click('.ag-back');
  await set.locator('button.ag-row:has-text("Playbooks")').click();
  assert.deepEqual(await page.locator('.ag-sub .ag-row-l').allTextContents(), ['Soiling']);
  await page.click('.ag-back');
  assert.equal(await set.locator('h3').count(), 5);
  assert.deepEqual(page.errors, []);
  await page.close();
});
