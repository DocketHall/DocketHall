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
import type { ReactNode } from 'react';
import Tag from './Tag.jsx';
import type { Tone } from './Tag.jsx';
import { inWords } from './words.js';
import type { WordKind } from './words.js';

interface StatusBadgeProps {
  /** Which list of words the status comes from. */
  /** '' for a line whose list has no words of its own. */
  kind: WordKind | '';
  status?: unknown;
  variant?: Tone;
  label?: ReactNode;
  className?: string;
  /** For words too long for their column. */
  wrap?: boolean;
}

const STATUS_VARIANT_MAP: Partial<Record<string, Tone>> = {
  // OK / Green
  approved: 'ok',
  paid: 'ok',
  passed: 'ok',
  active: 'ok',
  published: 'ok',
  fulfilled: 'ok',
  resolved: 'ok',
  issued: 'ok',
  completed: 'ok',
  complete: 'ok',
  met: 'ok',
  online: 'ok',
  closed_paid: 'ok',
  compliant: 'ok',
  accepted: 'ok',
  confirmed: 'ok',
  operational: 'ok',
  signed: 'ok',
  pass: 'ok',
  in_compliance: 'ok',
  delivered: 'ok',
  // Info / Blue
  new: 'info',
  received: 'info',
  council_review: 'info',
  hearing: 'info',
  under_review: 'info',
  review: 'info',
  scheduled: 'info',
  open: 'info',
  speaking: 'info',
  submitted: 'info',
  in_progress: 'info',
  assigned: 'info',
  informal_resolution: 'info',
  sending: 'info',
  mailed: 'info',
  in_transit: 'info',
  // Warn / Amber
  pending: 'warn',
  awaited: 'warn',
  draft: 'warn',
  partial: 'warn',
  waived: 'warn',
  investigating: 'warn',
  on_hold: 'warn',
  needs_info: 'warn',
  reinspection: 'warn',
  hearing_requested: 'warn',
  contested: 'warn',
  conditional: 'warn',
  due_soon: 'warn',
  expiring: 'warn',
  waitlisted: 'warn',
  waiting: 'warn',
  pending_submission: 'warn',
  extended: 'warn',
  upheld: 'warn',
  hidden: 'warn',
  // Danger / Red
  declined: 'danger',
  delinquent: 'danger',
  denied: 'danger',
  failed: 'danger',
  overdue: 'danger',
  unpaid: 'danger',
  disabled: 'danger',
  revoked: 'danger',
  expired: 'danger',
  cancelled: 'danger',
  canceled: 'danger',
  rejected: 'danger',
  notice_of_violation: 'danger',
  fail: 'danger',
  revisions_required: 'danger',
  revision_requested: 'danger',
  suspended: 'danger',
  non_compliant: 'danger',
  returned: 'danger',
  // Neutral / Slate
  dismissed: 'neutral',
  archived: 'neutral',
  closed: 'neutral',
  unknown: 'neutral',
  withdrawn: 'neutral',
};

/**
 * Semantic status pill mapping domain statuses to accessible CSS badge variants.
 */
export default function StatusBadge({ kind, status, variant, label, className = '', wrap = false }: StatusBadgeProps) {
  const key = String(status || '').trim().toLowerCase().replace(/[\s-]+/g, '_');
  const text = label ?? (status ? (kind ? inWords(kind, status) : String(status)) : 'Unknown');
  return <Tag tone={variant || STATUS_VARIANT_MAP[key] || 'neutral'} className={`${wrap ? '' : 'one-line '}${className}`.trim()}>{text}</Tag>;
}
