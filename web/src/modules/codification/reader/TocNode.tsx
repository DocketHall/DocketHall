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
import type { Dispatch, SetStateAction } from 'react';
import type { CodeChapter, CodeSection, OpenSection, SubsectionEntry, TreeSection, ViewMode } from '../types.js';

interface TocSubsectionsProps {
  subs: SubsectionEntry[];
  section: TreeSection;
  isSecActive: boolean;
  activeAnchorId: string;
  onSelectSection: OpenSection;
}

function TocSubsections({ subs, section: enriched, isSecActive, activeAnchorId, onSelectSection }: TocSubsectionsProps) {
  return (
    <div className="indent-rule stack-sm">
      {subs.map((sub) => (
        <button
          key={sub.id}
          type="button"
          className={`code-toc-link${isSecActive && activeAnchorId === sub.id ? ' active' : ''}`}
          aria-current={isSecActive && activeAnchorId === sub.id ? 'true' : undefined}
          onClick={() => onSelectSection(enriched, sub.id)}
        >
          <span>{sub.number}</span> {sub.label}
        </button>
      ))}
    </div>
  );
}

interface TocNodeProps {
  sec: CodeSection;
  chapter: CodeChapter;
  activeSectionId: number | null;
  activeAnchorId: string;
  viewMode: ViewMode;
  searchQuery: string;
  expandedSections: Record<number, boolean>;
  setExpandedSections: Dispatch<SetStateAction<Record<number, boolean>>>;
  subsectionTocCache: Map<number, SubsectionEntry[]>;
  onSelectSection: OpenSection;
  onToggleExpand: (sectionId: number, open: boolean) => void;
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
}: TocNodeProps) {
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
    <div>
      <div className="inline-group align-top">
        {isExpandable ? (
          <button
            type="button"
            className="code-toc-caret"
            aria-label={isOpen ? `Collapse ${sec.section_number}` : `Expand ${sec.section_number}`}
            aria-expanded={isOpen}
            onClick={() => onToggleExpand(sec.id, !isOpen)}
          >
            <span aria-hidden="true">{isOpen ? '▾' : '▸'}</span>
          </button>
        ) : (
          <span className="code-toc-caret" />
        )}
        <button
          type="button"
          className={`code-toc-link${isSecActive ? ' active' : ''}`}
          aria-current={isSecActive && !activeAnchorId ? 'true' : undefined}
          onClick={() => {
            if (hasChildren) {
              setExpandedSections((prev) => ({ ...prev, [sec.id]: true }));
            }
            onSelectSection(enriched);
          }}
        >
          <strong>{formatNodePrefix(sec)}</strong> {sec.title}
          {hasChildren && <span className="muted gap-left">({children.length})</span>}
        </button>
      </div>

      {isOpen && hasChildren && (
        <div className="indent-rule">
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
