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
import type { CSSProperties, ReactNode } from 'react';

interface StatusBadgeProps {
  status?: unknown;
  variant?: string;
  label?: ReactNode;
  className?: string;
  style?: CSSProperties;
}

const STATUS_VARIANT_MAP: Record<string, string> = {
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
  online: 'ok',
  closed_paid: 'ok',
  compliant: 'ok',
  accepted: 'ok',
  confirmed: 'ok',
  operational: 'ok',
  signed: 'ok',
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
  // Warn / Amber
  pending: 'warn',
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
  // Neutral / Slate
  dismissed: 'neutral',
  archived: 'neutral',
  closed: 'neutral',
  unknown: 'neutral',
  withdrawn: 'neutral',
};

export function formatStatusLabel(status: unknown) {
  if (!status) return 'Unknown';
  return String(status)
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

/**
 * Semantic status pill mapping domain statuses to accessible CSS badge variants.
 */
export default function StatusBadge({ status, variant, label, className = '', style }: StatusBadgeProps) {
  const key = String(status || '').trim().toLowerCase().replace(/[\s-]+/g, '_');
  const resolvedVariant = variant || STATUS_VARIANT_MAP[key] || 'neutral';
  const text = label ?? formatStatusLabel(status);
  return (
    <span
      className={`badge ${resolvedVariant}${className ? ` ${className}` : ''}`}
      style={{ whiteSpace: 'nowrap', ...style }}
    >
      {text}
    </span>
  );
}
