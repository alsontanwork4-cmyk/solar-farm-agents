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

