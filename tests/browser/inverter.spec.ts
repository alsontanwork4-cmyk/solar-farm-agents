import { expect, test, MANAGER } from './server';
import type { CaseQueueData } from '../../frontend/src/api';

test.use({ serverEnv: { ...MANAGER, SOLAR_E2E_INVERTER: '1' } });
let url: string;
test.beforeEach(({ baseURL }) => { url = baseURL!; });
const inverter = 'B02-I01';

test.skip(process.env.SOLAR_TEST_INVERTER !== '1', 'Requires the isolated inverter trip fixture');

test('shows a scoped inverter trip, local checks, paid work and independent verification', async ({ page }) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 1440, height: 1050 });
  await page.goto(url + '/?view=farm');
  await expect(page.getByText('Inverter trip replay', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await page.getByRole('link', { name: new RegExp(`Production concern.*${inverter}`) }).first().click();
  const queue = await (await page.request.get(url + '/api/cases')).json() as CaseQueueData;
  expect(queue.cases.map((item) => item.asset_id)).toEqual([inverter]);
  const id = queue.cases[0]!.id;

  const ground = page.getByRole('region', { name: 'Ground visual job' });
  await expect(ground).toContainText('Overtemperature trip', { timeout: 45_000 });
  await expect(ground).toContainText('inverter-airflow');
  await expect(ground).toContainText('0.42 ratio');
  await expect(ground).toContainText('colorized IR');
  await expect(ground.getByRole('img')).toHaveCount(0);

  const work = page.getByRole('region', { name: 'Inverter cooling service job' });
  await expect(work).toContainText('$250 charged', { timeout: 45_000 });
  await expect(work).toContainText('90 farm min of scoped inverter downtime');
  for (const milestone of ['Attended', 'Completed', 'Returned to service']) {
    await expect(work.getByText(milestone, { exact: true })).toBeVisible();
  }
  await expect.poll(async () => (await (await page.request.get(url + '/api/cases/' + id)).json()).stage, {
    timeout: 45_000,
  }).toBe('resolved');
  const recovery = page.getByRole('region', { name: 'Recovery verification' });
  await expect(recovery).toContainText(inverter);
  await expect(recovery).toContainText('Recovered');
  await recovery.getByText('Calculation and component checks').click();
  await expect(recovery).toContainText('inverter-airflow');
  await expect(recovery.getByText('Verification result', { exact: true })).toBeVisible();

  await work.getByRole('link', { name: inverter }).click();
  await expect(page.getByRole('navigation', { name: 'Electrical path' })).toContainText('Inverter 01');
});
