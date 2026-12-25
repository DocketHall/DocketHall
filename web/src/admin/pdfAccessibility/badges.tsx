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

import React from 'react';
import { TRIAGE_LABELS } from './constants.js';
import type { Check } from './types.js';

// Automatic checks can find problems but never prove a document accessible, so no result reads as a pass.
export function summaryBadge(summary: string | undefined) {
  const cls = summary === 'Non-Compliant' ? 'disabled' : 'draft';
  return <span className={`badge ${cls}`}>{summary}</span>;
}

export function triageBadge(status: string) {
  return <span className={`badge ${status === 'active' ? 'active' : 'neutral'}`}>{TRIAGE_LABELS[status] || status}</span>;
}

const FINDING: Partial<Record<string, [string, string]>> = { fail: ['Fail', 'var(--cd-red-800)'], warn: ['Warning', 'var(--cd-amber-800)'] };

/** One result of the automatic checks: its severity in words, what was checked, and what was found. */
export function Finding({ check }: { check: Check }) {
  const [word, color] = FINDING[check.status] || ['Passed', 'inherit'];
  return (
    <>
      <strong style={{ color }}>{word}: {check.label}.</strong>{check.detail ? ` ${check.detail}` : ''}
    </>
  );
}
