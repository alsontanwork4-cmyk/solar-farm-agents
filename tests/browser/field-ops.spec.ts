import { expect, test } from '@playwright/test';

test('select the two visible Field Ops fixtures and respect demo persona scope', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('navigation', { name: 'Workspace' }).getByRole('button', { name: 'Field Ops', exact: true }).click();
  const proof = page.getByRole('region', { name: 'Field Ops inspection' });
  const fixture = proof.getByLabel('Inspection fixture');
  await fixture.selectOption('F-017');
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
  await expect(page.getByRole('heading', { name: 'Inspections', exact: true })).toBeVisible();
});
