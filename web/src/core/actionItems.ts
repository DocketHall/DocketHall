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

/* The pending action items, held once for the page and the header, so that both always show the same ones. */

import { useEffect, useState, useSyncExternalStore } from 'react';
import { onAssistantChanges } from './assistantChanges.js';
import { api, readableDates } from './api.js';
import type { ActionItem, Failure } from './componentTypes.js';
import { announce } from './announce.js';
import { confirmAction } from './ConfirmDialog.jsx';
import { focusNextAfterRemoval } from './focusNext.js';
import { focusElement } from './useViewFocus.js';
import { useToast } from './toast.jsx';
import { counted } from './words.js';
import type { PendingNotificationsOut } from './apiTypes/index.js';

const POLL_MS = 45000;
const NOTHING = { items: [] as ActionItem[], more: false, loading: true, loadError: '' };

let state = NOTHING;
let latest = 0; // an answer that a later request or change has overtaken is dropped
let watchers = 0;
let timer: ReturnType<typeof setInterval> | undefined;
const listeners = new Set<() => void>();

function update(changes: Partial<typeof NOTHING>) {
  state = { ...state, ...changes };
  listeners.forEach((listener) => listener());
}

async function load() {
  update({ loading: true });
  await refresh();
}

/** Read them again without a sign of it, as when time has passed. */
async function refresh() {
  const turn = ++latest;
  try {
    // Polling must never navigate away from a half-finished form.
    const data = await api<PendingNotificationsOut>('/api/notifications/pending', { skipAuthRedirect: true });
    if (turn !== latest) return;
    update({ items: Array.isArray(data?.items) ? data.items : [], more: Boolean(data?.at_least), loading: false, loadError: '' });
  } catch (err) {
    if (turn !== latest) return;
    if ((err as Failure)?.status === 401) window.dispatchEvent(new CustomEvent('dockethall:session-expired'));
    // A missed refresh keeps the items it could not renew.
    if (state.loading) update({ loading: false, loadError: (err as Failure)?.message || 'Failed to load action items' });
  }
}

let stopListening = () => {};

/** Keep the items up to date while a component shows them. The last one to go clears them for the next person. */
function watch() {
  watchers += 1;
  void refresh();
  if (watchers === 1) {
    timer = setInterval(refresh, POLL_MS);
    window.addEventListener('focus', refresh);
    stopListening = onAssistantChanges(refresh);
  }
  return () => {
    watchers -= 1;
    if (watchers) return;
    clearInterval(timer);
    window.removeEventListener('focus', refresh);
    stopListening();
    latest += 1;
    state = NOTHING;
  };
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

/** Resolve one action item, or every one of `keys` after the server asked. */
async function resolveItems(keys: string[], one = false) {
  await api(`/api/notifications/${one ? 'resolve' : 'resolve-all'}`, { method: 'POST', body: JSON.stringify(one ? { item_key: keys[0] } : { item_keys: keys }) });
  latest += 1;
  update({ items: state.items.filter((it) => !keys.includes(it.key)), loading: false });
}

/** The signed-in person's action items, and how to resolve them. The focus goes to `fallback` when no row is left. */
export function useActionItems(me: object | null | undefined, fallback: () => HTMLElement | null) {
  const showToast = useToast();
  const [busyKey, setBusyKey] = useState('');
  const { items, more, loading, loadError } = useSyncExternalStore(subscribe, () => state);
  const who = me ? String((me as { id?: number }).id) : '';
  useEffect(() => (who ? watch() : undefined), [who]);

  const run = async (busy: string, keys: string[], done: () => void, one = false) => {
    setBusyKey(busy);
    try {
      await resolveItems(keys, one);
      done();
    } catch (err) {
      showToast((err as Failure)?.message || 'Could not resolve this', 'error');
      void load();
    } finally {
      setBusyKey('');
    }
  };

  const resolveOne = async (item: ActionItem, button: HTMLButtonElement) => {
    const title = readableDates(item.title);
    // A resolved item cannot be put back on the list.
    if (!(await confirmAction({
      title: 'Resolve this action item?',
      message: `“${title}” leaves your list and cannot be put back there. The record itself does not change.`,
      confirmLabel: 'Resolve',
    }))) return;
    const restoreFocus = focusNextAfterRemoval(button, '[data-resolve]', fallback);
    await run(item.key, [item.key], () => {
      announce(`Resolved: ${title}`);
      restoreFocus();
    }, true);
  };

  const resolveAll = async (shown: ActionItem[], done: () => void) => {
    const number = counted(shown.length, 'action item');
    if (!shown.length) return;
    await run('__all__', shown.map((it) => it.key), () => {
      done();
      showToast(`${number} resolved.`, 'ok');
      focusElement(fallback());
    });
  };

  return { items, more, loading, loadError, reload: load, busyKey, resolveOne, resolveAll };
}

export const isUrgent = (item: ActionItem) => item.severity === 'urgent';

/** "12 pending", or "at least 500 pending" when the server did not read them all. */
export const pendingWords = (count: number, more: boolean) => `${more ? 'at least ' : ''}${count} pending`;
