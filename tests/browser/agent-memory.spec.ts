import { expect, test, VSF } from './server';

test.use({ serverEnv: VSF });

test('opens the authored profile and records a private correction from chat', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Farm Manager DM', exact: true }).click();
  const thread = page.getByRole('region', { name: 'Farm Manager DM' });
  const opener = thread.getByRole('button', { name: 'Farm Manager profile' });
  await opener.click();
  const profile = page.getByRole('complementary', { name: 'Farm Manager profile' });
  await profile.getByRole('button', { name: 'SOUL.md', exact: true }).click();
  await expect(profile.getByRole('textbox', { name: 'SOUL.md', exact: true })).toHaveValue(/You coordinate the investigation/);
  await page.keyboard.press('Escape');
  await expect(opener).toBeFocused();

  await thread.getByText('Options', { exact: true }).click();
  await thread.getByRole('button', { name: 'Private preference', exact: true }).click();
  await thread.getByRole('textbox', { name: 'Preference ID' }).fill('units');
  await thread.getByRole('textbox', { name: 'Preference', exact: true }).fill('Show energy in kWh.');
  await thread.getByRole('button', { name: 'Record correction' }).click();
  await expect(thread.getByText('Memory correction for units. Revision 1 recorded.')).toBeVisible();
  await opener.click();
  await profile.getByRole('button', { name: 'MEMORY.md', exact: true }).click();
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
  await profile.getByRole('button', { name: 'MEMORY.md', exact: true }).click();
  await expect(profile.getByText('No private preferences recorded.')).toBeVisible();
  await expect(profile.getByText('Show energy in MWh.')).toHaveCount(0);
});

test('keeps an open profile current through scoped task activity', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1', 'Requires the controlled Responses fixtures');
  const question = 'Hold this reply while the profile is open.';
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  const opener = page.getByRole('button', { name: 'Farm Manager profile' });
  await opener.click();
  const profile = page.getByRole('complementary', { name: 'Farm Manager profile' });
  await expect(profile.getByText('No active assignment in this view.')).toBeVisible();
  const { context_epoch } = await (await page.request.get('/api/bootstrap')).json();
  const sent = await page.request.post('/api/conversations/solar-operations/messages', {
    data: { client_message_id: 'profile-open-live', text: question, context_epoch },
  });
  expect(sent.status(), await sent.text()).toBe(202);
  const receipt = await sent.json();
  await expect(profile.getByText(new RegExp('group chat · running · ' + receipt.task_id))).toBeVisible();
  await profile.getByText('Stop and limits', { exact: true }).click();
  await expect(profile.getByText('12 turns · 24 tools · 300s')).toBeVisible();
  const release = await page.request.post('/__test__/operations/release', { params: { question } });
  expect(release.ok()).toBeTruthy();
  await expect(profile.getByText('No active assignment in this view.')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(opener).toBeFocused();
});

test('typing into a new preference is not moved to another field by the delayed focus', async ({ page }) => {
  // Slow machines run animation frames late; delay them so the form's focus move lands mid-typing.
  await page.addInitScript(() => {
    window.requestAnimationFrame = (callback) => window.setTimeout(() => callback(performance.now()), 400);
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Farm Manager DM', exact: true }).click();
  const thread = page.getByRole('region', { name: 'Farm Manager DM' });
  await thread.getByText('Options', { exact: true }).click();
  await thread.getByRole('button', { name: 'Private preference', exact: true }).click();
  const id = thread.getByRole('textbox', { name: 'Preference ID' });
  await id.click();
  await page.keyboard.type('un');
  await page.waitForTimeout(600);
  await page.keyboard.type('its');
  await expect(id).toHaveValue('units');
  await expect(thread.getByRole('textbox', { name: 'Preference', exact: true })).toHaveValue('');
});
