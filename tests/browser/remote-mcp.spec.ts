import { expect, test } from '@playwright/test';

const REF = 'solarfixtureproject1';
const TOKEN = 'sbp_browser-fixture-token';

test('operator adds a read-only Supabase connector from agent settings and the agent queries it', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled Responses browser fixture');
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await page.getByRole('button', { name: 'Platform Engineer DM', exact: true }).click();
  await page.getByRole('button', { name: 'Agent settings', exact: true }).click();
  const settings = page.getByRole('complementary', { name: 'Platform Engineer profile' });
  await settings.getByRole('button', { name: 'Connectors', exact: true }).click();
  await settings.getByRole('button', { name: '+ Add connector', exact: true }).click();
  const chooser = settings.getByRole('group', { name: 'Choose a connector type' });
  await expect(chooser.getByRole('button', { name: 'MCP server', exact: true })).toBeVisible();
  await chooser.getByRole('button', { name: 'Supabase', exact: true }).click();

  const form = settings.getByRole('form', { name: 'New Supabase connector' });
  await form.getByLabel('Project ref').fill(REF);
  const token = form.getByLabel('Personal access token');
  await token.fill(TOKEN);
  await form.getByRole('button', { name: 'Save disabled', exact: true }).click();

  const card = settings.getByRole('article', { name: 'Supabase' });
  let sourceId: string | null = null;
  try {
    await expect(card.getByText(`Supabase · ${REF} · read-only`)).toBeVisible();
    sourceId = await card.getAttribute('data-source-id');
    await expect(card).not.toContainText(TOKEN);
    await expect(card.getByRole('button', { name: 'Enable connector', exact: true })).toBeDisabled();
    await card.getByRole('button', { name: 'Test', exact: true }).click();
    await expect(card.getByText(/^Passed ·/)).toBeVisible();
    await expect(card.getByText('supabase 2.1.0', { exact: false })).toBeVisible();

    await card.getByRole('button', { name: 'Tools and access', exact: true }).click();
    const tools = card.getByRole('group', { name: 'Approved tools' });
    await expect(tools.getByRole('checkbox', { name: 'apply_migration', exact: true })).toBeDisabled();
    await expect(card.getByRole('checkbox', { name: 'Farm Manager · Operator Alice', exact: true })).toHaveCount(0);
    await tools.getByRole('checkbox', { name: 'execute_sql', exact: true }).check();
    await card.getByRole('checkbox', { name: 'Platform Engineer · Operator Alice', exact: true }).check();
    await card.getByRole('button', { name: 'Save access', exact: true }).click();
    await expect(card.getByText('execute_sql', { exact: true })).toBeVisible();
    await card.getByRole('button', { name: 'Enable connector', exact: true }).click();
    await expect(card.getByText('Enabled', { exact: true })).toBeVisible();

    const thread = page.getByRole('region', { name: 'Platform Engineer DM', exact: true });
    const message = thread.getByRole('textbox', { name: 'Message', exact: true });
    await message.fill('Total energy from Supabase?');
    await message.press('Enter');
    await expect(thread.getByText('Supabase returned {"rows": [{"inverter": "B02-I03", "kwh": 812.5}]}.')).toBeVisible({ timeout: 20_000 });
  } finally {
    if (sourceId) {
      const sources = await (await page.request.get('/api/connectors')).json();
      const source = sources.find((item: { id: string }) => item.id === sourceId);
      if (source) await page.request.delete(`/api/connectors/${sourceId}?revision=${source.revision}`);
    }
  }
});
