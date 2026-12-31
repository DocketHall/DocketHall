import fs from 'node:fs';
import path from 'node:path';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';
import { componentSources, WEB_ROOT, webSources } from '../sourceFiles.js';

const MODULES_PY_DIR = path.resolve(WEB_ROOT, '../api/app/modules');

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
  'SetupWizardModal.tsx',
]);

const isText = (node) => ts.isStringLiteralLike(node) || ts.isJsxText(node) || ts.isTemplateHead(node) || ts.isTemplateMiddleOrTemplateTail(node);

/** "bill(s)" in what a file shows, and each choice between a noun and the same noun with an "s". */
function plurals(source) {
  const found = [];
  const look = (node) => {
    if (isText(node) && /[a-z]\((s|es)\)/i.test(node.text)) found.push(node.text.trim());
    if (ts.isConditionalExpression(node) && ts.isStringLiteralLike(node.whenTrue) && ts.isStringLiteralLike(node.whenFalse)) {
      const [one, many] = [node.whenTrue.text, node.whenFalse.text].sort((a, b) => a.length - b.length);
      if (many === `${one}s` || many === `${one}es`) found.push(node.getText());
    }
    ts.forEachChild(node, look);
  };
  look(ts.createSourceFile('a.tsx', source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX));
  return found;
}

describe('Plain-language UI jargon check', () => {
  it('avoids developer and statutory jargon in user-facing JSX copy', () => {
    const violations = [];
    for (const { rel, text } of componentSources()) {
      if (ALLOWLISTED_FILES.has(path.basename(rel))) continue;
      const lines = text.split('\n');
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
          .replace(/['"`]codification(?:-[a-z0-9_-]+)?['"`]/gi, '')
          .replace(/\bcodification\s*:/gi, '')
          .replace(/codification\.(manage|admin)/gi, '');
        for (const { label, re } of BANNED_UI_PATTERNS) {
          if (re.test(cleaned)) {
            violations.push(`${rel}:${idx + 1} (${label}): ${trimmed}`);
          }
        }
      });
    }
    expect(violations, `Found banned jargon in UI copy:\n${violations.join('\n')}`).toEqual([]);
  });

  it('uses plain-language module and navigation labels in backend module definitions', () => {
    const violations = [];
    for (const entry of fs.readdirSync(MODULES_PY_DIR, { recursive: true }).map(String)) {
      if (!entry.endsWith('_module.py') && !entry.endsWith('__init__.py')) continue;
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

  it('sees a plural that is left open or made by hand', () => {
    for (const text of ['`${n} bill(s)`', '<b>{n} bill(s) left</b>', "<b>bill{n === 1 ? '' : 's'}</b>", "n > 1 ? 'pages' : 'page'"]) expect(plurals(text)).toHaveLength(1);
    for (const text of ['draft.edit(s);', '`${decisionText(s)}`', "n === 1 ? 'it' : 'them'"]) expect(plurals(text)).toEqual([]);
  });

  it('counts things with counted() from core/words.ts', () => {
    const found = webSources().flatMap(({ rel, text }) => (rel.endsWith('core/words.ts') ? [] : plurals(text).map((said) => `${rel}: ${said}`)));
    expect(found, "Use counted(n, 'bill') or pluralOf(). A label for one or more things takes the plural").toEqual([]);
  });
});
