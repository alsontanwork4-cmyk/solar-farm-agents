import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';

const asset = 'B02-I03-M04-S01';
const fixture = 'backend/media/inspection_catalog/img_07586dca95151ed8.jpg';

test('a mapped import previews and analyzes the selected image, then disappears on disable', async ({ page }) => {
  const original = await readFile(fixture);
  const digest = createHash('sha256').update(original).digest('hex');
  await page.goto(`/#asset=${asset}`);
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  const registry = page.getByRole('region', { name: 'Connectors' });
  await registry.getByRole('button', { name: '+ Add connector' }).click();
  await registry.getByLabel('Connector type').selectOption('inspection_media');
  await registry.getByLabel('Connector name').fill('Inspection sample');
  await registry.getByLabel('String asset ID').fill(asset);
  await registry.getByLabel('Capture civil time').fill('2026-11-23T13:14:15+08:00');
  await registry.getByLabel('View role').selectOption('ir_detail');
  await registry.getByLabel('Target modules').fill(`${asset}-P01`);
  await registry.getByLabel('Target ROI').fill('5, 5, 40, 40');
  await registry.getByRole('button', { name: 'Save disabled' }).click();
  const card = registry.getByRole('article', { name: 'Inspection sample' });
  await card.getByRole('button', { name: 'Test', exact: true }).click();
  const file = card.getByLabel('JPEG frame 1');
  await file.setInputFiles({ name: 'frame.jpg', mimeType: 'image/jpeg', buffer: Buffer.from('not an image') });
  await card.getByRole('button', { name: 'Test media' }).click();
  await expect(card.getByText(/Select a JPEG image/)).toBeVisible();
  await file.setInputFiles(fixture);
  await card.getByRole('button', { name: 'Test media' }).click();

  const image = card.getByRole('img', { name: 'Colorized IR detail' });
  await expect(image).toBeVisible();
  const preview = await page.request.get((await image.getAttribute('src'))!);
  expect(createHash('sha256').update(await preview.body()).digest('hex')).toBe(digest);

  await card.getByRole('button', { name: 'Agent access' }).click();
  await card.getByRole('checkbox', { name: asset, exact: true }).check();
  await card.getByRole('checkbox', { name: 'Field Ops Manager · Operator Alice' }).check();
  await card.getByRole('button', { name: 'Enable connector' }).click();
  await expect(card.getByText('Enabled', { exact: true })).toBeVisible();
  const gallery = page.getByRole('region', { name: 'Imported inspection snapshots' });
  await expect(gallery.getByText(/2026-11-23T13:14:15\+08:00/)).toBeVisible();
  const available = await page.request.get((await gallery.getByRole('img').getAttribute('src'))!);
  expect(createHash('sha256').update(await available.body()).digest('hex')).toBe(digest);

  await page.getByRole('button', { name: 'Field Ops Manager DM', exact: true }).click();
  const conversation = page.getByRole('region', { name: 'Field Ops Manager DM', exact: true });
  await conversation.getByText('Select inspection frames', { exact: true }).click();
  await conversation.getByRole('checkbox', { name: /Colorized IR detail/ }).check();
  await conversation.getByRole('textbox', { name: 'Message', exact: true }).fill('Describe the selected inspection snapshot.');
  await conversation.getByRole('button', { name: 'Send', exact: true }).click();
  const turn = conversation.getByRole('article').filter({ hasText: 'Describe the selected inspection snapshot.' });
  await expect(turn.getByText(/A visible contrasting band/)).toBeVisible();
  await turn.getByText('1 tool call').click();
  await expect(turn.getByRole('img', { name: 'Colorized IR detail' })).toBeVisible();

  await conversation.getByText('Select inspection frames', { exact: true }).click();
  await conversation.getByRole('checkbox', { name: /Colorized IR detail/ }).check();
  await conversation.getByRole('textbox', { name: 'Message', exact: true }).fill('A second observation.');
  await card.getByRole('button', { name: 'Agent access' }).click();
  await card.getByRole('checkbox', { name: 'Field Ops Manager · Operator Alice' }).uncheck();
  await card.getByRole('button', { name: 'Save access' }).click();
  await expect(conversation.getByText('The inspection selection is no longer current.')).toBeVisible();
  await expect(conversation.getByRole('button', { name: 'Send', exact: true })).toBeDisabled();
  await expect(card.getByText('None selected', { exact: true })).toBeVisible();
  await card.getByText(/Last test · Passed/).click();
  await expect(card.getByRole('img')).toHaveCount(0);
  await expect(gallery).toHaveCount(0);
  await expect(turn).toHaveCount(0);
  await card.getByRole('button', { name: 'Disable', exact: true }).click();
  await expect(card.getByRole('img')).toHaveCount(0);
  await expect(gallery).toHaveCount(0);
  await expect(turn).toHaveCount(0);
  expect((await page.request.get(available.url())).status()).toBe(404);
});
