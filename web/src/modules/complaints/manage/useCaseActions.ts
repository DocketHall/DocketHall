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

import { useState } from 'react';
import { api } from '../../../core/api.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { focusElement } from '../../../core/useViewFocus.js';
import { editedFields } from '../../../core/recordForm.js';
import { emptyNov } from './caseForms.js';
import type { FormEvent, RefObject } from 'react';
import type { useToast } from '../../../core/toast.jsx';
import type { UserPayload } from '../../../core/types.js';
import type { useCaseDrafts } from './useCaseDrafts.js';
import type { useCaseSelection } from './useCaseSelection.js';
import type { Complaint, Thrown, WorkOrder } from '../types.js';

/** Save, notice of violation, work order and delete for the open case. */
export function useCaseActions({ me, selection, drafts, closeCase, loadAll, setTab, showToast, detailHeadingRef, pageHeadingRef }: {
  me?: UserPayload | null;
  selection: ReturnType<typeof useCaseSelection>;
  drafts: ReturnType<typeof useCaseDrafts>;
  closeCase: () => void;
  loadAll: () => unknown;
  setTab: (tab: string) => void;
  showToast: ReturnType<typeof useToast>;
  detailHeadingRef: RefObject<HTMLElement | null>;
  pageHeadingRef: RefObject<HTMLElement | null>;
}) {
  const { selected, edit, selectedIdRef, applyCase } = selection;
  const { novForm, setNovForm, setShowNov, setError } = drafts;
  const [saving, setSaving] = useState(false);
  const [issuingNov, setIssuingNov] = useState(false);
  const [creatingWo, setCreatingWo] = useState(false);

  async function handleSaveCase(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!selected || !edit) return;
    const changes = editedFields(edit.base, edit.form);
    if (!Object.keys(changes).length) {
      showToast('No changes to save', 'ok');
      return;
    }
    setSaving(true);
    setError('case', null);
    try {
      const updated = await api<Complaint>(`/api/complaints/${selected.id}`, {
        method: 'PATCH',
        body: JSON.stringify(changes),
      });
      applyCase(updated, changes);
      showToast('Complaint updated', 'ok');
      await loadAll();
    } catch (err) {
      setError('case', err);
    } finally {
      setSaving(false);
    }
  }

  async function handleIssueNov(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!selected || issuingNov) return;
    setIssuingNov(true);
    setError('nov', null);
    try {
      const updated = await api<Complaint>(`/api/complaints/${selected.id}/nov`, {
        method: 'POST',
        body: JSON.stringify({
          issuing_official: novForm.issuing_official,
          violation_datetime: [novForm.violation_date, novForm.violation_time].filter(Boolean).join('T'),
          observed_violation: novForm.observed_violation,
          required_action: novForm.required_action,
          compliance_deadline: novForm.compliance_deadline,
        }),
      });
      if (selectedIdRef.current === updated.id) {
        applyCase(updated);
        setShowNov(false);
        setNovForm(emptyNov(me));
        // The notice form, with the pressed button, has just closed.
        setTimeout(() => focusElement(detailHeadingRef.current), 0);
      }
      showToast('Notice of Violation issued', 'ok');
      await loadAll();
    } catch (err) {
      setError('nov', err);
    } finally {
      setIssuingNov(false);
    }
  }

  async function handleCreateWorkOrder() {
    setCreatingWo(true);
    try {
      const wo = await api<WorkOrder>('/api/complaints/work-orders', {
        method: 'POST',
        body: JSON.stringify({
          source_complaint_id: selected!.id,
          category: 'Other',
          location: selected!.subject_property_address || '',
          description: `From ${selected!.complaint_number}: ${selected!.conduct_description}`.slice(0, 5000), // the most a work order takes
          assigned_crew: 'Public Works',
        }),
      });
      showToast(`Created Work Order ${wo.work_order_number}`, 'ok');
      setTab('work_orders');
      // The pressed button leaves with the case panel.
      setTimeout(() => focusElement(pageHeadingRef.current), 0);
    } catch (err) {
      setError('case', err);
    } finally {
      setCreatingWo(false);
    }
  }

  async function handleDeleteCase(c: Complaint) {
    if (!(await confirmAction(`Delete complaint ${c.complaint_number}?`))) return;
    try {
      await api(`/api/complaints/${c.id}`, { method: 'DELETE' });
      showToast('Complaint deleted', 'ok');
      closeCase();
      await loadAll();
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to delete complaint', 'error');
    }
  }

  return { saving, issuingNov, creatingWo, handleSaveCase, handleIssueNov, handleCreateWorkOrder, handleDeleteCase };
}
