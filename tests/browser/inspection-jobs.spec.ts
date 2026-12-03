import { createHash } from 'node:crypto';
import { mkdir, writeFile } from 'node:fs/promises';
import { expect, test, PLATFORM } from './server';
import type { CaseDetail, CaseQueueData, InspectionCase } from '../../frontend/src/api';

test.use({ serverEnv: { ...PLATFORM, SOLAR_E2E_INSPECTIONS: '1' } });
let url: string;
test.beforeEach(({ baseURL }) => { url = baseURL!; });

test('an operator queues a drone survey and a clamp test and reads the attributed evidence', async ({ page }) => {
  const live = process.env.SOLAR_LIVE_PLATFORM === '1';
  test.setTimeout(live ? 385_000 : 70_000);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(url + '/?view=farm');
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await page.getByRole('link', { name: /Production concern.*B02-I03/ }).first().click();
  const panel = page.getByRole('region', { name: 'Assigned inspections' });
  const select = panel.getByLabel('Controlled demo assignment');
  const authorize = panel.getByRole('button', { name: 'Authorize demo assignment' });
  await select.selectOption('drone_rgb|B02');
  await expect(authorize).toBeEnabled({ timeout: live ? 310_000 : 12_000 });
  await authorize.click();
  const drone = panel.getByRole('article', { name: 'Assignment for B02', exact: true });
  await expect(drone).toBeVisible();
  await select.selectOption('string_current_clamp|B02-I03-M04');
  await authorize.click();
  const clamp = panel.getByRole('article', { name: 'Assignment for B02-I03-M04', exact: true });
  await expect(clamp).toBeVisible();
  await expect(panel.getByLabel('Shared resource calendar')).toContainText('Reserved until', { timeout: live ? 100_000 : 10_000 });
  const synthesis = (card: typeof drone) => card.getByRole('article', { name: 'Platform Engineer case synthesis' });
  for (const card of [drone, clamp]) {
    await expect(synthesis(card)).toContainText(/Case synthesis · (done|blocked|cancelled)/, { timeout: live ? 210_000 : 45_000 });
    await expect(synthesis(card)).toContainText('Case synthesis · done');
  }
  await expect(drone.getByRole('img', { name: /Sampled RGB image of B02-I03-M04-S01/ })).toBeVisible();
  await expect(clamp.getByText('B02-I03-M04-S01 · Clamped string current')).toBeVisible();

  const queue = await (await page.request.get(`${url}/api/cases`)).json() as CaseQueueData;
  const caseId = queue.cases.find((item) => item.asset_id === 'B02-I03')?.id;
  const view = await (await page.request.get(`${url}/api/cases/${caseId}/inspections`)).json() as InspectionCase;
  const detail = await (await page.request.get(`${url}/api/cases/${caseId}`)).json() as CaseDetail;
  expect(view.jobs.map((job) => job.charged_usd)).toEqual([80, 80]);
  const droneJob = view.jobs.find((job) => job.quote.inspection_type === 'drone_rgb')!;
  const clampJob = view.jobs.find((job) => job.quote.inspection_type === 'string_current_clamp')!;
  expect(clampJob.evidence?.covered_asset_ids).toEqual(['B02-I03-M04-S01', 'B02-I03-M04-S02']);
  const capture = droneJob.evidence?.capture;
  expect(capture).toBeTruthy();
  const task = detail.tasks.find((item) => item.causation_id === droneJob.assignment_id && item.kind === 'inspection_interpretation');
  const request = task?.runtime_observed?.requests.find((item) => item.inspection_images?.length);
  const receipt = request?.inspection_images?.[0];
  expect(request?.inspection_tool_call_id).toBeTruthy();
  expect(receipt?.evidence_id).toBe(capture!.views.rgb_wide);
  const pixels = await (await page.request.get(`${url}/api/inspection-media/captures/${capture!.capture_id}/frames/${receipt!.evidence_id}`)).body();
  expect(createHash('sha256').update(pixels).digest('hex')).toBe(receipt!.sha256);
  expect(pixels.length).toBe(receipt!.byte_count);
  expect(task?.inspection_account?.evidence_id).toBe(droneJob.evidence?.id);

  if (live) {
    const path = process.env.SOLAR_INSPECTION_EVIDENCE_DIR ?? '.scratch/sol08';
    await mkdir(path, { recursive: true });
    await writeFile(`${path}/captured-rgb.jpg`, pixels);
    await writeFile(`${path}/jobs.json`, JSON.stringify({
      case: detail.id, run: detail.run_id, jobs: view.jobs, assignments: view.assignments, calendar: view.calendar,
      steps: detail.tasks.filter((item) => item.kind.startsWith('inspection_')).map((item) => ({
        task_id: item.id, assignment_id: item.causation_id, role: item.recipient, kind: item.kind,
        state: item.state, outcome: item.last_outcome, account: item.inspection_account, runtime: item.runtime_observed,
      })),
    }, null, 2) + '\n');
    await drone.screenshot({ path: `${path}/drone-rgb.png` });
    await clamp.screenshot({ path: `${path}/string-current.png` });
  }

  await page.reload();
  await expect(synthesis(drone)).toContainText('Case synthesis · done');
  await expect(synthesis(clamp)).toContainText('Case synthesis · done');
  await expect(clamp.getByText('B02-I03-M04-S01 · Clamped string current')).toBeVisible();
  const reloadedImage = drone.getByRole('img', { name: /Sampled RGB image of B02-I03-M04-S01/ });
  await expect.poll(() => reloadedImage.evaluate((element) => (element as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
  const reloaded = await (await page.request.get(`${url}/api/cases/${caseId}`)).json() as CaseDetail;
  const persisted = reloaded.tasks.find((item) => item.id === task?.id);
  expect(persisted?.inspection_account).toEqual(task?.inspection_account);
  expect(persisted?.runtime_observed?.requests).toEqual(task?.runtime_observed?.requests);
});

test('inspection Resume sends the current Bob Stop generation', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_PLATFORM === '1', 'Uses the controlled inspection provider.');
  await page.goto(url + '/?view=farm');
  await page.getByRole('button', { name: 'Reset', exact: true }).click();
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await page.getByRole('link', { name: /Production concern.*B02-I03/ }).first().click();
  const persona = page.getByLabel('Demo persona');
  const panel = page.getByRole('region', { name: 'Assigned inspections' });
  const authorize = panel.getByRole('button', { name: 'Authorize demo assignment' });
  const select = panel.getByLabel('Controlled demo assignment');
  const resume = panel.getByRole('button', { name: 'Resume case work' });
  const stop = panel.getByRole('button', { name: 'Stop case inspections' });
  const respond = async (action: () => Promise<void>, path: RegExp) => (await Promise.all([
    page.waitForResponse((item) => item.request().method() === 'POST' && path.test(new URL(item.url()).pathname)),
    action(),
  ]))[0];
  // The replay keeps running, so the page can send a case revision that just went stale; it then
  // shows the conflict and refreshes, and the operator authorizes again.
  const authorizeAssignment = async () => {
    for (let attempt = 1; ; attempt += 1) {
      const response = await respond(() => authorize.click(), /\/inspections\/demo-assignments$/);
      if (response.ok()) return;
      if (response.status() !== 409) throw new Error(`Authorize failed: ${response.status()} ${await response.text()}`);
      await expect(panel.getByText('Refresh the replay and case revision.')).toBeVisible();
      expect(attempt, 'stale-revision retries').toBeLessThan(3);
    }
  };
  const stopInspections = async () => {
    const response = await respond(() => stop.click(), /\/inspections\/[^/]+\/stop$/);
    if (response.status() !== 204) throw new Error(`Stop failed: ${response.status()} ${await response.text()}`);
  };
  await select.selectOption('string_current_clamp|B02-I03-M04');
  await expect(authorize).toBeEnabled({ timeout: 12_000 });
  await authorizeAssignment();
  await persona.selectOption('bob');
  await stopInspections();
  await expect(page.getByText(/Inspection workflow stopped by user/)).toBeVisible();
  await expect(resume).toHaveCount(0);
  await persona.selectOption('alice');

  const queue = await (await page.request.get(url + '/api/cases')).json() as CaseQueueData;
  const caseId = queue.cases.find((item) => item.asset_id === 'B02-I03')!.id;
  const path = url + '/api/cases/' + caseId;
  const readHold = async () => {
    const detail = await (await page.request.get(path)).json() as CaseDetail;
    return detail.holds?.find((item) => item.id.endsWith(':inspection-stop'));
  };
  const generation = (await readHold())?.stop_generation;
  expect(generation).toBeTruthy();
  const resumed = page.waitForResponse((item) => item.url().endsWith('/inspections/resume?demo_persona_id=alice'));
  await resume.click();
  const first = await resumed;
  expect(first.status()).toBe(204);
  const prior = first.request().postDataJSON();
  expect(prior.stop_generation).toBe(generation);
  await expect(resume).toHaveCount(0);

  await select.selectOption('ground_visual|B02-I03');
  await authorizeAssignment();
  await persona.selectOption('bob');
  await stopInspections();
  const next = await readHold();
  expect(next?.stop_generation).toBeTruthy();
  expect(next?.stop_generation).not.toBe(generation);
  expect((await page.request.post(path + '/inspections/resume', { data: prior })).status()).toBe(409);
  expect((await readHold())?.released_at).toBeNull();
  await persona.selectOption('alice');
  await resume.click();
  await expect(resume).toHaveCount(0);
});
