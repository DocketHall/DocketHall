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

import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { useSubmit } from '../../../core/useSubmit.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { PermitCategory } from './usePermitCategory.js';

export default function NewPermitItemForm({ vm }: { vm: PermitCategory }) {
  const { newItemName, setItemError, permitType, newItemFee, newItemNote, setNewItemNote, newItemGl, newItemCoi, newItemPlans, newItemSurvey, uses, setNewItemName, setNewItemFee, setNewItemGl, itemError, setNewItemCoi, setNewItemPlans, setNewItemSurvey } = vm;
  const [adding, addItem] = useSubmit(async () => {
    setItemError(null);
    try {
      await api('/api/permits/admin/uses', {
        method: 'POST',
        body: JSON.stringify({
          permit_type_id: permitType.id,
          name: newItemName.trim(),
          fee_amount: newItemFee.trim(),
          fee_note: newItemNote.trim(),
          gl_account_code: newItemGl.trim(),
          requires_coi: newItemCoi,
          requires_plans: newItemPlans,
          requires_survey: newItemSurvey,
          sort_order: uses.length + 1,
        }),
      });
      setNewItemName('');
      setNewItemFee('');
      setNewItemNote('');
      setNewItemGl('');
      await refresh('/api/permits');
    } catch (err) {
      setItemError(err);
    }
  });
  return (
    <form
      className="row divided"
      onSubmit={addItem}
    >
      <FormError error={itemError} />
      <label className="labelled-field">
        <span>New Item Name</span>
        <input
          placeholder="e.g. Deck or porch"
          name="name" value={newItemName}
          onChange={(e) => setNewItemName(e.target.value)}
        />
      </label>
      <label className="labelled-field">
        <span>Fee</span>
        <input
          name="fee_amount"
          placeholder="e.g. $75"
          value={newItemFee}
          onChange={(e) => setNewItemFee(e.target.value)}
        />
      </label>
      <label className="labelled-field">
        <span>Fee note (optional)</span>
        <input
          name="fee_note"
          placeholder="e.g. Varies by size"
          value={newItemNote}
          onChange={(e) => setNewItemNote(e.target.value)}
        />
      </label>
      <label className="labelled-field">
        <span>GL Code (optional)</span>
        <input
          name="gl_account_code"
          value={newItemGl}
          onChange={(e) => setNewItemGl(e.target.value)}
        />
      </label>
      <label className="check-label">
        <input type="checkbox" checked={newItemCoi} onChange={(e) => setNewItemCoi(e.target.checked)} />
        COI
      </label>
      <label className="check-label">
        <input type="checkbox" checked={newItemPlans} onChange={(e) => setNewItemPlans(e.target.checked)} />
        Plans
      </label>
      <label className="check-label">
        <input type="checkbox" checked={newItemSurvey} onChange={(e) => setNewItemSurvey(e.target.checked)} />
        Survey
      </label>
      <BusyButton type="submit" className="btn sm primary" busy={adding}>{adding ? 'Adding…' : 'Add Item'}</BusyButton>
    </form>
  );
}
