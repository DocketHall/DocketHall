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

// Automatic checks can find problems but never prove a document accessible, so no result reads as a pass.
export function summaryBadge(summary) {
  const cls = summary === 'Non-Compliant' ? 'disabled' : 'draft';
  return <span className={`badge ${cls}`}>{summary}</span>;
}

export function triageBadge(status) {
  if (status === 'archived_exempt') return <span className="badge neutral">Exempt, not accessible</span>;
  if (status === 'archive_candidate') return <span className="badge neutral">Archive cand.</span>;
  return <span className="badge active">Active</span>;
}
