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
import { pushUrl } from '../../../core/router.js';
import type { CodeChapter, ViewMode } from '../types.js';

/** The number after `/code/` or `/codification/`: '' without one, or undefined on another page. */
function numberInPath(page: string) {
  const m = window.location.pathname.match(new RegExp(`^/${page}(?:/([^/]+))?/?$`));
  if (!m) return undefined;
  try {
    return decodeURIComponent(m[1] || '');
  } catch {
    return m[1];
  }
}

/** The section (or chapter) number the address bar names, lower-cased. */
export function readTarget(initialSection: string, params: URLSearchParams) {
  const target = numberInPath('codification') || params.get('sec') || initialSection || '';
  return target.trim().toLowerCase();
}

export function findSection(list: CodeChapter[], target: string) {
  for (const ch of list) {
    const found = flattenTreeSections(ch.sections || [], ch, []).find(
      (s) => String(s.section_number || '').trim().toLowerCase() === target || String(s.id) === target,
    );
    if (found) return { chapter: ch, found };
  }
  return null;
}

export function findChapter(list: CodeChapter[], chTarget: string) {
  return chTarget && list.find(
    (c) => String(c.code_prefix || '').trim().toLowerCase() === chTarget || String(c.id) === chTarget,
  );
}

/** Put what is on screen in the address bar. */
export function pushCodeUrl(mode: ViewMode, chPrefix?: string, secNum?: string, anchorId: string | null = '') {
  if (typeof window === 'undefined') return;
  let target = '/codification';
  if (mode === 'chapter' && chPrefix) {
    target = `/codification/${encodeURIComponent(chPrefix)}`;
  } else if (mode === 'section' && secNum) {
    target = `/codification/${encodeURIComponent(secNum)}${anchorId ? `#${anchorId}` : ''}`;
  }
  const current = window.location.pathname + window.location.hash;
  if (current !== target) {
    pushUrl(target);
  }
}
