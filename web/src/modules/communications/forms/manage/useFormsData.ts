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
import { api } from '../../../../core/api.js';
import { useLoad } from '../../../../core/useLoad.js';
import { useToast } from '../../../../core/toast.jsx';
import { useUrlTab } from '../../../../core/useUrlTab.js';
import { usePagination } from '../../../../core/Pagination.jsx';
import { useViewFocus } from '../../../../core/useViewFocus.js';
import { FORM_TABS, EMPTY_FORM, formToDraft } from './constants.js';
import type { CityForm, FormDraft, FormField, FormSubmission } from '../../types.js';
import type { StaffFormOut } from '../../../../core/apiTypes/index.js';

export function useFormsData({ initialTab }: { initialTab: string }) {
  const [forms, setForms] = useState<CityForm[]>([]);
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
  const [selectedForm, setSelectedForm] = useState<CityForm | null>(null);
  const responsesHeadingRef = useViewFocus(selectedForm?.id);
  const [submissions, setSubmissions] = useState<FormSubmission[]>([]);
  const [subsLoading, setSubsLoading] = useState(false);
  const [subsError, setSubsError] = useState('');
  const subPg = usePagination(submissions, 25);
  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  const readForms = useCallback(async () => {
    const rows = await api<StaffFormOut[]>('/api/forms');
    setForms(Array.isArray(rows) ? rows : []);
  }, []);
  const { loading: formsLoading, loadError: formsError, reload: loadForms } = useLoad(readForms, 'Forms could not be loaded.');

  const populateEditDraft = useCallback((frm: CityForm) => {
    setEditingId(frm.id);
    setEditingForm(frm);
    setFormDraft(formToDraft(frm));
    resetFieldBuilder();
  }, [resetFieldBuilder]);

  return { editHeadingRef, resetFieldBuilder, responsesHeadingRef, subPg, showToast, loadForms, populateEditDraft, forms, setForms, formsLoading, formsError, editingId, setEditingId, saveError, setSaveError, editingForm, setEditingForm, tab, setTab, formDraft, setFormDraft, editingFieldIdx, setEditingFieldIdx, fSection, setFSection, fLabel, setFLabel, fType, setFType, fOptionList, setFOptionList, fReq, setFReq, fNotBefore, setFNotBefore, selectedForm, setSelectedForm, submissions, setSubmissions, subsLoading, setSubsLoading, subsError, setSubsError, busy, setBusy };
}
