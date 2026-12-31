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

import React, { useId, useRef, useState } from 'react';
import type { ComponentPropsWithRef, ReactNode, RefObject } from 'react';
import { FocusScope } from 'react-aria/FocusScope';
import { useOverlay } from 'react-aria/useOverlay';

interface PopoverProps {
  /** What a screen reader calls the open panel. */
  name: string;
  /** What the button shows, and what else it needs, such as its class. */
  label: ReactNode;
  button: Omit<ComponentPropsWithRef<'button'>, 'onClick' | 'children' | 'ref'>;
  /** The panel's own class. */
  className?: string;
  /** The class around both: the panel is placed against the nearest `anchor`. */
  around?: string;
  panelRef?: RefObject<HTMLDivElement | null>;
  onOpen?: () => void;
  /** `close` gives the focus back to the button first, so that a dialog opened next can return to it. */
  children: (close: () => void) => ReactNode;
}

/** A dialog opened from the panel leaves the panel open behind it. */
const besideThePage = (at: Element) => !at.closest('[aria-modal="true"]');

/**
 * A button that opens a small panel of links, buttons and boxes. A list of plain choices is an ActionMenu.
 * It closes on Escape, on a press elsewhere, and when the focus moves on.
 */
export default function Popover({ name, label, button, className = 'popover', around = 'anchor', panelRef, onOpen, children }: PopoverProps) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const wrapRef = useRef<HTMLDivElement>(null);
  const { overlayProps } = useOverlay({
    isOpen: open,
    onClose: () => setOpen(false),
    isDismissable: true,
    shouldCloseOnBlur: true,
    shouldCloseOnInteractOutside: besideThePage,
  }, wrapRef);
  const close = () => {
    document.getElementById(`${id}-button`)?.focus();
    setOpen(false);
  };

  return (
    <div ref={wrapRef} className={around} {...overlayProps}>
      <button
        {...button}
        id={`${id}-button`}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => {
          setOpen(!open);
          if (!open) onOpen?.();
        }}
      >
        {label}
      </button>
      {open && (
        <FocusScope autoFocus restoreFocus>
          <div ref={panelRef} id={id} tabIndex={-1} role="dialog" aria-label={name} className={className}>{children(close)}</div>
        </FocusScope>
      )}
    </div>
  );
}
