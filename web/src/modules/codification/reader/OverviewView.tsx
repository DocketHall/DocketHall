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
import Tag from '../../../core/Tag.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { redundantCodeHidden, withChapter } from './format.js';
import NotFoundNote from '../../../core/NotFoundNote.jsx';
import LoadError from '../../../core/LoadError.jsx';
import type { CodeChapter, OpenSection, PageHeadingProps } from '../types.js';

interface ChapterCardProps {
  chapter: CodeChapter;
  openChapter: (chapter: CodeChapter) => void;
  openSection: OpenSection;
}

function ChapterCard({ chapter: ch, openChapter, openSection }: ChapterCardProps) {
  return (
    <div className="surface box-pad stack-md">
      <div className="between">
        <button type="button" className="link-btn card-title" onClick={() => openChapter(ch)}>
          <Tag
            tone="ok" className="gap-right nowrap"
            aria-hidden={redundantCodeHidden(ch)}
          >
            {ch.code_prefix}
          </Tag>
          {ch.title}
        </button>
        <span className="muted small-text nowrap">
          {(ch.sections || []).length} series
        </span>
      </div>
      {ch.description && <p className="muted small-text flush">{ch.description}</p>}
      <div className="link-list">
        {(ch.sections || []).slice(0, 6).map((sec) => (
          <button
            key={sec.id}
            type="button"
            className="link-btn small-text"
            onClick={() => openSection(withChapter(sec, ch))}
          >
            § {sec.section_number} {sec.title}
            {(sec.children || []).length > 0 ? ` (${sec.children.length})` : ''}
          </button>
        ))}
        {(ch.sections || []).length > 6 && (
          <button
            type="button"
            className="link-btn small-text"
            aria-label={`View all ${(ch.sections || []).length} sections in ${ch.title}`}
            onClick={() => openChapter(ch)}
          >
            View all {(ch.sections || []).length} sections <span aria-hidden="true">&rarr;</span>
          </button>
        )}
      </div>
    </div>
  );
}

interface OverviewViewProps extends PageHeadingProps {
  cityTitle: string;
  notFound: boolean;
  loading: boolean;
  loadFailed: boolean;
  loadCode: () => void;
  fullChapters: CodeChapter[];
  openChapter: (chapter: CodeChapter) => void;
  openSection: OpenSection;
}

export default function OverviewView({
  ReaderHeading,
  headingRef,
  cityTitle,
  notFound,
  loading,
  loadFailed,
  loadCode,
  fullChapters,
  openChapter,
  openSection,
}: OverviewViewProps) {
  return (
    <div>
      <div className="ruled gap-below">
        <ReaderHeading ref={headingRef} tabIndex={-1} className="gap-below-sm flush-top">
          {cityTitle ? `Code of Ordinances — ${cityTitle}` : 'Municipal Code of Ordinances'}
        </ReaderHeading>
        <p className="muted flush">
          Expand any chapter or section series with the pull-down arrows in the Table of Contents to browse individual provisions, cross-references, print copies, or the compiled City Code PDF.
        </p>
      </div>

      {notFound && <NotFoundNote what="part of the City Code" />}
      {loading ? (
        <p className="muted" role="status">Loading Code of Ordinances…</p>
      ) : loadFailed ? (
        <LoadError message="The Code of Ordinances could not be loaded. Check your connection and try again." onRetry={loadCode} />
      ) : !fullChapters.length ? (
        <EmptyState>No published code chapters are currently available.</EmptyState>
      ) : (
        <div className="card-grid">
          {fullChapters.map((ch) => (
            <ChapterCard key={ch.id} chapter={ch} openChapter={openChapter} openSection={openSection} />
          ))}
        </div>
      )}
    </div>
  );
}
