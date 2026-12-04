import { expect, test, VSF, type APIRequestContext } from './server';

test.use({ serverEnv: VSF });

const TOKEN = 'warehouse-browser-fixture-token';

/** The local MCP server tests/serve_browser.py runs, enabled for the Platform Engineer in Alice's DMs. */
async function seedWarehouse(request: APIRequestContext) {
  const { endpoint } = await (await request.get('/__test__/remote-mcp')).json();
  const created = await request.post('/api/connectors', { data: {
    name: 'Warehouse', kind: 'remote_mcp', endpoint, auth: 'bearer', secret: TOKEN,
  } });
  expect(created.status()).toBe(201);
  const { id } = await created.json();
  const base = `/api/connectors/${id}`;
  const probe = await (await request.post(`${base}/test?config_revision=1`)).json();
  expect(probe.passed).toBe(true);
  const granted = await request.patch(base, { data: { revision: probe.revision, capabilities: ['list_tables'],
    grants: [{ role: 'platform_engineer', identities: ['alice'] }] } });
  expect(granted.ok()).toBe(true);
  const enabled = await request.patch(base, { data: { revision: (await granted.json()).revision, enabled: true } });
  expect(enabled.ok()).toBe(true);
  return { base, revision: (await enabled.json()).revision as number };
}

test('the DM withholds cached source-dependent replies during revocation and reconnect revalidation', async ({ page, context }) => {
  const { base, revision } = await seedWarehouse(page.request);
  await page.goto('/');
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
  const question = 'Which tables are in the warehouse?';
  await ask(question);
  const turn = thread.getByRole('article').filter({ hasText: question });
  const reply = turn.getByText('Warehouse returned {"tables": ["inverter_logs", "work_orders"]}.');
  await expect(reply).toBeVisible();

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
  try {
    await change(false);
    await blocked;
    await expect(reply).toHaveCount(0);
    await expect(ordinary).toBeVisible();
  } finally {
    releaseBlocked();
    await page.unroute(transcript);
  }
  await expect(turn).toHaveCount(0);
  // Re-enabling grants a new access generation: replies read under the revoked grant stay hidden. Ask again.
  await change(true);
  await expect(ordinary).toBeVisible();
  await expect(turn).toHaveCount(0);
  await ask(question);
  await expect(reply).toBeVisible();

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
    expect(await response.text()).toContain('Warehouse returned');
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
    releaseCaptured();
    await delivered;
    await expect(reply).toHaveCount(0);
    await expect(ordinary).toBeVisible();
  } finally {
    releaseCaptured();
    await page.unroute(transcript);
  }
  await change(true);
  await expect(ordinary).toBeVisible();
  await expect(reply).toHaveCount(0);
  expect((await page.request.delete(base, { params: { revision: current } })).status()).toBe(204);
});
