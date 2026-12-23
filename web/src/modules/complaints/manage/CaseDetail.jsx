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
import CaseForm from './CaseForm.jsx';
import CaseMessages from './CaseMessages.jsx';
import CaseReinspections from './CaseReinspections.jsx';
import CaseSummary from './CaseSummary.jsx';
import NovForm from './NovForm.jsx';

/** The open case panel beside the queue. Its drafts and busy flags live in the page. */
export default function CaseDetail({
  selection, drafts, caseActions, documentActions, entryActions,
  codeSections, codeSectionsFailed, novOn, workOrdersOn, canViewPrivate, headingRef, onClose,
}) {
  const { selected, editForm, setEditForm } = selection;
  const { showNov, setShowNov, errors } = drafts;
  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12, minWidth: 0 }}>
      <CaseSummary selected={selected} canViewPrivate={canViewPrivate} headingRef={headingRef} onClose={onClose} />

      <CaseForm
        selected={selected}
        editForm={editForm}
        setEditForm={setEditForm}
        codeSections={codeSections}
        codeSectionsFailed={codeSectionsFailed}
        error={errors.case}
        novOn={novOn}
        workOrdersOn={workOrdersOn}
        showNov={showNov}
        setShowNov={setShowNov}
        actions={caseActions}
      />

      {novOn && showNov && (
        <NovForm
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
        actions={entryActions}
      />

      <CaseDocuments
        selected={selected}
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
