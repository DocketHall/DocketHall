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

/** Title row shared by every dialog: heading on the left, close button on the right. */
export default function ModalHeader({ id, children }: { id?: string; children?: ReactNode }) {
  const { close, busy } = useDialog();
  return (
    <div className="modal-header">
      <h2 id={id}>{children}</h2>
      {close && (
        <BusyButton className="btn sm" data-dialog-close="" aria-label="Close dialog" busy={busy} onClick={close}>
          <span aria-hidden="true">✕</span>
        </BusyButton>
      )}
    </div>
  );
}
