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

import { formatStatusLabel } from '../../../core/StatusBadge.jsx';
import type { LinkCandidate, SavedPrerequisite } from './useApplicationFields.js';

/** The permits this one can depend on: the one already saved with the draft, then the applicant's others. */
export function prerequisiteChoices({ savedPrerequisite, linkCandidates, draftId }: {
  savedPrerequisite: SavedPrerequisite | null; linkCandidates: LinkCandidate[]; draftId: number | null;
}) {
  return [
    ...(savedPrerequisite && !linkCandidates.some((c) => c.id === savedPrerequisite.permit_id)
      ? [{ ...savedPrerequisite, id: savedPrerequisite.permit_id }] : []),
    ...linkCandidates.filter((c) => c.id !== draftId),
  ];
}

export function permitName(permit: Omit<LinkCandidate, 'id'>) {
  return `${permit.permit_number} — ${permit.permit_type_name} (${formatStatusLabel(permit.status)})${permit.project_name ? ` [${permit.project_name}]` : ''}`;
}
