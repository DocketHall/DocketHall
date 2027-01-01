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

import { useCallback, useState } from 'react';
import type { CodeChapter, TreeSection } from '../types.js';

type Expanded = Record<number, boolean>;

export type ContentsExpansion = ReturnType<typeof useContentsExpansion>;

/** What is expanded in the table of contents. It opens at the page that is shown, and stays as the reader leaves it after that. */
export function useContentsExpansion(chapter: CodeChapter | null | undefined, section: TreeSection | null | undefined) {
  const [chapters, setChapters] = useState<Expanded>({});
  const [sections, setSections] = useState<Expanded>({});
  const shown = section ? `s${section.id}` : chapter ? `c${chapter.id}` : '';
  const [openedFor, setOpenedFor] = useState('');
  if (openedFor !== shown) {
    setOpenedFor(shown);
    if (chapter) setChapters((now) => ({ ...now, [chapter.id]: true }));
    if (section) {
      const path = [section, ...(section.ancestors || [])].map(({ id }) => [id, true] as const);
      setSections((now) => ({ ...now, ...Object.fromEntries(path) }));
    }
  }
  const expandSection = useCallback((id: number, open: boolean) => setSections((now) => ({ ...now, [id]: open })), []);
  return { chapters, setChapters, sections, expandSection };
}
