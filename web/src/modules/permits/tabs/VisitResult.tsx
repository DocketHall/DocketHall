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
import { needsReason } from './visitReason.js';
import type { ChecklistEntry, Inspection, InspectionChanges } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';

/** How a visit came out. Staff enter it from the day of the visit on, and confirm a day an applicant asked for. */
export default function VisitResult({ ins, checklist, isManager, patchInspection }: {
  ins: Inspection; checklist: ChecklistEntry[]; isManager?: boolean;
  patchInspection: (ins: Inspection, body: InspectionChanges, opened?: Partial<Inspection>) => Promise<void>;
}) {
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const requested = ins.state === 'requested';
  if (!isManager) {
    return (
      <span className={`badge ${ins.result === 'passed' ? 'active' : (ins.result === 'failed' ? 'disabled' : 'draft')}`}>
        {ins.state_words}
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
          // The applicant is emailed at once, so ask for the reason first unless one is already recorded.
          if (!needsReason(result, checklist, ins.notes || '')) {
            await patchInspection(ins, { result });
            return;
          }
          // As it is now, not when the answer comes.
          const { notes } = ins;
          const reason = await askConfirm({
            title: 'What must be corrected?',
            message: `The applicant is emailed that ${ins.inspection_type} did not pass, with your answer.`,
            promptLabel: 'Reason',
            promptRequired: true,
            confirmLabel: 'Save and Email',
          });
          if (reason !== null) await patchInspection(ins, { result, notes: notes ? `${reason}\n${notes}` : reason }, { notes });
        }}
      >
        <option value="scheduled">{inWords('inspection_result', ins.result === 'scheduled' ? ins.state : 'scheduled')}</option>
        <option value="passed" disabled={toCome}>{inWords('inspection_result', 'passed')}</option>
        <option value="failed" disabled={toCome}>{inWords('inspection_result', 'failed')}</option>
        <option value="partial" disabled={toCome}>{inWords('inspection_result', 'partial')}</option>
        <option value="cancelled">{inWords('inspection_result', 'cancelled')}</option>
      </select>
      {requested && (
        <div className="gap-above-sm">
          <button type="button" className="btn sm primary" aria-label={`Confirm ${ins.inspection_type} visit`}
            onClick={() => patchInspection(ins, { accept_request: true })}>
            Confirm
          </button>
        </div>
      )}
      {confirmDialog}
    </>
  );
}
