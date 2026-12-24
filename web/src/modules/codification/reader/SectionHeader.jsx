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
import ArchivedBadge from './ArchivedBadge.jsx';

function SourceLinks({ parentId, companionIds }) {
  return (
    <>
      {parentId && (
        <a
          className="btn sm"
          href={`/api/codification/sections/${parentId}/pdf`}
          target="_blank"
          rel="noreferrer"
        >
          Source PDF
        <span className="sr-only"> (opens in new tab)</span></a>
      )}
      {parentId && companionIds.has(parentId) && (
        <a
          className="btn sm"
          href={`/api/pdf/public/companions/codification/${parentId}`}
          target="_blank"
          rel="noreferrer"
        >
          Source Web Page
        <span className="sr-only"> (opens in new tab)</span></a>
      )}
    </>
  );
}

function SectionActions({ section: activeSection, copiedKey, copySectionLink, companionIds }) {
  return (
    <div className="actions code-lib-no-print" style={{ flexWrap: 'wrap', minWidth: 0 }}>
      <button
        type="button"
        className="btn sm"
        onClick={() => copySectionLink(activeSection.section_number)}
      >
        {copiedKey === `${activeSection.section_number}:` ? 'Link Copied!' : 'Share / Copy Link'}
      </button>
      <button type="button" className="btn sm" onClick={() => window.print()}>
        Print
      </button>
      <a
        className="btn sm primary"
        href={`/api/codification/sections/${activeSection.id}/pdf`}
        target="_blank"
        rel="noreferrer"
      >
        Section PDF
      <span className="sr-only"> (opens in new tab)</span></a>
      <ArchivedBadge sectionId={activeSection.id} sectionNumber={activeSection.section_number} />
      <RequestAccessibleVersionButton
        documentTitle={`City Code Section ${activeSection.section_number}`}
        documentUrl={`/code?sec=${encodeURIComponent(activeSection.section_number)}`}
        sourceType="codification"
        sourceId={activeSection.id}
      />
      {companionIds.has(activeSection.id) && (
        <a
          className="btn sm"
          href={`/api/pdf/public/companions/codification/${activeSection.id}`}
          target="_blank"
          rel="noreferrer"
        >
          Web page
        <span className="sr-only"> for Section {activeSection.section_number} (opens in new tab)</span></a>
      )}
      <SourceLinks parentId={activeSection.parent_pdf_section_id} companionIds={companionIds} />
    </div>
  );
}

export default function SectionHeader({
  ReaderHeading,
  headingRef,
  activeSection,
  copiedKey,
  copySectionLink,
  companionIds,
}) {
  return (
    <div className="between" style={{ alignItems: 'flex-start', borderBottom: '2px solid var(--cd-slate-300)', paddingBottom: '.75rem', marginBottom: '.85rem', gap: 10, flexWrap: 'wrap' }}>
      <div>
        <div className="muted" style={{ fontSize: '.84rem' }}>
          {activeSection.chapter_prefix} — {activeSection.chapter_title}
          {activeSection.article ? ` · ${activeSection.article}` : ''}
        </div>
        <ReaderHeading ref={headingRef} tabIndex={-1} style={{ margin: '.2rem 0 0', fontSize: '1.35rem' }}>
          {activeSection.node_type === 'article' || activeSection.node_type === 'division'
            ? `${activeSection.section_number} — ${activeSection.title}`
            : `Sec. ${activeSection.section_number}. — ${activeSection.title}`}
        </ReaderHeading>
      </div>
      <SectionActions section={activeSection} copiedKey={copiedKey} copySectionLink={copySectionLink} companionIds={companionIds} />
    </div>
  );
}
