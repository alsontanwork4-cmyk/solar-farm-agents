import { expect, test } from './server';
import type { FarmSnapshot } from '../../frontend/src/api';

test.use({ serverEnv: { SOLAR_LIVE_VISION: '0' } });


test('recorded selection, scrub, failures and reconnect leave live execution untouched', async ({ page, context }) => {
  const initial = async () => await (await page.request.get('/api/farm/snapshot')).json() as FarmSnapshot;
  const live = await initial();
  const forbidden: string[] = [];
  let recording = false;
  page.on('request', (request) => {
    const pathname = new URL(request.url()).pathname;
    if (pathname.startsWith('/api/') &&
      (request.method() !== 'GET' || (recording && !pathname.startsWith('/api/recorded-runs')))) forbidden.push(pathname);
  });
  await page.goto('/?view=farm');
  await expect(page.getByRole('button', { name: 'Start', exact: true })).toBeEnabled();
  const picker = page.getByLabel('Execution view');
  await picker.selectOption('sol10-accepted');
  await expect(page.getByRole('heading', { name: 'Recorded execution', exact: true })).toBeVisible();
  recording = true;
  const map = page.getByRole('region', { name: 'Farm map' });
  await expect(map).toBeVisible();
  const originalHash = new URL(page.url()).hash;
  await map.getByRole('link', { name: /B02$/ }).click();
  await expect(map.getByRole('navigation', { name: 'Electrical path' })).toContainText('Northeast block');
  expect(new URL(page.url()).hash).toBe(originalHash);
  await expect(page.getByRole('region', { name: 'Case timeline' })).toBeVisible();
  await expect(page.getByRole('button', { name: /^(Start|Resume|Reset|Authorize|Send)\b/ })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Recorded actions unavailable' })).toBeDisabled();
  const cursor = page.getByLabel('Recorded event position');
  const controls = page.getByRole('region', { name: 'Playback controls' });
  await expect(cursor).toHaveValue('0');
  await expect(page.getByRole('img', { name: /Sampled RGB/ })).toHaveCount(0);
  await controls.getByText('Sources and capture limits').click();
  await expect.soft(controls.getByText('Resolved', { exact: true })).toHaveCount(0);
  await expect.soft(controls.getByRole('link')).toHaveCount(0);
  await cursor.focus();
  await cursor.press('End');
  const settled = page.getByLabel('Recorded position');
  await cursor.press('ArrowLeft');
  await expect(settled).toContainText('Event 925');
  const verification = page.getByRole('region', { name: 'Recovery verification' });
  await expect(verification).toContainText('Recovered');
  await expect.soft(verification.getByText('Platform interpretation', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('article', { name: 'Platform Engineer recorded task' })
    .filter({ hasText: 'recovery interpretation' })).toHaveCount(0);
  await expect.soft(controls.getByText('Resolved', { exact: true })).toHaveCount(0);
  await expect.soft(controls.getByRole('link', { name: /trace\.json|sse-events|pre-effect-public-history/ })).toHaveCount(0);
  await expect(page.getByRole('img', { name: /Sampled RGB/ })).toHaveCount(2);
  await cursor.press('ArrowLeft');
  await cursor.press('ArrowLeft');
  await expect(settled).toContainText('Event 676');
  await expect(page.getByRole('img', { name: /Sampled RGB/ })).toHaveCount(1);
  await expect.soft(controls.getByRole('link', { name: /img_42384d0b0b734d44a805b07ebf808aab/ })).toHaveCount(0);
  await cursor.press('End');
  await expect(settled).toContainText('2026-12-02T16:38:00+08:00');
  await expect(verification).toContainText('Recovered');
  await expect(verification.getByText('Platform interpretation', { exact: true })).toBeVisible();
  await expect(controls.getByText('Resolved', { exact: true })).toBeVisible();
  await expect(controls.getByRole('link', { name: /trace\.json/ })).toBeVisible();
  await expect(page.getByRole('img', { name: /Sampled RGB/ }).first()).toBeVisible();
  await expect.poll(() => page.getByRole('img', { name: /Sampled RGB/ }).first().evaluate(
    (image: HTMLImageElement) => image.complete && image.naturalWidth > 0,
  )).toBe(true);
  await expect(page.getByText('The scoped inspection result was validated.', { exact: true }).first()).toBeVisible();
  await context.setOffline(true);
  await cursor.press('Home');
  await expect(settled).toContainText('2026-12-02T09:47:00+08:00');
  await context.setOffline(false);
  await cursor.press('End');
  await expect(settled).toContainText('2026-12-02T16:38:00+08:00');
  await page.getByRole('button', { name: 'Replay from beginning' }).click();
  await expect(cursor).toHaveValue('0');
  await page.getByRole('button', { name: 'Play recording' }).click();
  await expect(cursor).not.toHaveValue('0');
  await page.getByRole('button', { name: 'Pause playback' }).click();
  await picker.selectOption('sol10-attempt-1');
  await expect(controls.getByRole('heading', { name: /attempt 1/i })).toBeVisible();
  await expect(controls.getByText('Closure refused', { exact: true })).toHaveCount(0);
  await cursor.press('End');
  await expect(controls.getByText('Closure refused', { exact: true })).toBeVisible();
  await expect(page.getByText('A Manager closure decision must cite the current validated interpretation and verdict.',
    { exact: true })).toBeVisible();
  const partial = page.getByText('Partial or unvalidated model output', { exact: true }).first();
  await partial.click();
  await expect(partial.locator('..')).toContainText('evidence_ids');
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  expect(forbidden).toEqual([]);
  recording = false;
  await picker.selectOption('');
  await expect(page.getByRole('heading', { name: 'Farm inspector' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Start', exact: true })).toBeEnabled();
  expect(forbidden).toEqual([]);
  expect(await initial()).toEqual(live);
  expect((await (await page.request.get('/api/cases')).json()).cases).toEqual([]);
  expect(await (await page.request.get('/api/field-ops/runs/latest')).json()).toBeNull();
});

test('authored inverter recording reveals each committed work and recovery field at its event', async ({ page }) => {
  await page.goto('/?recording=sol14-attempt-1');
  await expect(page.getByRole('heading', { name: 'Recorded execution', exact: true })).toBeVisible();
  const cursor = page.getByRole('slider', { name: 'Recorded event position' });
  const verification = page.getByRole('region', { name: 'Recovery verification' });
  const work = page.getByRole('article', { name: 'Inverter cooling service · B02-I01' });
  const interpretation = verification.getByText('Platform interpretation', { exact: true });
  const times = verification.getByLabel('Contract milestones').locator('time');
  const scrub = async (index: number) => {
    await cursor.fill(String(index));
    await expect(cursor).toHaveValue(String(index));
  };

  await scrub(137);
  await expect(verification).toHaveCount(0);
  await scrub(138);
  await expect(verification).toContainText('Inverter cooling service');
  await expect(verification).toContainText('Frozen contract');
  await expect(times).toHaveCount(0);
  await scrub(176);
  await expect(work).toContainText('scheduled');
  await expect(work).not.toContainText('250 charged');
  await scrub(177);
  await expect(work).toContainText('attending');
  await expect(times).toHaveCount(1);
  await scrub(183);
  await expect(work).toContainText('completed');
  await expect(work).toContainText('250 charged');
  await expect(times).toHaveCount(2);
  await scrub(185);
  await expect(times).toHaveCount(2);
  await scrub(186);
  await expect(times).toHaveCount(3);
  await scrub(500);
  await expect(verification).not.toContainText('Recovered');
  await expect(verification.getByRole('row', { name: /^After/ })).toContainText('Pending');
  await scrub(501);
  await expect(verification).toContainText('Recovered');
  await expect(interpretation).toHaveCount(0);
  await scrub(510);
  await expect(interpretation).toHaveCount(0);
  await scrub(511);
  await expect(interpretation).toBeVisible();
  await expect(page.getByRole('button', { name: 'Recorded actions unavailable' })).toBeDisabled();
  await expect(page.getByRole('button', { name: /^(Start|Resume|Reset|Authorize|Send)\b/ })).toHaveCount(0);
});
