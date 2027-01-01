/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

/* The mistakes that scripts/plantBugs.mjs makes in the web app each week, and the issue about those that got past. */
import { globSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { parseSync, traverse } from '@babel/core';
import { describe, expect, it } from 'vitest';
import { AREAS, choose, filesOf, inWords, issue, readNotes, saved, testsOf, thisWeek, writeIssue } from '../../../scripts/plantBugs.mjs';
import { leftOut } from '../../../scripts/plantBugsStryker.mjs';
import { WEB_ROOT, readWebFile } from '../sourceFiles.js';

const names = Object.keys(AREAS);
const SOURCE = 'const late = (due) => due < 30;\nif (late(3)) {\n  refuse();\n}\n';
const at = (line, from, to, more) => ({ id: `${line}${from}`, path: 'a.ts', start: { line, column: from }, end: { line, column: to }, kind: 'x', ...more });
const notes = (...lines) => lines.map((line) => JSON.stringify(line)).join('\n');
const result = (area, more) => ({ area, week: 7, tried: 3, past: [], untriedBugs: 0, untriedFiles: [], failed: [], ...more });

describe('which files are tried', () => {
  it.each(names)('%s has files, and tests for them', (area) => {
    expect(filesOf(area).length).toBeGreaterThan(20);
    expect(testsOf(area).length).toBeGreaterThan(5);
    expect(filesOf(area).filter((path) => /__tests__|\.test\./.test(path))).toEqual([]);
  });

  it('no file is in two areas', () => {
    const all = names.flatMap(filesOf);
    expect(new Set(all).size).toBe(all.length);
  });

  it('every pattern finds something', () => {
    for (const pattern of names.flatMap((area) => [...AREAS[area].code, ...AREAS[area].tests])) {
      const each = /\{(.*)\}/.exec(pattern)?.[1].split(',') ?? [''];
      for (const one of each.map((name) => pattern.replace(/\{.*\}/, name))) expect(globSync(one, { cwd: WEB_ROOT }), one).not.toEqual([]);
    }
  });

  it('every file comes up once in a cycle, in another order in the next', () => {
    const files = filesOf('permits');
    const weeks = [0, 1, 2, 3].map((week) => choose(files, week));
    expect(weeks.flat().sort()).toEqual(files);
    expect(choose(files, 4)).not.toEqual(weeks[0]);
    expect(choose(files, 4).sort()).toEqual(weeks[0].sort());
  });

  it('a week starts on a Monday, and has the number that the weekly run of the backend gives it', () => {
    expect(thisWeek(Date.UTC(2027, 0, 3, 23))).toBe(105711);
    expect(thisWeek(Date.UTC(2027, 0, 4))).toBe(105712);
  });

  it('the workflow tries every area', () => {
    const workflow = readWebFile('../.github/workflows/planted-bugs-in-web.yml');
    expect(/area: \[(.*)\]/.exec(workflow)[1].split(', ')).toEqual(names);
  });
});

it('classes, log lines and what a hook depends on are left out, and nothing else', () => {
  const code = `
    useEffect(() => { load([id]); }, [id]);
    console.warn(a < b);
    const row = <tr className={a < b ? 'late' : ''} hidden={a < b} />;
    send([id]);
  `;
  const skipped = [];
  traverse(parseSync(code, { configFile: false, parserOpts: { plugins: ['jsx'] } }), {
    enter(path) {
      if (leftOut(path)) skipped.push(code.slice(path.node.start, path.node.end));
    },
  });
  expect(skipped).toEqual(['[id]', 'console.warn(a < b)', "className={a < b ? 'late' : ''}"]);
});

describe('what is said about a mistake', () => {
  it.each([
    [at(1, 23, 31, { replacement: 'due <= 30' }), 'changed “due < 30” to “due <= 30”'],
    [{ ...at(2, 14, 0, { replacement: '{}' }), end: { line: 4, column: 2 } }, 'removed “{ refuse(); }”'],
    [at(3, 3, 13, { replacement: ';' }), 'removed “refuse();”'],
  ])('%#', (bug, words) => {
    expect(inWords(bug, SOURCE)).toBe(words);
  });

  it('a run that was stopped keeps what it had tried, and counts the rest', () => {
    const text = `${notes({ planned: ['123', '33', '9'] }, at(1, 23, 31, { replacement: 'true', status: 'Survived' }))}\n{"id": "3`;
    const { bugs, untried } = readNotes(text, () => SOURCE);
    expect(untried).toBe(2);
    expect(bugs).toEqual([{ path: 'a.ts', line: 1, kind: 'x', what: 'changed “due < 30” to “true”', status: 'Survived' }]);
  });

  it('a mistake that broke the app is not counted', () => {
    const bugs = ['Killed', 'Timeout', 'Survived', 'NoCoverage', 'RuntimeError'].map((status) => ({ path: 'a.ts', line: 1, what: 'w', status }));
    const found = saved('money', 7, { bugs, untriedBugs: 0, untriedFiles: [], failed: [] });
    expect(found.tried).toBe(4);
    expect(found.past.map(({ run }) => run)).toEqual([true, false]);
  });
});

describe('the issue', () => {
  const PAST = [{ path: 'src/a.ts', line: 3, what: 'changed “`a`” to “<b>”', run: true }];

  it('lists what got past, and names an area that did not finish', () => {
    const { body, open } = issue({ money: result('money', { past: [...PAST, { ...PAST[0], what: 'x' }], untriedBugs: 2, untriedFiles: ['b.ts'] }) }, 'https://run');
    expect(open).toBe(true);
    expect(body).toContain('**Did not finish: sign-in, permits.**');
    expect(body).toContain('- money: 2 of 3 got past (67%). Time ran out before 2 mistakes and 1 file could be tried.');
    expect(body).toContain('- `web/src/a.ts`, line 3: ``changed “`a`” to “<b>”``, and 1 more');
  });

  it('is opened only when there is something to say', () => {
    const areas = Object.fromEntries(names.map((area) => [area, result(area)]));
    expect(issue(areas, '').open).toBe(false);
    expect(issue({ ...areas, money: result('money', { failed: ['a.ts'] }) }, '').open).toBe(true);
    expect(issue({ ...areas, money: result('money', { tried: 0 }) }, '').open).toBe(true);
  });

  it('fits in what GitHub takes', () => {
    const { body } = issue({ money: result('money', { past: Array.from({ length: 2000 }, (_, line) => ({ ...PAST[0], line })) }) }, '');
    expect(body.length).toBeLessThan(65_000);
    expect(body).toMatch(/\d+ more lines are not listed here/);
  });

  it('is put together from what the areas saved', () => {
    const folder = mkdtempSync(join(tmpdir(), 'planted-'));
    writeFileSync(join(folder, 'money.json'), JSON.stringify(result('money')));
    expect(writeIssue(folder, join(folder, 'issue.md'), 1, 'u')).toBe('title=Planted bugs in the web app: week 7\nopen=true');
    expect(readFileSync(join(folder, 'issue.md'), 'utf8')).toContain('- money: 0 of 3 got past (0%).');
  });
});
