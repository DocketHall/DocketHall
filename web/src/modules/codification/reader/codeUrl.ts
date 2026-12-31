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

import { flattenTreeSections } from '../codeHelpers.jsx';
import type { CodeChapter, SectionTarget, TreeSection } from '../types.js';

const same = (value: unknown, wanted: string) => String(value ?? '').trim().toLowerCase() === wanted;

/** The number after `/codification/`, as somebody may have typed it. */
function numberInPath(pathname: string) {
  const part = pathname.match(/^\/(?:code|codification)\/([^/]+)/)?.[1] || '';
  try {
    return decodeURIComponent(part);
  } catch {
    return part;
  }
}

/** The chapter or section with this number, or with this id where nothing has it as its number. */
function find(chapters: CodeChapter[], wanted: string): { chapter?: CodeChapter; section?: TreeSection } {
  const sections = chapters.flatMap((ch) => flattenTreeSections(ch.sections || [], ch, []).map((section) => ({ chapter: ch, section })));
  return sections.find(({ section }) => same(section.section_number, wanted))
    || chapters.filter((ch) => same(ch.code_prefix, wanted)).map((chapter) => ({ chapter }))[0]
    || sections.find(({ section }) => String(section.id) === wanted)
    || chapters.filter((ch) => String(ch.id) === wanted).map((chapter) => ({ chapter }))[0]
    || {};
}

/** What the address names: `/codification/<number>`, or `?sec=` and `?ch=` in links that were sent out earlier. */
export function findInAddress(chapters: CodeChapter[], { pathname, search }: { pathname: string; search: string }) {
  const query = new URLSearchParams(search);
  const wanted = (numberInPath(pathname) || query.get('sec') || query.get('ch') || '').trim().toLowerCase();
  const found = wanted ? find(chapters, wanted) : {};
  return { ...found, missing: Boolean(wanted && chapters.length && !found.chapter) };
}

/** The address of a chapter or a section. One whose number is missing, or is also that of another, goes by its id. */
export function codeAddress(chapters: CodeChapter[], page: CodeChapter | SectionTarget) {
  const number = String(('section_number' in page ? page.section_number : page.code_prefix) || '').trim();
  const found = number ? find(chapters, number.toLowerCase()) : {};
  const opens = 'section_number' in page ? found.section?.id === page.id : !found.section && found.chapter?.id === page.id;
  return `/codification/${encodeURIComponent(opens ? number : page.id)}`;
}
