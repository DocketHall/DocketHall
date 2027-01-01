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

/* What scripts/plantBugs.mjs adds to Stryker: which mistakes to leave out, and a note of each one as soon as it was tried. */
import { appendFileSync } from 'node:fs';
import { relative } from 'node:path';
import { PluginKind, declareClassPlugin, declareValuePlugin } from '@stryker-mutator/api/plugin';

const LOOKS = new Set(['className', 'style', 'key']);

/** Why a mistake in this piece of code says nothing about the tests, or undefined when it should be tried. */
export function leftOut({ node, parent, key }) {
  if (node.type === 'JSXAttribute' && LOOKS.has(node.name.name)) return 'how it looks';
  if (node.type === 'CallExpression' && node.callee.type === 'MemberExpression' && node.callee.object.name === 'console') return 'a log line';
  const isLastOfHook = parent?.type === 'CallExpression' && key > 0 && key === parent.arguments.length - 1
    && /^use[A-Z]/.test(parent.callee.name ?? parent.callee.property?.name ?? '');
  if (node.type === 'ArrayExpression' && isLastOfHook) return 'what a hook depends on, which the linter checks';
  return undefined;
}

/** Writes one line for each mistake, so that a run that is stopped keeps what it found. */
class NotesReporter {
  static inject = ['options'];

  constructor(options) {
    this.to = options.notesFile;
  }

  note(line) {
    appendFileSync(this.to, `${JSON.stringify(line)}\n`);
  }

  onMutationTestingPlanReady({ mutantPlans }) {
    this.note({ planned: mutantPlans.map(({ mutant }) => mutant).filter(({ status }) => status !== 'Ignored').map(({ id }) => id) });
  }

  onMutantTested({ id, fileName, location, mutatorName, replacement, status, statusReason }) {
    if (status === 'Ignored') return;
    this.note({ id, path: relative(process.cwd(), fileName), start: location.start, end: location.end, kind: mutatorName, replacement, status, statusReason });
  }
}

export const strykerPlugins = [
  declareValuePlugin(PluginKind.Ignore, 'left-out', { shouldIgnore: leftOut }),
  declareClassPlugin(PluginKind.Reporter, 'notes', NotesReporter),
];
