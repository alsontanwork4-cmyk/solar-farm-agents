import { expect, test, VSF } from './server';
import { navigate } from './navigation';

test.use({ serverEnv: VSF });

test('the connector gallery opens the matching setup and filters sources', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await navigate(page, 'Connectors');
  const registry = page.getByRole('region', { name: 'Connectors' });
  const gallery = registry.getByRole('region', { name: 'Add a source' });
  await expect(registry.getByText('No connected sources match.')).toBeVisible();
  // The built-in simulator and its telemetry and weather files are gone: Supabase, any MCP server and inspection media remain.
  await expect(gallery.getByRole('listitem')).toHaveCount(3);
  await expect(registry.getByRole('button', { name: 'Data files', exact: true })).toHaveCount(0);

  await registry.getByRole('button', { name: 'Connect MCP server', exact: true }).click();
  await expect(registry.getByRole('form', { name: 'New MCP server connector' }).getByLabel('Server URL')).toBeVisible();
  await expect(registry.getByRole('button', { name: 'Connect Inspection media', exact: true })).toBeDisabled();
  await registry.getByRole('button', { name: 'Cancel', exact: true }).click();

  await registry.getByRole('button', { name: 'Connect Inspection media', exact: true }).click();
  await expect(registry.getByRole('form', { name: 'New inspection connector' })).toBeVisible();
  await registry.getByRole('button', { name: 'Cancel', exact: true }).click();

  await registry.getByRole('button', { name: 'MCP servers', exact: true }).click();
  await expect(gallery.getByRole('listitem')).toHaveCount(2); // Supabase and any MCP server.
  await registry.getByRole('button', { name: 'All', exact: true }).click();

  await registry.getByLabel('Search connectors').fill('no-such-source');
  await expect(gallery).toHaveCount(0);
  await registry.getByLabel('Search connectors').fill('inspection');
  await expect(gallery.getByRole('listitem')).toHaveCount(1);
  await expect(gallery.getByRole('button', { name: 'Connect Inspection media', exact: true })).toBeVisible();

  await page.getByRole('combobox', { name: 'Demo persona' }).selectOption('bob');
  await expect(registry.getByRole('button', { name: /^Connect / })).toHaveCount(0);
});
