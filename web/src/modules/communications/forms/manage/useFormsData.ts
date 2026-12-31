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
import { listOf } from '../../../../core/loaded.js';
import { useApi, useRows } from '../../../../core/useApi.js';
import { useToast } from '../../../../core/toast.jsx';
import { useUrlTab } from '../../../../core/useUrlTab.js';
import { usePagination } from '../../../../core/Pagination.jsx';
import { useViewFocus } from '../../../../core/useViewFocus.js';
import { FORM_TABS, EMPTY_FORM, formToDraft } from './constants.js';
import type { CityForm, FormDraft, FormField } from '../../types.js';
import type { FormSubmissionOut, StaffFormOut } from '../../../../core/apiTypes/index.js';

export function useFormsData({ initialTab }: { initialTab: string }) {
  const allForms = useApi<StaffFormOut[]>('/api/forms', { fallback: 'Forms could not be loaded.' });
  const forms = listOf(allForms.data);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [saveError, setSaveError] = useState<unknown>(null);
  useEffect(() => { setSaveError(null); }, [editingId]);
  const [editingForm, setEditingForm] = useState<CityForm | null>(null);
  const [tab, setTab] = useUrlTab('forms-manage', FORM_TABS, 'list', initialTab);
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
  const [selectedFormId, setSelectedFormId] = useState<number | null>(null);
  const selectedForm = forms.find((f) => f.id === selectedFormId) ?? null;
  const responsesHeadingRef = useViewFocus(selectedForm?.id);
  const responses = useRows<FormSubmissionOut>(selectedForm && `/api/forms/${selectedForm.id}/submissions`);
  const subPg = usePagination(listOf(responses.data), 25);
  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  const populateEditDraft = useCallback((frm: CityForm) => {
    setEditingId(frm.id);
    setEditingForm(frm);
    setFormDraft(formToDraft(frm));
    resetFieldBuilder();
  }, [resetFieldBuilder]);

  return { editHeadingRef, resetFieldBuilder, responsesHeadingRef, subPg, showToast, populateEditDraft, allForms, forms, editingId, setEditingId, saveError, setSaveError, editingForm, setEditingForm, tab, setTab, formDraft, setFormDraft, editingFieldIdx, setEditingFieldIdx, fSection, setFSection, fLabel, setFLabel, fType, setFType, fOptionList, setFOptionList, fReq, setFReq, fNotBefore, setFNotBefore, selectedForm, setSelectedFormId, responses, busy, setBusy };
}
