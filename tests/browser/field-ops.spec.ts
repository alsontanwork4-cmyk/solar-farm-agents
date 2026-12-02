import { expect, test } from '@playwright/test';

test('select the two visible Field Ops fixtures and respect demo persona scope', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Field Ops' }).click();
  const proof = page.getByRole('region', { name: 'Field Ops inspection' });
  const fixture = proof.getByLabel('Inspection fixture');
  await expect(fixture).toHaveValue('F-017');
  const rgb = proof.getByRole('img', { name: 'RGB evidence' });
  const ir = proof.getByRole('img', { name: 'IR evidence' });
  await expect(rgb).toHaveJSProperty('naturalWidth', 480);
  await expect(ir).toHaveJSProperty('naturalWidth', 480);
  await expect(rgb).toHaveAttribute('src', /F-017-RGB/);
  await fixture.selectOption('F-041');
  await expect(rgb).toHaveAttribute('src', /F-041-RGB/);
  await expect(ir).toHaveAttribute('src', /F-041-IR/);
  await expect(proof.getByRole('button', { name: 'Run inspection' })).toBeEnabled();

  await page.getByLabel('Demo persona').selectOption('bob');
  await expect(proof).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Farm inspector' })).toBeVisible();
});

test('stop a running inspection after its attributed observation has streamed', async ({ page }) => {
  test.skip(process.env.SOLAR_LIVE_VISION === '1', 'Stop uses a controlled provider stream');
  await page.goto('/');
  await page.getByRole('button', { name: 'Field Ops' }).click();
  const proof = page.getByRole('region', { name: 'Field Ops inspection' });
  const observation = proof.getByRole('article', { name: 'Field Ops observation' });
  await proof.getByRole('button', { name: 'Run inspection' }).click();
  await expect(observation.getByRole('status')).toHaveText('Inspecting');
  await expect(observation.getByText('A visible patch')).toBeVisible();
  await expect(proof.getByLabel('Inspection fixture')).toBeDisabled();
  await proof.getByRole('button', { name: 'Stop', exact: true }).click();
  await expect(observation.getByRole('status')).toHaveText('Stopped');
  await expect(observation.getByText('A visible patch')).toBeVisible();
  await page.reload();
  await expect(observation.getByRole('status')).toHaveText('Stopped');
  await expect(observation.getByText('A visible patch')).toBeVisible();
  await expect(proof.getByLabel('Inspection fixture')).toBeEnabled();
});
