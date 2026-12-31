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

import type { WhileTyped } from '../../core/types.js';
import type {
  DeadlineAlertOut,
  DeadlineAlertsOut,
  DeadlineRuleOut,
  DeadlineSummaryOut,
} from '../../core/apiTypes/index.js';
/** A deadline rule (api/app/sla.py, `_row_to_rule`). The day counts are text while being typed. */
export type SlaRule = WhileTyped<DeadlineRuleOut, 'target_days' | 'warning_days'>;

export type SlaSummary = DeadlineSummaryOut;

export type SlaAlert = DeadlineAlertOut;

/** `/api/sla/alerts`. */
export type SlaAlerts = DeadlineAlertsOut;

