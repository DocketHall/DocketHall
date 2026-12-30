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

/** Whether something is in a dialog that a menu entry opened. Closing the menu would close that dialog too. */
const inDialog = (node: EventTarget | null) => Boolean(node instanceof Element && node.closest('[role="dialog"]'));

interface HeaderMenuProps {
  label: string;
  /** What a screen reader calls the open menu. */
  name: string;
  children: (close: () => void) => ReactNode;
}

/** A button that opens a panel of links, buttons and file boxes, which a menu of plain choices cannot hold. */
export default function HeaderMenu({ label, name, children }: HeaderMenuProps) {
  const id = useId();
  const btnRef = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return undefined;
    const onDocClick = (e: MouseEvent) => {
      // A mouse event lands on a node.
      if (menuRef.current && !menuRef.current.contains(e.target as Node) && !inDialog(e.target)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !inDialog(e.target)) {
        if (menuRef.current?.contains(document.activeElement)) btnRef.current?.focus();
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const close = () => {
    document.getElementById(`${id}-button`)?.focus();
    setOpen(false);
  };

  return (
    <div
      ref={menuRef}
      className="anchor"
      onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget) && !inDialog(e.relatedTarget)) setOpen(false); }}
    >
      <button id={`${id}-button`} ref={btnRef} type="button" className="btn" aria-expanded={open} aria-controls={id} onClick={() => setOpen((v) => !v)}>
        {label} <span aria-hidden="true">▾</span>
      </button>
      {open && <div id={id} role="region" aria-label={name} className="agd-menu panel stack-sm">{children(close)}</div>}
    </div>
  );
}
