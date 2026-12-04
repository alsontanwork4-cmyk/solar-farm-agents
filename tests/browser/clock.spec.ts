import { expect, test, VSF, type Page } from './server';

// The pinned platform starts paused at 09:45 MYT on the fixture bundle (tests/vsf_fixture_bundle.py).
test.use({ serverEnv: VSF });

async function openClock(page: Page, persona: 'alice' | 'bob') {
  await page.goto(`/?view=farm&persona=${persona}`);
  const clock = page.getByRole('region', { name: 'Platform clock' });
  await expect(clock.getByLabel('Farm time', { exact: true })).toHaveText('09:45 MYT');
  await expect(clock.getByRole('status', { name: 'Clock state' })).toHaveText('Paused');
  return clock;
}

test('the operator moves the platform clock forward by 5 minutes', async ({ page }) => {
  const clock = await openClock(page, 'alice');
  await expect(clock.getByText('Data ends')).toBeVisible();
  await clock.getByRole('button', { name: '+5 min' }).click();
  await expect(clock.getByLabel('Farm time', { exact: true })).toHaveText('09:50 MYT');
  await expect(clock.getByRole('status', { name: 'Clock state' })).toHaveText('Paused');

  // Speed and resume go to the platform and come back from /health; there is no way back in time.
  await clock.getByRole('button', { name: '4×' }).click();
  await expect(clock.getByRole('button', { name: '4×' })).toHaveAttribute('aria-pressed', 'true');
  await clock.getByRole('button', { name: 'Resume' }).click();
  await expect(clock.getByRole('status', { name: 'Clock state' })).toHaveText('Running');
  await clock.getByRole('button', { name: 'Pause' }).click();
  await expect(clock.getByRole('status', { name: 'Clock state' })).toHaveText('Paused');
  await expect(clock.getByRole('button', { name: /rewind|reset|set time/i })).toHaveCount(0);
});

test('an engineer sees the platform clock without controls', async ({ page }) => {
  const clock = await openClock(page, 'bob');
  await expect(clock.getByRole('button')).toHaveCount(0);
  await expect(clock.getByText('Only the operator can change the platform clock.')).toBeVisible();
});
