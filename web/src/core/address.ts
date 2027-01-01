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

/**
 * Where the person is. The address is the only copy: a screen works out its tab and its open record from it, so
 * Back, a reload and a link somebody sent all show the same thing. To move, a screen changes the address, with
 * `useNavigate` or one of the hooks below. LeaveGuard.tsx asks about unsaved changes, so a screen does not.
 */

import { useCallback, useEffect, useRef } from 'react';
import { matchPath, useLocation, useNavigate, useNavigationType } from 'react-router';
import type { Location, NavigateFunction } from 'react-router';

/** Given with a move that follows a save, when there is nothing left to ask about: `navigate(to, { state: SAVED })`. */
export const SAVED = { saved: true };

/** Call `onMove` after each move to another address. A corrected address, which replaces the one before it, is no move. */
export function useOnMove(onMove: (to: Location) => void) {
  const location = useLocation();
  const type = useNavigationType();
  const latest = useRef(onMove);
  const seen = useRef(location);
  useEffect(() => { latest.current = onMove; });
  useEffect(() => {
    if (seen.current === location) return;
    seen.current = location;
    if (type !== 'REPLACE') latest.current(location);
  }, [location, type]);
}

/** Change part of the query of the address, without a new entry in the history. An empty value removes it. It may be called long after it was made. */
export function useSetQuery() {
  const navigate = useNavigate();
  return useCallback((changes: Record<string, string>) => {
    const { pathname, search, hash } = window.location;
    const query = new URLSearchParams(search);
    for (const [name, value] of Object.entries(changes)) {
      if (value) query.set(name, value);
      else query.delete(name);
    }
    void navigate({ pathname, search: query.toString(), hash }, { replace: true });
  }, [navigate]);
}

/** Change the path, keeping the query but not a form it names. Compared with the address as it is now, because what waits for a save began at an older one. */
function move(navigate: NavigateFunction, pathname: string, { saved = false }: { saved?: boolean } = {}) {
  if (window.location.pathname === pathname) return;
  const query = new URLSearchParams(window.location.search);
  query.delete('edit');
  void navigate({ pathname, search: query.toString() }, saved ? { state: SAVED } : undefined);
}

/**
 * The tab of the page `/app/<base>`, which is the next part of the address: `/app/<base>/<tab>`.
 * An address that names none of `tabs` shows the first tab, or `ofRecord` when it names a record.
 *
 * What a page keeps while its tab is hidden, it declares with `useUnsavedChanges(dirty, { within })`, so that
 * changing tabs does not ask about it but leaving the page does.
 */
export function useTab<Tab extends string>(base: string, tabs: readonly Tab[], { ofRecord = tabs[0] }: { ofRecord?: Tab } = {}): [Tab, (next: Tab, options?: { saved?: boolean }) => void] {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const part = matchPath(`/app/${base}/:tab/*`, pathname)?.params.tab || '';
  const tab = tabs.find((t) => t === part) || (/^\d+$/.test(part) ? ofRecord : tabs[0]);

  const setTab = (next: Tab, options?: { saved?: boolean }) => {
    if (tabs.includes(next)) move(navigate, next === tabs[0] ? `/app/${base}` : `/app/${base}/${next}`, options);
  };
  return [tab, setTab];
}

/**
 * The record open on a page, whose number is the next part of the address: `/app/<base>/<id>`.
 * `closed` is the address with no record open, when that is not `/app/<base>`.
 */
export function useOpenRecord(base: string, { closed = base }: { closed?: string } = {}): [number | null, (id: number | null, options?: { saved?: boolean }) => void] {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const id = Number(matchPath(`/app/${base}/:id/*`, pathname)?.params.id) || null;

  const open = (next: number | null, options?: { saved?: boolean }) => move(navigate, next ? `/app/${base}/${next}` : `/app/${closed}`, options);
  return [id, open];
}
