import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

const WEB_SRC = path.resolve(__dirname, '../..');
const MODULES_PY_DIR = path.resolve(WEB_SRC, '../../api/app/modules');

const BANNED_UI_PATTERNS = [
  { label: 'codification', re: /\bcodification\b/i },
  { label: 'ingestion', re: /\bingestion\b/i },
  { label: 'RBAC', re: /\bRBAC\b/ },
  { label: 'RAG', re: /\bRAG\b/ },
  { label: 'JSON schema', re: /\bJSON schema\b/i },
];

const ALLOWLISTED_FILES = new Set([
  'IntegrationsPage.jsx',
  'BackupRestorePage.jsx',
  'SetupWizardModal.jsx',
]);

function walkJsx(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === '__tests__' || entry.name === 'test') continue;
      out.push(...walkJsx(full));
    } else if (entry.name.endsWith('.jsx')) {
      out.push(full);
    }
  }
  return out;
}

describe('Plain-language UI jargon check', () => {
  it('avoids developer and statutory jargon in user-facing JSX copy', () => {
    const violations = [];
    for (const file of walkJsx(WEB_SRC)) {
      const base = path.basename(file);
      if (ALLOWLISTED_FILES.has(base)) continue;
      const lines = fs.readFileSync(file, 'utf8').split('\n');
      lines.forEach((line, idx) => {
        const trimmed = line.trim();
        if (!trimmed || trimmed.startsWith('//') || trimmed.startsWith('*') || trimmed.startsWith('import ')) return;
        // Strip API paths, route slugs, regexes, DOM IDs, and JS object keys before checking visible copy
        const cleaned = trimmed
          .replace(/\/api\/[a-z0-9_/-]+/gi, '')
          .replace(/\/app\/[a-z0-9_/-]+/gi, '')
          .replace(/\/codification[a-z0-9_/${}()?.#-]*/gi, '')
          .replace(/#[a-z0-9_-]+/gi, '')
          .replace(/id="section-codification-admin"/gi, '')
          .replace(/codification-admin[^\s'"`]*/gi, '')
          .replace(/['"`]codification(?:-[a-z0-9_-]+)*['"`]/gi, '')
          .replace(/\bcodification\s*:/gi, '')
          .replace(/codification\.(manage|admin)/gi, '');
        for (const { label, re } of BANNED_UI_PATTERNS) {
          if (re.test(cleaned)) {
            violations.push(`${path.relative(WEB_SRC, file)}:${idx + 1} (${label}): ${trimmed}`);
          }
        }
      });
    }
    expect(violations, `Found banned jargon in UI copy:\n${violations.join('\n')}`).toEqual([]);
  });

  it('uses plain-language module and navigation labels in backend module definitions', () => {
    const violations = [];
    for (const entry of fs.readdirSync(MODULES_PY_DIR)) {
      if (!entry.endsWith('_module.py')) continue;
      const full = path.join(MODULES_PY_DIR, entry);
      const text = fs.readFileSync(full, 'utf8');
      for (const m of text.matchAll(/(?:name\s*=|"label":)\s*"([^"]+)"/g)) {
        const labelVal = m[1];
        if (/\bcodification\b/i.test(labelVal) || /\brepository\b/i.test(labelVal)) {
          violations.push(`${entry}: "${labelVal}"`);
        }
      }
    }
    expect(violations, `Found jargon in module display labels:\n${violations.join('\n')}`).toEqual([]);
  });
});
