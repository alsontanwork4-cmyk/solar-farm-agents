import { createHash } from 'node:crypto';
import { mkdir, writeFile } from 'node:fs/promises';
import { expect, test, MANAGER } from './server';
import type { CaseDetail, CaseQueueData, InspectionCase } from '../../frontend/src/api';

test.use({ serverEnv: { ...MANAGER, SOLAR_E2E_SOILING: '1' } });
let url: string;
test.beforeEach(({ baseURL }) => { url = baseURL!; });
const live = process.env.SOLAR_LIVE_SOILING === '1';

test('soiling passes through the map, attributed field work and verified outcome', async ({ page }) => {
  test.setTimeout(live ? 570_000 : 150_000);
  await page.setViewportSize({ width: 1440, height: 1050 });
  await page.goto(url + '/?view=farm');
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await page.getByRole('link', { name: /Production concern.*B02/ }).first().click();
  const queue = await (await page.request.get(url + '/api/cases')).json() as CaseQueueData;
  const id = queue.cases.find((item) => item.asset_id === 'B02')!.id;
  const readCase = async () => await (await page.request.get(url + '/api/cases/' + id)).json() as CaseDetail;
  const readWork = async () => await (await page.request.get(url + '/api/cases/' + id + '/inspections')).json() as InspectionCase;
  try {
    await expect.poll(async () => (await readCase()).stage, { timeout: live ? 525_000 : 120_000 }).toBe('resolved');
    const detail = await readCase();
    await expect(page.getByRole('region', { name: 'Soiling recovery replay' })).toBeVisible();
    const recovery = detail.recovery!.at(-1)!;
    const work = await readWork();
    const service = work.jobs.find((job) => job.quote.inspection_type === 'cleaning_block')!;
    expect(recovery.verdict?.window.status).toBe('recovered');
    expect(recovery.contract.draft.asset_id).toBe('B02');
    expect(recovery.service?.id).toBe(service.id);
    expect(detail.decisions?.at(-1)?.chosen.kind).toBe('close');

    const verification = page.getByRole('region', { name: 'Recovery verification' });
    await expect(verification).toContainText('Recovered');
    await expect(verification.getByRole('table', { name: 'Scoped production measurements' })).toContainText('Expected');
    await verification.getByText('Production before the cleaning effect', { exact: true }).click();
    await expect(verification).toContainText('independent comparable samples');
    await verification.getByText('Calculation and component checks').click();
    await expect(verification).toContainText('Restored fraction');
    const compare = page.getByRole('region', { name: 'Work return comparison' });
    await expect(compare.getByRole('img', { name: /^Before/ })).toBeVisible();
    await expect(compare.getByRole('img', { name: /^After/ })).toBeVisible();
    await expect(compare).toContainText('generated');
    await expect(page.getByRole('region', { name: 'Assigned inspections' })).toContainText('$2,000 original case cap');
    await expect(page.getByRole('region', { name: 'Assigned inspections' })).toContainText('Simulated cleaning');
    const milestones = page.getByLabel('Visit and outcome milestones');
    await expect(milestones.locator('time')).toHaveCount(5);
    await expect(page.getByRole('article', { name: 'Platform Engineer interpretation' })).toContainText('Done');
    if (!live) {
      await page.getByRole('button', { name: 'Conversation', exact: true }).click();
      await page.getByRole('button', { name: 'Farm Manager profile', exact: true }).click();
      const profile = page.getByRole('complementary', { name: 'Farm Manager profile' });
      await profile.getByRole('button', { name: 'MEMORY.md', exact: true }).click();
      await profile.getByText('B02 · cleaning block · recovered · verified', { exact: true }).click();
      await expect(profile).toContainText('cause inconclusive');
      await expect(profile.getByRole('link', { name: `Source case · ${id}` })).toBeVisible();
      await profile.getByText('Evidence and configuration', { exact: true }).click();
      await expect(profile.getByText(recovery.verdict!.id, { exact: true })).toBeVisible();
      await profile.getByRole('button', { name: 'Correct this fact in chat' }).click();
      const thread = page.getByRole('region', { name: 'Solar Operations', exact: true });
      await thread.getByRole('textbox', { name: 'Correction reason' }).fill('Withdraw the lesson pending scope review.');
      await thread.getByRole('button', { name: 'Record correction' }).click();
      await expect(thread.getByText(/Revision 2 recorded/)).toBeVisible();
      await thread.getByText('Correction audit', { exact: true }).click();
      await expect(thread).toContainText('Withdraw the lesson pending scope review.');
    }
    if (live && process.env.SOLAR_SOILING_EVIDENCE_DIR) {
      await mkdir(process.env.SOLAR_SOILING_EVIDENCE_DIR, { recursive: true });
      await page.screenshot({ path: process.env.SOLAR_SOILING_EVIDENCE_DIR + '/recovered.png', fullPage: true });
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  } finally {
    if (live && process.env.SOLAR_SOILING_EVIDENCE_DIR) {
      const path = process.env.SOLAR_SOILING_EVIDENCE_DIR;
      await mkdir(path, { recursive: true });
      const detail = await readCase();
      const work = await readWork();
      await writeFile(path + '/trace.json', JSON.stringify({ detail, work: { ...work, options: undefined } }, null, 2) + '\n');
      for (const job of work.jobs) {
        const capture = job.evidence?.capture;
        if (!capture) continue;
        const receipts = detail.tasks.filter((task) => task.causation_id === job.assignment_id)
          .flatMap((task) => task.runtime_observed?.requests.flatMap((request) => request.inspection_images ?? []) ?? []);
        const ids = new Set([capture.views.rgb_wide, ...receipts.map((receipt) => receipt.evidence_id)]);
        for (const id of ids) {
          const imagePath = url + '/api/inspection-media/captures/' + capture.capture_id + '/frames/' + id;
          const image = await page.request.get(imagePath);
          expect(image.ok()).toBeTruthy();
          const data = await image.body();
          for (const receipt of receipts.filter((receipt) => id === receipt.evidence_id)) {
            expect(createHash('sha256').update(data).digest('hex')).toBe(receipt.sha256);
            expect(data.length).toBe(receipt.byte_count);
          }
          await writeFile(path + '/' + id + '.jpg', data);
        }
      }
    }
  }
});
