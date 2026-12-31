import fs from 'node:fs';
import path from 'node:path';

const DIR = process.env.A11Y_EVIDENCE_DIR || path.resolve(process.cwd(), 'a11y-results');

/** Save a result for e2e/a11y/tools/generate_a11y_evidence.py. One file per test, since tests may run side by side. */
export function saveEvidence(kind, name, result) {
  fs.mkdirSync(DIR, { recursive: true });
  const file = `${kind}-${name.replace(/[^a-z0-9.]+/gi, '_')}.json`;
  fs.writeFileSync(path.join(DIR, file), `${JSON.stringify(result, null, 2)}\n`);
}
