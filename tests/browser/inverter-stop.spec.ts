import { expect, test, MANAGER } from './server';
import type { CaseDetail, CaseQueueData, FarmSnapshot, InspectionCase } from '../../frontend/src/api';

test.use({ serverEnv: { ...MANAGER, SOLAR_E2E_INVERTER: '1', SOLAR_E2E_INVERTER_STOP: '1' } });

test.skip(process.env.SOLAR_TEST_INVERTER !== '1', 'Requires the isolated delayed inverter order fixture');

test('an inherited inspection Stop requires an explicit operator Resume with no assignments', async ({ page }) => {
  test.setTimeout(90_000);
  const current = async () => (await (await page.request.get('/api/farm/snapshot')).json() as FarmSnapshot).replay!;
  const queue = async () => (await (await page.request.get('/api/cases')).json() as CaseQueueData).cases;
  const details = async (id: string) => await (await page.request.get(`/api/cases/${id}`)).json() as CaseDetail;
  const work = async (id: string) => await (await page.request.get(`/api/cases/${id}/inspections`)).json() as InspectionCase;
  const stopHold = (detail: CaseDetail) => detail.holds?.find((hold) => hold.id.endsWith(':inspection-stop'));
  const replay = async (action: string) => {
    const state = await current();
    const result = await page.request.post(`/api/scenarios/inverter-trip/${action}`, {
      data: { run_id: state.run_id, version: state.version },
    });
    expect(result.ok()).toBeTruthy();
  };

  await page.goto('/?view=farm');
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await expect.poll(async () => (await queue()).length).toBe(1);
  const original = (await queue())[0]!;
  await page.getByRole('link', { name: /Production concern.*B02-I01/ }).first().click();
  await expect.poll(async () => (await work(original.id)).assignments.length, { timeout: 25_000 }).toBe(2);
  expect((await work(original.id)).jobs).toHaveLength(1);
  const cooling = page.getByRole('article', { name: 'Assignment for B02-I01', exact: true })
    .filter({ hasText: 'Submit one inverter cooling service' });
  await cooling.getByRole('button', { name: 'Stop case inspections', exact: true }).click();
  await expect.poll(async () => Boolean(stopHold(await details(original.id))?.stop_generation)).toBeTruthy();
  const late = await page.request.post('/__test__/inverter/release-order');
  expect(await late.json()).toEqual({ returned: true });
  const before = await work(original.id);
  expect(before.jobs).toHaveLength(1);
  expect(before.incurred_case_usd).toBe(60);
  expect(before.reserved_case_usd).toBe(0);

  const originalGeneration = stopHold(await details(original.id))?.stop_generation;
  await replay('reset');
  await replay('start');
  await expect.poll(async () => (await queue()).find((item) => item.recurrence_of === original.id)?.id).toBeTruthy();
  const recurrence = (await queue()).find((item) => item.recurrence_of === original.id)!;
  const held = await details(recurrence.id);
  const generation = stopHold(held)?.stop_generation;
  expect(generation).toBe(originalGeneration);
  expect(generation).toBeTruthy();
  expect(stopHold(held)?.released_at).toBeNull();
  const state = await current();
  const resumeUrl = `/api/cases/${recurrence.id}/inspections/resume`;
  const data = { run_id: state.run_id, replay_version: state.version, stop_generation: generation };
  expect((await page.request.post(resumeUrl + '?demo_persona_id=bob', { data })).status()).toBe(403);
  expect((await page.request.post(resumeUrl, { data: { ...data, stop_generation: 'old-generation' } })).status()).toBe(409);
  expect(stopHold(await details(recurrence.id))?.released_at).toBeNull();

  await page.goto(`/?persona=bob#asset=B02-I01&case=${recurrence.id}`);
  await expect(page.getByText(/Inspection workflow stopped by user/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Resume case work', exact: true })).toHaveCount(0);
  await page.goto(`/?persona=alice#asset=B02-I01&case=${recurrence.id}`);
  const resume = page.getByRole('button', { name: 'Resume case work', exact: true });
  await expect(resume).toBeVisible();
  expect((await work(recurrence.id)).assignments).toEqual([]);
  expect((await work(recurrence.id)).jobs).toEqual([]);
  const submitted = page.waitForResponse((response) =>
    new URL(response.url()).pathname === resumeUrl && response.request().method() === 'POST');
  await resume.click();
  const response = await submitted;
  expect(response.status()).toBe(204);
  expect(response.request().postDataJSON()).toEqual(data);
  await expect(resume).toHaveCount(0);
  const resumed = await details(recurrence.id);
  expect(stopHold(resumed)?.released_at).toBeTruthy();
  expect(resumed.holds?.filter((hold) => !hold.id.endsWith(':inspection-stop')))
    .toEqual(held.holds?.filter((hold) => !hold.id.endsWith(':inspection-stop')));
  expect((await work(recurrence.id)).incurred_case_usd).toBe(60);
});
