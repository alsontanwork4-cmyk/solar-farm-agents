import { expect, MANAGER, test } from './server';

test.use({ serverEnv: { SOLAR_LIVE_VISION: '0' } });

test.describe('with the weather drop scenario', () => {
  test.use({ serverEnv: { ...MANAGER, SOLAR_E2E_WEATHER: '1' } });

  test('investigates a production drop from the map and closes after a passive weather window', async ({ page, baseURL }) => {
    test.skip(process.env.SOLAR_TEST_WEATHER !== '1', 'Requires the isolated weather drop fixture');
    await page.setViewportSize({ width: 1440, height: 1000 });
    const url = baseURL!;
    await page.goto(url + '/?view=farm');
    await expect(page.getByText('Weather drop replay', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Start', exact: true }).click();
    const request = page.getByRole('button', { name: 'Investigate this production drop' });
    await expect(request).toBeEnabled();
    expect((await (await page.request.get(`${url}/api/cases`)).json()).cases).toEqual([]);
    await request.press('Enter');
    await expect(page.getByRole('region', { name: 'Production drop evidence' })).toContainText('Alice');
    const map = page.getByRole('region', { name: 'Farm map' });
    await expect(map.locator('[data-affected="true"]')).toHaveCount(4);
    const readings = page.getByRole('table', { name: 'Production drop and independent irradiance' });
    await expect(readings).toBeVisible();
    await expect(readings.getByRole('columnheader', { name: 'Transposed GHI' })).toBeVisible();
    const gate = page.getByRole('region', { name: 'Weather non-fault gate' });
    await expect(gate).toContainText('Code result · Normalized performance consistent', { timeout: 20_000 });
    await expect(gate).toContainText('Platform interpretation');
    await gate.getByText('Frozen reference and follow-up series', { exact: false }).click();
    await expect(gate.getByRole('table', { name: 'Frozen reference and follow-up series' })).toBeVisible();
    const decision = page.getByRole('article', { name: 'Farm Manager decision record' });
    await expect(decision.filter({ hasText: 'Request case closure' })).toBeVisible();
    await page.getByText('Earlier Manager decisions', { exact: true }).click();
    await expect(decision.filter({ hasText: 'Follow-up deadline' })).toBeVisible();
    await expect(page.getByRole('region', { name: 'Case timeline' })).toContainText('Weather-driven production changes carry no maintenance recovery credit.');
    const { cases } = await (await page.request.get(`${url}/api/cases`)).json();
    expect(cases).toHaveLength(1);
    expect(cases[0].stage).toBe('resolved');
    const work = await (await page.request.get(`${url}/api/cases/${cases[0].id}/inspections`)).json();
    expect(work.jobs).toEqual([]);
    await page.setViewportSize({ width: 390, height: 844 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  });
});

test('recorded weather evidence appears at its committed event and actions stay disabled', async ({ page, baseURL }) => {
  const url = baseURL!;
  const recording = await (await page.request.get(`${url}/api/recorded-runs/sol15-attempt-2`)).json();
  await page.goto(`${url}/?recording=sol15-attempt-2`);
  await expect(page.getByRole('heading', { name: 'Recorded execution' })).toBeVisible();
  const scrubber = page.getByRole('slider', { name: 'Recorded event position' });
  const scrub = (index: number) => scrubber.fill(String(index));
  const gate = page.getByRole('region', { name: 'Weather non-fault gate' });
  const interpretation = gate.getByText('Platform interpretation', { exact: true });
  const closure = page.getByRole('article', { name: 'Farm Manager decision record' }).filter({ hasText: 'Request case closure' });
  const index = (kind: string) => recording.events.findIndex((event: { kind: string }) => event.kind === kind);
  const closureIndex = recording.events.findLastIndex((event: { payload: { manager_decision_id?: string } }) => event.payload.manager_decision_id);
  const interpretedAt = recording.ledger.detail.tasks.find((task: { kind: string }) => task.kind === 'recovery_interpretation').last_outcome.recorded_at;
  const interpretationIndex = recording.events.findIndex((event: { kind: string; wall_time: string }) =>
    event.kind === 'case.diagnostic_activity' && event.wall_time >= interpretedAt);
  await expect(gate).toHaveCount(0);
  await expect(page.getByRole('region', { name: 'Production drop evidence' })).toContainText('Operator request');
  await expect(page.getByRole('table', { name: 'Production drop and independent irradiance' })).toHaveCount(0);
  await scrub(index('case.verification_started'));
  await expect(gate).toContainText('Waiting for comparable weather follow-up');
  await expect(gate).toContainText('0 of 15 eligible samples');
  await scrub(index('case.verification_evidence'));
  await expect(gate).toContainText('1 of 15 eligible samples');
  await scrub(index('case.verification_window_ready') - 1);
  await expect(gate).toContainText('14 of 15 eligible samples');
  await scrub(index('case.verification_window_ready'));
  await expect(gate).toContainText('Code result · Normalized performance consistent');
  await expect(interpretation).toHaveCount(0);
  await scrub(interpretationIndex);
  await expect(interpretation).toBeVisible();
  await expect(closure).toHaveCount(0);
  await scrub(closureIndex);
  await expect(closure).toBeVisible();
  await expect(page.getByRole('button', { name: 'Recorded actions unavailable' })).toBeDisabled();
  await expect(page.getByRole('button', { name: /^(Start|Resume|Reset|Authorize|Send)\b/ })).toHaveCount(0);
});
