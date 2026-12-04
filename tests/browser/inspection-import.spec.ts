import { createHash } from 'node:crypto';
import { expect, test, VSF, type Page } from './server';
import { navigate } from './navigation';

test.use({ serverEnv: VSF });

/** A soiled string of the pinned platform fixture; inspection frames are imported per string. */
const asset = 'INV-09.PV07';

/** A 320x240 JPEG drawn by the browser, so the test needs no checked-in photo. */
async function jpeg(page: Page) {
  const bytes = await page.evaluate(async () => {
    const canvas = new OffscreenCanvas(320, 240);
    const context = canvas.getContext('2d')!;
    context.fillStyle = '#204060';
    context.fillRect(0, 0, 320, 240);
    context.fillStyle = '#f0c040';
    context.fillRect(40, 40, 120, 60);
    const blob = await canvas.convertToBlob({ type: 'image/jpeg', quality: 0.9 });
    return [...new Uint8Array(await blob.arrayBuffer())];
  });
  return Buffer.from(bytes);
}

async function addInspectionMedia(page: Page) {
  const registry = page.getByRole('region', { name: 'Connectors' });
  await navigate(page, 'Connectors');
  await registry.getByRole('button', { name: 'Connect Inspection media', exact: true }).click();
  return registry;
}

test('a mapped import previews and analyzes the selected image, then disappears on disable', async ({ page }) => {
  await page.goto(`/?view=chat#asset=${asset}`);
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  const original = await jpeg(page);
  const digest = createHash('sha256').update(original).digest('hex');
  const registry = await addInspectionMedia(page);
  await registry.getByLabel('Connector name').fill('Inspection sample');
  await registry.getByLabel('String asset ID').fill(asset);
  await registry.getByLabel('Capture civil time').fill('2026-11-23T13:14:15+08:00');
  await registry.getByLabel('View role').selectOption('ir_detail');
  await registry.getByLabel('Target modules').fill(`${asset}.M01`);
  await registry.getByLabel('Target ROI').fill('5, 5, 40, 40');
  await registry.getByRole('button', { name: 'Save disabled' }).click();
  const card = registry.getByRole('article', { name: 'Inspection sample' });
  await card.getByRole('button', { name: 'Test', exact: true }).click();
  const file = card.getByLabel('JPEG frame 1');
  await file.setInputFiles({ name: 'frame.jpg', mimeType: 'image/jpeg', buffer: Buffer.from('not an image') });
  await card.getByRole('button', { name: 'Test media' }).click();
  await expect(card.getByText(/Select a JPEG image/)).toBeVisible();
  await file.setInputFiles({ name: 'frame.jpg', mimeType: 'image/jpeg', buffer: original });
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
  await navigate(page, 'Field Ops');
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
  await navigate(page, 'Connectors');
  await card.getByRole('button', { name: 'Agent access' }).click();
  await card.getByRole('checkbox', { name: 'Field Ops Manager · Operator Alice' }).uncheck();
  await card.getByRole('button', { name: 'Save access' }).click();
  await navigate(page, 'Field Ops Manager DM');
  await expect(conversation.getByText('The inspection selection is no longer current.')).toBeVisible();
  await expect(conversation.getByRole('button', { name: 'Send', exact: true })).toBeDisabled();
  await navigate(page, 'Connectors');
  await expect(card.getByText('None selected', { exact: true })).toBeVisible();
  await card.getByText(/Last test · Passed/).click();
  await expect(card.getByRole('img')).toHaveCount(0);
  await navigate(page, 'Field Ops');
  await expect(gallery).toHaveCount(0);
  await navigate(page, 'Field Ops Manager DM');
  await expect(turn).toHaveCount(0);
  await navigate(page, 'Connectors');
  await card.getByRole('button', { name: 'Disable', exact: true }).click();
  await expect(card.getByRole('img')).toHaveCount(0);
  await expect(gallery).toHaveCount(0);
  await expect(turn).toHaveCount(0);
  expect((await page.request.get(available.url())).status()).toBe(404);
  await navigate(page, 'Field Ops Manager DM');
  await expect(turn).toHaveCount(0);
});

test('video setup previews only the selected source offsets and retains the original', async ({ page }) => {
  const video = Buffer.concat([
    Buffer.from('YUV4MPEG2 W16 H16 F4:1 Ip A1:1 C420jpeg XYSCSS=420JPEG\n'),
    ...[16, 90, 235].flatMap((level) => [Buffer.from('FRAME\n'), Buffer.alloc(256, level), Buffer.alloc(128, 128)]),
  ]);
  await page.goto(`/?view=chat#asset=${asset}`);
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  const registry = await addInspectionMedia(page);
  await registry.getByLabel('Connector name').fill('Three-frame video');
  await registry.getByLabel('Media format').selectOption('y4m');
  await registry.getByLabel('String asset ID').fill(asset);
  await registry.getByRole('button', { name: 'Add offset' }).click();
  const first = registry.getByRole('group', { name: 'Selected offset 1' });
  const second = registry.getByRole('group', { name: 'Selected offset 2' });
  await first.getByLabel('Source offset').fill('500');
  await second.getByLabel('Source offset').fill('0');
  for (const fieldset of [first, second]) {
    await fieldset.getByLabel('Target modules').fill(`${asset}.M01`);
    await fieldset.getByLabel('Target ROI').fill('0, 0, 16, 16');
  }
  await registry.getByRole('button', { name: 'Save disabled' }).click();
  const card = registry.getByRole('article', { name: 'Three-frame video' });
  await card.getByRole('button', { name: 'Test', exact: true }).click();
  await card.getByLabel('Y4M video').setInputFiles({ name: 'clip.y4m', mimeType: 'application/octet-stream', buffer: video });
  await card.getByRole('button', { name: 'Test media' }).click();
  const firstFrame = card.getByRole('link', { name: 'Open RGB wide · +500 ms in source' });
  const secondFrame = card.getByRole('link', { name: 'Open RGB wide · +0 ms in source' });
  await expect(firstFrame).toBeVisible();
  await expect(secondFrame).toBeVisible();
  await expect(card.getByRole('img')).toHaveCount(2);
  const pixels = await page.evaluate(async (urls) => {
    return Promise.all(urls.map(async (url) => {
      const image = await createImageBitmap(await (await fetch(url!)).blob());
      const canvas = document.createElement('canvas');
      canvas.width = image.width;
      canvas.height = image.height;
      const context = canvas.getContext('2d')!;
      context.drawImage(image, 0, 0);
      return [...context.getImageData(8, 8, 1, 1).data];
    }));
  }, [await firstFrame.getAttribute('href'), await secondFrame.getAttribute('href')]);
  expect(pixels).toEqual([[255, 255, 255, 255], [0, 0, 0, 255]]);

  await card.getByRole('button', { name: 'Agent access' }).click();
  await card.getByRole('checkbox', { name: asset, exact: true }).check();
  await card.getByRole('checkbox', { name: 'Field Ops Manager · Operator Alice' }).check();
  await card.getByRole('button', { name: 'Enable connector' }).click();
  const gallery = page.getByRole('region', { name: 'Imported inspection snapshots' });
  const original = gallery.getByRole('link', { name: 'Download source Y4M' });
  await navigate(page, 'Field Ops');
  await expect(original).toBeVisible();
  await expect(gallery.getByRole('img')).toHaveCount(2);
  const source = await page.request.get((await original.getAttribute('href'))!);
  expect(await source.body()).toEqual(video);
});
