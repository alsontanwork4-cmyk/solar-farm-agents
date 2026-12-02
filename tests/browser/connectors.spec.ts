import { expect, test } from '@playwright/test';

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
