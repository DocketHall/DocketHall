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

import type { SpendingDecisionOut } from '../../core/apiTypes/index.js';

/** "$30,000.00, at most $2,500.00 a month". The server writes the amounts. */
export function limitWords({ limit, month_limit, quarter_limit }: Pick<SpendingDecisionOut, 'limit' | 'month_limit' | 'quarter_limit'>) {
  const shorter = [month_limit && `${month_limit} a month`, quarter_limit && `${quarter_limit} a quarter`].filter(Boolean).join(' and ');
  return [limit || 'No limit set', shorter && `at most ${shorter}`].filter(Boolean).join(', ');
}
