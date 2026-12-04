import { expect, test, VSF } from './server';

test.use({ serverEnv: VSF });

test('Enter sends the message and Shift+Enter inserts a new line', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled Responses browser fixture');
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await page.getByRole('button', { name: 'Field Ops Manager DM', exact: true }).click();
  const thread = page.getByRole('region', { name: 'Field Ops Manager DM', exact: true });
  const message = thread.getByRole('textbox', { name: 'Message', exact: true });
  await message.fill('First line');
  await message.press('Shift+Enter');
  await message.pressSequentially('second line');
  await expect(message).toHaveValue('First line\nsecond line');
  const sent = page.waitForRequest((request) => request.method() === 'POST'
    && request.url().includes('/messages') && request.postDataJSON()?.text === 'First line\nsecond line');
  await message.press('Enter');
  await sent;
  await expect(message).toHaveValue('');
});

test('the right side panel shows the current agent settings instead of farm details', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await expect(page.getByText('In this workspace', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Field Ops Manager DM', exact: true }).click();
  const panel = page.getByRole('complementary', { name: 'Field Ops Manager profile', exact: true });
  await expect(panel).toBeVisible();
  await expect(panel.getByRole('textbox', { name: 'SOUL.md', exact: true })).toBeVisible();
  const thread = page.getByRole('region', { name: 'Field Ops Manager DM', exact: true });
  const box = await thread.boundingBox();
  const side = await panel.boundingBox();
  expect(side!.x).toBeGreaterThanOrEqual(box!.x + box!.width - 1);
  await panel.getByRole('button', { name: 'Close profile', exact: true }).click();
  await expect(panel).toBeHidden();
  await page.getByRole('button', { name: 'Agent settings panel', exact: true }).click();
  await expect(panel).toBeVisible();
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await page.keyboard.press('Escape');
  await expect(panel).toBeHidden();
  await page.getByRole('button', { name: 'Agent settings panel', exact: true }).click();
  await expect(panel).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(panel).toBeHidden();
  await page.getByRole('button', { name: 'Open navigation', exact: true }).click();
  await page.getByRole('navigation', { name: 'Workspace' }).getByRole('button', { name: 'Field Ops Manager DM', exact: true }).click();
  await thread.getByRole('button', { name: 'Agent settings', exact: true }).click();
  await expect(panel).toBeInViewport();
  await panel.getByRole('button', { name: 'Close profile', exact: true }).click();
  await expect(thread.getByRole('textbox', { name: 'Message', exact: true })).toBeInViewport();
});

test('the settings panel keeps its tab when connector access changes in the background', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await page.getByRole('button', { name: 'Platform Engineer DM', exact: true }).click();
  const panel = page.getByRole('complementary', { name: 'Platform Engineer profile', exact: true });
  await panel.getByRole('button', { name: 'Connectors', exact: true }).click();
  await expect(panel.getByRole('button', { name: 'Connectors', exact: true })).toHaveAttribute('aria-pressed', 'true');

  const { endpoint } = await (await page.request.get('/__test__/remote-mcp')).json();
  const created = await page.request.post('/api/connectors', { data: {
    name: 'Background grant sample', kind: 'remote_mcp', endpoint, auth: 'bearer', secret: 'warehouse-browser-fixture-token',
  } });
  expect(created.ok()).toBeTruthy();
  const source = (await created.json()).id;
  const base = `/api/connectors/${source}`;
  try {
    const probe = await (await page.request.post(`${base}/test?config_revision=1`)).json();
    expect(probe.passed).toBe(true);
    const granted = await page.request.patch(base, { data: { revision: probe.revision, capabilities: ['list_tables'],
      grants: [{ role: 'platform_engineer', identities: ['alice'] }] } });
    expect(granted.ok()).toBeTruthy();
    expect((await page.request.patch(base, { data: { revision: (await granted.json()).revision, enabled: true } })).ok()).toBeTruthy();
    // The access change reaches the open panel: it lists the new source without resetting to SOUL.md.
    await expect(panel.getByRole('article', { name: 'Background grant sample' })).toBeVisible();
    await expect(panel.getByRole('button', { name: 'Connectors', exact: true })).toHaveAttribute('aria-pressed', 'true');
  } finally {
    const current = (await (await page.request.get('/api/connectors')).json()).find((item: { id: string }) => item.id === source);
    if (current) await page.request.delete(`${base}?revision=${current.revision}`);
  }
});
