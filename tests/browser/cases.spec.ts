import { expect, test } from './server';

test.use({ serverEnv: { SOLAR_E2E_CASES: '1', SOLAR_LIVE_VISION: '0' } });

test('follow live triage to the affected inverter and request one cloud assessment', async ({ page, context }) => {
  await page.goto('/?view=farm');
  const replay = page.getByRole('region', { name: 'Healthy day replay' });
  const queue = page.getByRole('region', { name: 'Case queue' });
  const map = page.getByRole('region', { name: 'Farm map' });
  const timeline = page.getByRole('region', { name: 'Case timeline' });
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await expect(queue.getByText('No cases have been opened.')).toBeVisible();

  await replay.getByRole('button', { name: 'Start', exact: true }).click();
  const concern = queue.getByRole('link', { name: /Production concern.*B02-I03/ });
  await expect(concern).toHaveCount(1, { timeout: 12_000 });
  await concern.press('Enter');
  await expect(concern).toHaveAttribute('aria-current', 'true');
  const marker = map.getByRole('link', { name: /B02-I03.*Triage/ });
  await expect(marker).toHaveAttribute('aria-current', 'location');
  await expect(timeline.getByText('Platform Engineer')).toBeVisible();
  await expect(timeline.getByText('Ready · Diagnostic assessment')).toBeVisible();
  await expect(timeline.getByText('Measured AC power below the bounded AC reference').first()).toBeVisible();
  await expect(timeline.getByText('Verified outcome')).toBeVisible();
  await expect(timeline.getByRole('button', { name: /close or resolve|mark.*recover/i })).toHaveCount(0);

  const investigate = queue.getByRole('button', { name: 'Investigate this production drop' });
  await expect(investigate).toBeVisible({ timeout: 12_000 });
  await expect(queue.getByText('Consistent with irradiance')).toBeVisible();
  await investigate.click();
  await expect(queue.getByRole('link', { name: /Production drop assessment.*FARM-01/ })).toHaveCount(1);
  // The evidence list folds older items as the replay adds evidence; the drop panel always shows the request.
  const operatorRequest = timeline.getByRole('region', { name: 'Production drop evidence' })
    .getByText(/Operator request · Operator Alice requested investigation of this production drop ·/);
  await expect(operatorRequest).toBeVisible();

  await context.setOffline(true);
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Reconnecting');
  await expect(timeline.getByText('Platform Engineer')).toBeVisible();
  await context.setOffline(false);
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await expect(queue.getByRole('link', { name: /Production drop assessment.*FARM-01/ })).toHaveCount(1);
  await expect(operatorRequest).toHaveCount(1);

  await replay.getByRole('button', { name: 'Pause', exact: true }).click();
  await expect(replay.getByRole('status', { name: 'Replay state' })).toHaveText('Paused');
  await concern.click();
  if (process.env.SOLAR_CASE_EVIDENCE_DIR) {
    await timeline.scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${process.env.SOLAR_CASE_EVIDENCE_DIR}/case-workspace.png`, fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    await queue.scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${process.env.SOLAR_CASE_EVIDENCE_DIR}/case-queue-mobile.png` });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await replay.getByRole('button', { name: 'Reset', exact: true }).click();
  await expect(queue.getByText('No cases have been opened.')).toBeVisible();
  await expect(timeline.getByText('Platform Engineer')).toHaveCount(0);
});
