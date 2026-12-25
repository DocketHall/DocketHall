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
import type { CodeChapter, OpenSection, TreeSection, ViewMode } from '../types.js';

interface BreadcrumbsProps {
  viewMode: ViewMode;
  activeChapter: CodeChapter | null | undefined;
  activeSection: TreeSection | null | undefined;
  sectionById: Map<number, TreeSection>;
  q: string;
  openOverview: () => void;
  openChapter: (chapter: CodeChapter) => void;
  openSection: OpenSection;
}

export default function Breadcrumbs({
  viewMode,
  activeChapter,
  activeSection,
  sectionById,
  q,
  openOverview,
  openChapter,
  openSection,
}: BreadcrumbsProps) {
  return (
    <nav className="page-breadcrumb cluster-center ruled small-text gap-below code-lib-no-print" aria-label="Code navigation breadcrumbs">
      <button type="button" className="link-btn" onClick={openOverview}>
        Code of Ordinances
      </button>
      {(viewMode === 'chapter' || viewMode === 'section') && activeChapter && (
        <>
          <span aria-hidden="true">›</span>
          <button type="button" className="link-btn" onClick={() => openChapter(activeChapter)}>
            {activeChapter.code_prefix} — {activeChapter.title}
          </button>
        </>
      )}
      {viewMode === 'section' && activeSection && (activeSection.ancestors || []).map((anc) => (
        <React.Fragment key={anc.id}>
          <span aria-hidden="true">›</span>
          <button
            type="button"
            className="link-btn"
            onClick={() => openSection(sectionById.get(anc.id) || { ...anc, chapter_id: activeSection.chapter_id, chapter_prefix: activeSection.chapter_prefix, chapter_title: activeSection.chapter_title })}
          >
            {anc.section_number} — {anc.title}
          </button>
        </React.Fragment>
      ))}
      {viewMode === 'section' && activeSection && (
        <>
          <span aria-hidden="true">›</span>
          <strong>Sec. {activeSection.section_number}</strong>
        </>
      )}
      {viewMode === 'search' && (
        <>
          <span aria-hidden="true">›</span>
          <strong>Search: “{q.trim()}”</strong>
        </>
      )}
    </nav>
  );
}
