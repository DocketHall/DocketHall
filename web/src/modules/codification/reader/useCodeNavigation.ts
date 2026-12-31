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

import { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { scrollBehavior } from '../../../core/a11y.js';
import { useOnMove } from '../../../core/address.js';
import { codeAddress, findInAddress } from './codeUrl.js';
import type { Dispatch, SetStateAction } from 'react';
import type { CodeChapter, SectionTarget, ViewMode } from '../types.js';

function scrollToAnchor(anchorId: string) {
  setTimeout(() => {
    const el = document.getElementById(anchorId);
    if (el) {
      el.scrollIntoView({ behavior: scrollBehavior(), block: 'start' });
      el.tabIndex = -1;
      el.focus({ preventScroll: true });
      el.classList.add('code-lib-flash');
      setTimeout(() => el.classList.remove('code-lib-flash'), 1800);
    }
  }, 60);
}

interface CodeNavigationOptions {
  fullChapters: CodeChapter[];
  /** What is typed in the search box. */
  q: string;
  setFocusRequest: Dispatch<SetStateAction<number>>;
}

export type CodeNavigation = ReturnType<typeof useCodeNavigation>;

/**
 * Which page of the code is open, which the address names, and what is expanded beside it. The results of a search
 * lie over that page until one of them is opened or the search is emptied.
 */
export function useCodeNavigation({ fullChapters, q, setFocusRequest }: CodeNavigationOptions) {
  const location = useLocation();
  const navigate = useNavigate();
  const { chapter, section, missing } = useMemo(() => findInAddress(fullChapters, location), [fullChapters, location]);
  const activeAnchorId = section ? location.hash.slice(1) : '';
  const [searching, setSearching] = useState(false);
  const [inlineAllChildren, setInlineAllChildren] = useState(false);
  const [expandedChapters, setExpandedChapters] = useState<Record<number, boolean>>({});
  const [expandedSections, setExpandedSections] = useState<Record<number, boolean>>({});

  // The table of contents opens at the page that is shown, and stays as the reader leaves it after that.
  const shown = section ? `s${section.id}` : chapter ? `c${chapter.id}` : '';
  const [openedFor, setOpenedFor] = useState('');
  if (openedFor !== shown) {
    setOpenedFor(shown);
    setInlineAllChildren(false);
    if (chapter) setExpandedChapters((now) => ({ ...now, [chapter.id]: true }));
    if (section) {
      const path = [section, ...(section.ancestors || [])].map(({ id }) => [id, true] as const);
      setExpandedSections((now) => ({ ...now, ...Object.fromEntries(path) }));
    }
  }
  if (searching && !q.trim()) setSearching(false);

  // Where the link that opened this page leads, once there is something to scroll to.
  const loaded = fullChapters.length > 0;
  useEffect(() => {
    if (loaded && window.location.hash) scrollToAnchor(window.location.hash.slice(1));
  }, [loaded]);

  const arrive = useCallback((anchorId: string) => {
    if (anchorId) scrollToAnchor(anchorId);
    else setFocusRequest((n) => n + 1);
  }, [setFocusRequest]);
  useOnMove((to) => {
    setSearching(false);
    if (to.pathname.startsWith('/codification')) arrive(to.hash.slice(1));
  });

  const open = useCallback((to: string) => {
    setSearching(false);
    setInlineAllChildren(false);
    if (window.location.pathname + window.location.hash !== to) void navigate(to);
    else arrive(window.location.hash.slice(1)); // pressed again, or behind the results of a search
  }, [navigate, arrive]);

  const openOverview = useCallback(() => open('/codification'), [open]);
  const openChapter = useCallback((chap: CodeChapter) => open(codeAddress(fullChapters, chap)), [open, fullChapters]);
  const openSection = useCallback((sec: SectionTarget, anchorId: string | null = '') => {
    open(codeAddress(fullChapters, sec) + (anchorId ? `#${anchorId}` : ''));
    if (!anchorId) document.getElementById('code-lib-reader-top')?.scrollIntoView({ behavior: scrollBehavior(), block: 'start' });
  }, [open, fullChapters]);

  const toggleSectionExpand = useCallback((secId: number, openState: boolean) => {
    setExpandedSections((prev) => ({ ...prev, [secId]: openState }));
  }, []);

  const page: ViewMode = section ? 'section' : chapter ? 'chapter' : 'overview';
  return {
    notFound: missing,
    viewMode: searching ? 'search' as const : page,
    showSearch: useCallback(() => setSearching(true), []),
    activeChapterId: chapter?.id ?? null,
    activeSectionId: section?.id ?? null,
    activeAnchorId,
    inlineAllChildren,
    setInlineAllChildren,
    expandedChapters,
    setExpandedChapters,
    expandedSections,
    setExpandedSections,
    openOverview,
    openChapter,
    openSection,
    toggleSectionExpand,
  };
}
