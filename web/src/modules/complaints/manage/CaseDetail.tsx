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

import CaseDocuments from './CaseDocuments.jsx';
import type { useCodeSections } from './useCodeSections.js';
import CaseForm from './CaseForm.jsx';
import CaseMessages from './CaseMessages.jsx';
import CaseReinspections from './CaseReinspections.jsx';
import CaseSummary from './CaseSummary.jsx';
import NovForm from './NovForm.jsx';
import type { Ref } from 'react';
import type { useCaseActions } from './useCaseActions.js';
import type { useCaseDrafts } from './useCaseDrafts.js';
import type { useCaseSelection } from './useCaseSelection.js';
import type { useCaseEntryActions } from './useCaseEntryActions.js';
import type { useDocumentActions } from './useDocumentActions.js';
import type { CodeSection } from '../types.js';

/** The open case panel beside the queue. Its drafts and busy flags live in the page. */
export default function CaseDetail({
  selection, drafts, caseActions, documentActions, entryActions,
  codeSections, codeLoad, novOn, workOrdersOn, canDelete, canViewPrivate, headingRef, onClose,
}: {
  selection: ReturnType<typeof useCaseSelection>;
  drafts: ReturnType<typeof useCaseDrafts>;
  caseActions: ReturnType<typeof useCaseActions>;
  documentActions: ReturnType<typeof useDocumentActions>;
  entryActions: ReturnType<typeof useCaseEntryActions>;
  codeSections: CodeSection[];
  codeLoad: ReturnType<typeof useCodeSections>['codeLoad'];
  novOn: boolean;
  workOrdersOn: boolean;
  canDelete: boolean;
  canViewPrivate: boolean;
  headingRef: Ref<HTMLHeadingElement>;
  onClose: () => void;
}) {
  // The page shows this panel only while a case and its form are set.
  const selected = selection.selected!;
  const editForm = selection.editForm!;
  const { setEditForm } = selection;
  const { showNov, setShowNov, errors } = drafts;
  return (
    <div className="card stack shrinkable">
      <CaseSummary selected={selected} canViewPrivate={canViewPrivate} headingRef={headingRef} onClose={onClose} />

      <CaseForm
        selected={selected}
        editForm={editForm}
        setEditForm={setEditForm}
        codeSections={codeSections}
        codeLoad={codeLoad}
        error={errors.case}
        novOn={novOn}
        workOrdersOn={workOrdersOn}
        canDelete={canDelete}
        showNov={showNov}
        setShowNov={setShowNov}
        actions={caseActions}
      />

      {novOn && showNov && (
        <NovForm
          selected={selected}
          novForm={drafts.novForm}
          setNovForm={drafts.setNovForm}
          onSubmit={caseActions.handleIssueNov}
          busy={caseActions.issuingNov}
          error={errors.nov}
        />
      )}

      <CaseReinspections
        selected={selected}
        reinspForm={drafts.reinspForm}
        setReinspForm={drafts.setReinspForm}
        error={errors.reinsp}
        canDelete={canDelete}
        actions={entryActions}
      />

      <CaseDocuments
        selected={selected}
        canDelete={canDelete}
        docCategory={drafts.docCategory}
        setDocCategory={drafts.setDocCategory}
        docConfidential={drafts.docConfidential}
        setDocConfidential={drafts.setDocConfidential}
        actions={documentActions}
      />

      <CaseMessages
        selected={selected}
        msgText={drafts.msgText}
        setMsgText={drafts.setMsgText}
        msgInternal={drafts.msgInternal}
        setMsgInternal={drafts.setMsgInternal}
        error={errors.msg}
        actions={entryActions}
      />
    </div>
  );
}
