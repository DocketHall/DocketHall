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

import { useCallback, useEffect, useRef, useState } from 'react';
import LoadError from '../../../core/LoadError.jsx';
import { useLoad } from '../../../core/useLoad.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { validationError } from '../../../core/http.js';
import { announce } from '../../../core/announce.js';
import { DEFAULT_WORKFLOW_STEPS } from './constants.js';
import type { PermitType, StaffUser, TemplateStep } from '../detailTypes.js';
import { counted } from '../../../core/words.js';
import type { AssignableStaffOut } from '../../../core/apiTypes/index.js';

export default function WorkflowTemplateEditor({ permitType, onSave }: {
  permitType: PermitType; onSave: (next: TemplateStep[], was: TemplateStep[]) => Promise<unknown>;
}) {
  const steps = Array.isArray(permitType.workflow_template) ? permitType.workflow_template : [];
  const [stepName, setStepName] = useState('');
  const [dept, setDept] = useState('');
  const [assignee, setAssignee] = useState('');
  const [staff, setStaff] = useState<StaffUser[]>([]);
  const loadStaff = useCallback(async () => {
    const rows = await api<AssignableStaffOut[]>('/api/permits/staff-users');
    setStaff(Array.isArray(rows) ? rows : []);
  }, []);
  const { loadError: staffError, reload: reloadStaff } = useLoad(loadStaff);

  const [saveError, setSaveError] = useState<unknown>(null);
  /** Whether the new list of steps was saved. A refusal is shown with the steps. */
  const save = async (next: TemplateStep[]) => {
    setSaveError(null);
    try {
      await onSave(next, steps);
      return true;
    } catch (err) {
      setSaveError(err);
      return false;
    }
  };

  const addStep = async () => {
    if (!stepName.trim()) {
      setSaveError(validationError([{ loc: ['body', 'step_name'], msg: 'Enter a name for the step' }]));
      return;
    }
    const next = [
      ...steps,
      { step_name: stepName.trim(), department: dept.trim(), assigned_to: assignee.trim() },
    ];
    if (!(await save(next))) return;
    setStepName('');
    setDept('');
    setAssignee('');
  };

  const rootRef = useRef<HTMLDivElement>(null);
  const movedRef = useRef<{ name: string; at: number; dir: number } | null>(null);
  // Focus follows the step that moved, once its row is drawn in the new place.
  const focusMoved = () => {
    const moved = movedRef.current;
    if (!moved || steps[moved.at]?.step_name !== moved.name) return;
    movedRef.current = null;
    rootRef.current?.querySelector<HTMLElement>(`[aria-label="Move workflow step ${moved.at + 1} ${moved.dir < 0 ? 'up' : 'down'}"]`)?.focus();
  };
  useEffect(focusMoved);
  const moveStep = async (idx: number, dir: number) => {
    const target = idx + dir;
    if (target < 0 || target >= steps.length) return;
    const next = [...steps];
    [next[idx], next[target]] = [next[target], next[idx]];
    movedRef.current = { name: steps[idx].step_name, at: target, dir };
    if (!(await save(next))) {
      movedRef.current = null;
      return;
    }
    announce(`${steps[idx].step_name} moved to position ${target + 1} of ${steps.length}`);
  };

  return (
    <div ref={rootRef} className="divided stack-md">
      <div className="between">
        <div>Review Workflow Template</div>
        <button
          type="button"
          className="btn sm"
          onClick={async () => {
            if (steps.length && !(await confirmAction({ title: `Replace the ${counted(steps.length, 'step')} in this workflow with the default steps?`, message: 'New applications get the default steps. Permits already submitted keep theirs.', confirmLabel: 'Replace Steps', danger: true }))) return;
            await save(DEFAULT_WORKFLOW_STEPS);
          }}
        >
          Reset to Default
        </button>
      </div>
      {steps.length > 0 && (
        <div className="list-grid">
          {steps.map((s, idx) => (
            <div
              key={`${s.step_name}-${idx}`}
              className="between panel box-pad-sm"
            >
              <div>
                <strong>{idx + 1}. {s.step_name}</strong>
                {s.department ? <span className="muted"> · {s.department}</span> : null}
                {s.assigned_to ? <span className="muted"> · Assignee: {s.assigned_to}</span> : null}
              </div>
              <div className="item-actions">
                <BusyButton
                  type="button"
                  className="btn sm"
                  unavailable={idx === 0}
                  onClick={() => moveStep(idx, -1)}
                  aria-label={`Move workflow step ${idx + 1} up`}
                  title="Move up"
                >
                  &uarr;
                </BusyButton>
                <BusyButton
                  type="button"
                  className="btn sm"
                  unavailable={idx === steps.length - 1}
                  onClick={() => moveStep(idx, 1)}
                  aria-label={`Move workflow step ${idx + 1} down`}
                  title="Move down"
                >
                  &darr;
                </BusyButton>
                <button
                  type="button"
                  className="btn sm danger"
                  aria-label={`Remove workflow step ${idx + 1}`}
                  onClick={async () => {
                    if (!(await confirmAction({ title: `Remove the step "${s.step_name}"?`, message: 'New applications of this type will not get it. Permits already submitted keep theirs.', confirmLabel: 'Remove Step', danger: true }))) return;
                    await save(steps.filter((_, i) => i !== idx));
                  }}
                >
                  &times;
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
      <FormError error={saveError} />
      <div className="row">
        <label className="labelled-field">
          <span>Step</span>
          <input
            name="step_name"
            placeholder="e.g. Zoning Tech Check"
            value={stepName}
            onChange={(e) => setStepName(e.target.value)}
          />
        </label>
        <label className="labelled-field">
          <span>Department</span>
          <input
            placeholder="e.g. Zoning"
            value={dept}
            onChange={(e) => setDept(e.target.value)}
          />
        </label>
        <label className="labelled-field">
          <span>Default Assignee (optional)</span>
          <input
            placeholder="Username"
            list={`workflow-staff-${permitType.id}`}
            value={assignee}
            onChange={(e) => setAssignee(e.target.value)}
          />
        </label>
        <datalist id={`workflow-staff-${permitType.id}`}>
          {staff.map((u) => <option key={u.id} value={u.username}>{u.title || u.username}</option>)}
        </datalist>
        {staffError && <LoadError what="Staff names" message={staffError} onRetry={reloadStaff}>You can also type the username.</LoadError>}
        <button type="button" className="btn sm primary" onClick={addStep}>
          + Add Step
        </button>
      </div>
    </div>
  );
}
