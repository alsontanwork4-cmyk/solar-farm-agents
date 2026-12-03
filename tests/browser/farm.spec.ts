import { expect, test } from './server';
import { navigate } from './navigation';

test('inspect a physical module and follow its electrical parents', async ({ page }) => {
  await page.goto('/?view=farm');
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
  await expect(detail.getByText(/^\d+(\.\d+)? A$/)).toBeVisible();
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

test('run the healthy day, pause, reconnect without a browser and reset', async ({ page, context }) => {
  await page.goto('/?view=farm');
  const replay = page.getByRole('region', { name: 'Healthy day replay' });
  const state = replay.getByRole('status', { name: 'Replay state' });
  const time = replay.getByLabel('Local solar time', { exact: true });
  await expect(state).toHaveText('Ready');
  await expect(time).toHaveText('08:30');
  await expect(replay.getByText('09:43 MYT')).toBeVisible();
  await replay.getByRole('button', { name: 'Start', exact: true }).click();
  await expect(state).toHaveText('Running');
  const production = replay.getByRole('img', { name: 'Production and grid export over local solar time' });
  const weather = replay.getByRole('img', { name: 'Irradiance over local solar time' });
  await expect(production.locator('path[data-series="grid_export"]')).toHaveAttribute('d', /M[^L]+L/);
  await expect(weather.locator('path[data-series="poa_west"]')).toHaveAttribute('d', /M[^L]+L/);

  await replay.getByRole('button', { name: 'Pause', exact: true }).click();
  await expect(state).toHaveText('Paused');
  const pausedTime = await time.innerText();
  const pausedClock = await (await context.request.get('/api/farm/snapshot')).json();
  await expect(time).toHaveText(pausedClock.replay.solar_time);
  await page.reload();
  await expect(state).toHaveText('Paused');
  await expect(time).toHaveText(pausedTime);
  await replay.getByRole('button', { name: 'Resume', exact: true }).click();
  await expect(state).toHaveText('Running');

  const whenClosed = (await (await context.request.get('/api/farm/snapshot')).json()).replay;
  await page.close();
  await expect.poll(async () => {
    const response = await context.request.get('/api/farm/snapshot');
    return (await response.json()).replay.tick;
  }).toBeGreaterThanOrEqual(whenClosed.tick + 2);

  const reopened = await context.newPage();
  await reopened.goto('/?view=farm');
  const controls = reopened.getByRole('region', { name: 'Healthy day replay' });
  await expect(controls.getByRole('status', { name: 'Replay state' })).toHaveText('Running');
  const westTrace = controls.getByRole('img', { name: 'Irradiance over local solar time' })
    .locator('path[data-series="poa_west"]');
  await expect(westTrace).toHaveAttribute('d', /M[^M]+M/, { timeout: 12_000 });
  await controls.getByRole('button', { name: 'Reset', exact: true }).click();
  await expect(controls.getByRole('status', { name: 'Replay state' })).toHaveText('Ready');
  await expect(controls.getByLabel('Local solar time', { exact: true })).toHaveText('08:30');
  const reset = (await (await context.request.get('/api/farm/snapshot')).json()).replay;
  expect(reset.run_id).not.toBe(whenClosed.run_id);
  expect(reset.context_epoch).toBe(whenClosed.context_epoch + 1);
});

test('reset the replay during a standalone Field Ops stream and stop only that inspection', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_VISION === '1', 'Stop uses a controlled provider stream');
  await page.goto('/#asset=B02-I03-M04-S01-P01');
  const controls = page.getByRole('region', { name: 'Healthy day replay' });
  const state = controls.getByRole('status', { name: 'Replay state' });
  const time = controls.getByLabel('Local solar time', { exact: true });
  await expect(state).toHaveText('Ready');
  const initial = (await (await page.request.get('/api/farm/snapshot')).json()).replay;
  await controls.getByRole('button', { name: 'Start', exact: true }).click();
  await expect(state).toHaveText('Running');

  await page.getByRole('button', { name: 'Field Ops', exact: true }).click();
  const proof = page.getByRole('region', { name: 'Field Ops inspection' });
  const observation = proof.getByRole('article', { name: 'Field Ops observation' });
  const fixture = proof.getByLabel('Inspection fixture');
  await expect(proof.getByText('Standalone fixture proof · Read only')).toBeVisible();
  await fixture.selectOption('F-041');
  await proof.getByRole('button', { name: 'Run inspection' }).click();
  await expect(observation.getByRole('status')).toHaveText('Inspecting');
  await expect(observation.getByText('A visible patch')).toBeVisible();
  await expect(fixture).toBeDisabled();
  await navigate(page, 'Farm workspace');
  await expect(time).not.toHaveText(initial.solar_time);
  const inspection = await (await page.request.get('/api/field-ops/runs/latest')).json();

  await controls.getByRole('button', { name: 'Reset', exact: true }).click();
  await expect(state).toHaveText('Ready');
  await expect(time).toHaveText(initial.solar_time);
  await navigate(page, 'Field Ops');
  await expect(observation.getByRole('status')).toHaveText('Inspecting');
  await expect(observation.getByText('A visible patch')).toBeVisible();
  await proof.getByRole('button', { name: 'Stop', exact: true }).click();
  await expect(observation.getByRole('status')).toHaveText('Stopped');
  await expect(observation.getByText('A visible patch')).toBeVisible();

  await page.reload();
  await navigate(page, 'Farm workspace');
  await expect(state).toHaveText('Ready');
  await navigate(page, 'Field Ops');
  await expect(fixture).toBeEnabled();
  await expect(fixture).toHaveValue('F-041');
  await expect(observation.getByRole('status')).toHaveText('Stopped');
  await expect(observation.getByText('A visible patch')).toBeVisible();
  await navigate(page, 'Farm workspace');
  await expect(page.getByRole('region', { name: 'Asset details' }).getByRole('heading', { name: 'Module 01', exact: true })).toBeVisible();
  const timeline = page.getByRole('region', { name: 'Case timeline' });
  await expect(timeline.getByText('Field Ops fixture proof', { exact: true })).toHaveCount(1);
  await expect(timeline.getByText('Replay ready').last()).toBeVisible();
  const stopped = await (await page.request.get('/api/field-ops/runs/latest')).json();
  expect(stopped).toMatchObject({ id: inspection.id, context: 'standalone_fixture', status: 'stopped' });
  const reset = (await (await page.request.get('/api/farm/snapshot')).json()).replay;
  expect(reset.run_id).not.toBe(initial.run_id);
  expect(reset.context_epoch).toBe(initial.context_epoch + 1);
});

test('skip stops at an observable event and reconnect restores the skipped range', async ({ page, context }) => {
  await page.goto('/?view=farm');
  const farm = page.getByRole('region', { name: 'Healthy day replay' });
  const mode = farm.getByRole('combobox', { name: 'Clock mode' });
  await expect(mode).toHaveValue('adaptive');
  await mode.selectOption('interactive');
  await expect(mode).toHaveValue('interactive');
  const skip = farm.getByRole('button', { name: 'Skip to next event' });
  await expect(skip).toBeDisabled();
  await farm.getByRole('button', { name: 'Start', exact: true }).click();
  await skip.click();
  const range = farm.getByRole('status', { name: 'Last skipped farm time' });
  await expect(range).toContainText('New detector case');
  await expect(range).toContainText('2026-12-02');
  const read = async () => (await (await context.request.get('/api/farm/snapshot')).json()).replay;
  const first = await read();
  expect(first.last_skip.reasons).toEqual(['detector_case']);

  const accepted = page.waitForResponse((response) => response.url().includes('/skip') && response.ok());
  await skip.click();
  await accepted;
  await context.setOffline(true);
  try {
    await expect(skip).toBeDisabled();
    // Skipping to sunrise simulates the rest of the day: about 3 s alone and up to 7 s across parallel workers.
    await expect.poll(async () => (await read()).last_skip.reasons, { timeout: 20_000 }).toEqual(['sunrise']);
  } finally {
    await context.setOffline(false);
  }
  await expect(range).toContainText('Sunrise');
  await expect(range).toContainText('2026-12-03');
  await expect(mode).toHaveValue('interactive');
  expect((await read()).run_id).toBe(first.run_id);
  await farm.getByRole('button', { name: 'Pause', exact: true }).click();
  await expect(skip).toBeDisabled();
  await page.reload();
  await expect(farm.getByRole('status', { name: 'Replay state' })).toHaveText('Paused');
  await expect(range).toContainText('Sunrise');
  const skips = page.getByRole('region', { name: 'Case timeline' }).getByRole('listitem').filter({ hasText: 'Farm time skipped' });
  await expect(skips).toHaveCount(2);
  await expect(skips.first()).toContainText('New detector case');
  await expect(skips.last()).toContainText('Sunrise');
  // Return the shared browser fixture to a runnable epoch for the next workflow.
  await farm.getByRole('button', { name: 'Reset', exact: true }).click();
  await expect(farm.getByRole('status', { name: 'Replay state' })).toHaveText('Ready');
});
