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

import React, { useState } from 'react';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { formatDateOnly } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import type { AgendaSummary } from '../types.js';

interface TransferSelectProps {
  otherAgendas: AgendaSummary[];
  className: string;
  placeholder: string;
  ariaLabel: string;
  subjectLabel: string;
  /** What is on a finalized agenda stays on it. */
  copyOnly?: boolean;
  onTransfer: (targetId: number, copy: boolean) => Promise<void>;
  onNavigate: (hash: string) => void;
}

export default function TransferSelect({ otherAgendas, className, placeholder, ariaLabel, subjectLabel, copyOnly = false, onTransfer, onNavigate }: TransferSelectProps) {
  const showToast = useToast();
  const [busy, setBusy] = useState(false);
  if (!otherAgendas.length) return null;

  return (
    <select
      className={`btn sm ${className} fit-width`}
      aria-label={ariaLabel}
      aria-disabled={busy || undefined}
      defaultValue=""
      onChange={async (e) => {
        const raw = e.target.value;
        if (busy) { e.target.value = ''; return; }
        if (!raw) return;
        const [mode, idStr] = raw.split(':');
        const targetId = Number(idStr);
        const targetTitle = e.target.options[e.target.selectedIndex].textContent;
        const verb = mode === 'copy' ? 'Copy' : 'Move';
        if (!(await confirmAction(`${verb} ${subjectLabel} to "${targetTitle}"?`))) {
          e.target.value = '';
          return;
        }
        const select = e.target;
        setBusy(true);
        try {
          await onTransfer(targetId, mode === 'copy');
          showToast(
            `${mode === 'copy' ? 'Copied' : 'Moved'} ${subjectLabel} to "${targetTitle}"`,
            'ok',
            { label: 'Open', onClick: () => onNavigate(`#agendas/${targetId}`) },
          );
        } catch (err) {
          // What a failed request or upload throws is an Error.
          showToast((err as Error).message, 'error');
        } finally {
          select.value = '';
          setBusy(false);
        }
      }}
    >
      <option value="">{placeholder}</option>
      {[['move', 'Move to…'], ['copy', 'Copy to…']].slice(copyOnly ? 1 : 0).map(([mode, grpLbl]) => (
        <optgroup key={mode} label={grpLbl}>
          {otherAgendas.map(oa => (
            <option key={`${mode}-${oa.id}`} value={`${mode}:${oa.id}`}>
              {oa.meeting_date ? `${oa.title} (${formatDateOnly(oa.meeting_date)})` : oa.title}
            </option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}
