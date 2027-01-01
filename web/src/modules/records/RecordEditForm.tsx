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

import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import RecordEditFields from './RecordEditFields.jsx';
import { recordToForm, renewalDays } from './recordFields.js';
import type { useToast } from '../../core/toast.jsx';
import type { RepositoryRecord } from './types.js';
import type { StaffRecordOut } from '../../core/apiTypes/index.js';

export default function RecordEditForm({ selected, canManage, onSaved, onDelete, showToast }: {
  selected: RepositoryRecord;
  canManage: boolean;
  onSaved: (updated: StaffRecordOut) => void;
  onDelete: (rec: RepositoryRecord) => void;
  showToast: ReturnType<typeof useToast>;
}) {
  const form = useAppForm({
    values: recordToForm(selected),
    record: selected.id,
    send: async (values, { changes, opened }) => {
      if (!Object.keys(changes).length) {
        showToast('No changes to save', 'ok');
        return NOT_SENT;
      }
      return api<StaffRecordOut>(`/api/records/${selected.id}`, {
        method: 'PATCH',
        body: JSON.stringify(
          'renewal_notice_days' in changes
            ? { ...changes, renewal_notice_days: renewalDays(values.renewal_notice_days) }
            : changes,
        ),
        opened,
      });
    },
    done: async (updated) => {
      showToast('Record updated', 'ok');
      onSaved(updated);
      await refresh('/api/records');
    },
  });
  return (
    <Form of={form} className="stack">
      <RecordEditFields form={form} canManage={canManage} />

      {canManage && (
        <div className="between">
          <BusyButton type="submit" className="btn primary" busy={form.busy}>
            {form.busy ? 'Saving...' : 'Save Changes'}
          </BusyButton>
          <button
            type="button"
            className="btn danger"
            onClick={() => onDelete(selected)}
          >
            Delete Record
          </button>
        </div>
      )}
    </Form>
  );
}
