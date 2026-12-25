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

import { useEffect, useState } from 'react';
import { announce } from '../../../../core/announce.js';

export function useCopyPostLink(activePostSlug: string) {
  const [copyMsg, setCopyMsg] = useState('');
  useEffect(() => { setCopyMsg(''); }, [activePostSlug]);
  const copyPostLink = async () => {
    try {
      await navigator.clipboard.writeText(`${location.origin}/#blog/${activePostSlug}`);
      setCopyMsg('Link copied');
      announce('Link copied');
    } catch {
      setCopyMsg('Copy failed. Copy the address from your browser’s address bar.');
      announce('Copy failed. Copy the address from your browser’s address bar.');
    }
  };

  return { copyMsg, copyPostLink };
}
