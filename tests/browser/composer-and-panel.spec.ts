import { expect, test } from '@playwright/test';

test('Enter sends the message and Shift+Enter inserts a new line', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Controlled Responses browser fixture');
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await page.getByRole('button', { name: 'Field Ops Manager DM', exact: true }).click();
  const thread = page.getByRole('region', { name: 'Field Ops Manager DM', exact: true });
  const message = thread.getByRole('textbox', { name: 'Message', exact: true });
  await message.fill('First line');
  await message.press('Shift+Enter');
  await message.pressSequentially('second line');
  await expect(message).toHaveValue('First line\nsecond line');
  const sent = page.waitForRequest((request) => request.method() === 'POST'
    && request.url().includes('/messages') && request.postDataJSON()?.text === 'First line\nsecond line');
  await message.press('Enter');
  await sent;
  await expect(message).toHaveValue('');
});

test('the right side panel shows the current agent settings instead of farm details', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await expect(page.getByText('In this workspace', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Field Ops Manager DM', exact: true }).click();
  const panel = page.getByRole('complementary', { name: 'Field Ops Manager profile', exact: true });
  await expect(panel).toBeVisible();
  await expect(panel.getByRole('textbox', { name: 'soul.md', exact: true })).toBeVisible();
  const thread = page.getByRole('region', { name: 'Field Ops Manager DM', exact: true });
  const box = await thread.boundingBox();
  const side = await panel.boundingBox();
  expect(side!.x).toBeGreaterThanOrEqual(box!.x + box!.width - 1);
  await panel.getByRole('button', { name: 'Close profile', exact: true }).click();
  await expect(panel).toBeHidden();
  await page.getByRole('button', { name: 'Agent settings panel', exact: true }).click();
  await expect(panel).toBeVisible();
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await page.keyboard.press('Escape');
  await expect(panel).toBeHidden();
  await page.getByRole('button', { name: 'Agent settings panel', exact: true }).click();
  await expect(panel).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(panel).toBeHidden();
  await page.getByRole('button', { name: 'Open navigation', exact: true }).click();
  await page.getByRole('navigation', { name: 'Workspace' }).getByRole('button', { name: 'Field Ops Manager DM', exact: true }).click();
  await thread.getByRole('button', { name: 'Agent settings', exact: true }).click();
  await expect(panel).toBeInViewport();
  await panel.getByRole('button', { name: 'Close profile', exact: true }).click();
  await expect(thread.getByRole('textbox', { name: 'Message', exact: true })).toBeInViewport();
});
