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
import type { ChapterRef, CodeChapter, CodeSection, SectionAncestor, TreeSection } from '../types.js';


export function flattenTreeSections(sections: CodeSection[] | undefined, chapter: ChapterRef, ancestors: SectionAncestor[] = []) {
  const out: (TreeSection & { ancestors: SectionAncestor[] })[] = [];
  for (const sec of sections || []) {
    const enriched = {
      ...sec,
      chapter_id: chapter.id,
      chapter_prefix: chapter.code_prefix,
      chapter_title: chapter.title,
      ancestors,
    };
    out.push(enriched);
    if (Array.isArray(sec.children) && sec.children.length > 0) {
      out.push(
        ...flattenTreeSections(sec.children, chapter, [
          ...ancestors,
          { id: sec.id, section_number: sec.section_number, title: sec.title, node_type: sec.node_type || 'section' },
        ]),
      );
    }
  }
  return out;
}

export function buildSectionMap(chapters: CodeChapter[] | undefined) {
  const map = new Map<string, TreeSection & { ancestors: SectionAncestor[] }>();
  for (const ch of chapters || []) {
    for (const enriched of flattenTreeSections(ch.sections || [], ch, [])) {
      const key = String(enriched.section_number || '').trim().toLowerCase();
      if (key && !map.has(key)) {
        map.set(key, enriched);
      }
    }
  }
  return map;
}
