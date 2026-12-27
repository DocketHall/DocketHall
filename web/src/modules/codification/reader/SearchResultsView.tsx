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
import type { CodeChapter, OpenSection, PageHeadingProps, TreeSection } from '../types.js';
import { counted } from '../../../core/words.js';

function SearchHit({ sec, q, openSection }: { sec: TreeSection; q: string; openSection: OpenSection }) {
  const snippet = getSearchSnippet(sec, q);
  const pathPrefix = (sec.ancestors || []).map((a) => `${a.section_number} ${a.title}`).join(' › ');
  return (
    <button
      type="button"
      className="item surface"
      onClick={() => openSection(sec)}
    >
      {pathPrefix && (
        <div className="muted small-text">{pathPrefix}</div>
      )}
      <div className="strong">
        Sec. <HighlightText text={sec.section_number} query={q} /> — <HighlightText text={sec.title} query={q} />
      </div>
      {snippet && (
        <div className="muted small-text gap-above-sm flush-bottom">
          <HighlightText text={snippet} query={q} />
        </div>
      )}
    </button>
  );
}

interface SearchResultsViewProps extends PageHeadingProps {
  q: string;
  searchMatchCount: number;
  flatSearchHitsByChapter: { chapter: CodeChapter; hits: TreeSection[] }[];
  chapterById: Map<number, CodeChapter>;
  openChapter: (chapter: CodeChapter) => void;
  openSection: OpenSection;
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
}: SearchResultsViewProps) {
  return (
    <div>
      <ReaderHeading ref={headingRef} tabIndex={-1} className="feature-title flush-top">
        Search Results ({counted(searchMatchCount, 'section')})
      </ReaderHeading>
      {!flatSearchHitsByChapter.length ? (
        <EmptyState>No code sections match “{q.trim()}”.</EmptyState>
      ) : (
        <div className="stack-lg">
          {flatSearchHitsByChapter.map(({ chapter: ch, hits }) => (
            <div key={ch.id} className="ruled">
              <div className="small-text">
                <button type="button" className="link-btn" onClick={() => openChapter(chapterById.get(ch.id) || ch)}>
                  {ch.code_prefix} — {ch.title}
                </button>
              </div>
              <div className="list-grid gap-above-sm">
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
