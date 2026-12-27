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

import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { api } from '../../core/api.js';
import { useAssistantChanges } from '../../core/assistantChanges.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { changedRecordFields } from '../../core/recordForm.js';
import { reminderSummary, type ReminderResult } from '../../core/sentCount.js';
import { useToast } from '../../core/toast.jsx';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useLoad } from '../../core/useLoad.js';
import { useUrlTab } from '../../core/useUrlTab.js';
import { useViewFocus } from '../../core/useViewFocus.js';

const TABS = ['directory', 'add'];

interface RegisterOptions<Form> {
  /** Where the list is read, and where an entry is added. */
  url: string;
  /** The page's own address, and what it calls one entry there. */
  page: string;
  entry: string;
  /** The names here are the fields that are sent. */
  emptyForm: Form;
  initialTab?: string;
  /** What is wrong with the form, if anything, before it is sent. */
  check: (form: Form) => unknown;
  /** Values that are not sent as they were typed. */
  toSend?: (form: Form) => Partial<Form>;
  added: string;
  updated: string;
}

const trimmed = (form: object) => Object.fromEntries(
  Object.entries(form).map(([key, value]) => [key, typeof value === 'string' ? value.trim() : value]),
);

/** A register that staff keep: a list with a search and filters, and one form that adds an entry or changes it. */
export function useRegister<Row extends { id: number }, Form extends object>({
  url, page, entry, emptyForm, initialTab, check, toSend, added, updated,
}: RegisterOptions<Form>) {
  const showToast = useToast();
  const [items, setItems] = useState<Row[]>([]);
  const [tab, setTab] = useUrlTab(page, TABS, 'directory', initialTab);
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [form, setForm] = useState<Form>(emptyForm);
  const [original, setOriginal] = useState<Row | null>(null);
  const [saveError, setSaveError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const editId = original?.id ?? null;
  const editHeadingRef = useViewFocus(editId);
  useEffect(() => { setSaveError(null); }, [editId]);

  const asking = new URLSearchParams(Object.entries(filters).map(([name, value]) => [name, value.trim()]).filter(([, value]) => value));
  asking.sort(); // the same choices ask the same question, whichever was made first
  const query = asking.toString();
  const asked = useRef(0);
  const load = useCallback(async () => {
    const mine = ++asked.current;
    try {
      const rows = await fetchAllPages<Row>(query ? `${url}?${query}` : url, { firstPageBare: true });
      if (mine === asked.current) setItems(rows);
    } catch (err) {
      if (mine === asked.current) throw err; // a newer search has its own answer
    }
  }, [url, query]);
  const { loading, loadError, reload } = useLoad(load, 'The list could not be loaded.', { quiet: true });
  useAssistantChanges(load);

  const close = () => { setOriginal(null); setForm(emptyForm); };
  const open = (row: Row) => {
    setOriginal(row);
    setTab('add');
    setForm(Object.fromEntries(Object.entries(emptyForm).map(([key, blank]) => [key, (row as Record<string, unknown>)[key] ?? blank])) as Form);
  };
  useEditAddress(entry, { rows: items, editingId: editId, open, replace: true, close });
  const backToList = () => { close(); setTab('directory'); };

  const save = async (e: FormEvent) => {
    e.preventDefault();
    const wrong = check(form);
    setSaveError(wrong || null);
    if (wrong) return;
    setBusy(true);
    try {
      const values = { ...trimmed(form), ...toSend?.(form) };
      if (original) await api(`${url}/${original.id}`, { method: 'PATCH', body: JSON.stringify(changedRecordFields(values, original)), opened: original });
      else await api(url, { method: 'POST', body: JSON.stringify(values) });
      showToast(original ? updated : added);
      backToList();
      await reload();
    } catch (err) {
      setSaveError(err);
    } finally {
      setBusy(false);
    }
  };

  const sendReminders = async () => {
    try {
      const { message, type } = reminderSummary(await api<ReminderResult>(`${url}/send-reminders`, { method: 'POST' }));
      showToast(message, type);
    } catch (err) {
      showToast((err as Error).message, 'error'); // api() rejects with an Error
    }
  };

  return {
    items, loading, loadError, reload, tab, setTab, showToast,
    filter: (name: string) => filters[name] || '',
    setFilter: (name: string, value: string) => setFilters((all) => ({ ...all, [name]: value })),
    form, setForm, editId, editHeadingRef, open, backToList, save, saveError, busy, sendReminders,
  };
}
