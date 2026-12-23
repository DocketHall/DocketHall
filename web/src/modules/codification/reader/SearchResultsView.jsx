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
import { HighlightText, getSearchSnippet } from '../codeHelpers.jsx';

function SearchHit({ sec, q, openSection }) {
  const snippet = getSearchSnippet(sec, q);
  const pathPrefix = (sec.ancestors || []).map((a) => `${a.section_number} ${a.title}`).join(' › ');
  return (
    <button
      type="button"
      className="code-lib-search-hit"
      onClick={() => openSection(sec)}
    >
      {pathPrefix && (
        <div className="muted" style={{ fontSize: '.76rem', marginBottom: 2 }}>{pathPrefix}</div>
      )}
      <div style={{ fontWeight: 600 }}>
        Sec. <HighlightText text={sec.section_number} query={q} /> — <HighlightText text={sec.title} query={q} />
      </div>
      {snippet && (
        <div className="muted" style={{ fontSize: '.85rem', marginTop: 3 }}>
          <HighlightText text={snippet} query={q} />
        </div>
      )}
    </button>
  );
}

export default function SearchResultsView({
  ReaderHeading,
  headingRef,
  q,
  searchMatchCount,
  flatSearchHitsByChapter,
  chapterById,
  openChapter,
  openSection,
}) {
  return (
    <div>
      <ReaderHeading ref={headingRef} tabIndex={-1} style={{ marginTop: 0, fontSize: '1.3rem' }}>
        Search Results ({searchMatchCount} {searchMatchCount === 1 ? 'section' : 'sections'})
      </ReaderHeading>
      {!flatSearchHitsByChapter.length ? (
        <EmptyState>No code sections match “{q.trim()}”.</EmptyState>
      ) : (
        <div style={{ display: 'grid', gap: '1rem' }}>
          {flatSearchHitsByChapter.map(({ chapter: ch, hits }) => (
            <div key={ch.id} className="code-lib-search-group">
              <div className="code-lib-search-chap">
                <button type="button" className="link-btn" onClick={() => openChapter(chapterById.get(ch.id) || ch)}>
                  {ch.code_prefix} — {ch.title}
                </button>
              </div>
              <div style={{ display: 'grid', gap: '.5rem', marginTop: '.45rem' }}>
                {hits.map((sec) => (
                  <SearchHit key={sec.id} sec={sec} q={q} openSection={openSection} />
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
