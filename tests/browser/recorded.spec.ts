import { expect, test } from '@playwright/test';
import type { FarmSnapshot } from '../../frontend/src/api';

test.use({ baseURL: `http://127.0.0.1:${Number(process.env.SOLAR_E2E_PORT ?? '5187') + 7}` });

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
  await page.goto('/');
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
  await expect(cursor).toHaveValue('0');
  await expect(page.getByRole('img', { name: /Sampled RGB/ })).toHaveCount(0);
  await cursor.focus();
  await cursor.press('End');
  const settled = page.getByLabel('Recorded position');
  await expect(settled).toContainText('2026-12-02T16:38:00+08:00');
  await expect(page.getByRole('region', { name: 'Recovery verification' })).toContainText('Recovered');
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
  await expect(page.getByText('Closure refused', { exact: true })).toBeVisible();
  await page.getByLabel('Recorded event position').press('End');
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
