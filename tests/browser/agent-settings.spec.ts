import { expect, test, VSF } from './server';

test.use({ serverEnv: VSF });

test('operator edits one agent and reconnects its sources without changing another agent', async ({ page }) => {
  const route = '/api/agents/platform_engineer/settings';
  const original = await (await page.request.get(route)).json();
  // A shared source: the local MCP server tests/serve_browser.py runs, granted to two agents.
  const { endpoint } = await (await page.request.get('/__test__/remote-mcp')).json();
  const created = await page.request.post('/api/connectors', { data: {
    name: 'Agent settings sample', kind: 'remote_mcp', endpoint, auth: 'bearer', secret: 'warehouse-browser-fixture-token',
  } });
  expect(created.ok()).toBeTruthy();
  const source = (await created.json()).id;
  const base = `/api/connectors/${source}`;
  const probe = await (await page.request.post(`${base}/test?config_revision=1`)).json();
  const granted = await page.request.patch(base, { data: { revision: probe.revision, capabilities: ['list_tables'],
    grants: [{ role: 'farm_manager', identities: ['alice'] }, { role: 'platform_engineer', identities: ['alice'] }] } });
  expect(granted.ok()).toBeTruthy();
  expect((await page.request.patch(base, { data: { revision: (await granted.json()).revision, enabled: true } })).ok()).toBeTruthy();
  try {
    await page.goto('/');
    await page.getByRole('button', { name: 'Platform Engineer DM', exact: true }).click();
    await page.getByRole('button', { name: 'Agent settings', exact: true }).click();
    const settings = page.getByRole('complementary', { name: 'Platform Engineer profile' });
    await settings.getByRole('textbox', { name: 'SOUL.md', exact: true }).fill('You are the thoughtful Platform Engineer. Explain the evidence.');
    await settings.getByRole('button', { name: 'MEMORY.md', exact: true }).click();
    await settings.getByRole('textbox', { name: 'MEMORY.md', exact: true }).fill('Use the east weather station as a cross-check.');
    await settings.getByRole('button', { name: 'Tools', exact: true }).click();
    await settings.getByRole('checkbox', { name: 'search_chat_history', exact: true }).uncheck();
    await settings.getByRole('button', { name: 'Save settings', exact: true }).click();
    await expect(settings.getByRole('status', { name: 'Settings save' })).toContainText('Saved.');
    await page.reload();
    await page.getByRole('button', { name: 'Agent settings', exact: true }).click();
    await expect(settings.getByRole('textbox', { name: 'SOUL.md', exact: true })).toHaveValue('You are the thoughtful Platform Engineer. Explain the evidence.');
    await settings.getByRole('button', { name: 'MEMORY.md', exact: true }).click();
    await expect(settings.getByRole('textbox', { name: 'MEMORY.md', exact: true })).toHaveValue('Use the east weather station as a cross-check.');
    await settings.getByRole('button', { name: 'Tools', exact: true }).click();
    await expect(settings.getByRole('checkbox', { name: 'search_chat_history', exact: true })).not.toBeChecked();
    await settings.getByRole('button', { name: 'Connectors', exact: true }).click();
    const connector = settings.getByRole('article', { name: 'Agent settings sample' });
    await connector.getByLabel('Manage Agent settings sample', { exact: true }).click();
    await connector.getByRole('button', { name: 'Tools and access', exact: true }).click();
    await expect(connector.getByRole('checkbox', { name: 'Farm Manager · Operator Alice', exact: true })).toHaveCount(0);
    // Another agent uses this source, so its approved tools change only from the main Connectors page.
    await expect(connector.getByRole('checkbox', { name: 'list_tables', exact: true })).toBeDisabled();
    await connector.getByRole('button', { name: 'Cancel', exact: true }).click();
    await connector.getByRole('button', { name: 'Disconnect agent', exact: true }).click();
    await expect(connector).toHaveCount(0);
    const sources = await (await page.request.get('/api/connectors')).json();
    expect(sources.find((item: { id: string }) => item.id === source).grants).toEqual([{ role: 'farm_manager', identities: ['alice'] }]);
    await settings.getByRole('checkbox', { name: 'Show other workspace connectors to assign' }).check();
    await connector.getByLabel('Manage Agent settings sample', { exact: true }).click();
    await connector.getByRole('button', { name: 'Tools and access', exact: true }).click();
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
