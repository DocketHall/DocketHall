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
      <div className="between u-items-flex-start u-border-bottom-2px-solid-slate-300 u-pb-75 u-mb-100">
        <div>
          <div className="muted u-fs-85 u-text-transform-uppercase u-tracking-p04em">
            Chapter {activeChapter.code_prefix}
          </div>
          <ReaderHeading ref={headingRef} tabIndex={-1} className="u-m-p25rem-0-0 u-fs-125">{activeChapter.title}</ReaderHeading>
          {activeChapter.description && <p className="muted u-m-p25rem-0-0">{activeChapter.description}</p>}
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
                className="link-btn u-fs-90 u-fw-500"
                onClick={() => openSection(withChapter(s, activeChapter))}
              >
                Sec. {s.section_number}. {s.title}
                {(s.children || []).length > 0 ? ` (${s.children.length})` : ''}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="u-display-grid u-gap-200 u-mt-125">
        {(activeChapter.sections || []).map((sec) =>
          renderContinuousSection(sec, activeChapter, allSectionsMap, q, copiedKey, copySectionLink, openSection, companionIds, 0),
        )}
      </div>
    </div>
  );
}
