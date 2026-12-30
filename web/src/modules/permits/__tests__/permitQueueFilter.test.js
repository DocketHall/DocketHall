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

import { expect, it } from 'vitest';
import { filterPermits } from '../permitQueueFilter.js';
import cases from '../../../../../tests/fixtures/permit_queue_filters.json';

const FILTERS = ['needs_action', 'waiting_on_me', 'outstanding_review', 'statutory_clock', 'expiring', 'annual_license'];

function inDays(days) {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-');
}

it.each(cases)('shows a permit in the filters in which the server exports it: $case', ({ permit, filters }) => {
  const row = {
    id: 1, status: permit.status, assigned_to: permit.assigned_to || '', permit_kind: permit.kind || 'construction',
    workflow_steps: permit.steps || [], expires_at: permit.expires_in === undefined ? null : inDays(permit.expires_in),
    // What the server answers for these days: see decision_deadline.py.
    statutory_clock: (permit.decision_days ?? permit.type_days) ? { started: true, deadline_date: inDays(20) } : { started: false, deadline_date: '' },
  };
  const shown = FILTERS.filter((name) => filterPermits([row], name, '', { username: 'me' }).length);
  expect(shown.sort()).toEqual([...filters].sort());
});
