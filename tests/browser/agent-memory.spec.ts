import { expect, test } from '@playwright/test';

test('opens the authored profile and records a private correction from chat', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Farm Manager DM', exact: true }).click();
  const thread = page.getByRole('region', { name: 'Farm Manager DM' });
  const opener = thread.getByRole('button', { name: 'Farm Manager profile' });
  await opener.click();
  const profile = page.getByRole('dialog', { name: 'Farm Manager profile' });
  await expect(profile.getByText('Authored soul')).toBeVisible();
  await profile.getByText('Authored soul').click();
  await expect(profile.getByText(/You coordinate the investigation/)).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(opener).toBeFocused();

  await thread.getByRole('button', { name: 'Private preference', exact: true }).click();
  await thread.getByRole('textbox', { name: 'Preference ID' }).fill('units');
  await thread.getByRole('textbox', { name: 'Preference', exact: true }).fill('Show energy in kWh.');
  await thread.getByRole('button', { name: 'Record correction' }).click();
  await expect(thread.getByText('Memory correction for units. Revision 1 recorded.')).toBeVisible();
  await opener.click();
  await expect(profile.getByText('Show energy in kWh.')).toBeVisible();
  await profile.getByRole('button', { name: 'Correct units in chat' }).click();
  await expect(thread.getByText('Private preference · units · revision 1')).toBeVisible();
  await thread.getByRole('textbox', { name: 'Preference', exact: true }).fill('Show energy in MWh.');
  await thread.getByRole('button', { name: 'Record correction' }).click();
  await expect(thread.getByText('Memory correction for units. Revision 2 recorded.')).toBeVisible();
  const corrected = thread.getByRole('article').filter({ hasText: 'Revision 2 recorded.' });
  await corrected.getByText('Correction audit', { exact: true }).click();
  await expect(corrected.getByText('Show energy in kWh.', { exact: true })).toBeVisible();
  await expect(corrected.getByText('Show energy in MWh.', { exact: true })).toBeVisible();

  await page.goto('/?persona=bob');
  await page.getByRole('button', { name: 'Farm Manager DM', exact: true }).click();
  await opener.click();
  await expect(profile.getByText('No private preferences recorded.')).toBeVisible();
  await expect(profile.getByText('Show energy in MWh.')).toHaveCount(0);
});
