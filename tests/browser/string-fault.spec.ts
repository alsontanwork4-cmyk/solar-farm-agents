import { expect, test, MANAGER } from './server';
import type { CaseQueueData } from '../../frontend/src/api';

test.use({ serverEnv: { ...MANAGER, SOLAR_E2E_STRING_FAULT: '1' } });
let url: string;
test.beforeEach(({ baseURL }) => { url = baseURL!; });
const input = 'B02-I01-M04';
const circuit = input + '-S01';

test.skip(process.env.SOLAR_TEST_STRING_FAULT !== '1', 'Requires the isolated string-fault fixture');

test('shows the tested circuit, separate image uncertainty and scoped verification', async ({ page }) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 1440, height: 1050 });
  await page.goto(url + '/?view=farm');
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await page.getByRole('link', { name: new RegExp(`Production concern.*${input}`) }).first().click();
  const queue = await (await page.request.get(url + '/api/cases')).json() as CaseQueueData;
  const id = queue.cases.find((item) => item.asset_id === input)!.id;
  await expect.poll(async () => (await (await page.request.get(url + '/api/cases/' + id)).json()).stage, {
    timeout: 95_000,
  }).toBe('resolved');

  const repair = page.getByRole('region', { name: 'Connector repair job' });
  await expect(repair).toContainText(circuit);
  await expect(repair).toContainText('$180 charged');
  await expect(repair).toContainText('60 farm min of scoped string downtime');
  await expect(repair.getByText('Returned to service', { exact: true })).toBeVisible();

  const inspection = page.getByRole('region', { name: 'Ground visual job' });
  await expect(inspection).toContainText('Overview image inconclusive');
  await expect(inspection).toContainText('2.4 mm');
  await expect(inspection.getByRole('img', { name: new RegExp(circuit) })).toBeVisible();

  const recovery = page.getByRole('region', { name: 'Recovery verification' });
  await expect(recovery).toContainText(input);
  await expect(recovery).toContainText(circuit);
  await expect(recovery).toContainText('Recovered');
  await recovery.getByText('Calculation and component checks').click();
  await expect(recovery).toContainText('connection-seating');
  await expect(page.getByText('Returned to service', { exact: true }).first()).toBeVisible();

  await page.getByRole('button', { name: 'Platform Engineer profile' }).click();
  const profile = page.getByRole('complementary', { name: 'Platform Engineer profile' });
  await profile.getByText(`${input} · connector repair · recovered · verified`, { exact: true }).click();
  await expect(profile).toContainText(`Service target · ${circuit}`);
  await expect(profile).toContainText('cause inconclusive');
  await profile.getByText('Evidence and configuration').click();
  await expect(profile.getByText(/:evidence:connection-seating:check/)).toBeVisible();
  await profile.getByRole('button', { name: 'Close profile' }).click();

  await repair.getByRole('link', { name: circuit }).click();
  await expect(page.getByRole('navigation', { name: 'Electrical path' })).toContainText('String 01');

  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});
