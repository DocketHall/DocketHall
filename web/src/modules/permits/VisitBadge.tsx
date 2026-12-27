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
import StatusBadge from '../../core/StatusBadge.jsx';
import { inWords } from '../../core/words.js';

/** How far an inspection visit is. One still to be made says whether its day is asked for, planned or agreed. */
export default function VisitBadge({ ins }: { ins: { result: string; state_words?: string } }) {
  return <StatusBadge kind="inspection_result" status={ins.result} label={ins.result === 'scheduled' && ins.state_words ? inWords('inspection_result', ins.state_words) : undefined} />;
}
