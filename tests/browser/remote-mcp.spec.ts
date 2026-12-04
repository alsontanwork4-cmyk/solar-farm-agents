import { expect, test, VSF } from './server';

test.use({ serverEnv: VSF });

const TOKEN = 'warehouse-browser-fixture-token';

test('operator connects an MCP server from agent settings, approves a read-only tool and the agent uses it', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled Responses browser fixture');
  // tests/serve_browser.py serves a local MCP server on a free port and reports its URL here.
  const { endpoint } = await (await page.request.get('/__test__/remote-mcp')).json();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await page.getByRole('button', { name: 'Platform Engineer DM', exact: true }).click();
  await page.getByRole('button', { name: 'Agent settings', exact: true }).click();
  const settings = page.getByRole('complementary', { name: 'Platform Engineer profile' });
  await settings.getByRole('button', { name: 'Connectors', exact: true }).click();
  // The agent panel offers the same one-click gallery as the Connectors page, Supabase included.
  const gallery = settings.getByRole('region', { name: 'Add a source' });
  await expect(gallery.getByRole('button', { name: 'Connect Supabase', exact: true })).toBeEnabled();
  await gallery.getByRole('button', { name: 'Connect MCP server', exact: true }).click();

  const form = settings.getByRole('form', { name: 'New MCP server connector' });
  await form.getByLabel('Connector name').fill('Warehouse');
  await form.getByLabel('Server URL').fill(endpoint);
  const token = form.getByLabel('Access token');
  await token.fill(TOKEN);
  await form.getByRole('button', { name: 'Save disabled', exact: true }).click();

  const card = settings.getByRole('article', { name: 'Warehouse' });
  let sourceId: string | null = null;
  try {
    await expect(card.getByText('MCP server · 127.0.0.1', { exact: false })).toBeVisible();
    sourceId = await card.getAttribute('data-source-id');
    await expect(card).not.toContainText(TOKEN);
    await expect(card.getByRole('button', { name: 'Enable connector', exact: true })).toBeDisabled();
    await card.getByRole('button', { name: 'Test', exact: true }).click();
    await expect(card.getByText(/^Passed ·/)).toBeVisible();

    await card.getByRole('button', { name: 'Tools and access', exact: true }).click();
    const tools = card.getByRole('group', { name: 'Approved tools' });
    await expect(tools.getByRole('checkbox', { name: 'drop_table', exact: true })).toBeDisabled();
    await expect(tools.getByRole('checkbox', { name: 'notes', exact: true })).toBeDisabled();
    await expect(card.getByRole('checkbox', { name: 'Farm Manager · Operator Alice', exact: true })).toHaveCount(0);
    await tools.getByRole('checkbox', { name: 'list_tables', exact: true }).check();
    await card.getByRole('checkbox', { name: 'Platform Engineer · Operator Alice', exact: true }).check();
    await card.getByRole('button', { name: 'Save access', exact: true }).click();
    await expect(card.getByText('list_tables', { exact: true })).toBeVisible();
    await card.getByRole('button', { name: 'Enable connector', exact: true }).click();
    await expect(card.getByText('Enabled', { exact: true })).toBeVisible();

    const thread = page.getByRole('region', { name: 'Platform Engineer DM', exact: true });
    const message = thread.getByRole('textbox', { name: 'Message', exact: true });
    await message.fill('Which tables are in the warehouse?');
    await message.press('Enter');
    await expect(thread.getByText('Warehouse returned {"tables": ["inverter_logs", "work_orders"]}.')).toBeVisible({ timeout: 20_000 });
  } finally {
    if (sourceId) {
      const sources = await (await page.request.get('/api/connectors')).json();
      const source = sources.find((item: { id: string }) => item.id === sourceId);
      if (source) await page.request.delete(`/api/connectors/${sourceId}?revision=${source.revision}`);
    }
  }
});
