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

import { useCallback, useState } from 'react';
import { announce } from '../../../core/announce.js';

export function useCopySectionLink() {
  const [copiedKey, setCopiedKey] = useState('');

  const copySectionLink = useCallback(async (secNum: string, anchorId = '') => {
    const base = `${window.location.origin}/code?sec=${encodeURIComponent(secNum)}${anchorId ? `#${anchorId}` : ''}`;
    try {
      await navigator.clipboard.writeText(base);
      const token = `${secNum}:${anchorId}`;
      setCopiedKey(token);
      announce('Link copied');
      setTimeout(() => setCopiedKey((cur) => (cur === token ? '' : cur)), 2000);
    } catch {
      /* clipboard blocked */
    }
  }, []);

  return { copiedKey, copySectionLink };
}
