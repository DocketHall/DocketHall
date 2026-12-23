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
import { formatNodePrefix } from './format.js';

function TocSubsections({ subs, section: enriched, isSecActive, activeAnchorId, onSelectSection }) {
  return (
    <div className="code-lib-toc-subs">
      {subs.map((sub) => (
        <button
          key={sub.id}
          type="button"
          className={`code-lib-toc-sub-btn${isSecActive && activeAnchorId === sub.id ? ' active' : ''}`}
          aria-current={isSecActive && activeAnchorId === sub.id ? 'true' : undefined}
          onClick={() => onSelectSection(enriched, sub.id)}
        >
          <span>{sub.number}</span> {sub.label}
        </button>
      ))}
    </div>
  );
}

export default function TocNode({
  sec,
  chapter,
  activeSectionId,
  activeAnchorId,
  viewMode,
  searchQuery,
  expandedSections,
  setExpandedSections,
  subsectionTocCache,
  onSelectSection,
  onToggleExpand,
}) {
  const children = Array.isArray(sec.children) ? sec.children : [];
  const hasChildren = children.length > 0;
  const subs = !hasChildren ? (subsectionTocCache.get(sec.id) || []) : [];
  const isExpandable = hasChildren || subs.length > 0;
  const isOpen = isExpandable && (Boolean(searchQuery.trim()) || !!expandedSections[sec.id]);
  const isSecActive = viewMode === 'section' && activeSectionId === sec.id;
  const enriched = {
    ...sec,
    chapter_id: chapter.id,
    chapter_prefix: chapter.code_prefix,
    chapter_title: chapter.title,
  };

  return (
    <div className="code-lib-toc-sec-wrap">
      <div className="code-lib-toc-row">
        {isExpandable ? (
          <button
            type="button"
            className="code-lib-toc-caret sm"
            aria-label={isOpen ? `Collapse ${sec.section_number}` : `Expand ${sec.section_number}`}
            aria-expanded={isOpen}
            onClick={() => onToggleExpand(sec.id, !isOpen)}
          >
            <span aria-hidden="true">{isOpen ? '▾' : '▸'}</span>
          </button>
        ) : (
          <span className="code-lib-toc-spacer" />
        )}
        <button
          type="button"
          className={`code-lib-toc-sec-btn${isSecActive ? ' active' : ''}`}
          aria-current={isSecActive && !activeAnchorId ? 'true' : undefined}
          onClick={() => {
            if (hasChildren) {
              setExpandedSections((prev) => ({ ...prev, [sec.id]: true }));
            }
            onSelectSection(enriched);
          }}
        >
          <strong>{formatNodePrefix(sec)}</strong> {sec.title}
          {hasChildren && <span className="code-lib-node-count">({children.length})</span>}
        </button>
      </div>

      {isOpen && hasChildren && (
        <div className="code-lib-toc-children code-lib-toc-nested">
          {children.map((child) => (
            <TocNode
              key={child.id}
              sec={child}
              chapter={chapter}
              activeSectionId={activeSectionId}
              activeAnchorId={activeAnchorId}
              viewMode={viewMode}
              searchQuery={searchQuery}
              expandedSections={expandedSections}
              setExpandedSections={setExpandedSections}
              subsectionTocCache={subsectionTocCache}
              onSelectSection={onSelectSection}
              onToggleExpand={onToggleExpand}
            />
          ))}
        </div>
      )}

      {isOpen && !hasChildren && subs.length > 0 && (
        <TocSubsections
          subs={subs}
          section={enriched}
          isSecActive={isSecActive}
          activeAnchorId={activeAnchorId}
          onSelectSection={onSelectSection}
        />
      )}
    </div>
  );
}
