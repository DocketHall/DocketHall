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

import React, { useEffect, useId, useRef, useState } from 'react';
import type { ReactNode } from 'react';

/**
 * Keeps an "add" form closed behind a button so the list comes first.
 * `editing` opens it, for forms that also edit an existing row.
 * `savedCount` is the length of the list; the form closes when a new row arrives.
 * The form stays in the page while closed, so nothing typed is lost.
 */
interface CreatePanelProps {
  label: ReactNode;
  editing?: boolean;
  savedCount?: number;
  /** Open from the start, for a link that brings something to fill in. */
  startOpen?: boolean;
  children?: ReactNode;
}

export default function CreatePanel({ label, editing = false, savedCount = 0, startOpen = false, children }: CreatePanelProps) {
  const [open, setOpen] = useState(startOpen);
  const [lastCount, setLastCount] = useState(savedCount);
  const [wasEditing, setWasEditing] = useState(editing);
  const panelRef = useRef<HTMLDivElement>(null);
  const panelId = useId();
  const shown = open || editing;

  if (savedCount !== lastCount) {
    setLastCount(savedCount);
    if (savedCount > lastCount) setOpen(false);
  }

  // Saving or cancelling an edit goes back to the list, not to a blank form.
  if (editing !== wasEditing) {
    setWasEditing(editing);
    setOpen(false);
  }

  useEffect(() => {
    if (shown) panelRef.current?.querySelector<HTMLElement>('input:not([type="hidden"]), select, textarea')?.focus();
  }, [shown]);

  return (
    <div className="gap-below">
      {!editing && (
        <button
          type="button"
          className={`btn${shown ? '' : ' primary'}`}
          aria-expanded={shown}
          aria-controls={panelId}
          onClick={() => setOpen((v) => !v)}
        >
          {shown ? 'Close Form' : label}
        </button>
      )}
      <div id={panelId} ref={panelRef} className="gap-above" hidden={!shown}>{children}</div>
    </div>
  );
}
