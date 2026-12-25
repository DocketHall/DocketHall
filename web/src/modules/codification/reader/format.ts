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
import type { ChapterRef, CodeSection, TreeSection } from '../types.js';

export function formatNodePrefix(sec: { node_type?: string; section_number?: string }) {
  if (sec?.node_type === 'article' || sec?.node_type === 'division') return sec.section_number;
  return `§ ${sec?.section_number || ''}`;
}

/** Hide a chapter code from screen readers when the title already starts with it. */
export function redundantCodeHidden(ch: { title?: string; code_prefix?: string }): 'true' | undefined {
  return String(ch.title || '').trim().toLowerCase().startsWith(String(ch.code_prefix || '').trim().toLowerCase()) ? 'true' : undefined;
}

export function withChapter(sec: CodeSection, chapter: ChapterRef): TreeSection {
  return { ...sec, chapter_id: chapter.id, chapter_prefix: chapter.code_prefix, chapter_title: chapter.title };
}
