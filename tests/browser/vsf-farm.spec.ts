import { expect, test, VSF, type Locator, type Page } from './server';

// The fixture bundle (tests/vsf_fixture_bundle.py): only INV-09 reports, its strings PV07-PV12 are
// soiled to 80 % of baseline, and the platform reports no plant AC power. The clock starts paused at 09:45 MYT.
test.use({ serverEnv: VSF });

/** The value a <dl> card shows beside its label. */
function reading(card: Locator, label: string) {
  return card.locator('dt').filter({ hasText: new RegExp(`^${label}$`) }).locator('xpath=following-sibling::dd[1]');
}

/** A table cell by its row header and column header. */
async function cell(table: Locator, row: string, column: string) {
  const headers = (await table.getByRole('columnheader').allTextContents()).map((text) => text.trim());
  const index = headers.indexOf(column);
  expect(index, `${column} is a column of the table`).toBeGreaterThan(0);
  return table.getByRole('row').filter({ has: table.page().getByRole('rowheader', { name: row, exact: true }) })
    .getByRole('cell').nth(index - 1);
}

const percent = async (locator: Locator) => Number((await locator.innerText()).replace(/[^\d.]/g, ''));

async function openFarm(page: Page) {
  await page.goto('/?view=farm');
  const plant = page.getByRole('article', { name: 'Plant status' });
  await expect(reading(plant, 'As of')).toContainText('09:45');
  return plant;
}

async function advance(page: Page, minutes: number) {
  const moved = await page.request.post('/api/vsf/admin/clock?demo_persona_id=alice', { data: { advance_minutes: minutes } });
  expect(moved.ok()).toBe(true);
}

test('INV-09 strings show soiled ratios', async ({ page }) => {
  const plant = await openFarm(page);
  await advance(page, 45);
  await expect(reading(plant, 'As of')).toContainText('10:30');
  await expect(reading(plant, 'Open incidents')).toHaveText('1');
  await expect(reading(plant, 'Energy today')).toHaveText(/^[\d,.]+ kWh$/);
  await expect(reading(plant, 'Revenue today')).toHaveText(/^RM [\d,.]+$/);

  const inverters = page.getByRole('table', { name: 'Inverters' });
  await expect(inverters.getByRole('rowheader')).toHaveCount(12);
  await inverters.getByRole('link', { name: 'INV-09', exact: true }).click();
  await expect(page).toHaveURL(/#asset=INV-09$/);

  const strings = page.getByRole('table', { name: 'Strings of INV-09' });
  await expect(strings.getByRole('rowheader')).toHaveCount(18);
  for (const pv of ['PV07', 'PV08', 'PV09', 'PV10', 'PV11', 'PV12']) {
    const ratio = await cell(strings, pv, 'Baseline ratio');
    await expect(ratio).toHaveText(/^\d+ %$/);
    expect(await percent(ratio), `${pv} baseline ratio`).toBeLessThan(85);
  }
  const healthy = await cell(strings, 'PV01', 'Baseline ratio');
  expect(await percent(healthy)).toBeGreaterThanOrEqual(98);
  expect(await percent(healthy)).toBeLessThanOrEqual(102);
  await expect(await cell(strings, 'PV07', 'Comparable')).toHaveText('Yes');

  // The map flies to the inverter: one link per string, with the soiled ones marked for attention.
  const map = page.getByRole('region', { name: 'Farm map' });
  await expect(map.getByRole('link', { name: /INV-09\.PV\d\d/ })).toHaveCount(18);
  await expect(map.getByRole('link', { name: /INV-09\.PV07 · low/ })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Electrical path' })).toContainText('INV-09');
});

test('unknown stays unknown', async ({ page }) => {
  const plant = await openFarm(page);
  // The platform reports plant AC and export power as null: unknown, never 0.
  await expect(reading(plant, 'AC power')).toHaveText('unknown');
  await expect(reading(plant, 'Export power')).toHaveText('unknown');
  // The fixture's meter is offline, so the platform derives grid_connection_state "disconnected". The
  // hero line hides its labels, so the value itself must say that it is the grid, not the event stream.
  await expect(reading(page.getByLabel('Plant at a glance'), 'Grid')).toHaveText('Grid disconnected');

  const inverters = page.getByRole('table', { name: 'Inverters' });
  await expect(await cell(inverters, 'INV-09', 'AC power')).toHaveText('110 kW');
  await expect(await cell(inverters, 'INV-01', 'AC power')).toHaveText('unknown');
  await expect(await cell(inverters, 'INV-01', 'State')).toHaveText('unknown');

  // An inverter without observed strings says so instead of showing zeros.
  await inverters.getByRole('link', { name: 'INV-01', exact: true }).click();
  const details = page.getByRole('region', { name: 'Asset details' });
  await expect(details.getByText(/No observed data is available for INV-01/)).toBeVisible();
  await expect(details.getByRole('table', { name: 'Strings of INV-01' })).toHaveCount(0);
});

test('telemetry ticks refresh the plant at most once per 5 s', async ({ page, vsf }) => {
  const plant = await openFarm(page);
  await expect(page.getByRole('status', { name: 'Platform events' })).toHaveText('Live');
  // Let the refreshes from the initial event replay settle.
  await page.waitForTimeout(5_500);
  const reads: number[] = [];
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === '/api/vsf/plants/plant-a/realtime') reads.push(Date.now());
  });
  // A fast clock: a telemetry.tick every half second of wall time.
  await vsf!.clock({ paused: false, speed: 600 });
  await page.waitForTimeout(4_000);
  const ticked = await vsf!.clock({ paused: true });
  expect(ticked.time > '2026-11-29T10:10', `the clock ran (${ticked.time})`).toBe(true);
  expect(reads.length).toBeLessThanOrEqual(1);
  // The trailing refresh still lands on a later state.
  await expect(reading(plant, 'As of')).not.toContainText('09:45');
});
