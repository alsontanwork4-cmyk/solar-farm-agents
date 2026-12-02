import { expect, test } from '@playwright/test';
import { mkdir, writeFile } from 'node:fs/promises';
import type { ChatTurn, FarmEvent } from '../../frontend/src/api';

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
  await page.goto('/');
  const group = page.getByRole('region', { name: 'Solar Operations' });
  await group.getByRole('button', { name: 'Generate farm report' }).click();
  const article = group.getByRole('article').filter({ hasText: 'Prepare the simulated farm report.' });
  const saved = async () => {
    const response = await page.request.get('/api/conversations/solar-operations/messages');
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
  const portfolio = await (await page.request.get('/api/portfolio')).json();
  const report = portfolio.reports[0];
  expect(report).toMatchObject({ charged_work_usd: 0, unresolved_count: 0, audience: 'workspace' });
  expect((await (await page.request.get('/api/cases')).json()).cases).toEqual([]);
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
  await expect(group.getByText('On-demand farm report')).toBeVisible();
  await expect(article.getByText('Farm Manager', { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: 'Conversation', exact: true }).click();
  await expect(group.getByRole('button', { name: 'Generate farm report' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});
