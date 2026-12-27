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
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { changedRecordFields } from '../../../core/recordForm.js';
import type { FormEvent } from 'react';
import type { Parcel, ShowToast } from '../detailTypes.js';
import type { EditingParcel } from './ProfileHeader.jsx';

/** Save the property form, then reopen the saved parcel. */
export function useParcelSave({ editingParcel, setEditingParcel, openParcel, loadParcels, showToast }: {
  editingParcel: EditingParcel | null; setEditingParcel: (parcel: null) => void;
  openParcel: (parcelId: string, address: string) => void; loadParcels: () => void; showToast: ShowToast;
}) {
  const [parcelError, setParcelError] = useState<unknown>(null);
  const [savingParcel, setSavingParcel] = useState(false);

  async function saveParcel(e: FormEvent) {
    e.preventDefault();
    setParcelError(null);
    if (!editingParcel) return;
    const pid = (editingParcel.parcel_id || '').trim();
    const { original, ...values } = editingParcel;
    // Another ID adds another parcel; it does not rename this one. The server refuses an ID that exists.
    const changed = original && pid === original.parcel_id ? original : null;
    if (original && !changed && !(await confirmAction({
      message: `Add parcel ${pid} with these details? Parcel ${original.parcel_id} stays unchanged.`,
      confirmLabel: 'Add Parcel',
    }))) return;
    setSavingParcel(true);
    try {
      const saved = changed
        ? await api<Parcel>(`/api/permits/parcels/${changed.id}`, { method: 'PATCH', body: JSON.stringify(changedRecordFields(values, changed)) })
        : await api<Parcel>('/api/permits/parcels', { method: 'POST', body: JSON.stringify({ ...values, parcel_id: pid }) });
      showToast(`Saved parcel ${saved.parcel_id}`, 'ok');
      setEditingParcel(null);
      loadParcels();
      openParcel(saved.parcel_id || '', saved.address || '');
    } catch (err) {
      setParcelError(err);
    } finally {
      setSavingParcel(false);
    }
  }

  return { parcelError, savingParcel, saveParcel };
}
