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

import DataTable from '../../../core/DataTable.jsx';
import EditItemRow from './EditItemRow.jsx';
import ItemRow from './ItemRow.jsx';
import type { PermitType, PermitUse, ShowToast } from '../detailTypes.js';

interface PermitItemsTableProps {
  permitType: PermitType;
  uses: PermitUse[];
  showToast: ShowToast;
  editingId: number | null;
  onEdit: (use: PermitUse) => void;
  onClose: () => void;
}

export default function PermitItemsTable({ permitType, uses, showToast, editingId, onEdit, onClose }: PermitItemsTableProps) {
  return (
    <div role="region" aria-label={`Permit items in ${permitType.name}`} tabIndex={0} className="table-scroll">
    <DataTable aria-label={`Permit items in ${permitType.name}`}>
  <thead>
    <tr><th scope="col">Permit Item / Use</th><th scope="col">Fee</th><th scope="col">GL Code</th><th scope="col">Required Attachments</th><th scope="col" className="col-actions">Actions</th></tr>
  </thead>
  <tbody>
    {uses.length === 0 ? (
      <tr><td colSpan={5} className="muted">No permit items in this category yet. Add one below.</td></tr>
    ) : uses.map((u) => (editingId === u.id
      ? <EditItemRow key={u.id} use={u} showToast={showToast} onClose={onClose} />
      : <ItemRow key={u.id} u={u} permitType={permitType} onEdit={onEdit} />))}
  </tbody>
</DataTable>
</div>
  );
}
