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

/**
 * Run a load when the screen opens, with loading and error states and a retry. `loading` starts true,
 * and what was loaded before stays in place while it reloads or if a reload fails.
 * @param load Fetches and stores the data. Memoized; a new identity loads again.
 * @param fallback Shown when the failure has no message.
 * @param options `quiet`: only the first load is `loading`, for screens that
 *   swap their content for a placeholder and must not do so each time they refresh.
 */
export function useLoad(load: () => Promise<unknown>, fallback = 'The city did not answer.', { quiet = false }: { quiet?: boolean } = {}) {
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');

  const reload = useCallback(async () => {
    if (!quiet) setLoading(true);
    try {
      await load();
      setLoadError('');
    } catch (err) {
      setLoadError((err as Error).message || fallback);
    } finally {
      setLoading(false);
    }
  }, [load, fallback, quiet]);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { loading, loadError, reload };
}
