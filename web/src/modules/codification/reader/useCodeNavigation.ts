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

import { useCallback, useEffect, useState } from 'react';
import { scrollBehavior } from '../../../core/a11y.js';
import { findChapter, findSection, pushCodeUrl, readTarget } from './codeUrl.js';
import { onLocationChange } from '../../../core/router.js';
import type { Dispatch, SetStateAction } from 'react';
import type { CodeChapter, SectionTarget, TreeSection, ViewMode } from '../types.js';

function scrollToAnchor(anchorId: string) {
  if (!anchorId) return;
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
  standalone: boolean;
  initialSection: string;
  fullChapters: CodeChapter[];
  sectionById: Map<number, TreeSection>;
  qRef: { current: string };
  setFocusRequest: Dispatch<SetStateAction<number>>;
}

export type CodeNavigation = ReturnType<typeof useCodeNavigation>;

/** Which page of the code is open, what is expanded, and the address that goes with it. */
export function useCodeNavigation({
  standalone,
  initialSection,
  fullChapters,
  sectionById,
  qRef,
  setFocusRequest,
}: CodeNavigationOptions) {
  const [viewMode, setViewMode] = useState<ViewMode>('overview');
  const [activeChapterId, setActiveChapterId] = useState<number | null>(null);
  const [activeSectionId, setActiveSectionId] = useState<number | null>(null);
  // Whether the address names a section or chapter that the code does not have.
  const [notFound, setNotFound] = useState(false);
  const [activeAnchorId, setActiveAnchorId] = useState('');
  const [inlineAllChildren, setInlineAllChildren] = useState(false);
  const [expandedChapters, setExpandedChapters] = useState<Record<number, boolean>>({});
  const [expandedSections, setExpandedSections] = useState<Record<number, boolean>>({});

  /** Show what the address bar names: a section, a chapter, or the overview. */
  const showFromUrl = useCallback((list: CodeChapter[]) => {
    const params = new URLSearchParams(window.location.search);
    const target = readTarget(standalone, initialSection, params);
    const hashAnchor = window.location.hash.replace(/^#/, '');
    setInlineAllChildren(false);
    setNotFound(false);

    const match = target ? findSection(list, target) : null;
    if (match) {
      const { chapter: ch, found } = match;
      setViewMode('section');
      setActiveChapterId(ch.id);
      setActiveSectionId(found.id);
      setActiveAnchorId(hashAnchor);
      setExpandedChapters((prev) => ({ ...prev, [ch.id]: true }));
      const expandMap = { [found.id]: true };
      for (const anc of found.ancestors || []) expandMap[anc.id] = true;
      setExpandedSections((prev) => ({ ...prev, ...expandMap }));
      if (hashAnchor) scrollToAnchor(hashAnchor);
      return;
    }

    const chTarget = (standalone && (params.get('ch') || '').trim().toLowerCase()) || target;
    const foundCh = findChapter(list, chTarget);
    setActiveSectionId(null);
    setActiveAnchorId('');
    if (foundCh) {
      setViewMode('chapter');
      setActiveChapterId(foundCh.id);
      setExpandedChapters((prev) => ({ ...prev, [foundCh.id]: true }));
    } else {
      setNotFound(Boolean(chTarget));
      setViewMode(qRef.current ? 'search' : 'overview');
      setActiveChapterId(null);
    }
  }, [initialSection, standalone, qRef]);

  // Follow the address once the code has loaded, and again on Back and Forward
  useEffect(() => {
    if (!fullChapters.length) return undefined;
    showFromUrl(fullChapters);
    const onPop = () => {
      if (!standalone && !window.location.pathname.startsWith('/codification')) return;
      showFromUrl(fullChapters);
      setFocusRequest((n) => n + 1);
    };
    return onLocationChange(onPop);
  }, [fullChapters, showFromUrl, standalone, setFocusRequest]);

  const updateUrl = useCallback(
    (mode: ViewMode, chPrefix?: string, secNum?: string, anchorId: string | null = '') => {
      pushCodeUrl(standalone, mode, chPrefix, secNum, anchorId);
    }, [standalone]);

  const openOverview = useCallback(() => {
    setNotFound(false);
    setViewMode('overview');
    setActiveChapterId(null);
    setActiveSectionId(null);
    setActiveAnchorId('');
    setInlineAllChildren(false);
    updateUrl('overview');
    setFocusRequest((n) => n + 1);
  }, [updateUrl, setFocusRequest]);

  const openChapter = useCallback((chap: CodeChapter) => {
    if (!chap) return;
    setViewMode('chapter');
    setActiveChapterId(chap.id);
    setActiveSectionId(null);
    setActiveAnchorId('');
    setInlineAllChildren(false);
    setExpandedChapters((prev) => ({ ...prev, [chap.id]: true }));
    updateUrl('chapter', chap.code_prefix);
    setFocusRequest((n) => n + 1);
  }, [updateUrl, setFocusRequest]);

  const openSection = useCallback((secOrTarget: SectionTarget, anchorId: string | null = '') => {
    if (!secOrTarget) return;
    const sec = sectionById.get(secOrTarget.id) || secOrTarget;
    setViewMode('section');
    setActiveChapterId(sec.chapter_id);
    setActiveSectionId(sec.id);
    setActiveAnchorId(anchorId || '');
    setInlineAllChildren(false);
    setExpandedChapters((prev) => ({ ...prev, [sec.chapter_id]: true }));
    setExpandedSections((prev) => {
      const next = { ...prev, [sec.id]: true };
      for (const anc of sec.ancestors || []) next[anc.id] = true;
      return next;
    });
    updateUrl('section', sec.chapter_prefix, sec.section_number, anchorId);
    if (anchorId) {
      scrollToAnchor(anchorId);
    } else if (typeof window !== 'undefined') {
      setFocusRequest((n) => n + 1);
      const readerEl = document.getElementById('code-lib-reader-top');
      readerEl?.scrollIntoView({ behavior: scrollBehavior(), block: 'start' });
    }
  }, [sectionById, updateUrl, setFocusRequest]);

  const toggleSectionExpand = useCallback((secId: number, openState: boolean) => {
    setExpandedSections((prev) => ({ ...prev, [secId]: openState }));
  }, []);

  return {
    notFound,
    viewMode,
    setViewMode,
    activeChapterId,
    activeSectionId,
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
