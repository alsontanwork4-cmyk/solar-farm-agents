import { expect, test, VSF } from './server';

test.use({ serverEnv: VSF });

// Software-rendered WebGL (no GPU acceleration) stalls the main thread for seconds while the
// 3D farm is built. The farm overview must stay responsive there and keep its accessible map.
test('the farm overview stays responsive without GPU acceleration', async ({ page }) => {
  await page.addInitScript(() => {
    const longTasks: number[] = [];
    Object.assign(window, { longTasks });
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) longTasks.push(entry.duration);
    }).observe({ type: 'longtask', buffered: true });
  });
  await page.goto('/?view=farm');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Live');
  const map = page.getByRole('region', { name: 'Farm map' });
  await expect(map.getByRole('link', { name: /^INV-09 · INV-09/ })).toBeVisible();
  await page.waitForTimeout(1500);
  const longest = await page.evaluate(() => Math.max(0, ...(window as unknown as { longTasks: number[] }).longTasks));
  expect(longest).toBeLessThan(600);
});
