import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const [suite, ...args] = process.argv.slice(2);

function run(command, args) {
  const result = spawnSync(command, args, { stdio: 'inherit' });
  if (result.error) console.error(result.error.message);
  return result.status ?? 1;
}

function npmRun(script) {
  return run(process.execPath, [process.env.npm_execpath, 'run', script]);
}

let testStatus = 0;
if (suite === 'all' || suite === 'api') {
  const pytestArgs = suite === 'api' ? args : [];
  testStatus = run('uv', ['run', '--locked', 'pytest', '-q', ...pytestArgs]);
}
if (testStatus === 0 && (suite === 'all' || suite === 'e2e')) {
  const playwright = fileURLToPath(import.meta.resolve('@playwright/test/cli'));
  testStatus = npmRun('build') || run(process.execPath, [playwright, 'test', ...args]);
}

const lintStatus = npmRun('lint');
process.exitCode = testStatus || lintStatus;
