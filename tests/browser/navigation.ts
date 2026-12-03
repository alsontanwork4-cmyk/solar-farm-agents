import { expect, type Page } from '@playwright/test';

/** Use the same workspace navigation on desktop and in the mobile drawer. */
export async function navigate(page: Page, name: string) {
  const destination = page.getByRole('navigation', { name: 'Workspace' }).getByRole('button', { name, exact: true });
  const opener = page.getByRole('button', { name: 'Open navigation', exact: true });
  // A destination can appear a few milliseconds after the action that grants it, so wait for
  // either the desktop entry or the mobile drawer before deciding which one to use.
  await expect(destination.or(opener).first()).toBeVisible();
  if (!await destination.isVisible()) await opener.click();
  await destination.click();
}
