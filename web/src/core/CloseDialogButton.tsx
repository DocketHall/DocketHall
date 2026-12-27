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

import React from 'react';
import type { ReactNode } from 'react';
import BusyButton from './BusyButton.jsx';
import { useDialog } from './ModalDialog.jsx';

/** Cancel, Close or whatever the dialog calls it. It closes the ModalDialog around it, which asks about lost changes. */
export default function CloseDialogButton({ children = 'Cancel', className = 'btn' }: { children?: ReactNode; className?: string }) {
  const { close, busy } = useDialog();
  if (!close) return null;
  return <BusyButton className={className} busy={busy} onClick={close}>{children}</BusyButton>;
}
