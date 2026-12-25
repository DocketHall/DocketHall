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

import React from 'react';
import TocNode from './TocNode.jsx';
import { redundantCodeHidden } from './format.js';
import type { CodeChapter, SubsectionEntry } from '../types.js';
import type { CodeNavigation } from './useCodeNavigation.js';

type TocNavigation = Pick<
  CodeNavigation,
  'viewMode' | 'activeChapterId' | 'activeSectionId' | 'activeAnchorId' | 'expandedChapters' | 'setExpandedChapters'
  | 'expandedSections' | 'setExpandedSections' | 'openChapter' | 'openSection' | 'toggleSectionExpand'
>;

interface TocChapterProps extends TocNavigation {
  chapter: CodeChapter;
  q: string;
  subsectionTocCache: Map<number, SubsectionEntry[]>;
}

function TocChapter({
  chapter: ch,
  q,
  viewMode,
  activeChapterId,
  activeSectionId,
  activeAnchorId,
  expandedChapters,
  setExpandedChapters,
  expandedSections,
  setExpandedSections,
  subsectionTocCache,
  openChapter,
  openSection,
  toggleSectionExpand,
}: TocChapterProps) {
  const isOpen = Boolean(q.trim()) || !!expandedChapters[ch.id];
  const isChActive = viewMode === 'chapter' && activeChapterId === ch.id;
  return (
    <div className="pad-below">
      <div className="inline-group align-top">
        <button
          type="button"
          className="code-toc-caret"
          aria-label={isOpen ? `Collapse ${ch.code_prefix}` : `Expand ${ch.code_prefix}`}
          aria-expanded={isOpen}
          onClick={() => setExpandedChapters((prev) => ({ ...prev, [ch.id]: !isOpen }))}
        >
          <span aria-hidden="true">{isOpen ? '▾' : '▸'}</span>
        </button>
        <button
          type="button"
          className={`code-toc-link strong${isChActive ? ' active' : ''}`}
          aria-current={isChActive ? 'true' : undefined}
          onClick={() => openChapter(ch)}
        >
          <span
            className="text-accent"
            aria-hidden={redundantCodeHidden(ch)}
          >
            {ch.code_prefix}
          </span>{' '}
          <span>{ch.title}</span>
        </button>
      </div>

      {isOpen && (
        <div className="indent-rule">
          {(ch.sections || []).map((sec) => (
            <TocNode
              key={sec.id}
              sec={sec}
              chapter={ch}
              activeSectionId={activeSectionId}
              activeAnchorId={activeAnchorId}
              viewMode={viewMode}
              searchQuery={q}
              expandedSections={expandedSections}
              setExpandedSections={setExpandedSections}
              subsectionTocCache={subsectionTocCache}
              onSelectSection={openSection}
              onToggleExpand={toggleSectionExpand}
            />
          ))}
        </div>
      )}
    </div>
  );
}

interface TableOfContentsProps extends Omit<TocChapterProps, 'chapter'> {
  fullChapters: CodeChapter[];
  tocChapters: CodeChapter[];
  loading: boolean;
  loadFailed: boolean;
  openOverview: () => void;
}

export default function TableOfContents({
  fullChapters,
  tocChapters,
  loading,
  loadFailed,
  openOverview,
  ...chapterProps
}: TableOfContentsProps) {
  const { viewMode, expandedChapters, setExpandedChapters } = chapterProps;
  const allExpanded = fullChapters.length > 0 && fullChapters.every((c) => !!expandedChapters[c.id]);
  const toggleAllChapters = () => {
    const next: Record<number, boolean> = {};
    if (!allExpanded) {
      for (const c of fullChapters) next[c.id] = true;
    }
    setExpandedChapters(next);
  };

  return (
    <aside id="code-lib-toc-sidebar" className="code-lib-toc card flush" aria-label="Code Table of Contents">
      <div className="between ruled kicker gap-below-sm">
        <h2 className="plain-heading">Table of Contents</h2>
        {fullChapters.length > 0 && (
          <button
            type="button"
            className="link-btn small-strong"
            aria-expanded={allExpanded}
            onClick={toggleAllChapters}
          >
            {allExpanded ? 'Collapse all' : 'Expand all'}
          </button>
        )}
      </div>

      <button
        type="button"
        className={`code-toc-link strong${viewMode === 'overview' ? ' active' : ''}`}
        aria-current={viewMode === 'overview' ? 'true' : undefined}
        onClick={openOverview}
      >
        Code of Ordinances
      </button>

      {loading ? (
        <p className="muted small-text box-pad-sm" role="status">Loading code…</p>
      ) : !tocChapters.length ? (
        <p className="muted small-text box-pad-sm">
          {loadFailed ? 'The contents could not be loaded.' : 'No matching sections.'}
        </p>
      ) : (
        <div className="stack-sm">
          {tocChapters.map((ch) => (
            <TocChapter key={ch.id} chapter={ch} {...chapterProps} />
          ))}
        </div>
      )}
    </aside>
  );
}
