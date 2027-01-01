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

/*
 * Plants small mistakes in a copy of the web app and says which ones no test noticed: the web app's half of
 * scripts/plant_bugs.py. Stryker makes the mistakes and runs the tests; this picks the files, keeps to the time, and
 * writes the summary and the issue. See "Planted bugs" in src/test/README.md.
 *
 * Each week of a cycle takes its share of an area's files, a few at a time, in another order in each cycle: what the time
 * did not reach comes earlier in another.
 */
import { execFileSync, spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { appendFileSync, cpSync, existsSync, globSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { parseArgs } from 'node:util';

const WEB = resolve(import.meta.dirname, '..');
const WEEKS_IN_CYCLE = 4;
const FILES_AT_A_TIME = 8;
const MOST_ISSUE_CHARACTERS = 65_000;

/** What is tried each week: the code, and the tests that should notice. A file belongs to one area. */
export const AREAS = {
  money: {
    code: [
      'src/core/billing/**', 'src/core/{money,amountFields,billPayments,paymentUrl,receiptNote}.ts',
      'src/core/{BillingManagePage,PaymentReversalsCard,UnappliedPaymentsCard}.tsx',
      'src/core/myAccount/{AccountBillsCard,PayItemControl,UnpaidFeesCard,UnpaidItemRow}.tsx', 'src/core/myAccount/unpaidItems.ts',
      'src/public/payBills/**', 'src/public/{PayBillsPublicTab,PaymentConfigError}.tsx',
      'src/public/{startCheckout,useCheckoutReturn,usePaymentConfig}.ts',
      'src/modules/utilities/billing/**', 'src/admin/lateFees/**',
    ],
    tests: [
      'src/core/__tests__/{account,Bill,bill,money,My,pay,Pay,Unapplied,feesPage}*', 'src/public/__tests__/{Bill,Pay,pay,use}*',
      'src/modules/{utilities,citations}/**/__tests__/*', 'src/admin/lateFees/__tests__/*', 'src/modules/permits/__tests__/*{Fee,Money}*',
    ],
  },
  'sign-in': {
    code: [
      'src/public/Auth*.tsx', 'src/public/authRequests.ts', 'src/public/home/{emailedCode,useEmailVerification}.ts',
      'src/public/home/EmailVerificationBanners.tsx',
      'src/core/{session,signedIn,roles,publicFetch,api,http,contactPrefill,fieldWork}.ts', 'src/core/{ReauthDialog,ReauthDialogHost,AccountMenu}.tsx',
      'src/core/shell/{useSession,menuAccess,resolveRoute,coreRoutes,useRedirects}.ts', 'src/core/shell/{PasswordDialog,AdminMenu,ModuleMenu}.tsx',
      'src/core/myAccount/{TwoFactorCard,PersonalAccessTokensCard}.tsx',
    ],
    tests: [
      'src/core/__tests__/{Account,api,CoreShell,contact,feesPage,fieldWork,firstPassword,menuAccess,My,Password,Personal,publicFetch,Reauth,serverQ,session,shared,useLate,workspace}*',
      'src/public/__tests__/{Auth,auth,home}*', 'src/admin/users/__tests__/*',
    ],
  },
  permits: { code: ['src/modules/permits/**'], tests: ['src/modules/permits/__tests__/*'] },
};

/**
 * Left out: words on the screen, and what the type check notices already (`a?.b` as `a.b`).
 * The rest are wrong amounts, conditions, calls and blocks.
 */
const LEFT_OUT = ['StringLiteral', 'OptionalChaining', 'ArrayDeclaration'];

const NOTICED = new Set(['Killed', 'Timeout']);
const PAST = new Set(['Survived', 'NoCoverage']);

const hash = (text) => createHash('sha256').update(text).digest('hex');
const oneLine = (text) => text.replace(/\s+/g, ' ').trim();
const shortened = (text, most = 90) => (text.length > most ? `${text.slice(0, most - 1)}…` : text);

/** The number plant_bugs.py gives the week, so that both issues of a week have the same one. */
export const thisWeek = (now = Date.now()) => Math.floor((Math.floor(now / 86_400_000) + 719_162) / 7);

const isCode = (path) => /\.tsx?$/.test(path) && !path.endsWith('.d.ts') && !path.includes('__tests__');
const found = (patterns, keep) => [...new Set(patterns.flatMap((pattern) => globSync(pattern, { cwd: WEB })))]
  .map((path) => path.replaceAll('\\', '/')).filter(keep).sort();

export const filesOf = (area) => found(AREAS[area].code, isCode);
export const testsOf = (area) => found(AREAS[area].tests, (path) => /\.test\.[jt]sx?$/.test(path));

/** This week's share of the files, in this cycle's order. */
export function choose(files, week) {
  const cycle = Math.floor(week / WEEKS_IN_CYCLE);
  return [...files].sort((a, b) => hash(a).localeCompare(hash(b))).filter((_, place) => place % WEEKS_IN_CYCLE === week % WEEKS_IN_CYCLE)
    .sort((a, b) => hash(`${cycle}|${a}`).localeCompare(hash(`${cycle}|${b}`)));
}

/** What the mistake was, such as: changed “a < b” to “a <= b”. Stryker counts lines and columns from 1, and leaves out the last. */
export function inWords({ start, end, replacement }, source) {
  const lines = source.split('\n').slice(start.line - 1, end.line);
  lines[lines.length - 1] = lines.at(-1).slice(0, end.column - 1);
  lines[0] = lines[0].slice(start.column - 1);
  const [from, to] = [lines.join('\n'), replacement ?? ''].map((text) => shortened(oneLine(text)));
  return /^(\{\s*\}|;|)$/.test(to) ? `removed “${from}”` : `changed “${from}” to “${to}”`;
}

/** What one run of Stryker noted, as the mistakes that were tried and the number that were not. */
export function readNotes(text, sourceOf) {
  // A run that is stopped may leave half a line.
  const lines = text.split('\n').filter(Boolean).flatMap((line) => { try { return [JSON.parse(line)]; } catch { return []; } });
  const planned = lines.find((line) => line.planned)?.planned ?? [];
  const tried = lines.filter((line) => line.id);
  const done = new Set(tried.map(({ id }) => id));
  return {
    untried: planned.filter((id) => !done.has(id)).length,
    bugs: tried.map((bug) => ({
      path: bug.path, line: bug.start.line, kind: bug.kind, what: inWords(bug, sourceOf(bug.path)), status: bug.status,
    })),
  };
}

/** What an area saves for the issue. */
export function saved(area, week, { bugs, untriedBugs, untriedFiles, failed }) {
  const past = bugs.filter(({ status }) => PAST.has(status)).sort((a, b) => a.path.localeCompare(b.path) || a.line - b.line);
  return {
    area, week, untriedBugs, untriedFiles, failed,
    tried: past.length + bugs.filter(({ status }) => NOTICED.has(status)).length,
    past: past.map(({ path, line, what, status }) => ({ path, line, what, run: status !== 'NoCoverage' })),
  };
}

/** Text from the code, which may hold anything, as Markdown that shows it and nothing else. */
const code = (text) => {
  const fence = '`'.repeat(1 + Math.max(0, ...[...text.matchAll(/`+/g)].map(([ticks]) => ticks.length)));
  const space = /^`|`$/.test(text) ? ' ' : '';
  return `${fence}${space}${text}${space}${fence}`;
};

/** One entry for each line of code, with the first of its mistakes: a condition gives up to five, which one test often settles. */
function listed(past) {
  const lines = Map.groupBy(past, ({ path, line }) => `${path}:${line}`);
  return [...lines.values()].map(([{ path, line, what, run }, ...more]) => {
    const notes = [run ? '' : ' (no test of this area runs the line)', more.length ? `, and ${more.length} more` : ''];
    return `- ${code(`web/${path}`)}, line ${line}: ${code(what)}${notes.join('')}`;
  });
}

const many = (number, what) => number && `${number} ${what}${number === 1 ? '' : 's'}`;

function counted({ area, tried, past, untriedBugs, untriedFiles, failed }) {
  const share = tried ? ` (${Math.round((past.length / tried) * 100)}%)` : '';
  const notes = [`- ${area}: ${past.length} of ${tried} got past${share}.`];
  const untried = [many(untriedBugs, 'mistake'), many(untriedFiles.length, 'file')].filter(Boolean);
  if (untried.length) notes.push(`Time ran out before ${untried.join(' and ')} could be tried.`);
  if (failed.length) notes.push(`**Could not be tried: ${failed.map((path) => code(path)).join(', ')}.** The tests failed without any mistake; the log says which.`);
  return notes.join(' ');
}

const nothingTried = (found) => found.tried === 0;

/** The issue for one run. An area that saved nothing did not finish. */
export function issue(areas, runUrl) {
  const names = Object.keys(AREAS);
  const missing = names.filter((name) => !areas[name]);
  const there = names.filter((name) => areas[name]).map((name) => areas[name]);
  const lines = [`The web app's tests let these planted bugs past. [The run](${runUrl}) has each area's log.`, ''];
  if (missing.length) lines.push(`**Did not finish: ${missing.join(', ')}.** Nothing is known about what got past there.`, '');
  lines.push(...there.map(counted), '', 'See “Planted bugs” in web/src/test/README.md for what to do with them.');
  const list = there.filter(({ past }) => past.length).flatMap(({ area, past }) => [`\n### ${area}\n`, ...listed(past)]);
  let room = MOST_ISSUE_CHARACTERS - 200 - lines.join('\n').length;
  const shown = list.findIndex((line) => { room -= line.length + 1; return room < 0; });
  if (shown < 0) lines.push(...list);
  else {
    const left = list.slice(shown).filter((line) => line.startsWith('- ')).length;
    lines.push(...list.slice(0, shown), '', `${left} more lines are not listed here, to fit GitHub's limit. The job summaries have them all.`);
  }
  const open = missing.length > 0 || there.some((found) => found.past.length || found.failed.length || nothingTried(found));
  return { body: `${lines.join('\n')}\n`, open };
}

/** A copy of the repository to spoil. Some tests read files outside web/, so it is all of it. */
function copyRepository() {
  const root = resolve(WEB, '..');
  const copy = mkdtempSync(join(tmpdir(), 'plant-bugs-'));
  const files = execFileSync('git', ['ls-files', '-z', '--cached', '--others', '--exclude-standard'], { cwd: root, encoding: 'utf8', maxBuffer: 2 ** 26 });
  for (const file of files.split('\0').filter((path) => path && existsSync(join(root, path)))) {
    mkdirSync(dirname(join(copy, file)), { recursive: true });
    cpSync(join(root, file), join(copy, file), { verbatimSymlinks: true });
  }
  symlinkSync(join(WEB, 'node_modules'), join(copy, 'web/node_modules'));
  return copy;
}

/** Run Stryker on some files until it is done or `seconds` are over. */
function tryFiles(web, files, tests, { workers, seconds }) {
  const notesFile = join(web, 'plant-bugs-notes.jsonl');
  rmSync(notesFile, { force: true });
  // The tests are named here and not in Stryker's own `testFiles`: with that it turns a mistake in a constant on too late, and
  // says that no test noticed it (10.2.0).
  writeFileSync(join(web, 'plant-bugs.vitest.js'), `import { mergeConfig } from 'vitest/config';
import config from './vitest.config.js';

export default mergeConfig(config, { test: { include: ${JSON.stringify(tests)} } });
`);
  writeFileSync(join(web, 'plant-bugs.json'), JSON.stringify({
    testRunner: 'vitest',
    plugins: ['@stryker-mutator/vitest-runner', './scripts/plantBugsStryker.mjs'],
    mutate: files,
    vitest: { configFile: 'plant-bugs.vitest.js' },
    mutator: { excludedMutations: LEFT_OUT },
    ignorers: ['left-out'],
    reporters: ['notes'],
    notesFile,
    inPlace: true,  // it is a copy already, and one under another folder would lose the files outside web/
    tempDirName: '../stryker',  // Vitest would take tests from a folder in web/
    concurrency: workers,
    warnings: { unknownOptions: false },
  }));
  return new Promise((done, fail) => {
    const stryker = spawn(process.execPath, ['node_modules/@stryker-mutator/core/bin/stryker.js', 'run', 'plant-bugs.json'], { cwd: web, stdio: 'inherit', detached: true });
    let stopped = false;
    const timer = setTimeout(() => {
      stopped = true;
      process.kill(-stryker.pid, 'SIGKILL');  // with the workers it started
    }, seconds * 1000);
    stryker.on('error', fail);
    stryker.on('close', (exit) => {
      clearTimeout(timer);
      done({ stopped, failed: !stopped && exit !== 0, notes: existsSync(notesFile) ? readFileSync(notesFile, 'utf8') : '' });
    });
  });
}

async function plant(files, tests, { workers, minutes }) {
  const until = Date.now() + minutes * 60_000;
  const copy = copyRepository();
  const web = join(copy, 'web');
  const result = { bugs: [], untriedBugs: 0, untriedFiles: [], failed: [] };
  try {
    for (let place = 0; place < files.length; place += FILES_AT_A_TIME) {
      const some = files.slice(place, place + FILES_AT_A_TIME);
      const seconds = (until - Date.now()) / 1000;
      if (seconds < 30) {
        result.untriedFiles.push(...files.slice(place));
        break;
      }
      const run = await tryFiles(web, some, tests, { workers, seconds });
      const { bugs, untried } = readNotes(run.notes, (path) => readFileSync(join(WEB, path), 'utf8'));
      result.bugs.push(...bugs);
      result.untriedBugs += untried;
      if (run.failed) result.failed.push(...some);
      if (run.stopped && !bugs.length && !untried) result.untriedFiles.push(...some);
      if (run.stopped) { // what Stryker had changed in the copy is not put back
        result.untriedFiles.push(...files.slice(place + FILES_AT_A_TIME));
        break;
      }
    }
  } finally {
    rmSync(copy, { recursive: true, force: true });
  }
  return result;
}

function options() {
  const { values } = parseArgs({
    options: {
      area: { type: 'string' }, file: { type: 'string', multiple: true }, tests: { type: 'string', multiple: true },
      week: { type: 'string' }, minutes: { type: 'string', default: '30' }, workers: { type: 'string', default: '2' },
      list: { type: 'boolean' }, all: { type: 'boolean' }, save: { type: 'string' }, issue: { type: 'string' }, body: { type: 'string' },
    },
  });
  const numbers = Object.fromEntries(['week', 'minutes', 'workers'].map((name) => [name, values[name] ? Number(values[name]) : undefined]));
  if (Object.values(numbers).some((number) => number !== undefined && !(number >= 0))) throw new Error('--week, --minutes and --workers are numbers');
  if (!values.issue && !values.file && !AREAS[values.area]) throw new Error(`Give --file, or --area with one of: ${Object.keys(AREAS).join(', ')}`);
  return { ...values, ...numbers, week: numbers.week ?? thisWeek() };
}

/** Write the issue's text from what the areas saved. Prints what the workflow reads: its title, and whether to open one. */
export function writeIssue(folder, body, week, runUrl) {
  const files = existsSync(folder) ? readdirSync(folder).filter((name) => name.endsWith('.json')) : [];
  const areas = Object.fromEntries(files.map((name) => JSON.parse(readFileSync(join(folder, name), 'utf8'))).map((found) => [found.area, found]));
  const made = issue(areas, runUrl);
  writeFileSync(body, made.body);
  return `title=Planted bugs in the web app: week ${Object.values(areas)[0]?.week ?? week}\nopen=${made.open}`;
}

async function main() {
  const given = options();
  if (given.issue) {
    console.log(writeIssue(given.issue, given.body, given.week, process.env.RUN_URL ?? ''));
    return;
  }
  const area = given.area ?? Object.keys(AREAS).find((name) => filesOf(name).includes(given.file[0]));
  if (!area && !given.tests) throw new Error('That file is in no area: say which tests to use with --tests');
  const files = given.file ?? (given.all ? filesOf(area) : choose(filesOf(area), given.week));
  const tests = given.tests ?? testsOf(area);
  if (given.list) {
    console.log(files.join('\n'));
    return;
  }
  const found = saved(area ?? 'these files', given.week, await plant(files, tests, given));
  if (given.save) {
    mkdirSync(dirname(resolve(given.save)), { recursive: true });
    writeFileSync(given.save, JSON.stringify(found));
  }
  const summary = [`## Planted bugs: ${found.area}`, '', counted(found), '', ...listed(found.past), ''].join('\n');
  console.log(summary);
  if (process.env.GITHUB_STEP_SUMMARY) appendFileSync(process.env.GITHUB_STEP_SUMMARY, summary);
  if (nothingTried(found) && files.length) process.exitCode = 1; // the tool itself is broken
}

if (import.meta.main) await main();
