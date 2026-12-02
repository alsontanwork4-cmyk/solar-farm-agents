import { expect, test } from '@playwright/test';
import type { ChatTurn } from '../../frontend/src/api';
import { navigate } from './navigation';

const messages = '/api/conversations/solar-operations/messages';

test('Investigate clears mentions and displays the actual case task receipt', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled browser fixture');
  await page.setViewportSize({ width: 1440, height: 950 });
  await page.goto('/?view=chat#asset=B03');
  const group = page.getByRole('region', { name: 'Solar Operations' });
  const mention = group.getByRole('button', { name: '@Field Ops Manager', exact: true });
  await mention.click();
  await expect(mention).toHaveAttribute('aria-pressed', 'true');
  const purpose = group.getByLabel('Message purpose');
  await purpose.selectOption('investigate');
  await expect(mention).toBeDisabled();
  await expect(mention).toHaveAttribute('aria-pressed', 'false');
  await purpose.selectOption('question');
  await expect(mention).toBeEnabled();
  await expect(mention).toHaveAttribute('aria-pressed', 'false');
  await purpose.selectOption('investigate');
  const text = 'Check B03 output against its peers.';
  await group.getByRole('textbox', { name: 'Message' }).fill(text);
  const accepted = page.waitForResponse((res) => res.url().endsWith(messages + '?demo_persona_id=alice')
    && res.request().method() === 'POST' && res.request().postDataJSON().text === text);
  await group.getByRole('button', { name: 'Send', exact: true }).click();
  const response = await accepted;
  expect(response.status()).toBe(202);
  expect(response.request().postDataJSON().mentions).toEqual([]);
  const receipt = await response.json();
  expect(receipt.recipient_id).toBe('platform_engineer');
  expect(receipt.consultation).toBeNull();
  const turn = group.getByRole('article').filter({ hasText: text });
  await expect(turn.getByRole('link', { name: 'Case · B03' })).toBeVisible();
  await expect(turn.getByText(/Platform Engineer case task/)).toBeVisible();
  await expect(turn.getByText(receipt.task_id, { exact: true })).toBeVisible();
  await expect(turn.getByRole('button', { name: 'Stop reply' })).toHaveCount(0);
});

test('loaded older replies settle through SSE and reconcile on reconnect', async ({ page, context }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled Responses fixture');
  test.setTimeout(45_000);
  await page.addInitScript(() => {
    const Native = window.EventSource;
    window.EventSource = class extends Native {
      constructor(url: string | URL, config?: EventSourceInit) {
        super(url, config);
        this.addEventListener('conversation.activity', (event: MessageEvent<string>) => {
          const id = window.sessionStorage.getItem('suppress-operations-events');
          if (id && JSON.parse(event.data).entity_id === id) event.stopImmediatePropagation();
        });
      }
    };
  });
  await page.setViewportSize({ width: 1440, height: 950 });
  const refreshes: string[][] = [];
  page.on('request', (request) => {
    const url = new URL(request.url());
    const ids = url.searchParams.getAll('message_ids');
    if (request.method() === 'GET' && url.pathname === messages && ids.length) refreshes.push(ids);
  });
  await page.goto('/');
  const group = page.getByRole('region', { name: 'Solar Operations' });
  const compose = group.getByRole('textbox', { name: 'Message' });
  const connection = page.getByRole('status', { name: 'Event connection' });
  await expect(connection).toHaveText('Connected');
  const clock = async () => (await (await page.request.get('/api/farm/snapshot')).json()).replay;
  const replay = await clock();
  const list = async (before?: string) => {
    const res = await page.request.get(messages, { params: before ? { before_message_id: before } : {} });
    return (await res.json()).turns as ChatTurn[];
  };

  for (const [index, question] of ['Hold older reply for SSE update.', 'Hold older reply through reconnect.'].entries()) {
    await compose.fill(question);
    await group.getByRole('button', { name: 'Send', exact: true }).click();
    const turn = group.getByRole('article').filter({ hasText: question });
    await expect(turn.getByRole('button', { name: 'Stop reply' })).toBeVisible();
    const pending = (await list()).find((item) => item.request.text === question);
    expect(pending).toBeDefined();
    const id = pending!.request.id;
    let firstLaterId = '';
    for (let offset = 0; offset < 30; offset++) {
      const later = await page.request.post(messages, { data: {
        client_message_id: `review-${index}-${offset}`, text: `Investigation attachment ${index}-${offset}`,
        asset_id: 'B03', intent: 'investigate', context_epoch: replay.context_epoch,
      } });
      expect(later.status()).toBe(202);
      if (offset === 0) firstLaterId = (await later.json()).message_id;
    }
    await expect(group.getByText(`Investigation attachment ${index}-29`, { exact: true })).toBeVisible();
    expect((await list()).some((item) => item.request.id === id)).toBe(false);
    await compose.fill('Keep this draft while another reply finishes.');
    if (index === 1) {
      await page.evaluate((key) => window.sessionStorage.setItem('suppress-operations-events', key), id);
      await context.setOffline(true);
      await expect(connection).toHaveText('Reconnecting');
    }
    const release = await page.request.post('/__test__/operations/release', { params: { question } });
    expect(release.ok()).toBeTruthy();
    const readOlder = async () => (await list(firstLaterId)).find((item) => item.request.id === id);
    await expect.poll(async () => (await readOlder())?.task?.state).toBe('done');
    if (index === 1) {
      await context.setOffline(false);
      await expect(connection).toHaveText('Connected');
    }
    await expect(turn.getByText('FARM-01 is the selected farm.', { exact: true })).toBeVisible();
    await expect(turn.locator('[data-kind="agent"] strong')).toHaveText('Farm Manager');
    await expect(turn.getByRole('button', { name: 'Stop reply' })).toHaveCount(0);
    await turn.getByText('1 tool call', { exact: true }).click();
    await expect(turn.getByText('Read farm context · ok')).toBeVisible();
    await expect(compose).toHaveValue('Keep this draft while another reply finishes.');
    expect((await readOlder())?.runtime_observed?.requests).toHaveLength(2);
    expect(refreshes.some((ids) => ids.includes(id) && ids.length <= 30)).toBeTruthy();
  }

  const current = 'Check the current page after reconnect.';
  await compose.fill(current);
  await group.getByRole('button', { name: 'Send', exact: true }).click();
  await expect(group.getByRole('article').filter({ hasText: current }).getByText('FARM-01 is the selected farm.')).toBeVisible();
  const reset = await page.request.post(`/api/scenarios/${replay.scenario_id}/reset`, { data: {
    run_id: replay.run_id, version: replay.version,
  } });
  expect(reset.ok()).toBeTruthy();
  await expect(group.getByRole('article')).toHaveCount(0);
  expect(await list()).toEqual([]);
});

test('the farm skip control waits for an active Operations reply', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled Responses fixture');
  await page.goto('/?view=farm');
  const farm = page.getByRole('region', { name: 'Healthy day replay' });
  await farm.getByRole('button', { name: 'Start', exact: true }).click();
  const skip = farm.getByRole('button', { name: 'Skip to next event' });
  await expect(skip).toBeEnabled();
  await navigate(page, 'Conversation');
  const group = page.getByRole('region', { name: 'Solar Operations' });
  const question = 'Hold the farm clock for this reply.';
  await group.getByRole('textbox', { name: 'Message' }).fill(question);
  await group.getByRole('button', { name: 'Send', exact: true }).click();
  await navigate(page, 'Farm workspace');
  await expect(farm.getByText('Farm time held while an agent is working.')).toBeVisible();
  await expect(skip).toBeDisabled();
  const turn = group.getByRole('article').filter({ hasText: question });
  await navigate(page, 'Conversation');
  await turn.getByRole('button', { name: 'Stop reply' }).click();
  await navigate(page, 'Farm workspace');
  await expect(farm.getByText('Farm time held while an agent is working.')).toHaveCount(0);
  await expect(skip).toBeEnabled();
  await farm.getByRole('button', { name: 'Reset', exact: true }).click();
  await expect(farm.getByRole('button', { name: 'Start', exact: true })).toBeVisible();
});
