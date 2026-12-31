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

import { useEffect, useEffectEvent, useState } from 'react';
import { api } from '../../core/api.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { useAppForm } from '../../core/form.js';
import { listOf, refresh, useLoaded, useSettled } from '../../core/loaded.js';
import { changedRecordFields } from '../../core/recordForm.js';
import { reminderSummary, type ReminderResult } from '../../core/sentCount.js';
import { useToast } from '../../core/toast.jsx';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useTab } from '../../core/address.js';
import { useViewFocus } from '../../core/useViewFocus.js';

/*
 * A register that staff keep, such as the contractors: a list with a search and filters, and one form that adds an
 * entry or changes it.
 */

const TABS = ['directory', 'add'];

/** The entries that match the search and the filters. */
export function useRegisterList<Row extends { id: number }>(url: string) {
  const [filters, setFilters] = useState<Record<string, string>>({});
  const asking = new URLSearchParams(Object.entries(filters).map(([name, value]) => [name, value.trim()]).filter(([, value]) => value));
  asking.sort(); // the same choices ask the same question, whichever was made first
  const query = useSettled(asking.toString(), 200);
  const { data, loading, error: loadError, reload } = useLoaded<Row[]>(
    'rows', query ? `${url}?${query}` : url, (address) => fetchAllPages<Row>(address, { firstPageBare: true }),
    { keep: true, fallback: 'The list could not be loaded.' },
  );
  return {
    items: listOf(data), loading, loadError, reload,
    filter: (name: string) => filters[name] || '',
    setFilter: (name: string, value: string) => setFilters((all) => ({ ...all, [name]: value })),
  };
}

/**
 * Which of `items` is in the form, as it was when it was opened. The form is on a tab of its own.
 * @param page The page's own address
 * @param entry What the address calls one entry
 */
export function useRegisterEntry<Row extends { id: number }>(page: string, entry: string, items: Row[]) {
  const [tab, setTab] = useTab(page, TABS);
  const [editing, setEditing] = useState<Row | null>(null);
  const headingRef = useViewFocus(editing?.id ?? null);
  const close = () => setEditing(null);
  const open = (row: Row) => {
    setEditing(row);
    setTab('add');
  };
  useEditAddress(entry, { rows: items, editingId: editing?.id ?? null, open, replace: true, close });
  // An entry that was left is not there the next time.
  const forget = useEffectEvent(close);
  useEffect(() => { if (tab !== 'add') forget(); }, [tab]);
  return { tab, setTab, editing, headingRef, open, backToList: (options?: { saved?: boolean }) => setTab('directory', options) };
}

interface EntryFormOptions<Form> {
  /** Where an entry is added. */
  url: string;
  /** The entry being changed, or null to add one. */
  editing: { id: number } | null;
  /** The names here are the fields that are sent. */
  emptyForm: Form;
  /** What is wrong with the form, if anything, before it is sent. */
  check: (form: Form) => unknown;
  /** Values that are not sent as they were typed. */
  toSend?: (form: Form) => object;
  added: string;
  updated: string;
  onSaved: () => void;
}

const trimmed = (form: object) => Object.fromEntries(
  Object.entries(form).map(([key, value]) => [key, typeof value === 'string' ? value.trim() : value]),
);

/** The form of one entry. Every field holds text. Give the component that draws it the id of the entry as its key. */
export function useEntryForm<Form extends { [Name in keyof Form]: string }>({
  url, editing, emptyForm, check, toSend, added, updated, onSaved,
}: EntryFormOptions<Form>) {
  const showToast = useToast();
  const saved = editing as Record<string, unknown> | null;
  return useAppForm({
    values: Object.fromEntries(Object.entries(emptyForm).map(([key, blank]) => [key, String(saved?.[key] ?? blank)])) as Form,
    send: async (form) => {
      const wrong = check(form);
      if (wrong) throw wrong;
      const values = { ...trimmed(form), ...toSend?.(form) };
      if (editing) await api(`${url}/${editing.id}`, { method: 'PATCH', body: JSON.stringify(changedRecordFields(values, editing)), opened: editing });
      else await api(url, { method: 'POST', body: JSON.stringify(values) });
    },
    done: async () => {
      showToast(editing ? updated : added);
      onSaved();
      await refresh('/api/permits');
    },
  });
}

/** Emails everybody whose entry runs out soon, and says how many that were. */
export function useSendReminders(url: string) {
  const showToast = useToast();
  return async () => {
    try {
      const { message, type } = reminderSummary(await api<ReminderResult>(`${url}/send-reminders`, { method: 'POST' }));
      showToast(message, type);
    } catch (err) {
      showToast((err as Error).message, 'error'); // api() rejects with an Error
    }
  };
}
