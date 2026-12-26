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

import { todayIso } from '../../../core/api.js';
import { useConfirmDialog } from '../../../core/ConfirmDialog.jsx';
import { confirmOpenItems } from './openItems.js';
import type { ChecklistEntry, Inspection, InspectionChanges } from '../detailTypes.js';

// The server starts a note with this when the applicant wrote it.
const APPLICANT_NOTE = 'From the applicant: ';

/** How a visit came out. Staff enter it from the day of the visit on, and confirm a day an applicant asked for. */
export default function VisitResult({ ins, checklist, isManager, patchInspection }: {
  ins: Inspection; checklist: ChecklistEntry[]; isManager?: boolean;
  patchInspection: (ins: Inspection, body: InspectionChanges) => Promise<void>;
}) {
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const requested = ins.result === 'scheduled' && Boolean(ins.awaiting_confirmation);
  if (!isManager) {
    return (
      <span className={`badge ${ins.result === 'passed' ? 'active' : (ins.result === 'failed' ? 'disabled' : 'draft')}`}>
        {requested ? 'Requested — awaiting staff' : ins.result}
      </span>
    );
  }
  const toCome = Boolean(ins.scheduled_date) && ins.scheduled_date > todayIso();
  return (
    <>
      <select aria-label={`Result of ${ins.inspection_type}`}
        className="btn sm inline-select"
        value={ins.result}
        aria-describedby="inspection-autosave-hint"
        onChange={async (e) => {
          const result = e.target.value;
          if (result === 'passed' && !(await confirmOpenItems(ins.inspection_type, checklist))) return;
          // The applicant is emailed at once, so ask for the reason first unless one is already recorded.
          const unexplained = (result === 'failed' || result === 'partial')
            && !checklist.some((c) => c.status === 'fail') && (!ins.notes || ins.notes.startsWith(APPLICANT_NOTE));
          if (!unexplained) {
            await patchInspection(ins, { result });
            return;
          }
          const reason = await askConfirm({
            title: 'What must be corrected?',
            message: `The applicant is emailed that ${ins.inspection_type} did not pass, with your answer.`,
            promptLabel: 'Reason',
            promptRequired: true,
            confirmLabel: 'Save and Email',
          });
          if (reason !== null) await patchInspection(ins, { result, notes: ins.notes ? `${reason}\n${ins.notes}` : reason });
        }}
      >
        <option value="scheduled">{requested ? 'Requested' : 'Scheduled'}</option>
        <option value="passed" disabled={toCome}>Passed</option>
        <option value="failed" disabled={toCome}>Failed</option>
        <option value="partial" disabled={toCome}>Partial</option>
        <option value="cancelled">Cancelled</option>
      </select>
      {requested && (
        <div className="gap-above-sm">
          <button type="button" className="btn sm primary" aria-label={`Confirm ${ins.inspection_type} visit`}
            onClick={() => patchInspection(ins, { confirm: true })}>
            Confirm
          </button>
        </div>
      )}
      {confirmDialog}
    </>
  );
}
