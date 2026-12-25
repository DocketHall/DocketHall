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
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import { formatDateOnly } from '../../../core/api.js';
import { StructuredCodeBody } from '../codeHelpers.jsx';
import ArchivedBadge from './ArchivedBadge.jsx';
import { useReaderAccount } from './readerAccount.js';
import { withChapter } from './format.js';
import type { ChapterRef, CodeSection, CopySectionLink, OpenSection, ReadingProps } from '../types.js';

function SectionToolbar({ sec, copied, copySectionLink, hasCompanion }: { sec: CodeSection; copied: boolean; copySectionLink: CopySectionLink; hasCompanion: boolean }) {
  const me = useReaderAccount();
  return (
    <div className="actions code-lib-no-print">
      <button type="button" className="btn sm" onClick={() => copySectionLink(sec.section_number)}>
        {copied ? 'Copied!' : 'Share'}
      </button>
      <a className="btn sm" href={`/api/codification/sections/${sec.id}/pdf`} target="_blank" rel="noreferrer">
        PDF
      <span className="sr-only"> (opens in new tab)</span></a>
      <ArchivedBadge sectionId={sec.id} sectionNumber={sec.section_number} />
      {hasCompanion && (
        <a className="btn sm" href={`/api/pdf/public/companions/codification/${sec.id}`} target="_blank" rel="noreferrer">
          Web page
        <span className="sr-only"> for Section {sec.section_number} (opens in new tab)</span></a>
      )}
      <RequestAccessibleVersionButton
        documentTitle={`City Code Section ${sec.section_number}`}
        documentUrl={`/code?sec=${encodeURIComponent(sec.section_number)}`}
        sourceType="codification"
        sourceId={sec.id}
        me={me}
      />
    </div>
  );
}

function SectionDates({ sec }: { sec: CodeSection }) {
  if (!sec.ordinance_ref && !sec.effective_date) return null;
  return (
    <div className="muted small-text gap-around">
      {sec.ordinance_ref && <>Ordinance: <strong>{sec.ordinance_ref}</strong></>}
      {sec.ordinance_ref && sec.effective_date && ' · '}
      {sec.effective_date && <>Effective: <strong>{formatDateOnly(sec.effective_date)}</strong></>}
    </div>
  );
}

function PdfOnlyNote({ sec, hasCompanion }: { sec: CodeSection; hasCompanion: boolean }) {
  return (
    <p className="muted">
      Full ordinance text is available in the{' '}
      <a href={`/api/codification/sections/${sec.id}/pdf`} target="_blank" rel="noreferrer">
        Official Section PDF
      <span className="sr-only"> (opens in new tab)</span></a>
      {hasCompanion && (
        <>{' '}or the{' '}<a href={`/api/pdf/public/companions/codification/${sec.id}`} target="_blank" rel="noreferrer">web page version<span className="sr-only"> for Section {sec.section_number} (opens in new tab)</span></a></>
      )}.
    </p>
  );
}

export function renderContinuousSection(
  sec: CodeSection,
  chapter: ChapterRef,
  allSectionsMap: ReadingProps['allSectionsMap'],
  q: string,
  copiedKey: string,
  copySectionLink: CopySectionLink,
  openSection: OpenSection,
  companionIds: Set<number>,
  depth = 0,
) {
  const token = `${sec.section_number}:`;
  const children = sec.children || [];
  const hasChildren = children.length > 0;
  const hasCompanion = companionIds?.has(sec.id);
  return (
    <article key={sec.id} className={`ruled${depth > 0 ? ' indent-rule' : ''}`}>
      {sec.article && depth === 0 && <div className="kicker">{sec.article}</div>}
      <div className="between">
        <h2 className={depth === 0 ? 'card-title' : 'panel-title flush'}>
          <button
            type="button"
            className="link-btn"
            onClick={() => openSection(withChapter(sec, chapter))}
          >
            {sec.node_type === 'article' || sec.node_type === 'division'
              ? `${sec.section_number} — ${sec.title}`
              : `Sec. ${sec.section_number}. — ${sec.title}`}
          </button>
        </h2>
        <SectionToolbar sec={sec} copied={copiedKey === token} copySectionLink={copySectionLink} hasCompanion={hasCompanion} />
      </div>
      <SectionDates sec={sec} />
      {sec.summary && (
        <div className="box-pad box-info gap-below"><strong>In Plain English:</strong> {sec.summary}</div>
      )}
      {sec.body ? (
        <StructuredCodeBody
          text={sec.body}
          sectionMap={allSectionsMap}
          currentSectionId={sec.id}
          tableContext={`Sec. ${sec.section_number} ${sec.title}`}
          onSelectSection={openSection}
          query={q}
          onCopyAnchor={(aid) => copySectionLink(sec.section_number, aid)}
        />
      ) : !hasChildren ? (
        <PdfOnlyNote sec={sec} hasCompanion={hasCompanion} />
      ) : null}

      {hasChildren && (
        <div className="stack-lg gap-above">
          {children.map((chNode) =>
            renderContinuousSection(chNode, chapter, allSectionsMap, q, copiedKey, copySectionLink, openSection, companionIds, depth + 1),
          )}
        </div>
      )}
    </article>
  );
}
