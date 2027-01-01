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

/* The pending action items. The page and the header ask for the same address, so both always show the same ones. */

import { useState } from 'react';
import { api, readableDates } from './api.js';
import type { ActionItem, Failure } from './componentTypes.js';
import { announce } from './announce.js';
import { confirmAction } from './ConfirmDialog.jsx';
import { focusNextAfterRemoval } from './focusNext.js';
import { focusElement } from './useViewFocus.js';
import { listOf, useLoaded } from './loaded.js';
import { useToast } from './toast.jsx';
import { counted } from './words.js';
import type { PendingNotificationsOut } from './apiTypes/index.js';

const POLL_MS = 45000;

async function load(): Promise<PendingNotificationsOut> {
  try {
    // Polling must never navigate away from a half-finished form.
    return await api<PendingNotificationsOut>('/api/notifications/pending', { skipAuthRedirect: true });
  } catch (err) {
    if ((err as Failure)?.status === 401) window.dispatchEvent(new CustomEvent('dockethall:session-expired'));
    throw err;
  }
}

/** The signed-in person's action items, and how to resolve them. The focus goes to `fallback` when no row is left. */
export function useActionItems(me: object | null | undefined, fallback: () => HTMLElement | null) {
  const showToast = useToast();
  const [busyKey, setBusyKey] = useState('');
  const pending = useLoaded('one', me ? '/api/notifications/pending' : null, load, { every: POLL_MS, fallback: 'Failed to load action items' });
  const { data, reload, change } = pending;

  /** Resolve one action item, or every one of `keys` after the server asked. */
  const resolveItems = async (keys: string[], one: boolean) => {
    await api(`/api/notifications/${one ? 'resolve' : 'resolve-all'}`, { method: 'POST', body: JSON.stringify(one ? { item_key: keys[0] } : { item_keys: keys }) });
    change((now) => ({ ...now, items: now.items.filter((it) => !keys.includes(it.key)) }));
  };

  const run = async (busy: string, keys: string[], done: () => void, one = false) => {
    setBusyKey(busy);
    try {
      await resolveItems(keys, one);
      done();
    } catch (err) {
      showToast((err as Failure)?.message || 'Could not resolve this', 'error');
      void reload();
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

  return {
    items: listOf<ActionItem>(data?.items), more: Boolean(data?.at_least), loading: Boolean(me) && !data && !pending.error,
    // A missed refresh keeps the items it could not renew.
    loadError: data ? '' : pending.error, reload, busyKey, resolveOne, resolveAll,
  };
}

export const isUrgent = (item: ActionItem) => item.severity === 'urgent';

/** "12 pending", or "at least 500 pending" when the server did not read them all. */
export const pendingWords = (count: number, more: boolean) => `${more ? 'at least ' : ''}${count} pending`;
