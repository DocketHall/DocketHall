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

import { useEffect, useEffectEvent, type FormEvent } from 'react';
import type { FormField, FormSubmission } from '../../types.js';
import type { useFormsData } from './useFormsData.js';
import { api, missingError } from '../../../../core/api.js';
import { refresh } from '../../../../core/loaded.js';
import { changedFields } from '../../../../core/formFields.js';
import { announce } from '../../../../core/announce.js';
import { useDetailFromUrl } from '../../../../core/useDetailFromUrl.js';
import { EMPTY_FORM, formToDraft, draftPayload, otherDates } from './constants.js';

/** What the parts of the Forms screen read: its data and what can be done with it. */
export type FormsVm = ReturnType<typeof useFormsData> & ReturnType<typeof useFormsEditor>;

export function useFormsEditor(state: ReturnType<typeof useFormsData>) {
  const { responses, forms, allForms, editId, editingId, populateEditDraft, tab, setTab, fLabel, fSection, fType, fReq, fNotBefore, setFNotBefore, fOptionList, setFormDraft, editingFieldIdx, setEditingFieldIdx, setFLabel, setFOptionList, setFReq, setFSection, setFType, resetFieldBuilder, setEditingId, setEditingForm, setSaveError, busy, formDraft, setBusy, editingForm, showToast } = state;
  const updateSubmission = async (id: number, change: Partial<FormSubmission>, opened?: Partial<FormSubmission>) => {
    await api(`/api/forms/submissions/${id}`, { method: 'PATCH', body: JSON.stringify(change), opened });
    responses.change((rows) => rows.map((row) => (row.id === id ? { ...row, ...change } : row)));
  };

  const buildDraftField = (current: FormField[], index: number) => {
    const existing = current[index];
    const base = fLabel.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40)
      || `field_${index + 1}`;
    // Two questions with one label need keys of their own, for a date rule to say which it means.
    const key = existing?.key || (current.some((f) => f.key === base) ? `${base}_${index + 1}` : base);
    const fld: FormField = {
      ...(existing || {}),
      key,
      section: fSection.trim() || 'Form Details',
      label: fLabel.trim(),
      type: fType,
      required: fReq,
    };
    if (fType === 'select' || fType === 'radio') {
      fld.options = fOptionList.map((s) => s.trim()).filter(Boolean);
    } else {
      delete fld.options;
    }
    if (fType === 'date' && otherDates(current, index).some((f) => f.key === fNotBefore)) fld.not_before = fNotBefore;
    else delete fld.not_before;
    return fld;
  };

  const commitDraftField = () => {
    setSaveError(null);
    if (!fLabel.trim()) {
      setSaveError(missingError('label'));
      return;
    }
    setFormDraft((d) => {
      const current = Array.isArray(d.fields) ? d.fields : [];
      if (editingFieldIdx !== null && editingFieldIdx >= 0 && editingFieldIdx < current.length) {
        const updated = current.map((item, idx) => (idx === editingFieldIdx ? buildDraftField(current, idx) : item));
        return { ...d, fields: updated };
      }
      return { ...d, fields: [...current, buildDraftField(current, current.length)] };
    });
    setEditingFieldIdx(null);
    setFLabel('');
    setFOptionList(['', '']);
    setFReq(false);
    setFNotBefore('');
  };

  const startEditField = (fld: FormField, idx: number) => {
    setEditingFieldIdx(idx);
    setFSection(fld.section || 'Form Details');
    setFLabel(fld.label || '');
    setFType(fld.type || 'text');
    const existingOpts = Array.isArray(fld.options) ? fld.options.filter(Boolean) : [];
    setFOptionList(existingOpts.length >= 2 ? existingOpts : [...existingOpts, ...Array<string>(2 - existingOpts.length).fill('')]);
    setFReq(Boolean(fld.required));
    setFNotBefore(fld.not_before || '');
  };

  const removeField = (idx: number) => {
    if (editingFieldIdx === idx) resetFieldBuilder();
    // The question being edited moves up when an earlier one is removed.
    else if (editingFieldIdx !== null && idx < editingFieldIdx) setEditingFieldIdx(editingFieldIdx - 1);
    setFormDraft((d) => ({ ...d, fields: d.fields.filter((_, i) => i !== idx) }));
    announce('Question removed');
  };

  const closeEditor = () => {
    setEditingId(null);
    setEditingForm(null);
    setFormDraft({ ...EMPTY_FORM });
    resetFieldBuilder();
  };

  // A list that was not read says nothing about whether the form is there.
  const failed = editId !== null && editingId !== editId && allForms.error;
  const byAddress = useDetailFromUrl({
    id: editId,
    selectedId: editingId,
    items: forms,
    ready: !allForms.asking && !allForms.error,
    onOpen: populateEditDraft,
    onClose: closeEditor,
    fetchOne: () => Promise.reject(Object.assign(new Error(), { status: 404 })), // the list has every form
  });
  const opened = failed ? { missing: false, failed, opening: allForms.asking, retry: () => { void allForms.reload(); } } : byAddress;
  // A new form that was left is not there the next time.
  const forget = useEffectEvent(closeEditor);
  useEffect(() => { if (tab !== 'create') forget(); }, [tab]);

  const saveForm = async (e: FormEvent) => {
    e.preventDefault();
    setSaveError(null);
    if (busy) return;
    const hasPendingOptions = fOptionList.some((s) => s.trim().length > 0);
    if (!fLabel.trim() && (fType === 'select' || fType === 'radio') && hasPendingOptions) {
      setSaveError('Please enter a Question / Field Label for your options before saving.');
      return;
    }
    const nextFields = Array.isArray(formDraft.fields) ? [...formDraft.fields] : [];
    if (fLabel.trim()) {
      if (editingFieldIdx !== null && editingFieldIdx >= 0 && editingFieldIdx < nextFields.length) {
        nextFields[editingFieldIdx] = buildDraftField(nextFields, editingFieldIdx);
      } else {
        nextFields.push(buildDraftField(nextFields, nextFields.length));
      }
    }
    setBusy(true);
    try {
      // editingForm is set together with editingId.
      const payload = draftPayload({ ...formDraft, fields: nextFields });
      if (editingId) {
        const opened = editingForm!;
        await api(`/api/forms/${editingId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, draftPayload(formToDraft(opened)))), opened });
        showToast('Form updated', 'ok');
      } else {
        await api('/api/forms', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Form created', 'ok');
      }
      closeEditor();
      setTab('list', { saved: true });
      await refresh('/api/forms');
    } catch (err) {
      setSaveError(err);
    } finally {
      setBusy(false);
    }
  };

  return { opened, updateSubmission, commitDraftField, startEditField, removeField, saveForm };
}
