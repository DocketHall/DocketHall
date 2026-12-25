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

import React, { createContext, useContext } from 'react';

/** Ids of the code sections whose stored PDF is archived. */
export const ArchivedSections = createContext(new Set<number>());

export default function ArchivedBadge({ sectionId, sectionNumber }: { sectionId: number; sectionNumber: string }) {
  if (!useContext(ArchivedSections).has(sectionId)) return null;
  return <span className="badge neutral">Archived<span className="sr-only"> PDF of Section {sectionNumber}</span></span>;
}
