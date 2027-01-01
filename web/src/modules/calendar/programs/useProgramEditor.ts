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

import { useState } from 'react';
import { api } from '../../../core/api.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import type { Program } from '../types.js';

/** Which program is in the form, and deleting one. */
export default function useProgramEditor({ rosterProg, closeRoster }: { rosterProg: Program | null; closeRoster: () => void }) {
  const showToast = useToast();
  const [editing, setEditing] = useState<Program | null>(null);
  const closeEditor = () => setEditing(null);

  async function deleteProgram(p: Program) {
    const restore = holdFocus();
    try {
      await api(`/api/calendar/programs/${p.id}`, { method: 'DELETE' });
      showToast('Program deleted', 'ok');
      if (rosterProg?.id === p.id) closeRoster();
      if (editing?.id === p.id) closeEditor();
      await refresh('/api/calendar');
      restore();
    } catch (err) {
      showToast((err as Error).message, 'error');
    }
  }

  return { editing, startEdit: setEditing, closeEditor, deleteProgram };
}
