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
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import type { Complaint, Thrown } from '../types.js';
import type { StaffWorkOrderOut } from '../../../core/apiTypes/index.js';

/** What the buttons below the open case do besides saving it. */
export function useCaseActions(selected: Complaint, { onError, onOrderMade, onDeleted }: {
  onError: (error: unknown) => void;
  onOrderMade: () => void;
  onDeleted: () => void;
}) {
  const showToast = useToast();
  const [creatingWo, setCreatingWo] = useState(false);

  async function createWorkOrder() {
    setCreatingWo(true);
    try {
      const wo = await api<StaffWorkOrderOut>('/api/complaints/work-orders', {
        method: 'POST',
        body: JSON.stringify({
          source_complaint_id: selected.id,
          category: 'Other',
          location: selected.subject_property_address || '',
          description: `From ${selected.complaint_number}: ${selected.conduct_description}`.slice(0, 5000), // the most a work order takes
          assigned_crew: 'Public Works',
        }),
      });
      showToast(`Created Work Order ${wo.work_order_number}`, 'ok');
      onOrderMade();
    } catch (err) {
      onError(err);
    } finally {
      setCreatingWo(false);
    }
  }

  async function deleteCase() {
    try {
      await api(`/api/complaints/${selected.id}`, { method: 'DELETE' });
      showToast('Complaint deleted', 'ok');
      onDeleted();
      await refresh('/api/complaints');
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to delete complaint', 'error');
    }
  }

  return { creatingWo, createWorkOrder, deleteCase };
}
