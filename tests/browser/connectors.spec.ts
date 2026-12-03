import { expect, test, type APIRequestContext, type Request } from '@playwright/test';
import { navigate } from './navigation';

test('Alice previews a snapshot, grants scoped agent evidence, and can disable and remove it', async ({ page }) => {
  await page.goto('/#asset=GRID-01');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await page.getByRole('button', { name: 'Connectors', exact: true }).click();
  const registry = page.getByRole('region', { name: 'Connectors' });
  await expect(registry.getByText('Solar Simulator', { exact: true })).toBeVisible();
  await expect(registry.getByText('Approved simulated maintenance')).toBeHidden();
  await registry.getByLabel('Manage Solar Simulator', { exact: true }).click();
  await expect(registry.getByText('Approved simulated maintenance')).toBeVisible();
  await registry.getByRole('button', { name: '+ Add connector', exact: true }).click();
  await registry.getByRole('button', { name: 'Telemetry or weather snapshot', exact: true }).click();
  await registry.getByLabel('Connector name').fill('Grid training sample');
  await registry.getByRole('combobox', { name: 'Provenance', exact: true }).selectOption('synthetic');
  await registry.getByLabel('Source reference').fill('Training fixture SOL-22');
  await registry.getByRole('button', { name: 'Save disabled' }).click();
  const connector = registry.getByRole('article', { name: 'Grid training sample' });
  await expect(connector.getByText('Disabled', { exact: true })).toBeVisible();
  await connector.getByRole('button', { name: 'Test', exact: true }).click();
  const file = connector.getByLabel('Snapshot file');
  await file.setInputFiles({
    name: 'bad.csv', mimeType: 'text/csv',
    buffer: Buffer.from('asset_id,measured_at,value,unit\nGRID-01,2026-12-02T05:00:00Z,2750,wrong\n'),
  });
  await connector.getByRole('button', { name: 'Test snapshot' }).click();
  await expect(connector.getByText(/Row 1.*supported power_ac unit/)).toBeVisible();
  await file.setInputFiles({
    name: 'meter.csv', mimeType: 'text/csv',
    buffer: Buffer.from('asset_id,measured_at,value,unit\nGRID-01,2026-12-02T05:00:00Z,2750,W\n'),
  });
  await connector.getByRole('button', { name: 'Test snapshot' }).click();
  await expect(connector.getByText('2.75 kW', { exact: true })).toBeVisible();
  await connector.getByRole('button', { name: 'Agent access' }).click();
  await connector.getByRole('checkbox', { name: 'GRID-01', exact: true }).check();
  await connector.getByRole('checkbox', { name: 'Platform Engineer · Operator Alice', exact: true }).check();
  await connector.getByRole('button', { name: 'Enable connector' }).click();
  await expect(connector.getByText('Enabled', { exact: true })).toBeVisible();
  await navigate(page, 'Farm workspace');
  await expect(page.getByRole('region', { name: 'Asset details' }).getByText('2.75 kW', { exact: true })).toBeVisible();

  await navigate(page, 'Connectors');
  const sourceId = await connector.getAttribute('data-source-id');
  expect(sourceId).toMatch(/^snapshot-/);
  await page.getByRole('button', { name: 'Platform Engineer DM', exact: true }).click();
  const conversation = page.getByRole('region', { name: 'Platform Engineer DM', exact: true });
  const question = `Read the imported training snapshot ${sourceId}.`;
  await conversation.getByRole('textbox', { name: 'Message', exact: true }).fill(question);
  await conversation.getByRole('button', { name: 'Send', exact: true }).click();
  const turn = conversation.getByRole('article').filter({ hasText: question });
  await expect(turn.getByText(/Grid snapshot evidence measured 2.75 kW/)).toBeVisible();
  await turn.getByText('1 tool call').click();
  await expect(turn.getByText('Read snapshot evidence · ok', { exact: true })).toBeVisible();
  await expect(turn.getByRole('region', { name: 'Imported snapshots' }).getByText('2.75 kW', { exact: true })).toBeVisible();
  await turn.getByText('Snapshot provenance').click();
  const evidence = turn.getByRole('link', { name: new RegExp(`^${sourceId}-r1-1$`) });
  const audit = await page.request.get((await evidence.getAttribute('href'))!);
  expect(await audit.json()).toMatchObject({ value: 2.75, unit: 'kW', source_id: sourceId });

  await navigate(page, 'Connectors');
  await connector.getByRole('button', { name: 'Disable', exact: true }).click();
  await navigate(page, 'Farm workspace');
  await expect(page.getByRole('region', { name: 'Asset details' }).getByText('2.75 kW', { exact: true })).toHaveCount(0);
  await navigate(page, 'Platform Engineer DM');
  await expect(turn).toHaveCount(0);
  await navigate(page, 'Connectors');
  await connector.getByRole('button', { name: 'Remove', exact: true }).click();
  await connector.getByRole('button', { name: 'Remove connector', exact: true }).click();
  await expect(connector).toHaveCount(0);
  await page.getByRole('combobox', { name: 'Demo persona' }).selectOption('bob');
  await expect(registry.getByRole('button', { name: '+ Add connector', exact: true })).toHaveCount(0);
});

test('recorded playback suspends connector reads and revalidates grants before showing the live snapshot', async ({ page }) => {
  const create = await page.request.post('/api/connectors', { data: {
    name: 'Playback scope sample', kind: 'telemetry', format: 'csv', provenance: 'synthetic',
    source_reference: 'Training fixture SOL-22',
    mapping: { asset: 'asset_id', measured_at: 'measured_at', value: 'value', unit: 'unit', metric: 'power_ac' },
  } });
  expect(create.status()).toBe(201);
  const { id } = await create.json();
  const base = `/api/connectors/${id}`;
  const testRun = await page.request.post(`${base}/test?config_revision=1`, {
    data: 'asset_id,measured_at,value,unit\nGRID-01,2026-12-02T05:00:00Z,9777,W\n',
  });
  const preview = await testRun.json();
  expect(preview.passed).toBe(true);
  const enabled = await page.request.patch(base, { data: {
    revision: preview.revision, enabled: true, resources: ['GRID-01'],
    grants: [{ role: 'platform_engineer', identities: ['alice'] }],
  } });
  expect(enabled.ok()).toBe(true);
  const active = await enabled.json();
  await page.goto('/#asset=GRID-01');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  const reading = page.getByRole('region', { name: 'Asset details' }).getByText('9.777 kW', { exact: true });
  await expect(reading).toBeVisible();

  const liveRequests: string[] = [];
  const trackLiveRequest = (request: Request) => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith('/api/') && !path.startsWith('/api/recorded-runs')) liveRequests.push(path);
  };
  const picker = page.getByRole('combobox', { name: 'Execution view' });
  await picker.selectOption('sol10-accepted');
  await expect(page.getByRole('region', { name: 'Playback controls' })).toBeVisible();
  page.on('request', trackLiveRequest);
  await expect(page.getByRole('button', { name: 'Connectors', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Platform Engineer DM', exact: true })).toHaveCount(0);
  const disabled = await page.request.patch(base, { data: { revision: active.revision, enabled: false } });
  expect(disabled.ok()).toBe(true);
  await page.getByLabel('Recorded event position').press('End');
  expect(liveRequests).toEqual([]);
  page.off('request', trackLiveRequest);

  // Hold both live authority checks so the cached snapshot cannot pass by racing the refresh.
  let release: () => void = () => {};
  const held = new Promise<void>((resolve) => { release = resolve; });
  await page.route((url) => ['/api/events', '/api/farm/snapshot'].includes(url.pathname), async (route) => {
    await held;
    await route.continue();
  });
  try {
    await picker.selectOption('');
    await expect(page.getByRole('heading', { name: 'Farm inspector' })).toBeVisible();
    await expect(page.getByRole('region', { name: 'Asset details' })).toBeVisible();
    await expect(reading).toHaveCount(0);
  } finally {
    release();
  }
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await navigate(page, 'Connectors');
  await expect(page.getByRole('article', { name: 'Playback scope sample' }).getByText('Disabled', { exact: true })).toBeVisible();
  const exact = await page.request.get(`/api/evidence/${preview.observations[0].id}/content`);
  expect(exact.status()).toBe(404);
});

const access = { enabled: true, resources: ['GRID-01'], grants: [{ role: 'platform_engineer', identities: ['alice'] }] };
const meterFile = (watts: number) => `asset_id,measured_at,value,unit\nGRID-01,2026-12-02T05:00:00Z,${watts},W\n`;

async function seedMeter(request: APIRequestContext, name: string, watts: number) {
  const created = await request.post('/api/connectors', { data: {
    name, kind: 'telemetry', format: 'csv', provenance: 'synthetic', source_reference: 'Review training fixture SOL-22',
    mapping: { asset: 'asset_id', measured_at: 'measured_at', value: 'value', unit: 'unit', metric: 'power_ac' },
  } });
  expect(created.status()).toBe(201);
  const { id } = await created.json();
  const base = `/api/connectors/${id}`;
  const staged = await request.post(`${base}/test?config_revision=1`, { data: meterFile(watts) });
  const preview = await staged.json();
  expect(preview.passed).toBe(true);
  const enabled = await request.patch(base, { data: { revision: preview.revision, ...access } });
  expect(enabled.ok()).toBe(true);
  return { base, id, revision: (await enabled.json()).revision as number };
}

test('the live farm refreshes after a snapshot replacement with the same grants', async ({ page }) => {
  const { base, id, revision } = await seedMeter(page.request, 'Unchanged grant training meter', 2500);
  await page.goto('/#asset=GRID-01');
  const details = page.getByRole('region', { name: 'Asset details' });
  await expect(details.getByText('2.5 kW', { exact: true })).toBeVisible();
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  const edit = await page.request.patch(base, { data: { revision, replace_snapshot: true } });
  expect(edit.status()).toBe(200);
  const tested = await page.request.post(`${base}/test?config_revision=2`, { data: meterFile(9750) });
  const preview = await tested.json();
  expect(preview.passed).toBe(true);
  const enabled = await page.request.patch(base, { data: { revision: preview.revision, ...access } });
  expect(enabled.status()).toBe(200);
  await expect(details.getByText('9.75 kW', { exact: true })).toBeVisible();
  await expect(details.getByText('2.5 kW', { exact: true })).toHaveCount(0);
  const original = await page.request.get(`/api/evidence/${id}-r1-1/content`);
  expect(await original.json()).toMatchObject({ configuration_revision: 1, value: 2.5 });
  expect((await page.request.delete(base, { params: { revision: (await enabled.json()).revision } })).status()).toBe(204);
});

test('the DM withholds cached snapshot evidence during revocation and reconnect revalidation', async ({ page, context }) => {
  const { base, id, revision } = await seedMeter(page.request, 'Revocation training meter', 2775);
  await page.goto('/#asset=GRID-01');
  const status = page.getByRole('status', { name: 'Event connection' });
  await expect(status).toHaveText('Connected');
  await page.getByRole('button', { name: 'Platform Engineer DM', exact: true }).click();
  const thread = page.getByRole('region', { name: 'Platform Engineer DM', exact: true });
  async function ask(question: string) {
    await thread.getByRole('textbox', { name: 'Message', exact: true }).fill(question);
    await thread.getByRole('button', { name: 'Send', exact: true }).click();
  }
  await ask('An unrelated conversation.');
  const ordinary = thread.getByText('The unrelated conversation is visible.', { exact: true });
  await expect(ordinary).toBeVisible();
  const question = `Read the imported training snapshot ${id}.`;
  await ask(question);
  const turn = thread.getByRole('article').filter({ hasText: question });
  const reply = turn.getByText(/Grid snapshot evidence measured 2.775 kW/);
  await expect(reply).toBeVisible();
  await turn.getByText('1 tool call').click();
  await expect(turn.getByText('Read snapshot evidence · ok', { exact: true })).toBeVisible();

  const transcript = (url: URL) => url.pathname === '/api/conversations/dm-alice-platform_engineer/messages';
  let notifyBlocked: () => void = () => {};
  const blocked = new Promise<void>((resolve) => { notifyBlocked = resolve; });
  let releaseBlocked: () => void = () => {};
  const blockedReads = new Promise<void>((resolve) => { releaseBlocked = resolve; });
  await page.route(transcript, async (route) => {
    notifyBlocked();
    await blockedReads;
    await route.continue().catch(() => {});
  });
  let current = revision;
  async function change(enabled: boolean) {
    const response = await page.request.patch(base, { data: { revision: current, enabled } });
    expect(response.status()).toBe(200);
    current = (await response.json()).revision;
  }
  const reading = page.getByRole('region', { name: 'Asset details' }).getByText('2.775 kW', { exact: true });
  try {
    await change(false);
    await blocked;
    await expect(reading).toHaveCount(0);
    await expect(reply).toHaveCount(0);
    await expect(turn.getByText('Read snapshot evidence · ok', { exact: true })).toHaveCount(0);
    await expect(ordinary).toBeVisible();
    expect((await page.request.get(`/api/evidence/${id}-r1-1/content`)).status()).toBe(404);
  } finally {
    releaseBlocked();
    await page.unroute(transcript);
  }
  await expect(turn).toHaveCount(0);
  await change(true);
  await expect(reply).toBeVisible();
  await expect(ordinary).toBeVisible();

  let notifyCaptured: () => void = () => {};
  const captured = new Promise<void>((resolve) => { notifyCaptured = resolve; });
  let releaseCaptured: () => void = () => {};
  const waitForDelivery = new Promise<void>((resolve) => { releaseCaptured = resolve; });
  let notifyDelivered: () => void = () => {};
  const delivered = new Promise<void>((resolve) => { notifyDelivered = resolve; });
  let holdAuthorized = true;
  let firstCaptured = false;
  await page.route(transcript, async (route) => {
    if (route.request().method() !== 'GET' || !holdAuthorized) {
      await route.continue().catch(() => {});
      return;
    }
    if (firstCaptured) {
      await waitForDelivery;
      await route.continue().catch(() => {});
      return;
    }
    firstCaptured = true;
    const response = await route.fetch();
    expect(await response.text()).toContain('Grid snapshot evidence measured 2.775 kW');
    notifyCaptured();
    await waitForDelivery;
    await route.fulfill({ response }).catch(() => {});
    notifyDelivered();
  });
  try {
    await context.setOffline(true);
    await expect(status).toHaveText('Reconnecting');
    await context.setOffline(false);
    await expect(status).toHaveText('Connected');
    await captured;
    await expect(reply).toHaveCount(0);
    await change(false);
    holdAuthorized = false;
    await expect(reading).toHaveCount(0);
    releaseCaptured();
    await delivered;
    await expect(reply).toHaveCount(0);
    await expect(ordinary).toBeVisible();
  } finally {
    releaseCaptured();
    await page.unroute(transcript);
  }
  await change(true);
  await expect(reply).toBeVisible();
  expect((await page.request.delete(base, { params: { revision: current } })).status()).toBe(204);
});
