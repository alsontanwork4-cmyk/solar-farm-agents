import { expect, test, MANAGER } from './server';

test.use({ serverEnv: { ...MANAGER, SOLAR_E2E_SENSOR_COMMS: '1' } });
let url: string;
test.beforeEach(({ baseURL }) => { url = baseURL!; });

test.skip(process.env.SOLAR_TEST_SENSOR_COMMS !== '1', 'Requires the sensor and communications perturbation fixture');

test('shows the instrument work, measurement verdict and separate inverter coverage gap', async ({ page }) => {
  test.setTimeout(90_000);
  await page.goto(url + '/?view=farm');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  const queue = page.getByRole('region', { name: 'Case queue' });
  const timeline = page.getByRole('region', { name: 'Case timeline' });
  const map = page.getByRole('region', { name: 'Farm map' });
  await queue.getByRole('link', { name: /Irradiance reference.*WX-01/ }).click();
  await expect(map.getByRole('link', { name: /WX-01/ })).toHaveAttribute('aria-current', 'location');
  await expect(timeline.getByText(/POA East irradiance disagrees/).first()).toBeVisible();
  const check = timeline.getByRole('region', { name: 'Sensor check job' });
  await expect(check).toContainText('$80 charged', { timeout: 40_000 });
  await expect(check).toContainText('12/12 qualified independent minutes');

  const service = timeline.getByRole('region', { name: 'Sensor recalibration job' });
  await expect(service).toContainText('$120 charged', { timeout: 40_000 });
  await expect(service).toContainText('WX-01:poa_east');
  const verification = page.getByRole('region', { name: 'Reference verification' });
  await expect(verification).toContainText('Channel agreement confirmed', { timeout: 35_000 });
  await expect(verification).toContainText('Generated energy and grid export are unchanged');
  await expect(verification.getByText('Restored fraction')).toHaveCount(0);
  const stream = await fetch(`${url}/api/events?after=0`);
  expect(stream.ok).toBe(true);
  const reader = stream.body!.getReader();
  const decoder = new TextDecoder();
  let events = '';
  try {
    while (!events.includes(': caught up')) {
      const chunk = await reader.read();
      if (chunk.done) break;
      events += decoder.decode(chunk.value, { stream: true });
    }
  } finally {
    await reader.cancel();
  }
  expect(events.match(/^event: case\.verification_window_ready$/gm)).toHaveLength(1);

  await queue.getByRole('link', { name: /Telemetry.*B02-I03/ }).click({ timeout: 40_000 });
  await expect(timeline).toContainText('Measured grid export');
  await expect(timeline).toContainText('31 of 32 aligned inverters');
  await expect(timeline.getByText(/inverter.*stale/i).first()).toBeVisible();
  await expect(queue).toContainText('31/32');
});
