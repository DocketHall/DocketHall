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

import React, { useEffect, useRef, useState } from 'react';
import { usePageTitle } from '../../core/pageTitle.js';
import Breadcrumbs from './reader/Breadcrumbs.jsx';
import ChapterView from './reader/ChapterView.jsx';
import OverviewView from './reader/OverviewView.jsx';
import SearchResultsView from './reader/SearchResultsView.jsx';
import SearchStatus from './reader/SearchStatus.jsx';
import SectionView from './reader/SectionView.jsx';
import TableOfContents from './reader/TableOfContents.jsx';
import Toolbar from './reader/Toolbar.jsx';
import { ArchivedSections } from './reader/SectionPdfLink.jsx';
import { ReaderAccount } from './reader/readerAccount.js';
import { useCodeTree, useCompanionIds } from './reader/useCodeData.js';
import { useCodeNavigation } from './reader/useCodeNavigation.js';
import { useCodeSearch, useSearchMatches } from './reader/useCodeSearch.js';
import { useContentsExpansion } from './reader/useContentsExpansion.js';
import { useCopySectionLink } from './reader/useCopySectionLink.js';
import type { CodeChapter, TreeSection, ViewMode } from './types.js';

/** The open search term, and moving focus to a page that was just opened. */
function useReaderFocus() {
  const [q, setQ] = useState('');
  const headingRef = useRef<HTMLHeadingElement>(null);
  const [focusRequest, setFocusRequest] = useState(0);
  // Move focus into the page that was just opened, once its heading is on screen
  useEffect(() => {
    if (focusRequest) headingRef.current?.focus({ preventScroll: true });
  }, [focusRequest]);

  return { q, setQ, headingRef, setFocusRequest };
}

function pageName(viewMode: ViewMode, activeChapter: CodeChapter | null | undefined, activeSection: TreeSection | null | undefined) {
  if (viewMode === 'section' && activeSection) return `Sec. ${activeSection.section_number} ${activeSection.title}`;
  if (viewMode === 'chapter' && activeChapter) return `${activeChapter.code_prefix} ${activeChapter.title}`;
  return null;
}

function neighbours(ordered: TreeSection[], activeSection: TreeSection | null | undefined) {
  const activeIdx = activeSection ? ordered.findIndex((s) => s.id === activeSection.id) : -1;
  const prevSection = activeIdx > 0 ? ordered[activeIdx - 1] : null;
  const nextSection = activeIdx >= 0 && activeIdx < ordered.length - 1 ? ordered[activeIdx + 1] : null;
  return { prevSection, nextSection };
}

interface CodeLibraryViewerProps {
  branding?: { city_title?: string };
  me?: { email?: string } | null;
}

export default function CodeLibraryViewer({ branding = {}, me = null }: CodeLibraryViewerProps) {
  const ReaderHeading: 'h1' | 'h2' = 'h2';
  const [sidebarOpen, setSidebarOpen] = useState(() => (
    typeof window !== 'undefined' ? window.innerWidth >= 860 : true
  ));
  const { q, setQ, headingRef, setFocusRequest } = useReaderFocus();
  const cityTitle = (branding?.city_title || '').trim();

  const { companionIds, archivedEntries } = useCompanionIds();
  const {
    fullChapters,
    loading,
    loadFailed,
    loadCode,
    allSectionsMap,
    orderedReadableSections,
    chapterById,
    sectionById,
    totalNodeCount,
    subsectionTocCache,
  } = useCodeTree();
  const nav = useCodeNavigation({ fullChapters, q, setFocusRequest });
  const { viewMode, openOverview, openChapter, openSection } = nav;
  const { searchResults, searchFailed } = useCodeSearch(q, nav.showSearch);
  const { copiedKey, copySectionLink } = useCopySectionLink();

  const activeChapter = nav.activeChapterId ? chapterById.get(nav.activeChapterId) : null;
  const activeSection = nav.activeSectionId ? sectionById.get(nav.activeSectionId) : null;
  const expansion = useContentsExpansion(activeChapter, activeSection);
  const { prevSection, nextSection } = neighbours(orderedReadableSections, activeSection);

  usePageTitle(pageName(viewMode, activeChapter, activeSection));
  const { flatSearchHitsByChapter, searchMatchCount } = useSearchMatches(q, searchResults);

  const tocChapters = searchResults && q.trim() ? searchResults : fullChapters;
  const heading = { ReaderHeading, headingRef };
  const reading = { allSectionsMap, q, copiedKey, copySectionLink, openSection, companionIds };

  return (
    <ReaderAccount.Provider value={me}>
    <ArchivedSections.Provider value={archivedEntries}>
    <div className="stack">
      {/* Top Toolbar */}
      <Toolbar
        sidebarOpen={sidebarOpen}
        setSidebarOpen={setSidebarOpen}
        cityTitle={cityTitle}
        chapterCount={fullChapters.length}
        totalNodeCount={totalNodeCount}
        q={q}
        setQ={setQ}
      />

      {/* Main Split Workspace */}
      <div className={`code-lib-layout${sidebarOpen ? '' : ' toc-collapsed'}`}>
        {sidebarOpen && (
          <TableOfContents
            fullChapters={fullChapters}
            tocChapters={tocChapters}
            loading={loading}
            loadFailed={loadFailed}
            q={q}
            subsectionTocCache={subsectionTocCache}
            viewMode={viewMode}
            activeChapterId={nav.activeChapterId}
            activeSectionId={nav.activeSectionId}
            activeAnchorId={nav.activeAnchorId}
            expansion={expansion}
            openOverview={openOverview}
            openChapter={openChapter}
            openSection={openSection}
          />
        )}

        {/* Reading Pane */}
        <section id="code-lib-reader-top" className="card flush shrinkable" aria-label="City Code Reader">
          {/* Breadcrumbs */}
          <Breadcrumbs
            viewMode={viewMode}
            activeChapter={activeChapter}
            activeSection={activeSection}
            sectionById={sectionById}
            q={q}
            openOverview={openOverview}
            openChapter={openChapter}
            openSection={openSection}
          />

          <SearchStatus
            q={q}
            viewMode={viewMode}
            searchMatchCount={searchMatchCount}
            searchFailed={searchFailed}
            showSearch={nav.showSearch}
          />

          {/* MODE 1: SEARCH RESULTS */}
          {viewMode === 'search' && (searchResults || !searchFailed) && (
            <SearchResultsView
              {...heading}
              q={q}
              searchMatchCount={searchMatchCount}
              flatSearchHitsByChapter={flatSearchHitsByChapter}
              chapterById={chapterById}
              openChapter={openChapter}
              openSection={openSection}
            />
          )}

          {/* MODE 2: OVERVIEW / CODE COVER */}
          {viewMode === 'overview' && (
            <OverviewView
              {...heading}
              cityTitle={cityTitle}
              notFound={nav.notFound}
              loading={loading}
              loadFailed={loadFailed}
              loadCode={loadCode}
              fullChapters={fullChapters}
              openChapter={openChapter}
              openSection={openSection}
            />
          )}

          {/* MODE 3: FULL CHAPTER CONTINUOUS VIEW */}
          {viewMode === 'chapter' && activeChapter && (
            <ChapterView {...heading} {...reading} activeChapter={activeChapter} />
          )}

          {/* MODE 4: FOCUSED SECTION / SERIES VIEW */}
          {viewMode === 'section' && activeSection && (
            <SectionView
              {...heading}
              {...reading}
              activeSection={activeSection}
              activeChapter={activeChapter}
              prevSection={prevSection}
              nextSection={nextSection}
            />
          )}
        </section>
      </div>
    </div>
    </ArchivedSections.Provider>
    </ReaderAccount.Provider>
  );
}
