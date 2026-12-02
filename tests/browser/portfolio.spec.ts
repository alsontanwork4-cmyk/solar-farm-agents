import { expect, test } from '@playwright/test';
import { mkdir, writeFile } from 'node:fs/promises';
import { spawn, type ChildProcess } from 'node:child_process';
import { createServer } from 'node:net';
import { once } from 'node:events';
import type { ChatTurn, FarmEvent } from '../../frontend/src/api';
import { navigate } from './navigation';

let server: ChildProcess | undefined;
let base: string;

test.beforeAll(async () => {
  const listener = createServer().listen(0, '127.0.0.1');
  await once(listener, 'listening');
  const address = listener.address();
  if (typeof address !== 'object' || !address) throw new Error('Could not allocate the portfolio browser port.');
  await new Promise<void>((resolve) => listener.close(() => resolve()));
  base = `http://127.0.0.1:${address.port}`;
  server = spawn('uv', ['run', '--locked', 'python', '-m', 'tests.serve_browser'], {
    stdio: 'inherit',
    env: { ...process.env, SOLAR_E2E_PORT: String(address.port), SOLAR_LIVE_VISION: '0', SOLAR_PORTFOLIO_ACCESS_FIXTURE: '1' },
  });
  await expect.poll(async () => (await fetch(`${base}/api/bootstrap`).catch(() => undefined))?.status,
    { timeout: 15_000 }).toBe(200);
});

test.afterAll(async () => {
  if (server?.exitCode !== null) return;
  const exited = once(server, 'exit');
  server.kill('SIGTERM');
  await exited;
});

test('publishes a bounded, attributed farm report from the operations pane', async ({ page }) => {
  const live = process.env.SOLAR_LIVE_OPERATIONS === '1';
  test.setTimeout(live ? 150_000 : 30_000);
  await page.addInitScript(() => {
    const evidence: FarmEvent[] = [];
    Object.assign(window, { portfolioEvidence: evidence });
    const Native = window.EventSource;
    window.EventSource = class extends Native {
      constructor(url: string | URL, config?: EventSourceInit) {
        super(url, config);
        const collect = (event: MessageEvent<string>) => evidence.push(JSON.parse(event.data));
        this.addEventListener('portfolio.changed', collect);
        this.addEventListener('conversation.activity', collect);
      }
    };
  });
  await page.goto(base);
  const group = page.getByRole('region', { name: 'Solar Operations' });
  await group.getByText('Farm reports & priorities', { exact: true }).click();
  await group.getByRole('button', { name: 'Generate farm report' }).click();
  const article = group.getByRole('article').filter({ hasText: 'Prepare the simulated farm report.' });
  const saved = async () => {
    const response = await page.request.get(`${base}/api/conversations/solar-operations/messages`);
    return ((await response.json()).turns as ChatTurn[]).find((turn) => turn.request.text === 'Prepare the simulated farm report.');
  };
  await expect.poll(async () => {
    const turn = await saved();
    return turn?.task?.state === 'blocked' ? turn.task.code : turn?.task?.state;
  }, { timeout: live ? 130_000 : 10_000 }).toBe('done');
  const turn = await saved();
  expect(turn?.reply?.actor_id).toBe('farm_manager');
  expect(turn?.runtime_observed?.tools.map(({ operation, status }) => [operation, status])).toEqual([
    ['read_portfolio_record', 'ok'],
  ]);
  await expect(article.getByText('Farm Manager', { exact: true })).toBeVisible();
  await expect(group.getByText('On-demand farm report')).toBeVisible();
  await expect(group.getByText('USD 0 simulated field charges')).toBeVisible();
  const portfolio = await (await page.request.get(`${base}/api/portfolio`)).json();
  const report = portfolio.reports[0];
  expect(report).toMatchObject({ charged_work_usd: 0, unresolved_count: 0, audience: 'workspace' });
  expect((await (await page.request.get(`${base}/api/cases`)).json()).cases).toEqual([]);
  if (live) {
    const directory = process.env.SOLAR_PORTFOLIO_EVIDENCE_DIR ?? '.scratch/sol27';
    await mkdir(directory, { recursive: true });
    const evidence = await page.evaluate(() =>
      (window as Window & { portfolioEvidence?: FarmEvent[] }).portfolioEvidence ?? []);
    expect(evidence.some(event => event.kind === 'portfolio.changed')).toBe(true);
    await writeFile(`${directory}/report.json`, JSON.stringify({ report, turn }, null, 2) + '\n');
    await writeFile(`${directory}/sse-events.json`, JSON.stringify(evidence, null, 2) + '\n');
    await group.screenshot({ path: `${directory}/group-report.png` });
  }
  await page.getByLabel('Demo persona').selectOption('bob');
  await group.getByText('Farm reports & priorities', { exact: true }).click();
  await expect(group.getByText('On-demand farm report')).toBeVisible();
  await expect(article.getByText('Farm Manager', { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await navigate(page, 'Conversation');
  await expect(group.getByRole('button', { name: 'Generate farm report' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test('open conversation removes and restores a source-dependent report excerpt', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled history provider');
  await page.goto(base);
  const group = page.getByRole('region', { name: 'Solar Operations' });
  await group.getByText('Farm reports & priorities', { exact: true }).click();
  await group.getByRole('button', { name: 'Generate farm report' }).click();
  await expect(group.getByText('Simulated field charges are USD 0.', { exact: true }).last()).toBeVisible();
  const textbox = group.getByRole('textbox', { name: 'Message' });
  await textbox.fill('Find the earlier report text.');
  await group.getByRole('button', { name: 'Send', exact: true }).click();
  const derived = group.getByText('Earlier report excerpt: Simulated field charges are USD 0.', { exact: true });
  await expect(derived).toBeVisible();
  await group.getByRole('button', { name: '@Platform Engineer', exact: true }).click();
  await textbox.fill('An unrelated conversation.');
  await group.getByRole('button', { name: 'Send', exact: true }).click();
  const unrelated = group.getByText('The unrelated conversation is visible.', { exact: true });
  await expect(unrelated).toBeVisible();

  const grant = (allowed: boolean) => page.request.put(`${base}/__test__/operations/telemetry-grant`, {
    params: { allowed },
  });
  expect((await grant(false)).ok()).toBeTruthy();
  await expect(derived).toHaveCount(0);
  await expect(group.getByText('On-demand farm report')).toHaveCount(0);
  await expect(unrelated).toBeVisible();
  expect((await grant(true)).ok()).toBeTruthy();
  await expect(derived).toBeVisible();
  await expect(unrelated).toBeVisible();
});
