import { spawn, type ChildProcess } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rename, rm, writeFile } from 'node:fs/promises';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';
import { navigate } from './navigation';

async function portForFixture() {
  const listener = createServer().listen(0, '127.0.0.1');
  await once(listener, 'listening');
  const address = listener.address();
  if (!address || typeof address === 'string') throw new Error('No loopback address.');
  await new Promise<void>((resolve, reject) => listener.close((error) => error ? reject(error) : resolve()));
  return address.port;
}

test('reconnect after restart shows retained work and requires operator action', async ({ page, playwright }) => {
  test.setTimeout(60_000);
  const directory = await mkdtemp(join(tmpdir(), 'solar-25-browser-'));
  const port = await portForFixture();
  const url = `http://127.0.0.1:${port}`;
  const api = await playwright.request.newContext({ baseURL: url });
  let backend: ChildProcess | undefined;
  let logs = '';
  async function setClock(seconds: number) {
    await writeFile(join(directory, 'clock.next'), `${seconds}`);
    await rename(join(directory, 'clock.next'), join(directory, 'clock'));
  }
  async function stop() {
    if (!backend?.pid || backend.exitCode !== null || backend.signalCode !== null) return;
    const stopped = once(backend, 'exit');
    if (process.platform === 'win32') backend.kill('SIGKILL');
    else process.kill(-backend.pid, 'SIGKILL');
    await stopped;
  }
  async function start() {
    backend = spawn('uv', ['run', '--locked', 'python', '-m', 'tests.restart_backend', directory, `${port}`],
      { detached: process.platform !== 'win32' });
    backend.stderr?.on('data', (data: Buffer) => { logs += data.toString(); });
    await expect.poll(async () => {
      try { return (await api.get('/api/bootstrap', { timeout: 1_000 })).status(); } catch { return 0; }
    }, { timeout: 15_000 }).toBe(200);
  }
  async function clock() { return (await (await api.get('/api/farm/snapshot')).json()).replay; }
  const state = page.getByRole('status', { name: 'Replay state', exact: true });
  const eventConnection = page.getByRole('status', { name: 'Event connection', exact: true });
  try {
    await setClock(0);
    await start();
    await page.goto(`${url}/#asset=GRID-01`);
    await expect(eventConnection).toHaveText('Connected');
    await page.getByRole('button', { name: 'Start', exact: true }).click();
    await expect(state).toHaveText('Running');
    await setClock(4);
    await expect.poll(async () => (await clock()).tick).toBe(514);
    const { cases: [item] } = await (await api.get('/api/cases')).json();
    const caseUrl = `/api/cases/${item.id}`;
    await expect.poll(async () => (await (await api.get(caseUrl)).json()).tasks[0].state).toBe('done');
    const now = await clock();
    const { revision } = await (await api.get(caseUrl)).json();
    const assigned = await api.post(`${caseUrl}/inspections/demo-assignments`, { data: {
      command_id: 'browser-restart-clamp', run_id: now.run_id, replay_version: now.version, case_revision: revision,
      inspection_type: 'string_current_clamp', target_id: 'B02-I03-M04',
    } });
    expect(assigned.status()).toBe(202);
    const assignment = await assigned.json();
    await expect.poll(async () => (await (await api.get(`${caseUrl}/inspections`)).json()).jobs.length).toBe(1);
    await expect.poll(async () => (await clock()).diagnostic_hold_task_id).toBeUndefined();

    const created = await api.post('/api/connectors', { data: {
      name: 'Restart scope sample', kind: 'telemetry', format: 'csv', provenance: 'synthetic',
      source_reference: 'Controlled SOL-25 fixture',
      mapping: { asset: 'asset_id', measured_at: 'measured_at', value: 'value', unit: 'unit', metric: 'power_ac' },
    } });
    expect(created.status()).toBe(201);
    const { id: sourceId } = await created.json();
    const connectorUrl = `/api/connectors/${sourceId}`;
    const preview = await (await api.post(`${connectorUrl}/test?config_revision=1`, {
      data: 'asset_id,measured_at,value,unit\nGRID-01,2026-12-02T05:00:00Z,2775,W\n',
    })).json();
    expect(preview.passed).toBe(true);
    const enabled = await api.patch(connectorUrl, { data: {
      revision: preview.revision, enabled: true, resources: ['GRID-01'],
      grants: [{ role: 'platform_engineer', identities: ['alice'] }],
    } });
    expect(enabled.ok()).toBe(true);
    const connectorRevision = (await enabled.json()).revision;
    const persona = page.getByRole('combobox', { name: 'Demo persona' });
    const openDm = () => navigate(page, 'Platform Engineer DM');
    await openDm();
    const dm = page.getByRole('region', { name: 'Platform Engineer DM', exact: true });
    await dm.getByRole('textbox', { name: 'Message', exact: true }).fill('An unrelated conversation.');
    await dm.getByRole('button', { name: 'Send', exact: true }).click();
    const ordinary = dm.getByText('The unrelated conversation is visible.', { exact: true });
    await expect(ordinary).toBeVisible();
    await dm.getByRole('textbox', { name: 'Message', exact: true }).fill(`Read the imported training snapshot ${sourceId}.`);
    await dm.getByRole('button', { name: 'Send', exact: true }).click();
    const reply = dm.getByText(/Grid snapshot evidence measured 2.775 kW/);
    const reading = page.getByRole('region', { name: 'Asset details' }).getByText('2.775 kW', { exact: true });
    await expect(reply).toBeVisible();
    await navigate(page, 'Farm workspace');
    await expect(reading).toBeVisible();
    await openDm();

    await stop();
    await expect(eventConnection).toHaveText('Reconnecting');
    await expect(reply).toHaveCount(0);
    await setClock(10_004);
    await start();
    await expect(eventConnection).toHaveText('Connected');
    await navigate(page, 'Farm workspace');
    await expect(state).toHaveText('Paused');
    await expect(page.getByRole('heading', { name: 'Backend restarted' })).toBeVisible();
    await expect(page.getByText(/String-current clamp · scheduled · \$80 reserved · \$0 charged/i)).toBeVisible();
    expect(await clock()).toMatchObject({ tick: 514, run_id: now.run_id, restart_pending: true });
    await openDm();
    await expect(reply).toBeVisible();
    expect((await api.patch(connectorUrl, { data: { revision: connectorRevision, enabled: false } })).ok()).toBe(true);
    await expect(reply).toHaveCount(0);
    await navigate(page, 'Farm workspace');
    await expect(reading).toHaveCount(0);
    expect((await api.get(`/api/evidence/${sourceId}-r1-1/content`)).status()).toBe(404);

    await persona.selectOption('bob');
    await expect(state).toHaveText('Paused');
    await expect(page.getByRole('button', { name: 'Resume', exact: true })).toHaveCount(0);
    expect((await api.get('/api/conversations/dm-alice-platform_engineer/messages?demo_persona_id=bob')).status()).toBe(404);
    await persona.selectOption('alice');
    await page.reload();
    await expect(eventConnection).toHaveText('Connected');
    await expect(state).toHaveText('Paused');
    await expect(page.getByText(/String-current clamp · scheduled/i)).toBeVisible();
    await openDm();
    await expect(ordinary).toBeVisible();
    const paused = await clock();
    const stopped = await api.post(`${caseUrl}/inspections/${assignment.id}/stop?demo_persona_id=bob`, { data: {
      run_id: paused.run_id, replay_version: paused.version,
    } });
    expect(stopped.status()).toBe(204);
    await navigate(page, 'Farm workspace');
    await expect(page.getByText('Hold · Inspection workflow stopped by user.')).toBeVisible();
    await expect(page.getByText(/String-current clamp · cancelled/i)).toBeVisible();
    await page.getByRole('button', { name: 'Resume', exact: true }).click();
    await expect(state).toHaveText('Running');
    expect((await clock()).tick).toBe(514);
    expect((await (await api.get(caseUrl)).json()).holds[0].released_at).toBeNull();
    await page.getByRole('button', { name: 'Reset', exact: true }).click();
    await expect(state).toHaveText('Ready');
    await expect(page.getByText('A new replay is ready. Select Start to begin.')).toBeVisible();
    await expect(page.getByText(/String-current clamp · scheduled/i)).toHaveCount(0);
    await openDm();
    await expect(reply).toHaveCount(0);
    await expect(ordinary).toHaveCount(0);
    expect((await api.get(caseUrl)).status()).toBe(404);
    expect(await clock()).toMatchObject({ state: 'ready', tick: 510, context_epoch: now.context_epoch + 1 });
  } catch (error) {
    await test.info().attach('disposable-backend.log', { body: logs, contentType: 'text/plain' });
    throw error;
  } finally {
    await stop();
    await api.dispose();
    await rm(directory, { recursive: true, force: true });
  }
});
