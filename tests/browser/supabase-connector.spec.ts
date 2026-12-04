import { expect, test, VSF } from './server';
import { navigate } from './navigation';

test.use({ serverEnv: VSF });

test('Alice connects Supabase like an app: sign in, pick a project, choose agents', async ({ page }) => {
  await page.goto('/');
  await navigate(page, 'Connectors');
  const registry = page.getByRole('region', { name: 'Connectors' });
  await expect(registry.getByRole('listitem').filter({ hasText: 'Supabase' }).locator('svg path')).toHaveCount(1);

  // No form first: Connect opens Supabase's sign-in in its own window.
  const popup = page.waitForEvent('popup');
  await registry.getByRole('button', { name: 'Connect Supabase' }).click();
  const signIn = await popup;
  const dialog = page.getByRole('dialog', { name: 'Connect Supabase' });
  await expect(dialog.getByText('Sign in to Supabase and allow access.')).toBeVisible();
  // The window signs in at the authorization server, hands the result back and closes itself.
  await signIn.waitForEvent('close');

  await expect(dialog.getByText('Choose the project agents can read.')).toBeVisible();
  const projects = dialog.getByRole('list', { name: 'Your Supabase projects' });
  await expect(projects.getByRole('button')).toHaveCount(2);
  await expect(projects.getByRole('button', { name: /Staging/ })).toContainText('inactive');
  await projects.getByRole('button', { name: /Plant database/ }).click();

  await expect(dialog.getByText('Choose who can query Plant database.')).toBeVisible();
  await expect(dialog.getByLabel('Platform Engineer')).toBeChecked();
  await dialog.getByLabel('Farm Manager').check();
  await dialog.getByRole('button', { name: 'Connect', exact: true }).click();

  const done = page.getByRole('dialog', { name: 'Supabase is connected' });
  await expect(done.getByText('Farm Manager and Platform Engineer can query Plant database')).toBeVisible();
  await done.getByRole('button', { name: 'Done' }).click();
  await expect(done).toHaveCount(0);

  const card = registry.getByRole('article', { name: 'Plant database' });
  await expect(card.getByText('Connected', { exact: true })).toBeVisible();
  await expect(card.getByText('Supabase · abcdefghijklmnopqrst · read only')).toBeVisible();
  await expect(card.getByText('readings', { exact: true })).toBeVisible();
  await expect(card.getByText('List tables and run SELECT queries · 1 other tool not offered')).toBeVisible();
  await expect(card.getByText(/Farm Manager · Operator Alice/)).toBeVisible();
  await expect(card.getByText(/Platform Engineer · Operator Alice/)).toBeVisible();

  await card.getByRole('button', { name: 'Remove' }).click();
  await card.getByRole('button', { name: 'Remove connector' }).click();
  await expect(registry.getByRole('article', { name: 'Plant database' })).toHaveCount(0);
});

test('Cancelling a new Supabase connection before signing in leaves nothing behind', async ({ page }) => {
  await page.goto('/');
  await navigate(page, 'Connectors');
  const registry = page.getByRole('region', { name: 'Connectors' });
  const popup = page.waitForEvent('popup');
  await registry.getByRole('button', { name: 'Connect Supabase' }).click();
  const signIn = await popup;
  await signIn.close();
  const dialog = page.getByRole('dialog', { name: 'Connect Supabase' });
  await dialog.getByRole('button', { name: 'Cancel' }).click();
  await expect(dialog).toHaveCount(0);
  await expect(registry.getByRole('article', { name: 'Supabase' })).toHaveCount(0);
});
