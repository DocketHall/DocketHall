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
import { publicFetch } from './publicFetch.js';
import type { JsonAnswer } from './types.js';

/**
 * One public JSON resource with separate loading, failed and loaded states.
 * @param opts delay debounces URL changes while typing
 */
export function usePublicResource<T = JsonAnswer>(url: string, { delay = 0, fallback }: { delay?: number; fallback?: string } = {}) {
  const [state, setState] = useState<{ data: T | null; error: string; loading: boolean }>({ data: null, error: '', loading: true });
  const seqRef = useRef(0);

  const reload = useCallback(async () => {
    const seq = ++seqRef.current;
    setState((s) => ({ ...s, loading: true, error: '' }));
    try {
      const data = await publicFetch<T>(url, { fallback });
      if (seq === seqRef.current) setState({ data, error: '', loading: false });
    } catch (err) {
      if (seq === seqRef.current) setState({ data: null, error: (err as Error).message, loading: false });
    }
  }, [url, fallback]);

  useEffect(() => {
    const t = setTimeout(reload, delay);
    return () => clearTimeout(t);
    // `delay` only debounces typing; it must not trigger a load by itself.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reload]);

  return { ...state, reload };
}
