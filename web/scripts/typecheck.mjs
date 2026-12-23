// Type check src/core. tsc also reports on every file that core imports, including
// feature modules that are not ready to be checked, so only errors under CHECKED fail.
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const CHECKED = ['src/core/'];

const web = fileURLToPath(new URL('..', import.meta.url));
const tsc = fileURLToPath(new URL('../node_modules/typescript/bin/tsc', import.meta.url));
const run = spawnSync(process.execPath, [tsc, '--noEmit', '--pretty', 'false'], {
  cwd: web,
  encoding: 'utf8',
  maxBuffer: 64 * 1024 * 1024,
});

// A diagnostic is one unindented line, followed by indented detail lines.
const diagnostics = `${run.stdout}${run.stderr}`.split(/\r?\n(?=\S)/).filter((d) => d.trim());
const outside = diagnostics.filter(
  (d) => /^\S+\(\d+,\d+\): error /.test(d) && !CHECKED.some((dir) => d.startsWith(dir)),
);
const failures = diagnostics.filter((d) => !outside.includes(d));

if (run.error || (run.status !== 0 && diagnostics.length === 0)) {
  console.error(run.error || `tsc exited with ${run.status ?? run.signal}`);
  process.exit(1);
}
if (failures.length) {
  console.error(failures.join('\n'));
  process.exit(1);
}
