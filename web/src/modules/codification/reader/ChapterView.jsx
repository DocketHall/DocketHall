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
import { renderContinuousSection } from './continuousSection.jsx';
import { withChapter } from './format.js';

export default function ChapterView({
  ReaderHeading,
  headingRef,
  activeChapter,
  allSectionsMap,
  q,
  copiedKey,
  copySectionLink,
  openSection,
  companionIds,
}) {
  return (
    <div>
      <div className="between cod-heading-row cod-rule cod-block-lg">
        <div>
          <div className="muted small-text cod-eyebrow">
            Chapter {activeChapter.code_prefix}
          </div>
          <ReaderHeading ref={headingRef} tabIndex={-1} className="cod-reader-title">{activeChapter.title}</ReaderHeading>
          {activeChapter.description && <p className="muted gap-above-sm flush-bottom">{activeChapter.description}</p>}
        </div>
        <button type="button" className="btn sm" onClick={() => window.print()}>Print Chapter</button>
      </div>

      {(activeChapter.sections || []).length > 0 && (
        <div className="code-lib-chap-index">
          <strong>Sections in this Chapter:</strong>
          <div className="code-lib-chap-index-grid">
            {(activeChapter.sections || []).map((s) => (
              <button
                key={s.id}
                type="button"
                className="link-btn small-strong"
                onClick={() => openSection(withChapter(s, activeChapter))}
              >
                Sec. {s.section_number}. {s.title}
                {(s.children || []).length > 0 ? ` (${s.children.length})` : ''}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="cod-section-list">
        {(activeChapter.sections || []).map((sec) =>
          renderContinuousSection(sec, activeChapter, allSectionsMap, q, copiedKey, copySectionLink, openSection, companionIds, 0),
        )}
      </div>
    </div>
  );
}
