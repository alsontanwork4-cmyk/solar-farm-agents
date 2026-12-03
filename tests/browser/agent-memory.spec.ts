import { expect, PLATFORM, test } from './server';
import { navigate } from './navigation';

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

test.describe('with the Platform scenario', () => {
  test.use({ serverEnv: PLATFORM });

  test('keeps an open profile current through scoped task and case activity', async ({ page, baseURL }) => {
    test.skip(process.env.SOLAR_LIVE_OPERATIONS === '1' || process.env.SOLAR_LIVE_PLATFORM === '1',
      'Requires the controlled Responses fixtures');
    const base = baseURL!;
    const messages = base + '/api/conversations/solar-operations/messages';
    const question = 'Hold the farm clock for this reply.';
    const replay = async () => (await (await page.request.get(base + '/api/farm/snapshot')).json()).replay;
    const act = async (action: string) => {
      const state = await replay();
      const response = await page.request.post(base + '/api/scenarios/' + state.scenario_id + '/' + action, {
        data: { run_id: state.run_id, version: state.version },
      });
      expect(response.ok(), await response.text()).toBeTruthy();
    };
    const send = async (client_message_id: string, text: string, fields = {}) => {
      const response = await page.request.post(messages, {
        data: { client_message_id, text, context_epoch: (await replay()).context_epoch, ...fields },
      });
      expect(response.status(), await response.text()).toBe(202);
      return response.json();
    };

    await page.goto(base);
    await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
    await act('start');
    await act('pause');
    const opener = page.getByRole('button', { name: 'Farm Manager profile' });
    await opener.click();
    const profile = page.getByRole('complementary', { name: 'Farm Manager profile' });
    await expect(profile.getByText('No active assignment in this view.')).toBeVisible();
    const receipt = await send('profile-open-live', question);
    await expect(profile.getByText(new RegExp('group chat · ready · ' + receipt.task_id))).toBeVisible();
    await act('resume');
    await expect(profile.getByText(new RegExp('group chat · running · ' + receipt.task_id))).toBeVisible();
    await profile.getByText('Stop and limits', { exact: true }).click();
    await expect(profile.getByText('12 turns · 24 tools · 300s')).toBeVisible();
    const release = await page.request.post(base + '/__test__/operations/release', { params: { question } });
    expect(release.ok()).toBeTruthy();
    await expect(profile.getByText('No active assignment in this view.')).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(opener).toBeFocused();

    await act('reset');
    const linked = await send('profile-case-live', 'Investigate this monitored block.', { intent: 'investigate', asset_id: 'B03' });
    const detail = async () => (await (await page.request.get(base + '/api/cases/' + linked.case_id)).json());
    const initial = await detail();
    await page.goto(base + '/#asset=B03&case=' + linked.case_id);
    await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
    const timeline = page.getByRole('region', { name: 'Case timeline' });
    await expect(timeline.getByText('Solar Demo Farm › Southwest block · B03', { exact: true })).toBeVisible();
    await navigate(page, 'Conversation');
    await opener.click();
    await profile.getByText('Case checkpoint', { exact: true }).click();
    await expect(profile.getByText(new RegExp('B03 · triage · revision ' + initial.revision))).toBeVisible();
    await act('start');
    await expect.poll(async () => (await detail()).revision).toBeGreaterThan(initial.revision);
    await expect(profile.getByText(/B03 · (investigating|decision ready) · revision/)).toBeVisible();
    await expect(profile.getByRole('button', { name: 'Close profile' })).toBeVisible();
  });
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
