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

import React, { createContext, useContext, useLayoutEffect, useMemo, useRef } from 'react';
import DialogShell from './DialogShell.jsx';
import type { DialogShellProps } from './DialogShell.jsx';
import { guardDialog, hasEditedFields, useUnsavedChanges, watchFields } from './unsavedChanges.js';

interface ModalDialogProps extends DialogShellProps {
  /** Takes the dialog off the screen. Called once nothing is lost by it, so the caller never asks. */
  onClose?: () => void;
  /** Work is under way: nothing closes the dialog until it ends. */
  busy?: unknown;
  /** There are changes that its fields do not show, such as those made with buttons. */
  unsaved?: boolean;
}

interface DialogControls {
  /** Close the dialog, after asking when that loses changes. Undefined when it cannot be closed. */
  close?: () => void;
  /** Do something else that loses what was entered, with the same question. */
  leave: (go: () => void) => void;
  busy: unknown;
}

const DialogContext = createContext<DialogControls>({ leave: (go) => go(), busy: false });

/** For what is drawn inside a ModalDialog. The buttons that close it are CloseDialogButton and ModalHeader. */
export const useDialog = () => useContext(DialogContext);

/** Every dialog but a question. However it is closed, it asks first when a field in it was changed and not saved. */
export default function ModalDialog({ onClose, busy = false, unsaved = false, children, ...rest }: ModalDialogProps) {
  const card = useRef<HTMLDivElement>(null);
  const now = useRef({ onClose, busy, unsaved });

  // With the drawing itself, not after it: a Close button that is on screen must work.
  useLayoutEffect(() => {
    now.current = { onClose, busy, unsaved };
  });

  // For Back and closing the tab. Leaving the page closes the dialog too, if the page itself stays.
  useUnsavedChanges(() => now.current.unsaved || hasEditedFields(card.current), { discard: () => now.current.onClose?.() });

  // Before the shell moves the focus in, which is when the first field's value is noted.
  useLayoutEffect(() => watchFields(), []);

  const { leave, requestClose } = useMemo(() => {
    const leaveDialog = (go: () => void) => {
      if (!now.current.busy) void guardDialog(card.current, now.current.unsaved, go);
    };
    return { leave: leaveDialog, requestClose: () => leaveDialog(() => now.current.onClose?.()) };
  }, []);

  const close = onClose ? requestClose : undefined;
  const controls = useMemo(() => ({ close, leave, busy }), [close, leave, busy]);

  return (
    <DialogShell onClose={close} fieldsRef={card} {...rest}>
      <DialogContext.Provider value={controls}>{children}</DialogContext.Provider>
    </DialogShell>
  );
}
