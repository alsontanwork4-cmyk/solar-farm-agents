import { expect, test, VSF } from './server';

test.use({ serverEnv: VSF });

test('opens an agent workspace and preserves a DM draft while moving between farm and sources', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  const team = page.getByRole('region', { name: 'Solar Operations', exact: true });
  await expect(team.getByRole('textbox', { name: 'Message', exact: true })).toBeInViewport();
  await expect(page.getByRole('region', { name: 'Farm map', exact: true })).toBeHidden();
  await page.getByRole('button', { name: 'Platform Engineer DM', exact: true }).click();
  const thread = page.getByRole('region', { name: 'Platform Engineer DM', exact: true });
  const message = thread.getByRole('textbox', { name: 'Message', exact: true });
  await message.fill('Compare the selected asset with its peers.');
  await page.getByRole('button', { name: 'Farm workspace', exact: true }).click();
  await expect(page.getByRole('region', { name: 'Farm map', exact: true })).toBeVisible();
  await expect(thread).toBeHidden();
  await page.getByRole('button', { name: 'Connectors', exact: true }).click();
  await expect(page.getByRole('region', { name: 'Connectors', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Platform Engineer DM', exact: true }).click();
  await expect(message).toHaveValue('Compare the selected asset with its peers.');
  await expect(message).toBeInViewport();
  await thread.getByRole('button', { name: 'Platform Engineer profile', exact: true }).click();
  await expect(page.getByRole('complementary', { name: 'Platform Engineer profile', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Close profile', exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(message).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.getByRole('button', { name: 'Open navigation', exact: true }).click();
  await page.getByRole('button', { name: 'Conversation', exact: true }).click();
  await expect(team.getByRole('textbox', { name: 'Message', exact: true })).toBeInViewport();
});
