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

import React, { useEffect, useRef, useState } from 'react';
import BusyButton from './BusyButton.jsx';
import { focusElement } from './useViewFocus.js';

interface LoadableList {
  items: unknown[];
  hasMore: boolean;
  loading: boolean;
  loadMore: () => unknown;
}

/** Says that the server cut the list off, and offers the next page. */
export function LoadMore({ list, noun }: { list: LoadableList; noun: string }) {
  const statusRef = useRef<HTMLSpanElement>(null);
  // How many were listed when the button was last pressed.
  const [pressedAt, setPressedAt] = useState(0);
  const total = list.items.length;
  const finished = pressedAt > 0 && total >= pressedAt && !list.hasMore && !list.loading;

  // The button goes away with the last page, so focus moves to the words that say so.
  useEffect(() => {
    if (finished && (!document.activeElement || document.activeElement === document.body)) focusElement(statusRef.current);
  }, [finished]);

  let words = '';
  if (list.hasMore) words = `The first ${total} ${noun} are loaded. There may be more.`;
  else if (finished) words = `All ${total} ${noun} are loaded.`;
  return (
    <div className={words ? 'between' : undefined} style={words ? { marginTop: '.75rem', flexWrap: 'wrap', gap: '.5rem' } : undefined}>
      <span ref={statusRef} className="muted" role="status">{words}</span>
      {list.hasMore && (
        <BusyButton type="button" className="btn sm" busy={list.loading} onClick={() => { setPressedAt(total); list.loadMore(); }}>
          {list.loading ? 'Loading…' : `Load more ${noun}`}
        </BusyButton>
      )}
    </div>
  );
}
