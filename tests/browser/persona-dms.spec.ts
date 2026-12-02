import { mkdir, writeFile } from 'node:fs/promises';
import { expect, test, type Page } from '@playwright/test';
import type { ChatTurn, FarmEvent } from '../../frontend/src/api';

const dm = (page: Page, name: string) => page.getByRole('region', { name: `${name} DM`, exact: true });

async function openDM(page: Page, name: string) {
  await page.getByRole('button', { name: `${name} DM`, exact: true }).click();
  return dm(page, name);
}

test('two browser sessions scope DM state, evidence, reports and identity streams', async ({ page, browser, baseURL }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled Responses browser fixture');
  test.setTimeout(90_000);
  const second = await browser.newContext({ baseURL });
  const bob = await second.newPage();
  try {
    await page.addInitScript(() => {
      const records: string[] = [];
      Object.assign(window, { personaConnectionRecords: records });
      const Native = window.EventSource;
      window.EventSource = class extends Native {
        close() {
          records.push(`close:${new URL(this.url).searchParams.get('demo_persona_id')}`);
          super.close();
        }
      };
      const nativeFetch = window.fetch;
      window.fetch = (...args) => {
        const request = args[0];
        const url = new URL(request instanceof Request ? request.url : String(request), window.location.href);
        if (url.pathname === '/api/bootstrap' || url.pathname === '/api/farm/snapshot') {
          records.push(`snapshot:${url.searchParams.get('demo_persona_id')}`);
        }
        return nativeFetch(...args);
      };
    });
    await page.setViewportSize({ width: 1440, height: 950 });
    await bob.setViewportSize({ width: 1440, height: 950 });
    await Promise.all([page.goto('/'), bob.goto('/?persona=bob')]);
    await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
    await expect(bob.getByText(/Anyone with demo access can select Alice/)).toBeVisible();
    const aliceThread = await openDM(page, 'Platform Engineer');
    const bobThread = await openDM(bob, 'Platform Engineer');
    const privateQuestion = 'Alice private question 18-BROWSER';
    await aliceThread.getByRole('textbox', { name: 'Message', exact: true }).fill(privateQuestion);
    await aliceThread.getByRole('button', { name: 'Send', exact: true }).click();
    const aliceTurn = aliceThread.getByRole('article').filter({ hasText: privateQuestion });
    await expect(aliceTurn.locator('[data-kind=agent] strong')).toHaveText('Platform Engineer', { timeout: 20_000 });
    await expect(bobThread.getByText(privateQuestion)).toHaveCount(0);

    const boot = await (await page.request.get('/api/bootstrap')).json();
    const threadId = boot.conversations.find((item: { audience: string; label: string }) =>
      item.audience === 'alice' && item.label === 'Platform Engineer DM').id;
    const replay = (await (await page.request.get('/api/farm/snapshot')).json()).replay;
    const url = `/api/conversations/${threadId}/messages`;
    const created = await page.request.post(url, { data: {
      client_message_id: 'browser-private-case-18', context_epoch: replay.context_epoch, intent: 'investigate',
      text: 'Request a scoped inspection.', asset_id: 'B03', attachment: 'Alice evidence marker 18-MEDIA',
    } });
    expect(created.status()).toBe(202);
    const privateCase = await created.json();
    await aliceThread.getByRole('button', { name: 'View private evidence', exact: true }).click();
    await expect(aliceThread.getByText('Alice evidence marker 18-MEDIA', { exact: true })).toBeVisible();
    await expect(aliceThread.getByRole('link', { name: 'Case · B03' })).toBeVisible();
    const artifact = (await (await page.request.get(url, { params: { message_ids: privateCase.message_id } })).json())
      .turns[0].request.attachment.id;
    expect((await bob.request.get(`/api/evidence/${artifact}/content?demo_persona_id=bob`)).status()).toBe(404);
    expect((await bob.request.get(`${url}?demo_persona_id=bob`)).status()).toBe(404);

    await aliceThread.getByRole('button', { name: 'Report crew availability' }).click();
    await aliceThread.getByLabel('Cleaning crew availability').selectOption('unavailable');
    await aliceThread.getByRole('button', { name: 'Share report' }).click();
    await expect(aliceThread.getByText('Shared with Solar Operations', { exact: true })).toBeVisible();
    await expect(bobThread.getByText('Cleaning crew unavailable today.', { exact: true })).toBeVisible();
    await expect(bobThread.getByText('Request a scoped inspection.', { exact: true })).toHaveCount(0);
    await aliceThread.getByRole('button', { name: 'Report crew availability' }).click();
    await aliceThread.getByLabel('Cleaning crew availability').selectOption('available');
    await aliceThread.getByRole('button', { name: 'Share correction' }).click();
    await expect(bobThread.getByText('Cleaning crew available today.', { exact: true })).toBeVisible();

    await aliceThread.getByRole('textbox', { name: 'Message', exact: true }).fill('Alice-only unsent draft');
    await page.getByLabel('Demo persona', { exact: true }).selectOption('bob');
    await expect(page.getByText('Alice evidence marker 18-MEDIA', { exact: true })).toHaveCount(0);
    const asBob = await openDM(page, 'Platform Engineer');
    await expect(asBob.getByRole('textbox', { name: 'Message', exact: true })).toHaveValue('');
    await expect(asBob.getByText(privateQuestion)).toHaveCount(0);
    const records = await page.evaluate(() =>
      (window as Window & { personaConnectionRecords?: string[] }).personaConnectionRecords ?? []);
    expect(records.indexOf('close:alice')).toBeGreaterThanOrEqual(0);
    expect(records.indexOf('snapshot:bob')).toBeGreaterThan(records.indexOf('close:alice'));
  } finally {
    await second.close();
  }
});

test('CLI Proxy answers a Field Ops DM through the browser and its scoped stream', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS !== '1', 'Opt in to actual local CLI Proxy usage');
  test.setTimeout(210_000);
  await page.addInitScript(() => {
    const captured: FarmEvent[] = [];
    Object.assign(window, { dmEvidence: captured });
    const Native = window.EventSource;
    window.EventSource = class extends Native {
      constructor(url: string | URL, options?: EventSourceInit) {
        super(url, options);
        this.addEventListener('conversation.activity', (event: MessageEvent<string>) => captured.push(JSON.parse(event.data)));
      }
    };
  });
  await page.setViewportSize({ width: 1440, height: 950 });
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  const thread = await openDM(page, 'Field Ops Manager');
  const question = 'Use get_field_method for drone_rgb once. What can it observe, and what is one limitation? Confirm whether this question books a field visit.';
  await thread.getByRole('textbox', { name: 'Message', exact: true }).fill(question);
  await thread.getByRole('button', { name: 'Send', exact: true }).click();
  const turnURL = '/api/conversations/dm-alice-field_ops_manager/messages';
  const lookup = async () => {
    const response = await page.request.get(turnURL);
    return ((await response.json()).turns as ChatTurn[]).find((turn) => turn.request.text === question);
  };
  await expect.poll(async () => {
    const turn = await lookup();
    return turn?.task?.state === 'blocked' ? turn.task.code : turn?.task?.state;
  }, { timeout: 150_000 }).toBe('done');
  const turn = await lookup();
  expect(turn?.reply?.actor_id).toBe('field_ops_manager');
  expect(turn?.reply?.audience).toBe('alice');
  expect(turn?.runtime_observed?.tools.some((tool) =>
    tool.operation === 'get_field_method' && tool.status === 'ok' && tool.evidence_id)).toBe(true);
  expect(turn?.runtime_observed?.requests.length).toBeGreaterThanOrEqual(2);
  for (const receipt of turn?.runtime_observed?.requests ?? []) {
    expect(receipt.http_status).toBe(200);
    expect(receipt.model_returned).toBeTruthy();
    expect(receipt.usage?.total_tokens).toBeGreaterThan(0);
    expect(receipt.image_count).toBe(0);
  }
  const answer = thread.getByRole('article').filter({ hasText: question }).locator('[data-kind=agent]');
  await expect(answer.locator('strong')).toHaveText('Field Ops Manager');
  await expect(answer.locator('p')).toHaveText(turn?.reply?.text ?? '');
  expect((await page.request.get(turnURL, { params: { demo_persona_id: 'bob' } })).status()).toBe(404);
  const events = await page.evaluate(() => (window as Window & { dmEvidence?: FarmEvent[] }).dmEvidence ?? []);
  const matching = events.filter((event) => 'message_id' in event.payload && event.payload.message_id === turn?.request.id);
  expect(matching.some((event) => 'task' in event.payload && event.payload.task?.state === 'done')).toBe(true);
  expect(matching.every((event) => event.audience === 'alice')).toBe(true);
  const directory = process.env.SOLAR_DM_EVIDENCE_DIR ?? '.scratch/sol18';
  await mkdir(directory, { recursive: true });
  await writeFile(`${directory}/transcript.json`, JSON.stringify(turn, null, 2) + '\n');
  await writeFile(`${directory}/sse-events.json`, JSON.stringify(matching, null, 2) + '\n');
  await thread.screenshot({ path: `${directory}/conversation.png` });
});
