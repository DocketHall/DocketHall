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

import { useCallback, useEffect, useState } from 'react';
import { useMatch, useNavigate } from 'react-router';
import { listOf } from '../../../../core/loaded.js';
import { useApi, useRows } from '../../../../core/useApi.js';
import { useToast } from '../../../../core/toast.jsx';
import { useOpenRecord, useTab } from '../../../../core/address.js';
import { usePagination } from '../../../../core/Pagination.jsx';
import { useViewFocus } from '../../../../core/useViewFocus.js';
import { FORM_TABS, EMPTY_FORM, formToDraft } from './constants.js';
import type { CityForm, FormDraft, FormField } from '../../types.js';
import type { FormSubmissionOut, StaffFormOut } from '../../../../core/apiTypes/index.js';

export function useFormsData() {
  const allForms = useApi<StaffFormOut[]>('/api/forms', { fallback: 'Forms could not be loaded.' });
  const forms = listOf(allForms.data);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [saveError, setSaveError] = useState<unknown>(null);
  useEffect(() => { setSaveError(null); }, [editingId]);
  const [editingForm, setEditingForm] = useState<CityForm | null>(null);
  // /app/forms-manage/7 edits form 7, and /app/forms-manage/7/submissions shows what it was sent.
  const [openId, openForm] = useOpenRecord('forms-manage');
  const navigate = useNavigate();
  const showsResponses = Boolean(useMatch('/app/forms-manage/:id/submissions'));
  const [tab, setTab] = useTab('forms-manage', FORM_TABS, { ofRecord: showsResponses ? 'list' : 'create' });
  const editHeadingRef = useViewFocus(tab === 'create' ? editingId || 'new' : null);
  const [formDraft, setFormDraft] = useState<FormDraft>({ ...EMPTY_FORM });

  // New/Edit field builder inputs
  const [editingFieldIdx, setEditingFieldIdx] = useState<number | null>(null);
  const [fSection, setFSection] = useState('Form Details');
  const [fLabel, setFLabel] = useState('');
  const [fType, setFType] = useState<FormField['type']>('text');
  const [fOptionList, setFOptionList] = useState(['', '']);
  const [fReq, setFReq] = useState(false);
  const [fNotBefore, setFNotBefore] = useState('');

  const resetFieldBuilder = useCallback(() => {
    setEditingFieldIdx(null);
    setFSection('Form Details');
    setFLabel('');
    setFType('text');
    setFOptionList(['', '']);
    setFReq(false);
    setFNotBefore('');
  }, []);

  // Submissions viewer
  const selectedForm = (showsResponses && forms.find((f) => f.id === openId)) || null;
  const responsesHeadingRef = useViewFocus(selectedForm?.id);
  const responses = useRows<FormSubmissionOut>(selectedForm && `/api/forms/${selectedForm.id}/submissions`);
  const subPg = usePagination(listOf(responses.data), 25);
  const showResponses = (frm: CityForm) => {
    if (frm.id === selectedForm?.id) void responses.reload(); // pressed again, to see what has come in
    else void navigate(`/app/forms-manage/${frm.id}/submissions`);
  };
  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  const populateEditDraft = useCallback((frm: CityForm) => {
    setEditingId(frm.id);
    setEditingForm(frm);
    setFormDraft(formToDraft(frm));
    resetFieldBuilder();
  }, [resetFieldBuilder]);

  return { editHeadingRef, resetFieldBuilder, responsesHeadingRef, subPg, showToast, populateEditDraft, allForms, forms, editingId, setEditingId, saveError, setSaveError, editingForm, setEditingForm, tab, setTab, formDraft, setFormDraft, editingFieldIdx, setEditingFieldIdx, fSection, setFSection, fLabel, setFLabel, fType, setFType, fOptionList, setFOptionList, fReq, setFReq, fNotBefore, setFNotBefore, selectedForm, editId: showsResponses ? null : openId, openForm, showResponses, responses, busy, setBusy };
}
