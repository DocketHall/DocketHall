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
import { formatDate, formatDateOnly } from '../../../core/api.js';
import { StructuredCodeBody } from '../codeHelpers.jsx';
import SectionChildren, { type SectionChildrenProps } from './SectionChildren.jsx';
import SectionHeader from './SectionHeader.jsx';
import type { OpenSection, PageHeadingProps, TreeSection } from '../types.js';

function SectionMeta({ section: activeSection }: { section: TreeSection }) {
  if (!activeSection.ordinance_ref && !activeSection.effective_date && !activeSection.updated_at) return null;
  return (
    <div className="cluster muted small-text gap-below">
      {activeSection.ordinance_ref && <span>Ordinance: <strong>{activeSection.ordinance_ref}</strong></span>}
      {activeSection.effective_date && <span>Effective: <strong>{formatDateOnly(activeSection.effective_date)}</strong></span>}
      {activeSection.updated_at && <span>Updated: {formatDate(activeSection.updated_at)}</span>}
    </div>
  );
}

function NoExtractedText({ section: activeSection, companionIds }: { section: TreeSection; companionIds: Set<number> }) {
  return (
    <div className="surface box-pad">
      <p className="flush-top">
        Full codified text has not been extracted into HTML yet for Section {activeSection.section_number}.
      </p>
      <div className="actions">
        <a
          className="btn sm primary"
          href={`/api/codification/sections/${activeSection.id}/pdf`}
          target="_blank"
          rel="noreferrer"
        >
          Open Official Section PDF
        <span className="sr-only"> (opens in new tab)</span></a>
        {companionIds.has(activeSection.id) && (
          <a
            className="btn sm"
            href={`/api/pdf/public/companions/codification/${activeSection.id}`}
            target="_blank"
            rel="noreferrer"
          >
            Open Web Page Version
          <span className="sr-only"> for Section {activeSection.section_number} (opens in new tab)</span></a>
        )}
      </div>
    </div>
  );
}

interface PagerProps {
  prevSection: TreeSection | null;
  nextSection: TreeSection | null;
  openSection: OpenSection;
}

function Pager({ prevSection, nextSection, openSection }: PagerProps) {
  if (!prevSection && !nextSection) return null;
  return (
    <div className="between divided code-lib-no-print">
      <div>
        {prevSection && (
          <button type="button" className="btn sm" onClick={() => openSection(prevSection)}>
            <span aria-hidden="true">&larr;</span> Sec. {prevSection.section_number}: {prevSection.title}
          </button>
        )}
      </div>
      <div>
        {nextSection && (
          <button type="button" className="btn sm" onClick={() => openSection(nextSection)}>
            Sec. {nextSection.section_number}: {nextSection.title} <span aria-hidden="true">&rarr;</span>
          </button>
        )}
      </div>
    </div>
  );
}

interface SectionViewProps extends SectionChildrenProps, PageHeadingProps {
  prevSection: TreeSection | null;
  nextSection: TreeSection | null;
}

export default function SectionView({
  ReaderHeading,
  headingRef,
  prevSection,
  nextSection,
  ...childProps
}: SectionViewProps) {
  const { activeSection, allSectionsMap, q, copiedKey, copySectionLink, openSection, companionIds } = childProps;
  return (
    <div>
      <SectionHeader
        ReaderHeading={ReaderHeading}
        headingRef={headingRef}
        activeSection={activeSection}
        copiedKey={copiedKey}
        copySectionLink={copySectionLink}
        companionIds={companionIds}
      />

      <SectionMeta section={activeSection} />

      {activeSection.summary && (
        <div className="box-pad box-info gap-below">
          <strong>In Plain English:</strong> {activeSection.summary}
        </div>
      )}

      {activeSection.body && (
        <StructuredCodeBody
          text={activeSection.body}
          sectionMap={allSectionsMap}
          currentSectionId={activeSection.id}
          tableContext={`Sec. ${activeSection.section_number} ${activeSection.title}`}
          onSelectSection={openSection}
          query={q}
          onCopyAnchor={(aid) => copySectionLink(activeSection.section_number, aid)}
        />
      )}

      {(activeSection.children || []).length > 0 ? (
        <SectionChildren {...childProps} />
      ) : !activeSection.body ? (
        <NoExtractedText section={activeSection} companionIds={companionIds} />
      ) : null}

      {/* Previous / Next Navigation Footer */}
      <Pager prevSection={prevSection} nextSection={nextSection} openSection={openSection} />
    </div>
  );
}
