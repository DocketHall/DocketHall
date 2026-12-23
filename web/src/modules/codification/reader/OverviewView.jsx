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
import EmptyState from '../../../core/EmptyState.jsx';
import { redundantCodeHidden, withChapter } from './format.js';

function ChapterCard({ chapter: ch, openChapter, openSection }) {
  return (
    <div className="code-lib-chapter-card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8 }}>
        <button type="button" className="link-btn" style={{ fontSize: '1.02rem' }} onClick={() => openChapter(ch)}>
          <span
            className="badge active"
            aria-hidden={redundantCodeHidden(ch)}
            style={{ marginRight: 6, whiteSpace: 'nowrap', flexShrink: 0 }}
          >
            {ch.code_prefix}
          </span>
          {ch.title}
        </button>
        <span className="muted" style={{ fontSize: '.8rem', whiteSpace: 'nowrap' }}>
          {(ch.sections || []).length} series
        </span>
      </div>
      {ch.description && <p className="muted" style={{ fontSize: '.86rem', margin: '.35rem 0' }}>{ch.description}</p>}
      <div className="code-lib-chap-quick-secs">
        {(ch.sections || []).slice(0, 6).map((sec) => (
          <button
            key={sec.id}
            type="button"
            className="link-btn"
            style={{ fontSize: '.84rem', fontWeight: 400 }}
            onClick={() => openSection(withChapter(sec, ch))}
          >
            § {sec.section_number} {sec.title}
            {(sec.children || []).length > 0 ? ` (${sec.children.length})` : ''}
          </button>
        ))}
        {(ch.sections || []).length > 6 && (
          <button
            type="button"
            className="link-btn"
            style={{ fontSize: '.82rem' }}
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

export default function OverviewView({
  ReaderHeading,
  headingRef,
  cityTitle,
  loading,
  loadFailed,
  loadCode,
  fullChapters,
  openChapter,
  openSection,
}) {
  return (
    <div>
      <div className="code-lib-cover">
        <ReaderHeading ref={headingRef} tabIndex={-1} style={{ margin: '0 0 .35rem' }}>
          {cityTitle ? `Code of Ordinances — ${cityTitle}` : 'Municipal Code of Ordinances'}
        </ReaderHeading>
        <p className="muted" style={{ margin: 0 }}>
          Expand any chapter or section series with the pull-down arrows in the Table of Contents to browse individual provisions, cross-references, print copies, or the compiled City Code PDF.
        </p>
      </div>

      {loading ? (
        <p className="muted" role="status">Loading Code of Ordinances…</p>
      ) : loadFailed ? (
        <div className="error-msg" role="alert">
          The Code of Ordinances could not be loaded. Check your connection and try again.{' '}
          <button type="button" className="btn sm" onClick={loadCode}>Try again</button>
        </div>
      ) : !fullChapters.length ? (
        <EmptyState>No published code chapters are currently available.</EmptyState>
      ) : (
        <div className="code-lib-chapter-grid">
          {fullChapters.map((ch) => (
            <ChapterCard key={ch.id} chapter={ch} openChapter={openChapter} openSection={openSection} />
          ))}
        </div>
      )}
    </div>
  );
}
