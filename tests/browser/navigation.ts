import type { Page } from '@playwright/test';

/** Use the same workspace navigation on desktop and in the mobile drawer. */
export async function navigate(page: Page, name: string) {
  const destination = page.getByRole('navigation', { name: 'Workspace' }).getByRole('button', { name, exact: true });
  const drawer = page.getByRole('button', { name: 'Open navigation', exact: true });
  // Only the mobile layout shows the drawer toggle; otherwise wait for permission-dependent destinations to render.
  if (!await destination.isVisible() && await drawer.isVisible()) await drawer.click();
  await destination.click();
}
