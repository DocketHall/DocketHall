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

import { useCallback, useEffect, useRef, useState } from 'react';

const IDLE = { loading: false, error: '', hasMore: false, loaded: false };

/**
 * Load a server list page by page. Late answers to an older search are dropped, a
 * failed load is reported instead of looking like an empty list, and `hasMore` says
 * when the server cut the list off.
 * @param {(offset: number) => Promise<any[]>} loadPage Memoized; a new identity reloads the list.
 * @param {{ pageSize: number, enabled?: boolean, delay?: number }} opts pageSize is the server's page limit
 */
export function usePagedList(loadPage, { pageSize, enabled = true, delay = 0 }) {
  const [items, setItems] = useState([]);
  const [state, setState] = useState(IDLE);
  const seqRef = useRef(0);
  const countRef = useRef(0);

  const run = useCallback(async (offset) => {
    const seq = ++seqRef.current;
    setState((s) => ({ ...s, loading: true, error: '' }));
    try {
      const rows = await loadPage(offset);
      if (seq !== seqRef.current) return;
      setItems((prev) => {
        const seen = new Set(rows.map((r) => r.id));
        return offset ? [...prev.filter((r) => !seen.has(r.id)), ...rows] : rows;
      });
      countRef.current = offset + rows.length;
      setState({ loading: false, error: '', hasMore: rows.length >= pageSize, loaded: true });
    } catch (err) {
      if (seq !== seqRef.current) return;
      setState((s) => ({ ...s, loading: false, error: err?.message || 'The list could not be loaded.' }));
    }
  }, [loadPage, pageSize]);

  const reload = useCallback(() => run(0), [run]);
  const loadMore = useCallback(() => run(countRef.current), [run]);

  useEffect(() => {
    if (!enabled) return undefined;
    const t = setTimeout(reload, delay);
    return () => clearTimeout(t);
    // `delay` only debounces typing; it must not trigger a load by itself.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reload, enabled]);

  const loading = state.loading || (enabled && !state.loaded && !state.error);
  return { ...state, loading, items, setItems, reload, loadMore };
}

/** Every page of a list, for exports. */
export async function fetchAllPages(loadPage, pageSize) {
  const all = [];
  for (;;) {
    const rows = await loadPage(all.length);
    all.push(...rows);
    if (rows.length < pageSize) return all;
  }
}
