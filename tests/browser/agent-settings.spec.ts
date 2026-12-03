import { expect, test } from './server';

test('operator edits one agent and reconnects its sources without changing another agent', async ({ page }) => {
  const route = '/api/agents/platform_engineer/settings';
  const original = await (await page.request.get(route)).json();
  const created = await page.request.post('/api/connectors', { data: {
    name: 'Agent settings sample', kind: 'telemetry', format: 'csv', provenance: 'synthetic', source_reference: 'Settings workflow fixture',
    mapping: { asset: 'asset_id', measured_at: 'measured_at', value: 'value', unit: 'unit', metric: 'power_ac' },
  } });
  expect(created.ok()).toBeTruthy();
  const source = (await created.json()).id;
  const base = `/api/connectors/${source}`;
  const preview = await (await page.request.post(`${base}/test?config_revision=1`, {
    data: 'asset_id,measured_at,value,unit\nGRID-01,2026-12-02T05:00:00Z,2750,W\n',
  })).json();
  expect((await page.request.patch(base, { data: { revision: preview.revision, enabled: true, resources: ['GRID-01'],
    grants: [{ role: 'farm_manager', identities: ['alice'] }, { role: 'platform_engineer', identities: ['alice'] }],
  } })).ok()).toBeTruthy();
  try {
    await page.goto('/');
    await page.getByRole('button', { name: 'Platform Engineer DM', exact: true }).click();
    await page.getByRole('button', { name: 'Agent settings', exact: true }).click();
    const settings = page.getByRole('complementary', { name: 'Platform Engineer profile' });
    await settings.getByRole('textbox', { name: 'SOUL.md', exact: true }).fill('You are the thoughtful Platform Engineer. Explain the evidence.');
    await settings.getByRole('button', { name: 'MEMORY.md', exact: true }).click();
    await settings.getByRole('textbox', { name: 'MEMORY.md', exact: true }).fill('Use the east weather station as a cross-check.');
    await settings.getByRole('button', { name: 'Tools', exact: true }).click();
    await settings.getByRole('checkbox', { name: 'search_history', exact: true }).uncheck();
    await settings.getByRole('button', { name: 'Save settings', exact: true }).click();
    await expect(settings.getByRole('status', { name: 'Settings save' })).toContainText('Saved.');
    await page.reload();
    await page.getByRole('button', { name: 'Agent settings', exact: true }).click();
    await expect(settings.getByRole('textbox', { name: 'SOUL.md', exact: true })).toHaveValue('You are the thoughtful Platform Engineer. Explain the evidence.');
    await settings.getByRole('button', { name: 'MEMORY.md', exact: true }).click();
    await expect(settings.getByRole('textbox', { name: 'MEMORY.md', exact: true })).toHaveValue('Use the east weather station as a cross-check.');
    await settings.getByRole('button', { name: 'Tools', exact: true }).click();
    await expect(settings.getByRole('checkbox', { name: 'search_history', exact: true })).not.toBeChecked();
    await settings.getByRole('button', { name: 'Connectors', exact: true }).click();
    const connector = settings.getByRole('article', { name: 'Agent settings sample' });
    await connector.getByLabel('Manage Agent settings sample', { exact: true }).click();
    await connector.getByRole('button', { name: 'Agent access', exact: true }).click();
    await expect(connector.getByRole('checkbox', { name: 'Farm Manager · Operator Alice', exact: true })).toHaveCount(0);
    await expect(connector.getByRole('checkbox', { name: 'GRID-01', exact: true })).toBeDisabled();
    await connector.getByRole('button', { name: 'Cancel', exact: true }).click();
    await connector.getByRole('button', { name: 'Disconnect agent', exact: true }).click();
    await expect(connector).toHaveCount(0);
    const sources = await (await page.request.get('/api/connectors')).json();
    expect(sources.find((item: { id: string }) => item.id === source).grants).toEqual([{ role: 'farm_manager', identities: ['alice'] }]);
    await settings.getByRole('checkbox', { name: 'Show other workspace connectors to assign' }).check();
    await connector.getByLabel('Manage Agent settings sample', { exact: true }).click();
    await connector.getByRole('button', { name: 'Agent access', exact: true }).click();
    await connector.getByRole('checkbox', { name: 'Platform Engineer · Operator Alice', exact: true }).check();
    await connector.getByRole('button', { name: 'Save access', exact: true }).click();
    await settings.getByRole('checkbox', { name: 'Show other workspace connectors to assign' }).uncheck();
    await expect(connector).toBeVisible();
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(settings).toBeHidden();
    await page.getByRole('button', { name: 'Agent settings', exact: true }).click();
    await expect(settings.getByRole('button', { name: 'Close profile' })).toBeInViewport();
    expect(await settings.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBeTruthy();
  } finally {
    const current = await (await page.request.get(route)).json();
    await page.request.patch(route, { data: { revision: current.revision, soul: original.soul, memory: original.memory, disabled_tools: original.disabled_tools } });
    const items = await (await page.request.get('/api/connectors')).json();
    const item = items.find((value: { id: string }) => value.id === source);
    if (item) await page.request.delete(`${base}?revision=${item.revision}`);
  }
});

test('the open agent settings panel keeps its section and unsaved draft across an event reconnect', async ({ page, context }) => {
  await page.goto('/');
  const connection = page.getByRole('status', { name: 'Event connection' });
  await expect(connection).toHaveText('Connected');
  await page.getByRole('button', { name: 'Platform Engineer DM', exact: true }).click();
  await page.getByRole('button', { name: 'Agent settings', exact: true }).click();
  const settings = page.getByRole('complementary', { name: 'Platform Engineer profile' });
  await settings.getByRole('button', { name: 'MEMORY.md', exact: true }).click();
  await settings.getByRole('textbox', { name: 'MEMORY.md', exact: true }).fill('Unsaved note kept across reconnect.');
  const tools = settings.getByRole('button', { name: 'Tools', exact: true });
  await tools.click();

  await context.setOffline(true);
  await expect(connection).not.toHaveText('Connected');
  await context.setOffline(false);
  await expect(connection).toHaveText('Connected');

  await expect(tools).toHaveAttribute('aria-pressed', 'true');
  await settings.getByRole('button', { name: 'MEMORY.md', exact: true }).click();
  await expect(settings.getByRole('textbox', { name: 'MEMORY.md', exact: true })).toHaveValue('Unsaved note kept across reconnect.');
});
