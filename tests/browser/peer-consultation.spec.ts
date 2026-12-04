import { mkdir, writeFile } from 'node:fs/promises';
import { expect, test, VSF, type Locator, type Page } from './server';
import type { ChatTurn, FarmEvent } from '../../frontend/src/api';

type Peer = NonNullable<ChatTurn['consultations']>[number];

test.use({ serverEnv: VSF });

const groupId = 'solar-operations';
const dmId = 'dm-alice-field_ops_manager';
const groupQuestion = 'Lead a real specialist discussion. First use consult_peer for platform_engineer, purpose diagnosis, '
  + 'with evidence_ids ["platform"], to check what INV-09 strings show. Then use consult_peer for field_ops_manager, '
  + 'purpose field_evidence, with evidence_ids ["platform"], for what a site visit could add. Set rework to null and request '
  + 'specialist_finding_v1. Ask each specialist to read the platform once. After both findings, give your own synthesis.';
const dmQuestion = 'Private operator question • INV-09. Use consult_peer once for platform_engineer, purpose diagnosis, '
  + 'with evidence_ids ["platform"] and result contract specialist_finding_v1, no rework. The specialist should read '
  + 'INV-09 strings and cite the returned evidence_id. Based on that finding, does INV-09 justify a cleaning visit yet?';

async function start(page: Page) {
  await page.addInitScript(() => {
    const captured: FarmEvent[] = [];
    Object.assign(window, { peerEvidence: captured });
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
}

async function lookup(page: Page, conversationId: string, question: string) {
  const response = await page.request.get(`/api/conversations/${conversationId}/messages`);
  expect(response.ok()).toBe(true);
  return ((await response.json()).turns as ChatTurn[]).find((turn) => turn.request.text === question);
}

async function ask(page: Page, pane: Locator, conversationId: string, question: string, timeout: number) {
  await pane.getByRole('textbox', { name: 'Message', exact: true }).fill(question);
  await pane.getByRole('button', { name: 'Send', exact: true }).click();
  await expect.poll(async () => {
    const turn = await lookup(page, conversationId, question);
    return turn?.task?.state;
  }, { timeout }).toMatch(/^(done|blocked|cancelled)$/);
  return (await lookup(page, conversationId, question))!;
}

async function eventsFor(page: Page, turn: ChatTurn) {
  const events = () => page.evaluate((id) => {
    const captured = (window as Window & { peerEvidence?: FarmEvent[] }).peerEvidence ?? [];
    return captured.filter((event) => event.entity_id === id);
  }, turn.request.id);
  await expect.poll(async () => (await events()).some((event) =>
    'task' in event.payload && event.payload.task?.state === turn.task?.state)).toBe(true);
  return events();
}

async function archive(page: Page, pane: Locator, turn: ChatTurn, label: string) {
  const directory = `${process.env.SOLAR_PEER_EVIDENCE_DIR ?? '.scratch/sol19'}/${label}`;
  await mkdir(directory, { recursive: true });
  await writeFile(`${directory}/transcript.json`, JSON.stringify(turn, null, 2) + '\n');
  const events = await eventsFor(page, turn);
  await writeFile(`${directory}/sse-events.json`, JSON.stringify(events, null, 2) + '\n');
  await pane.screenshot({ path: `${directory}/conversation.png` });
  return events;
}

/** A validated finding with at least one successful platform read (`operation`, when the test pins one). */
async function assertFinding(pane: Locator, child: Peer, name: string, operation?: string) {
  expect(child.task.code).toBe('validated');
  const summary = child.assignee_account?.summary ?? '';
  expect(summary).toBeTruthy();
  const card = pane.getByRole('region', { name: `${name} consultation`, exact: true });
  await expect(card.getByText(name, { exact: true })).toBeVisible();
  await expect(card.getByText(summary, { exact: true })).toBeVisible();
  expect(child.runtime_observed?.tools.some((tool) =>
    (!operation || tool.operation === operation) && tool.status === 'ok' && !!tool.evidence_id)).toBe(true);
}

function assertReceipts(turn: ChatTurn) {
  const receipts = [turn.runtime_observed, ...(turn.consultations ?? []).map((child) => child.runtime_observed)]
    .flatMap((observed) => observed?.requests ?? []);
  expect(receipts.length).toBeGreaterThanOrEqual(4);
  for (const receipt of receipts) {
    expect(receipt.http_status).toBe(200);
    expect(receipt.model_requested).toBe('gpt-6.2-sol');
    expect(receipt.model_returned).toBeTruthy();
    expect(receipt.usage?.total_tokens).toBeGreaterThan(0);
    expect(receipt.image_count).toBe(0);
  }
}

test('renders and reconnects one attributed specialist finding before the Manager reply', async ({ page, context }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled Responses fixture');
  await start(page);
  const pane = page.getByRole('region', { name: 'Solar Operations' });
  const question = 'SOL-19 browser fixture: collect an attributed specialist finding.';
  const turn = await ask(page, pane, groupId, question, 20_000);
  expect(turn.reply?.actor_id).toBe('farm_manager');
  const child = turn.consultations?.[0];
  expect(child).toBeTruthy();
  await assertFinding(pane, child!, 'Platform Engineer', 'get_plant_status');
  const card = pane.getByRole('region', { name: 'Platform Engineer consultation' });
  await card.getByText('Consultation details').click();
  await card.getByText('1 tool call').click();
  await expect(card.getByText('Read plant status · ok')).toBeVisible();
  const events = await eventsFor(page, turn);
  expect(events.some((event) => 'consultation' in event.payload && event.payload.assignee_account
    && event.payload.actor_id === 'platform_engineer')).toBe(true);
  await context.setOffline(true);
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Reconnecting');
  await context.setOffline(false);
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await expect(card).toHaveCount(1);
  await page.reload();
  const exchange = pane.getByRole('article').filter({ hasText: question });
  await expect(exchange.getByRole('region', { name: 'Platform Engineer consultation' })).toHaveCount(1);
  await expect(exchange.locator('[data-kind=agent] strong')).toHaveText('Farm Manager');
});

test('CLI Proxy runs a Manager-led group discussion with both real specialists', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS !== '1', 'Opt in to actual local CLI Proxy usage');
  test.setTimeout(330_000);
  await start(page);
  const pane = page.getByRole('region', { name: 'Solar Operations' });
  for (const role of ['Platform Engineer', 'Field Ops Manager']) {
    await pane.getByRole('button', { name: `@${role}`, exact: true }).click();
  }
  const turn = await ask(page, pane, groupId, groupQuestion, 310_000);
  const events = await archive(page, pane, turn, 'group');
  expect(turn.reply?.actor_id).toBe('farm_manager');
  expect(turn.accepted.consultation).toBe('available');
  const peers = turn.consultations ?? [];
  expect(peers).toHaveLength(2);
  await assertFinding(pane, peers.find((child) => child.task.recipient_id === 'platform_engineer')!, 'Platform Engineer');
  await assertFinding(pane, peers.find((child) => child.task.recipient_id === 'field_ops_manager')!, 'Field Ops Manager');
  expect(events.filter((event) => 'assignee_account' in event.payload && event.payload.assignee_account)
    .map((event) => 'actor_id' in event.payload && event.payload.actor_id).sort())
    .toEqual(['field_ops_manager', 'platform_engineer']);
  await expect(pane.locator('[data-kind=agent] strong')).toHaveText('Farm Manager');
  assertReceipts(turn);
});

test('CLI Proxy runs Field Ops to Platform in Alice’s DM on platform evidence', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS !== '1', 'Opt in to actual local CLI Proxy usage');
  test.setTimeout(330_000);
  await start(page);
  await page.getByRole('button', { name: 'Field Ops Manager DM', exact: true }).click();
  const pane = page.getByRole('region', { name: 'Field Ops Manager DM', exact: true });
  const turn = await ask(page, pane, dmId, dmQuestion, 310_000);
  const events = await archive(page, pane, turn, 'dm');
  expect(turn.reply?.actor_id).toBe('field_ops_manager');
  expect(turn.reply?.audience).toBe('alice');
  expect(turn.consultations).toHaveLength(1);
  const child = turn.consultations?.[0];
  if (!child) throw new Error("The Platform Engineer consultation receipt is missing.");
  expect(child.task.audience).toBe('alice');
  await assertFinding(pane, child, 'Platform Engineer');
  const directory = process.env.SOLAR_PEER_EVIDENCE_DIR ?? '.scratch/sol19';
  await pane.getByRole('region', { name: 'Platform Engineer consultation', exact: true })
    .screenshot({ path: `${directory}/dm/platform-finding.png` });
  await expect(pane.locator('[data-kind=agent] strong')).toHaveText('Field Ops Manager');
  expect(events.every((event) => event.audience === 'alice')).toBe(true);
  expect(events.some((event) => 'assignee_account' in event.payload && event.payload.assignee_account
    && event.payload.actor_id === 'platform_engineer')).toBe(true);
  expect((await page.request.get(`/api/conversations/${dmId}/messages?demo_persona_id=bob`)).status()).toBe(404);
  expect(await lookup(page, groupId, dmQuestion)).toBeUndefined();
  assertReceipts(turn);
});
