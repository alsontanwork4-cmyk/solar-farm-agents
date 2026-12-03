import { expect, test } from '@playwright/test';
import { navigate } from './navigation';

test('the connector gallery opens the matching setup and filters sources', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
  await navigate(page, 'Connectors');
  const registry = page.getByRole('region', { name: 'Connectors' });
  // Other specs share this workspace and may add sources, so assert the shape, not a fixed count.
  await expect(registry.getByText(/^\d+ connected$/)).toBeVisible();

  await registry.getByRole('button', { name: 'Connect MCP server', exact: true }).click();
  await expect(registry.getByRole('form', { name: 'New MCP server connector' }).getByLabel('Server URL')).toBeVisible();
  await expect(registry.getByRole('button', { name: 'Connect Weather file', exact: true })).toBeDisabled();
  await registry.getByRole('button', { name: 'Cancel', exact: true }).click();

  await registry.getByRole('button', { name: 'Connect Demo meter (MCP)', exact: true }).click();
  await expect(registry.getByLabel('Connector type')).toHaveValue('mcp');
  await expect(registry.getByLabel('Streamable HTTP endpoint')).toBeVisible();
  await registry.getByRole('button', { name: 'Cancel', exact: true }).click();

  await registry.getByRole('button', { name: 'Connect Weather file', exact: true }).click();
  await expect(registry.getByLabel('Connector type')).toHaveValue('weather');
  await registry.getByRole('button', { name: 'Cancel', exact: true }).click();

  const gallery = registry.getByRole('region', { name: 'Add a source' });
  await registry.getByRole('button', { name: 'MCP servers', exact: true }).click();
  await expect(registry.getByRole('article', { name: 'Solar Simulator' })).toHaveCount(0);
  await expect(gallery.getByRole('listitem')).toHaveCount(3); // Supabase, any MCP server and the demo meter.
  await registry.getByRole('button', { name: 'All', exact: true }).click();

  await registry.getByLabel('Search connectors').fill('simulator');
  await expect(registry.getByRole('article', { name: 'Solar Simulator' })).toBeVisible();
  await expect(gallery).toHaveCount(0);
  await registry.getByLabel('Search connectors').fill('no-such-source');
  await expect(registry.getByText('No connected sources match.')).toBeVisible();
  await registry.getByLabel('Search connectors').fill('inspection');
  await expect(gallery.getByRole('listitem')).toHaveCount(1);
  await expect(gallery.getByRole('button', { name: 'Connect Inspection media', exact: true })).toBeVisible();

  await page.getByRole('combobox', { name: 'Demo persona' }).selectOption('bob');
  await expect(registry.getByRole('button', { name: /^Connect / })).toHaveCount(0);
});
