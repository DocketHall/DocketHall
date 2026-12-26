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
import { formatDateOnly, todayIso } from '../../../core/api.js';

/** When a section takes effect. Adopted text is shown at once, so a later date says that it is not law yet. */
export default function EffectiveDate({ date }: { date: string }) {
  const later = /^\d{4}-\d{2}-\d{2}$/.test(date) && date > todayIso();  // Older sections may hold a date in words.
  if (later) return <span><strong>Not in effect yet.</strong> Takes effect <strong>{formatDateOnly(date)}</strong></span>;
  return <span>Effective: <strong>{formatDateOnly(date)}</strong></span>;
}
