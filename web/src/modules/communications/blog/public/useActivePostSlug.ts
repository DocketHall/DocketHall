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

export function useActivePostSlug(initialPostSlug?: string, onSlugChange?: (slug: string) => void) {
  const [activePostSlug, setActivePostSlug] = useState(initialPostSlug || '');

  useEffect(() => {
    if (initialPostSlug !== undefined && initialPostSlug !== activePostSlug) {
      setActivePostSlug(initialPostSlug || '');
    }
  }, [initialPostSlug, activePostSlug]);

  const selectPostSlug = useCallback((slug: string) => {
    setActivePostSlug(slug || '');
    onSlugChange?.(slug || '');
  }, [onSlugChange]);

  return { activePostSlug, selectPostSlug };
}
