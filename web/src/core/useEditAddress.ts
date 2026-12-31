/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { useEffect, useLayoutEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { guardNavigation } from './unsavedChanges.js';

const PARAM = 'edit';

function idIn(search: string, kind: string) {
  const match = (new URLSearchParams(search).get(PARAM) || '').match(/^([a-z]+)-(\d+)$/);
  return match && match[1] === kind ? Number(match[2]) : null;
}

function withEdit(search: string, value: string) {
  const query = new URLSearchParams(search);
  if (value) query.set(PARAM, value);
  else query.delete(PARAM);
  return query.toString();
}

/**
 * Open a form on a screen that has several with an address. Only one of them is open at a time, so
 * this asks before what was typed in another is lost.
 */
export function openInstead(open: () => void) {
  if (new URLSearchParams(location.search).has(PARAM)) void guardNavigation(open, { to: location.pathname });
  else open();
}

/**
 * Give a row that is edited in place its own address, `?edit=<kind>-<id>`, so that
 * reloading or following a link opens its form again and Back closes it.
 *
 * @param kind One lowercase word, unique on the screen
 * @param form.rows The loaded rows
 * @param form.editingId The row in the form, if any
 * @param form.open Put a row in the form
 * @param form.close Empty the form
 * @param form.replace Set when opening a row also switches tabs, which has
 *   already added a history entry
 */
export function useEditAddress<Row extends { id: number }>(kind: string, { rows, editingId, open, close, replace = false }: {
  rows: Row[]; editingId: number | null | undefined; open: (row: Row) => void; close: () => void; replace?: boolean;
}) {
  const { search } = useLocation();
  const navigate = useNavigate();
  const wanted = idIn(search, kind);
  const latest = useRef({ editingId, open, close, replace });
  const shownRef = useRef(editingId);
  const wantedRef = useRef(wanted);

  // These two run as the form appears: a Back that came before them would put the form's address back.
  useLayoutEffect(() => { latest.current = { editingId, open, close, replace }; });

  // The next effects read the address as it is now: the first may have changed it since this was drawn.

  // The screen opened or closed the form: the address follows.
  useLayoutEffect(() => {
    const was = shownRef.current;
    shownRef.current = editingId;
    const { pathname, search: now } = window.location;
    if (was === editingId || !pathname.startsWith('/app/')) return;
    const inAddress = idIn(now, kind);
    if (editingId) {
      if (inAddress !== editingId) void navigate({ pathname, search: withEdit(now, `${kind}-${editingId}`) }, { replace: latest.current.replace });
    } else if (inAddress === was) {
      void navigate({ pathname, search: withEdit(now, '') }, { replace: true });
    }
  }, [kind, editingId, navigate]);

  // The address changed, or the rows arrived: the form follows.
  useEffect(() => {
    const before = wantedRef.current;
    wantedRef.current = wanted;
    const id = idIn(window.location.search, kind);
    const { editingId: shown } = latest.current;
    if (id === (shown || null)) return;
    const row = rows.find((r) => r.id === id);
    if (row) latest.current.open(row);
    // The address left the row in the form, for the list or for the form of something else.
    else if (before && before === shown) latest.current.close();
  }, [kind, wanted, rows]);
}
