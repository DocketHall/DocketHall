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

import { useEffect, useState } from 'react';
import { publicOptionalData } from '../../../core/publicRequest.js';
import type { CodeSection } from '../types.js';

/** A section as the public City Code sends it, with the sections under it. */
type PublicSection = Pick<CodeSection, 'id' | 'section_number' | 'title' | 'summary'> & { children?: PublicSection[] };

/**
 * The sections in reading order, each followed by those under it. A subsection numbered only "(a)" takes its
 * parent's number, so that the label saved on a case still says which section it is.
 */
function inReadingOrder(sections: PublicSection[], parent = ''): CodeSection[] {
  return sections.flatMap((sec) => {
    const number = String(sec.section_number);
    const full = parent && number.startsWith('(') ? `${parent}${number}` : number;
    const label = `§ ${full} — ${sec.title}`;
    // Non-breaking spaces, because a list of options drops ordinary ones at the start.
    const optionLabel = parent ? `\u00a0\u00a0\u00a0\u00a0${label} (under § ${parent})` : label;
    const own = { id: sec.id, section_number: sec.section_number, title: sec.title, summary: sec.summary || '', label, optionLabel };
    return [own, ...inReadingOrder(sec.children || [], full)];
  });
}

/** City code sections a case can be linked to. */
export function useCodeSections() {
  const [codeSections, setCodeSections] = useState<CodeSection[]>([]);
  const [codeSectionsFailed, setCodeSectionsFailed] = useState(false);

  useEffect(() => {
    publicOptionalData('/api/codification/public', null)
      .then((d: { chapters?: { sections?: PublicSection[] }[] } | null) => {
        setCodeSections((d?.chapters || []).flatMap((ch) => inReadingOrder(ch.sections || [])));
      })
      .catch(() => setCodeSectionsFailed(true));
  }, []);

  return { codeSections, codeSectionsFailed };
}
