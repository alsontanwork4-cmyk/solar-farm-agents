import { expect, test } from '@playwright/test';

test('inspect a physical module and follow its electrical parents', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Farm inspector' })).toBeVisible();
  await expect(page.getByText('9.984 MWdc')).toBeVisible();
  await expect(page.getByText('8 MWac')).toBeVisible();

  const map = page.getByRole('region', { name: 'Farm map' });
  for (const id of ['B02', 'B02-I03', 'B02-I03-M04', 'B02-I03-M04-S01']) {
    await map.getByRole('link', { name: new RegExp(`\\b${id}$`) }).click();
  }
  await map.getByRole('link', { name: /B02-I03-M04-S01-P01$/ }).press('Enter');

  const detail = page.getByRole('region', { name: 'Asset details' });
  await expect(detail.getByText('B02-I03-M04-S01-P01', { exact: true }).filter({ visible: true })).toBeVisible();
  await expect(detail.getByText('B02-I03-M04-R01', { exact: true })).toBeVisible();
  await expect(detail.getByText('Module power')).toBeVisible();
  await expect(detail.getByText('Sensor not installed')).toBeVisible();
  await expect(detail.getByText('18.4 A')).toBeVisible();
  await expect(detail.getByText('Observed at MPPT 04', { exact: true })).toBeVisible();

  const path = page.getByRole('navigation', { name: 'Electrical path' });
  await path.getByRole('link', { name: /MPPT 04/ }).click();
  await expect(detail.getByRole('heading', { name: 'MPPT 04', exact: true })).toBeVisible();
  await page.goBack();
  await expect(detail.getByRole('heading', { name: 'Module 01', exact: true })).toBeVisible();
});

test('resume the workspace timeline without duplicate transitions or cross-persona activity', async ({ page, context }) => {
  await page.goto('/#asset=B02-I03-M04-S01-P01');
  const connection = page.getByRole('status', { name: 'Event connection' });
  const timeline = page.getByRole('region', { name: 'Case timeline' });
  const details = page.getByRole('region', { name: 'Asset details' });

  await expect(connection).toHaveText('Connected');
  await expect(timeline.getByText('Canonical farm seeded')).toHaveCount(1);
  await expect(timeline.getByText('Field resources seeded')).toHaveCount(1);
  await expect(timeline.getByText('No cases have been opened.')).toBeVisible();

  await context.setOffline(true);
  await expect(connection).toHaveText('Reconnecting');
  await expect(details.getByRole('heading', { name: 'Module 01', exact: true })).toBeVisible();
  const reconnect = page.waitForRequest((request) => {
    const url = new URL(request.url());
    return url.pathname === '/api/events' && Number(url.searchParams.get('after')) >= 2;
  });
  await context.setOffline(false);
  await reconnect;
  await expect(connection).toHaveText('Connected');
  await expect(timeline.getByText('Canonical farm seeded')).toHaveCount(1);
  await expect(timeline.getByText('Field resources seeded')).toHaveCount(1);

  await page.getByLabel('Demo persona').selectOption('bob');
  await expect(timeline.getByText('Canonical farm seeded')).toHaveCount(1);
  await expect(timeline.getByText('Field resources seeded')).toHaveCount(0);
  await page.reload();
  await expect(page.getByLabel('Demo persona')).toHaveValue('bob');
  await expect(details.getByRole('heading', { name: 'Module 01', exact: true })).toBeVisible();
  await expect(timeline.getByText('Canonical farm seeded')).toHaveCount(1);
  await expect(timeline.getByText('Field resources seeded')).toHaveCount(0);
});
