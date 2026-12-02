import { mkdir, writeFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import type { ChatTurn, FarmEvent } from '../../frontend/src/api';

test('routes explicit mentions, keeps one reply across reconnect, and opens conversation on mobile', async ({ page, context }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled Responses browser fixture');
  await page.setViewportSize({ width: 1440, height: 950 });
  await page.goto('/');
  const conversation = page.getByRole('region', { name: 'Solar Operations' });
  await expect(conversation.getByText('Operator Alice', { exact: true })).toBeVisible();
  await expect(conversation.getByText('Engineer Bob', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: '@Platform Engineer', exact: true }).click();
  await expect(page.getByRole('button', { name: '@Platform Engineer', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await conversation.getByRole('textbox', { name: 'Message' }).fill('Check the committed farm context.');
  await conversation.getByRole('button', { name: 'Send', exact: true }).click();
  const turn = conversation.getByRole('article').filter({ hasText: 'Check the committed farm context.' });
  await expect(turn.getByText('Platform Engineer', { exact: true })).toBeVisible();
  await expect(turn.getByText('FARM-01 is the selected farm.', { exact: true })).toBeVisible();
  await turn.getByText('1 tool call').click();
  await expect(turn.getByText('Read farm context · ok')).toBeVisible();
  await context.setOffline(true);
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Reconnecting');
  await context.setOffline(false);
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await expect(turn).toHaveCount(1);
  await page.reload();
  await expect(turn.getByText('FARM-01 is the selected farm.', { exact: true })).toHaveCount(1);
  await page.getByLabel('Demo persona').selectOption('bob');
  await expect(turn.getByText('Operator Alice', { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: 'Conversation', exact: true }).click();
  await conversation.getByRole('textbox', { name: 'Message' }).fill('A mobile draft.');
  await page.getByRole('button', { name: 'Farm workspace', exact: true }).click();
  await page.getByRole('button', { name: 'Conversation', exact: true }).click();
  await expect(conversation.getByRole('textbox', { name: 'Message' })).toHaveValue('A mobile draft.');
  const replay = (await (await page.request.get('/api/farm/snapshot')).json()).replay;
  const caseRequest = await page.request.post('/api/conversations/solar-operations/messages', { data: {
    client_message_id: 'browser-case-link', text: 'Investigate the output at B03.', intent: 'investigate',
    context_epoch: replay.context_epoch, asset_id: 'B03',
  } });
  expect(caseRequest.status()).toBe(202);
  await conversation.getByRole('link', { name: 'Case · B03' }).click();
  await expect(page.getByRole('region', { name: 'Case timeline' })).toBeVisible();
  await expect(page).toHaveURL(/asset=B03&case=/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test('CLI Proxy streams separate attributed answers from all three operations roles', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS !== '1', 'Opt in to actual local CLI Proxy usage');
  test.setTimeout(360_000);
  await page.addInitScript(() => {
    const collect: FarmEvent[] = [];
    Object.assign(window, { operationsEvidence: collect });
    const Native = window.EventSource;
    window.EventSource = class extends Native {
      constructor(url: string | URL, config?: EventSourceInit) {
        super(url, config);
        this.addEventListener('conversation.activity', (event: MessageEvent<string>) => collect.push(JSON.parse(event.data)));
      }
    };
  });
  await page.setViewportSize({ width: 1440, height: 950 });
  await page.goto('/');
  const conversation = page.getByRole('region', { name: 'Solar Operations' });
  const message = conversation.getByRole('textbox', { name: 'Message' });
  const planned = [
    { id: 'farm_manager', name: 'Farm Manager', mention: [], operation: 'get_farm_context',
      question: 'Read the farm context once and tell me the current workspace farm asset ID and installed AC nameplate in MW. Cite the returned read ID. This is a question only.' },
    { id: 'platform_engineer', name: 'Platform Engineer', mention: ['Platform Engineer'], operation: 'get_farm_context',
      question: 'Use get_farm_context once. What current grid export observation is visible at farm scope? Give its quality and exact sample ID if available.' },
    { id: 'field_ops_manager', name: 'Field Ops Manager', mention: ['Field Ops Manager'], operation: 'get_field_method',
      question: 'Use get_field_method for drone_rgb. What can that method observe, and what is one limitation? Explain whether asking here schedules a visit.' },
    { id: 'farm_manager', name: 'Farm Manager', mention: ['Platform Engineer', 'Field Ops Manager'], operation: undefined,
      question: 'Could both specialists discuss why a drone RGB survey cannot by itself verify electrical recovery? Explain who is answering and whether a specialist consultation is available.' },
  ];
  const results: ChatTurn[] = [];
  for (const item of planned) {
    for (const role of item.mention) await conversation.getByRole('button', { name: `@${role}`, exact: true }).click();
    await message.fill(item.question);
    await conversation.getByRole('button', { name: 'Send', exact: true }).click();
    const article = conversation.getByRole('article').filter({ hasText: item.question });
    const all = async () => {
      const response = await page.request.get('/api/conversations/solar-operations/messages');
      return ((await response.json()).turns as ChatTurn[]).find((turn) => turn.request.text === item.question);
    };
    await expect.poll(async () => {
      const turn = await all();
      return turn?.task?.state === 'blocked' ? turn.task.code : turn?.task?.state;
    }, { timeout: 145_000 }).toBe('done');
    const turn = await all();
    expect(turn?.reply?.actor_id).toBe(item.id);
    expect(turn?.reply?.text.trim()).toBeTruthy();
    expect(turn?.runtime_observed?.requests.length).toBeGreaterThanOrEqual(1);
    for (const request of turn?.runtime_observed?.requests ?? []) {
      expect(request.http_status).toBe(200);
      expect(request.model_returned).toBeTruthy();
      expect(request.usage?.total_tokens).toBeGreaterThan(0);
      expect(request.image_count).toBe(0);
    }
    if (item.operation) expect(turn?.runtime_observed?.tools.some((entry) =>
      entry.operation === item.operation && entry.status === 'ok' && entry.evidence_id)).toBe(true);
    else {
      expect(turn?.accepted.consultation).toBe('unavailable');
      await expect(article.getByText('Specialist consultation is unavailable.', { exact: true })).toBeVisible();
    }
    await expect(article.getByText(item.name, { exact: true })).toBeVisible();
    await expect(article.locator('[data-kind=agent] p')).toHaveText(turn?.reply?.text ?? '');
    if (turn) results.push(turn);
  }

  const directory = process.env.SOLAR_OPERATIONS_EVIDENCE_DIR ?? '.scratch/sol17';
  await mkdir(directory, { recursive: true });
  const events = await page.evaluate(() => (window as Window & { operationsEvidence?: FarmEvent[] }).operationsEvidence ?? []);
  expect(events.filter((event) => 'task' in event.payload && event.payload.task?.state === 'done')).toHaveLength(4);
  await writeFile(`${directory}/transcript.json`, JSON.stringify(results, null, 2) + '\n');
  await writeFile(`${directory}/sse-events.json`, JSON.stringify(events, null, 2) + '\n');
  await conversation.screenshot({ path: `${directory}/conversation.png` });
});
