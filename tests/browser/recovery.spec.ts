import { expect, test } from '@playwright/test';

const recoveryURL = `http://127.0.0.1:${Number(process.env.SOLAR_E2E_PORT ?? '5187') + 4}`;

test('inspects frozen verification evidence and the original verdict after a revision', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1300 });
  await page.goto(recoveryURL);
  await page.getByRole('link', { name: /Production concern.*B02-I03/ }).first().click();
  const panel = page.getByRole('region', { name: 'Recovery verification' });
  await expect(panel).toContainText('Version 2');
  await expect(panel).toContainText('Awaiting service');
  await panel.getByLabel('Contract version').selectOption('1');
  await expect(panel).toContainText('Recovered');
  await expect(panel).toContainText('B02-I03');
  await expect(panel.getByText('0.960', { exact: true })).toHaveCount(2);
  await expect(panel.getByText('0.700', { exact: true })).toBeVisible();
  for (const milestone of ['Attended', 'Work completed', 'Returned to service', 'Verified outcome']) {
    await expect(panel.getByText(milestone, { exact: true })).toBeVisible();
  }
  await panel.getByText(/Rejected samples/).click();
  await expect(panel.getByText('AC clipping', { exact: true })).toBeVisible();
  await expect(panel.getByText('post-0', { exact: true })).toBeVisible();
  await panel.getByText('Frozen contract · version 1').click();
  await expect(panel.getByText('Matched POA anchor 540 W/m²')).toBeVisible();
  await expect(panel.getByText(/Observed episode onset/)).toBeVisible();
  const evidenceDir = process.env.SOLAR_RECOVERY_EVIDENCE_DIR;
  if (evidenceDir) {
    await panel.screenshot({ path: `${evidenceDir}/recovered.png` });
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(panel).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
    await panel.screenshot({ path: `${evidenceDir}/recovered-mobile.png` });
  }

  await page.reload();
  await expect(panel).toContainText('Version 2');
  await expect(panel).toContainText('Awaiting service');
  await panel.getByLabel('Contract version').selectOption('1');
  await expect(panel).toContainText('Recovered');
  await expect(panel.getByText('0.960', { exact: true })).toHaveCount(2);
  await panel.getByText(/Rejected samples/).click();
  await expect(panel.getByText('post-0', { exact: true })).toBeVisible();
});
