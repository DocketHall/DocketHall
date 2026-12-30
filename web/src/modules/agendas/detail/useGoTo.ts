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

import { useEffect, useRef } from 'react';
import { focusElement } from '../../../core/useViewFocus.js';

/** Move to a part of the page by its id, opening what it is folded into, as soon as the stage that holds it is drawn. */
export default function useGoTo() {
  const wanted = useRef('');
  const go = () => {
    const found = wanted.current && document.getElementById(wanted.current);
    if (!found) return;
    wanted.current = '';
    const folded = found.closest('details');
    if (folded) folded.open = true;
    focusElement(found);
  };
  useEffect(go);
  return (id: string) => { wanted.current = id; go(); };
}
