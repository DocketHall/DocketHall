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

import type { WordKind } from '../../core/words.js';
/** A deadline rule (api/app/sla.py, `_row_to_rule`). The day counts are text while being typed. */
export interface SlaRule {
  rule_key: string;
  label: string;
  module_id: string;
  target_days: number | string;
  warning_days: number | string;
  escalation_email: string;
  auto_escalate: boolean;
  enabled: boolean;
  updated_by: string;
  updated_at: string;
  /** Where the days are set, when each piece of work has its own deadline and `target_days` does not count. */
  days_set_in?: string;
}

export interface SlaSummary {
  total: number;
  overdue: number;
  warning: number;
  by_rule: Record<string, { overdue: number; warning: number }>;
}

export interface SlaAlert {
  rule_key: string;
  module_id: string;
  record_id: number;
  reference: string;
  title: string;
  detail: string;
  status: string;
  status_kind: WordKind;
  assigned_to: string;
  due_date: string;
  days_remaining: number;
  severity: 'overdue' | 'warning';
  link_hash: string;
}

/** `/api/sla/alerts`. */
export interface SlaAlerts {
  summary: SlaSummary;
  alerts: SlaAlert[];
}

/** `POST /api/sla/run-digest`. */
export interface DigestRun {
  sent: boolean;
  recipient_count: number;
  overdue_count: number;
  warning_count: number;
  emailed_rules: string[];
  summary: string[];
}
