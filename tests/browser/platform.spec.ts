import { mkdir, writeFile } from 'node:fs/promises';
import { expect, test, PLATFORM } from './server';
import type { CaseDetail, CaseQueueData } from '../../frontend/src/api';

test.use({ serverEnv: PLATFORM });
let platformURL: string;
test.beforeEach(({ baseURL }) => { platformURL = baseURL!; });
const dataGap = process.env.SOLAR_PLATFORM_FIXTURE === 'data-gap';

test('shows Platform analysis with attributed hypotheses and scoped evidence', async ({ page }) => {
  const live = process.env.SOLAR_LIVE_PLATFORM === '1';
  test.setTimeout(live ? 330_000 : 30_000);
  await page.setViewportSize({ width: 1440, height: 1050 });
  await page.goto(platformURL + '/?view=farm');
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  const caseRow = page.getByRole('link', {
    name: dataGap ? /Telemetry coverage concern.*B02-I03/ : /Production concern.*B02-I03/,
  }).first();
  await caseRow.click();
  const timeline = page.getByRole('region', { name: 'Case timeline' });
  const platform = timeline.getByRole('article', { name: 'Platform Engineer diagnosis' });
  await expect(platform.getByRole('status')).toBeVisible({ timeout: live ? 305_000 : 10_000 });
  const cases = await (await page.request.get(`${platformURL}/api/cases`)).json() as CaseQueueData;
  const selected = cases.cases.find((item) => item.asset_id === 'B02-I03'
    && item.category === (dataGap ? 'telemetry' : 'equipment'));
  expect(selected).toBeDefined();
  const detail = await (await page.request.get(`${platformURL}/api/cases/${selected?.id}`)).json() as CaseDetail;
  const task = detail.tasks[0];
  const runtime = task?.runtime_observed;
  const status = task?.last_outcome;
  if (live) {
    const directory = process.env.SOLAR_PLATFORM_EVIDENCE_DIR ?? '.scratch/sol06';
    await mkdir(directory, { recursive: true });
    const fixture = dataGap ? 'data-gap' : 'soiling';
    await writeFile(`${directory}/browser-${fixture}.json`, JSON.stringify({
      fixture, stage: detail.stage, asset: detail.asset_id,
      runtime, assignee_account: task?.assignee_account, outcome: status, hypotheses: detail.hypotheses,
      dependencies: detail.tasks.map(({ recipient, state }) => ({ role: recipient, state })),
    }, null, 2) + '\n');
    await platform.getByText(/Runtime and usage/).click();
    await platform.screenshot({ path: `${directory}/platform-${fixture}.png` });
  }
  expect(status?.status, status?.detail).toBe('validated_success');
  expect(detail.stage).toBe('decision_ready');
  await expect(platform.getByText(task?.assignee_account?.findings ?? 'missing assessment')).toBeVisible();
  await expect(platform.getByText(/Telemetry quality and operating state · ok/).first()).toBeVisible();
  await expect(timeline.getByRole('article', { name: 'Farm Manager decision' })).toContainText('Ready');
  for (const hypothesis of detail.hypotheses?.filter((item) => item.author_id === 'platform_engineer') ?? []) {
    const row = timeline.locator('summary').filter({ hasText: `${hypothesis.cause} · ${hypothesis.state}` });
    await row.click();
    await expect(timeline.getByText(hypothesis.next_discriminating_test ?? 'missing next test')).toBeVisible();
  }
  if (dataGap && live) {
    const meter = runtime?.tools.find((item) => item.operation === 'reconcile_meter');
    const minutes = meter?.evidence?.minutes as { covered_inverters: number; expected_export_kw: number | null }[];
    expect(minutes.at(-1)?.covered_inverters).toBe(31);
    expect(minutes.at(-1)?.expected_export_kw).toBeNull();
    expect(task?.assignee_account?.disposition).toBe('inconclusive');
  }
  expect(runtime?.requests.every((item) => item.input_token_ceiling <= item.input_budget)).toBeTruthy();
});
