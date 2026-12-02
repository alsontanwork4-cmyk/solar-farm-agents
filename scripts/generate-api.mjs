import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import openapiTS, { astToString } from 'openapi-typescript';

const schema = JSON.parse(execFileSync('uv', ['run', '--locked', 'python', '-m', 'backend.export_openapi'], {
  encoding: 'utf8',
}));
const output = new URL('../frontend/src/api.generated.ts', import.meta.url);
const content = '// Generated from FastAPI OpenAPI by npm run api:generate.\n\n'
  + astToString(await openapiTS(schema));

if (process.argv.includes('--check')) {
  if (readFileSync(output, 'utf8') !== content) {
    console.error('The TypeScript API contract is stale. Run npm run api:generate.');
    process.exitCode = 1;
  }
} else {
  writeFileSync(output, content);
}
