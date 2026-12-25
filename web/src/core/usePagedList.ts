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

import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react';
import type { JsonAnswer } from './types.js';

const IDLE = { loading: false, error: '', hasMore: false, loaded: false };

/**
 * Load a server list page by page. Late answers to an older search are dropped, a
 * failed load is reported instead of looking like an empty list, and `hasMore` says
 * when the server cut the list off.
 * @param loadPage Memoized; a new identity reloads the list.
 * @param opts pageSize is the server's page limit
 */
export function usePagedList<Row extends { id?: unknown } = JsonAnswer>(
  loadPage: (offset: number) => Promise<Row[]>,
  { pageSize, enabled = true, delay = 0 }: { pageSize: number; enabled?: boolean; delay?: number },
) {
  const [items, setItems] = useState<Row[]>([]);
  const [state, setState] = useState(IDLE);
  const seqRef = useRef(0);
  const countRef = useRef(0);

  const run = useCallback(async (offset: number) => {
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
      setState((s) => ({ ...s, loading: false, error: (err as Error | undefined)?.message || 'The list could not be loaded.' }));
    }
  }, [loadPage, pageSize]);

  const reload = useCallback(() => run(0), [run]);
  const loadMore = useCallback(() => run(countRef.current), [run]);

  // `delay` only debounces typing; it must not trigger a load by itself.
  const schedule = useEffectEvent((load: () => void) => setTimeout(load, delay));

  useEffect(() => {
    if (!enabled) return undefined;
    const t = schedule(reload);
    return () => clearTimeout(t);
  }, [reload, enabled]);

  const loading = state.loading || (enabled && !state.loaded && !state.error);
  return { ...state, loading, items, setItems, reload, loadMore };
}
