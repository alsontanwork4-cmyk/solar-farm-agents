import type { Page } from '@playwright/test';

/** Use the same workspace navigation on desktop and in the mobile drawer. */
export async function navigate(page: Page, name: string) {
  const destination = page.getByRole('navigation', { name: 'Workspace' }).getByRole('button', { name, exact: true });
  if (!await destination.isVisible()) await page.getByRole('button', { name: 'Open navigation', exact: true }).click();
  await destination.click();
}
