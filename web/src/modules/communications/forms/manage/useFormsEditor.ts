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

import { useCallback, useEffect, type FormEvent, type RefObject } from 'react';
import type { CityForm, FormField, FormSubmission } from '../../types.js';
import type { useFormsData } from './useFormsData.js';
import { api, missingError } from '../../../../core/api.js';
import { refresh } from '../../../../core/loaded.js';
import { changedFields } from '../../../../core/formFields.js';
import { announce } from '../../../../core/announce.js';
import { onLocationChange } from '../../../../core/router.js';
import { guardNavigation } from '../../../../core/unsavedChanges.js';
import { EMPTY_FORM, formToDraft, draftPayload, otherDates } from './constants.js';

export type ShowResponses = (form: CityForm, pushUrl?: boolean) => void;

/** What the parts of the Forms screen read: its data and what can be done with it. */
export type FormsVm = ReturnType<typeof useFormsData> & ReturnType<typeof useFormsEditor>;

export function useFormsEditor(
  state: ReturnType<typeof useFormsData>,
  showResponses: ShowResponses,
  openedRef: RefObject<string>,
  initialFormId: number | null,
  initialView: string,
) {
  const { responses, forms, setSelectedFormId, editingId, populateEditDraft, setTab, fLabel, fSection, fType, fReq, fNotBefore, setFNotBefore, fOptionList, setFormDraft, editingFieldIdx, setEditingFieldIdx, setFLabel, setFOptionList, setFReq, setFSection, setFType, resetFieldBuilder, setEditingId, setEditingForm, setSaveError, busy, formDraft, setBusy, editingForm, showToast } = state;
  const updateSubmission = async (id: number, change: Partial<FormSubmission>, opened?: Partial<FormSubmission>) => {
    await api(`/api/forms/submissions/${id}`, { method: 'PATCH', body: JSON.stringify(change), opened });
    responses.change((rows) => rows.map((row) => (row.id === id ? { ...row, ...change } : row)));
  };

  const syncFromUrl = useCallback(() => {
    if (typeof location === 'undefined' || forms.length === 0) return;
    let key = '';
    if (/^\/app\/forms-manage(\/|$)/.test(location.pathname)) {
      key = location.pathname.match(/^\/app\/forms-manage\/(\d+(?:\/submissions)?)$/)?.[1] || '';
    } else if (initialFormId) {
      key = initialView === 'submissions' ? `${initialFormId}/submissions` : String(initialFormId);
    }
    if (openedRef.current === key) return;
    if (!key) {
      if (openedRef.current.endsWith('/submissions')) setSelectedFormId(null);
      openedRef.current = '';
      return;
    }
    const frm = forms.find((f) => f.id === parseInt(key, 10));
    if (!frm) return;
    openedRef.current = key;
    if (key.endsWith('/submissions')) {
      showResponses(frm, false);
    } else {
      // Coming back to the form that is still open must not discard unsaved typing.
      if (editingId !== frm.id) populateEditDraft(frm);
      setTab('create', { skipUrl: true });
    }
  }, [editingId, forms, initialFormId, initialView, showResponses, populateEditDraft, setTab, openedRef, setSelectedFormId]);

  useEffect(() => {
    syncFromUrl();
  }, [syncFromUrl]);

  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    return onLocationChange(() => syncFromUrl());
  }, [syncFromUrl]);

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
    setTab('list');
  };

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
      await refresh('/api/forms');
    } catch (err) {
      setSaveError(err);
    } finally {
      setBusy(false);
    }
  };

  /** A blank builder, leaving any form that was being edited. */
  const cancelEditing = () => guardNavigation(closeEditor);

  const openNewForm = () => guardNavigation(() => {
    if (editingId) {
      setEditingId(null);
      setEditingForm(null);
      setFormDraft({ ...EMPTY_FORM });
      resetFieldBuilder();
    }
    setSelectedFormId(null);
    setTab('create');
  });

  return { updateSubmission, syncFromUrl, buildDraftField, commitDraftField, startEditField, removeField, cancelEditing, saveForm, openNewForm };
}
