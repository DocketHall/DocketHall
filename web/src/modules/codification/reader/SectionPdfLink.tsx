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

import React, { createContext, useContext, type ReactNode } from 'react';

/** The code sections whose stored PDF is archived, with the address of its entry in the document archive. */
export const ArchivedSections = createContext(new Map<number, string>());

interface SectionPdfLinkProps {
  sectionId: number;
  sectionNumber: string;
  className?: string;
  children: ReactNode;
}

/** The link to a section's PDF. An archived one is found only in the document archive, so the link leads there. */
export default function SectionPdfLink({ sectionId, sectionNumber, className, children }: SectionPdfLinkProps) {
  const entry = useContext(ArchivedSections).get(sectionId);
  return (
    <a className={className} href={entry || `/api/codification/sections/${sectionId}/pdf`} target="_blank" rel="noreferrer">
      {entry ? <>PDF in the document archive<span className="sr-only"> for Section {sectionNumber}</span></> : children}
      <span className="sr-only"> (opens in new tab)</span>
    </a>
  );
}
