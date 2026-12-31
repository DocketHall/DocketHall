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
import { useBlocker } from 'react-router';
import type { BlockerFunction } from 'react-router';
import { askToDiscard, discardUnsavedChanges, hasUnsavedChanges, watchUnsavedChanges } from './unsavedChanges.js';
import { SAVED } from './address.js';
import { setAfterWrite } from './http.js';
import { markSaved } from './unsavedChanges.js';

/** Whether a move has to wait for an answer. A move that loses nothing starts the fields afresh. */
const holds: BlockerFunction = ({ currentLocation: from, nextLocation: to, historyAction }) => {
  const samePage = from.pathname === to.pathname;
  // Back also closes a form that has its own address. Any other change of the same page leaves its fields alone.
  if (samePage && (historyAction !== 'POP' || from.search === to.search)) return false;
  if (historyAction === 'REPLACE') return false;
  if (historyAction === 'PUSH' && (to.state as typeof SAVED | null)?.saved) return false;
  if (hasUnsavedChanges(to.pathname)) return true;
  discardUnsavedChanges(to.pathname);
  return false;
};

/** Asks before a link, Back or closing the tab loses what somebody typed. Each site has one. */
export default function LeaveGuard() {
  const blocker = useBlocker(holds);
  const asked = useRef<unknown>(null);

  useEffect(() => {
    if (blocker.state !== 'blocked' || asked.current === blocker.location) return;
    asked.current = blocker.location;
    void askToDiscard(blocker.location.pathname).then((ok) => (ok ? blocker.proceed() : blocker.reset()));
  }, [blocker]);

  useEffect(() => {
    const stop = watchUnsavedChanges();
    setAfterWrite(markSaved);
    return () => {
      setAfterWrite(null);
      stop();
    };
  }, []);
  return null;
}
