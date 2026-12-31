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

import { prerequisiteOf } from './application.js';
import type { Draft, LinkCandidate } from './application.js';
import { inWords } from '../../../core/words.js';

/** The permits this one can depend on: the one already saved with the draft, then the applicant's others. */
export function prerequisiteChoices(draft: Draft | null, linkCandidates: LinkCandidate[]) {
  const saved = prerequisiteOf(draft?.permit);
  return [
    ...(saved && !linkCandidates.some((c) => c.id === saved.permit_id) ? [{ ...saved, id: saved.permit_id }] : []),
    ...linkCandidates.filter((c) => c.id !== draft?.permit.id),
  ];
}

export function permitName(permit: Omit<LinkCandidate, 'id'>) {
  return `${permit.permit_number} — ${permit.permit_type_name} (${inWords('permit_status', permit.status)})${permit.project_name ? ` [${permit.project_name}]` : ''}`;
}
