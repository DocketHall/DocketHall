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
}) {
  const isOpen = Boolean(q.trim()) || !!expandedChapters[ch.id];
  const isChActive = viewMode === 'chapter' && activeChapterId === ch.id;
  return (
    <div className="code-lib-toc-chapter">
      <div className="code-lib-toc-row">
        <button
          type="button"
          className="code-lib-toc-caret"
          aria-label={isOpen ? `Collapse ${ch.code_prefix}` : `Expand ${ch.code_prefix}`}
          aria-expanded={isOpen}
          onClick={() => setExpandedChapters((prev) => ({ ...prev, [ch.id]: !isOpen }))}
        >
          <span aria-hidden="true">{isOpen ? '▾' : '▸'}</span>
        </button>
        <button
          type="button"
          className={`code-lib-toc-chap-btn${isChActive ? ' active' : ''}`}
          aria-current={isChActive ? 'true' : undefined}
          onClick={() => openChapter(ch)}
        >
          <span
            className="code-lib-chap-code"
            aria-hidden={redundantCodeHidden(ch)}
          >
            {ch.code_prefix}
          </span>{' '}
          <span>{ch.title}</span>
        </button>
      </div>

      {isOpen && (
        <div className="code-lib-toc-children">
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

/**
 * @param {{ fullChapters: any[], tocChapters: any[], loading: boolean, loadFailed: any, openOverview: () => void }
 *   & Omit<Parameters<typeof TocChapter>[0], 'chapter'>} props
 */
export default function TableOfContents({
  fullChapters,
  tocChapters,
  loading,
  loadFailed,
  openOverview,
  ...chapterProps
}) {
  const { viewMode, expandedChapters, setExpandedChapters } = chapterProps;
  const allExpanded = fullChapters.length > 0 && fullChapters.every((c) => !!expandedChapters[c.id]);
  const toggleAllChapters = () => {
    const next = {};
    if (!allExpanded) {
      for (const c of fullChapters) next[c.id] = true;
    }
    setExpandedChapters(next);
  };

  return (
    <aside id="code-lib-toc-sidebar" className="code-lib-toc card" aria-label="Code Table of Contents">
      <div className="code-lib-toc-header">
        <span>Table of Contents</span>
        {fullChapters.length > 0 && (
          <button
            type="button"
            className="link-btn"
            aria-expanded={allExpanded}
            style={{ fontSize: '.76rem', fontWeight: 500 }}
            onClick={toggleAllChapters}
          >
            {allExpanded ? 'Collapse all' : 'Expand all'}
          </button>
        )}
      </div>

      <button
        type="button"
        className={`code-lib-toc-root${viewMode === 'overview' ? ' active' : ''}`}
        aria-current={viewMode === 'overview' ? 'true' : undefined}
        onClick={openOverview}
      >
        Code of Ordinances
      </button>

      {loading ? (
        <p className="muted" role="status" style={{ fontSize: '.85rem', padding: '.5rem' }}>Loading code…</p>
      ) : !tocChapters.length ? (
        <p className="muted" style={{ fontSize: '.85rem', padding: '.5rem' }}>
          {loadFailed ? 'The contents could not be loaded.' : 'No matching sections.'}
        </p>
      ) : (
        <div className="code-lib-toc-tree">
          {tocChapters.map((ch) => (
            <TocChapter key={ch.id} chapter={ch} {...chapterProps} />
          ))}
        </div>
      )}
    </aside>
  );
}
