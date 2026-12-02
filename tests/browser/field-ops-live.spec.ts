import { createHash } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import type { FieldOpsRun } from '../../frontend/src/api';

const fixtureIds = ['F-017', 'F-041'] as const;
type VisionReceipt = Omit<FieldOpsRun, 'context'>;

function verifyCapturedRun(run: VisionReceipt, id: (typeof fixtureIds)[number]) {
  expect(run.status, run.problem ?? `Fixture ${id}`).toBe('completed');
  expect(run.fixture_id).toBe(id);
  expect(run.delta_count).toBeGreaterThan(1);
  expect(run.requests).toHaveLength(2);
  expect(run.requests[0]?.images).toEqual([]);
  expect(run.requests[1]?.input_path).toBe('mcp_tool_output');
  expect(run.tool_call_id).toBeTruthy();
  expect(run.requests[1]?.tool_call_id).toBe(run.tool_call_id);
  expect(run.requests[1]?.images.map(({ evidence_id, media_type }) => [evidence_id, media_type])).toEqual([
    [`${id}-RGB`, 'image/jpeg'], [`${id}-IR`, 'image/png'],
  ]);
  expect(run.usage.complete).toBeTruthy();
  expect(run.usage.total_tokens).toBe(run.usage.input_tokens + run.usage.output_tokens);
  if (id === 'F-017') {
    expect(run.observation).toMatch(/upper[ -]left|top[ -]left/i);
    expect(run.observation).toMatch(/tan|beige|brown/i);
  } else {
    expect(run.observation).toMatch(/lower[ -]right|bottom[ -]right|bottom row[\s\S]+(?:panels? 5|panels? 6|right)/i);
    expect(run.observation).toMatch(/three|\b3\b/i);
    expect(run.observation).toMatch(/white|light[ -]colored/i);
  }
}

test('archived live receipts match the authorized fixtures and visual observations', async ({ request }) => {
  const captured = JSON.parse(await readFile('docs/evidence/sol02/streamed-runs.json', 'utf8')) as { runs: VisionReceipt[] };
  expect(captured.runs.map(({ fixture_id }) => fixture_id)).toEqual(fixtureIds);
  for (const run of captured.runs) {
    verifyCapturedRun(run, run.fixture_id);
    for (const image of run.requests[1]?.images ?? []) {
      const response = await request.get(`/api/field-ops/frames/${image.evidence_id}`);
      expect(response.ok()).toBeTruthy();
      expect(response.headers()['content-type']).toBe(image.media_type);
      const pixels = await response.body();
      expect(pixels.length).toBe(image.byte_count);
      expect(createHash('sha256').update(pixels).digest('hex')).toBe(image.sha256);
    }
  }
  expect(captured.runs[0]?.observation).not.toBe(captured.runs[1]?.observation);
});

test('real CLI Proxy streams distinct observations from both selected RGB and IR pairs', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_VISION !== '1', 'Opt-in CLI Proxy proof');
  test.setTimeout(310_000);
  const out = process.env.SOLAR_VISION_EVIDENCE_DIR ?? '.scratch/sol02-live';
  await mkdir(out, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 920 });
  await page.goto('/');
  await page.getByRole('navigation', { name: 'Workspace' }).getByRole('button', { name: 'Field Ops', exact: true }).click();
  const region = page.getByRole('region', { name: 'Field Ops inspection' });
  const fixture = region.getByLabel('Inspection fixture');
  const observation = region.getByRole('article', { name: 'Field Ops observation' });
  const traces: FieldOpsRun[] = [];

  for (const id of fixtureIds) {
    await fixture.selectOption(id);
    for (const mode of ['RGB', 'IR']) {
      const image = region.getByRole('img', { name: `${mode} evidence` });
      await expect(image).toHaveAttribute('src', new RegExp(`${id}-${mode}`));
      await expect(image).toHaveJSProperty('naturalWidth', 480);
    }
    await region.getByRole('button', { name: 'Run inspection' }).click();
    await expect(observation.getByRole('status')).toHaveText(/Completed|Failed|Stopped|Timed out/, { timeout: 145_000 });
    const response = await page.request.get('/api/field-ops/runs/latest');
    expect(response.ok()).toBeTruthy();
    const run = await response.json() as FieldOpsRun;
    traces.push(run);
    await writeFile(`${out}/streamed-runs.json`, `${JSON.stringify({ version: 1, provider: 'local CLI Proxy', runs: traces }, null, 2)}\n`);
    await observation.getByText('Run evidence and usage').click();
    await region.screenshot({ path: `${out}/${id}.png` });

    verifyCapturedRun(run, id);
    await expect(observation.getByText(run.observation, { exact: true })).toBeVisible();
  }
  expect(traces[0]?.observation).not.toBe(traces[1]?.observation);
});
