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

export function formatNodePrefix(sec) {
  if (sec?.node_type === 'article' || sec?.node_type === 'division') return sec.section_number;
  return `§ ${sec?.section_number || ''}`;
}

/**
 * Hide a chapter code from screen readers when the title already starts with it.
 * @param {{ title?: string, code_prefix?: string }} ch
 * @returns {'true' | undefined}
 */
export function redundantCodeHidden(ch) {
  return String(ch.title || '').trim().toLowerCase().startsWith(String(ch.code_prefix || '').trim().toLowerCase()) ? 'true' : undefined;
}

export function withChapter(sec, chapter) {
  return { ...sec, chapter_id: chapter.id, chapter_prefix: chapter.code_prefix, chapter_title: chapter.title };
}
