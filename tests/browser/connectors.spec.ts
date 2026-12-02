import { expect, test, type Request } from '@playwright/test';

test('Alice previews a snapshot, grants scoped agent evidence, and can disable and remove it', async ({ page }) => {
  await page.goto('/#asset=GRID-01');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await page.getByRole('button', { name: 'Connectors', exact: true }).click();
  const registry = page.getByRole('region', { name: 'Connectors' });
  await expect(registry.getByText('Solar Simulator', { exact: true })).toBeVisible();
  await expect(registry.getByText('Approved simulated maintenance')).toBeVisible();
  await registry.getByRole('button', { name: '+ Add connector', exact: true }).click();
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
  await expect(page.getByRole('region', { name: 'Asset details' }).getByText('2.75 kW', { exact: true })).toBeVisible();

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

  await connector.getByRole('button', { name: 'Disable', exact: true }).click();
  await expect(page.getByRole('region', { name: 'Asset details' }).getByText('2.75 kW', { exact: true })).toHaveCount(0);
  await expect(turn).toHaveCount(0);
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
  await expect(page.getByRole('article', { name: 'Playback scope sample' }).getByText('Disabled', { exact: true })).toBeVisible();
  const exact = await page.request.get(`/api/evidence/${preview.observations[0].id}/content`);
  expect(exact.status()).toBe(404);
});
