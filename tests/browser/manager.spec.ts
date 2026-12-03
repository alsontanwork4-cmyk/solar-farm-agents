import { createHash } from 'node:crypto';
import { mkdir, writeFile } from 'node:fs/promises';
import { expect, test, MANAGER } from './server';
import type { CaseDetail, CaseQueueData, InspectionCase } from '../../frontend/src/api';

test.use({ serverEnv: MANAGER });
let url: string;
test.beforeEach(({ baseURL }) => { url = baseURL!; });
const waiting = process.env.SOLAR_MANAGER_FIXTURE === 'wait';
const stopControl = process.env.SOLAR_MANAGER_FIXTURE === 'stop';
const legacyControl = process.env.SOLAR_MANAGER_FIXTURE === 'legacy';
const live = process.env.SOLAR_LIVE_MANAGER === '1';

test('shows the attributed Manager decision, economics and actual inspection outcome', async ({ page }) => {
  test.skip(stopControl || legacyControl, 'This fixture exercises Manager workflow controls.');
  test.setTimeout(live ? 460_000 : 85_000);
  await page.setViewportSize({ width: 1440, height: 1050 });
  await page.goto(url + '/?view=farm');
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await page.getByRole('link', {
    name: waiting ? /Telemetry coverage concern.*B02-I03/ : /Production concern.*B02-I03/,
  }).first().click();
  const queue = await (await page.request.get(`${url}/api/cases`)).json() as CaseQueueData;
  const caseId = queue.cases.find((item) => item.asset_id === 'B02-I03')!.id;
  const readCase = async () => await (await page.request.get(`${url}/api/cases/${caseId}`)).json() as CaseDetail;
  const readInspections = async () => await (await page.request.get(`${url}/api/cases/${caseId}/inspections`)).json() as InspectionCase;
  const decision = page.getByRole('article', { name: 'Farm Manager decision record' }).first();
  await expect(decision).toContainText('Farm Manager', { timeout: live ? 160_000 : 15_000 });
  const detail = await readCase();
  const first = detail.decisions?.[0];
  if (!first) throw new Error('The browser card has no committed Manager decision.');
  expect(first.author_id).toBe('farm_manager');
  expect(first.chosen.kind).toBe(waiting ? 'wait' : 'inspection');
  await expect(decision).toContainText(first.rationale);
  await expect(decision).toContainText('Simulated USD');
  await expect(decision).toContainText('24 farm hours');
  await decision.getByText('Comparison and assumptions').click();
  await expect(decision).toContainText('export-counterfactual-v3');
  await expect(decision).toContainText('90-day');
  if (waiting) {
    await expect(decision).toContainText('qualified_export_profile');
    expect((await readInspections()).assignments).toEqual([]);
  } else {
    await expect.poll(async () => (await readInspections()).jobs[0]?.status, {
      timeout: live ? 245_000 : 50_000,
    }).toBe('completed');
    const view = await readInspections();
    const assignment = view.assignments.find((item) => item.id === first.assignment_id);
    const job = view.jobs.find((item) => item.assignment_id === first.assignment_id);
    expect(assignment?.origin).toBe('farm_manager');
    expect(job?.assignment_id).toBe(first.assignment_id);
    expect(job?.charged_usd).toBe(assignment?.cost_cap_usd);
    await expect.poll(async () => (await readCase()).tasks.find((task) => task.kind === 'inspection_synthesis')?.state, {
      timeout: live ? 150_000 : 12_000,
    }).toBe('done');
  }
  if (live) {
    const path = process.env.SOLAR_MANAGER_EVIDENCE_DIR ?? '.scratch/sol09';
    await mkdir(path, { recursive: true });
    const record = await readCase();
    const view = await readInspections();
    for (const task of record.tasks) {
      const receipt = task.runtime_observed?.requests.flatMap((request) => request.inspection_images ?? [])[0];
      if (!receipt) continue;
      const capture = view.jobs.find((job) => job.assignment_id === task.causation_id)?.evidence?.capture;
      expect(capture).toBeTruthy();
      const pixels = await (await page.request.get(`${url}/api/inspection-media/captures/${capture!.capture_id}/frames/${receipt.evidence_id}`)).body();
      expect(createHash('sha256').update(pixels).digest('hex')).toBe(receipt.sha256);
      expect(pixels.length).toBe(receipt.byte_count);
      await writeFile(`${path}/provider-input.${receipt.media_type === 'image/png' ? 'png' : 'jpg'}`, pixels);
    }
    const key = waiting ? 'wait' : 'inspection';
    await writeFile(`${path}/${key}.json`, JSON.stringify({
      case: record.id, asset: record.asset_id, decisions: record.decisions,
      tasks: record.tasks.filter((task) => task.runtime_observed).map((task) => ({
        id: task.id, role: task.recipient, kind: task.kind, checkpoint: task.checkpoint, outcome: task.last_outcome,
        runtime: task.runtime_observed, assessment: task.assignee_account, inspection_report: task.inspection_account,
      })),
      assignments: view.assignments, jobs: view.jobs,
    }, null, 2) + '\n');
    await page.screenshot({ path: `${path}/${key}.png` });
  }
  await page.reload();
  await expect(decision).toContainText(first.rationale);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test('Bob can stop Manager and only Alice can explicitly resume the case', async ({ page }) => {
  test.skip(!stopControl, 'Run with SOLAR_MANAGER_FIXTURE=stop.');
  await page.goto(url + '/?view=farm');
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await page.getByRole('link', { name: /Production concern.*B02-I03/ }).first().click();
  const role = page.getByLabel('Demo persona');
  await role.selectOption('bob');
  const stop = page.getByRole('button', { name: 'Stop Manager decision', exact: true });
  await expect(stop).toBeVisible({ timeout: 12_000 });
  await stop.click();
  await expect(page.getByText(/Operator Alice must explicitly resume the case decision/)).toBeVisible();
  await page.reload();
  await expect(role).toHaveValue('bob');
  await expect(page.getByText(/Operator Alice must explicitly resume the case decision/)).toBeVisible();
  const resume = page.getByRole('button', { name: 'Resume Manager decision', exact: true });
  await expect(resume).toHaveCount(0);
  await role.selectOption('alice');
  await expect(page.getByRole('button', { name: 'Request Manager decision', exact: true })).toHaveCount(0);
  await resume.click();
  await expect(page.getByRole('article', { name: 'Farm Manager decision record' })).toContainText('Wait');
  await expect(page.getByText(/Operator Alice must explicitly resume the case decision/)).toHaveCount(0);
  const scheduled = page.getByRole('article', { name: 'Farm Manager decision', exact: true })
    .filter({ hasText: /Waiting · Case decision/ });
  const deadline = scheduled.getByText(/Reconsider at .* farm time/);
  const originalDeadline = await deadline.innerText();
  await role.selectOption('bob');
  await scheduled.getByRole('button', { name: 'Stop Manager decision' }).click({ timeout: 5_000 });
  await expect(page.getByText(/Operator Alice must explicitly resume the case decision/)).toBeVisible();
  await expect(deadline).toHaveText(originalDeadline);
  await expect(resume).toHaveCount(0);
  await role.selectOption('alice');
  await resume.click();
  await expect(page.getByText(/Operator Alice must explicitly resume the case decision/)).toHaveCount(0);
  await expect(deadline).toHaveText(originalDeadline);
});

test('upgraded failed-prerequisite wait exposes the original diagnosis and operator action', async ({ page }) => {
  test.skip(!legacyControl, 'Run with SOLAR_MANAGER_FIXTURE=legacy.');
  await page.goto(url + '/?view=farm');
  await page.getByRole('link', { name: /Production concern.*B02-I03/ }).first().click();
  const historical = page.getByRole('article', { name: 'Farm Manager decision record' });
  await expect(historical).toContainText('Wait');
  const review = page.getByRole('button', { name: 'View original failed prerequisite' });
  await expect(review).toBeVisible();
  await review.click();
  await expect(page.getByRole('article', { name: 'Platform Engineer diagnosis' }))
    .toContainText('The assigned role has no grant for this operation.');
  const request = page.getByRole('button', { name: 'Request Manager decision' });
  await expect(request).toHaveCount(0);
  await page.getByRole('button', { name: 'Resume', exact: true }).click();
  const role = page.getByLabel('Demo persona');
  await role.selectOption('bob');
  await expect(request).toHaveCount(0);
  await role.selectOption('alice');
  await expect(request).toBeVisible();
  await request.click();
  await expect(historical.first()).toContainText('Waiting for an operator review of the failed prerequisite.');
  await expect(page.getByText(/Operator review and a validated diagnostic are required to proceed/)).toBeVisible();
});
