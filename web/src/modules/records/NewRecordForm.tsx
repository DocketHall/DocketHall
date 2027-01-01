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
import { useAppForm } from '../../core/form.js';
import { validationError } from '../../core/http.js';
import NewRecordFields from './NewRecordFields.jsx';
import { EMPTY_FORM, renewalDays } from './recordFields.js';
import type { StaffRecordOut } from '../../core/apiTypes/index.js';

export default function NewRecordForm({ onCreated, onCancel }: {
  onCreated: (created: StaffRecordOut) => unknown;
  onCancel: () => void;
}) {
  const form = useAppForm({
    values: EMPTY_FORM,
    blankAfter: true,
    send: (values) => {
      if (!values.title.trim()) throw validationError([{ loc: ['body', 'title'], msg: 'Title is required' }]);
      return api<StaffRecordOut>('/api/records', {
        method: 'POST',
        body: JSON.stringify({ ...values, renewal_notice_days: renewalDays(values.renewal_notice_days) }),
      });
    },
    done: onCreated,
  });
  return (
    <Form of={form} className="card stack">
      <h2 className="card-title">New Repository Record</h2>
      <NewRecordFields register={form.register} />
      <label>
        <div className="muted small-text">Notes</div>
        <textarea className="input" rows={2} {...form.register('notes')} />
      </label>
      <label className="check">
        <input type="checkbox" className="keep-size" {...form.register('is_public')} />
        <span>Publish to public repository endpoint</span>
      </label>
      <label className="check">
        <input type="checkbox" className="keep-size" {...form.register('auto_unpublish_on_expire')} />
        <span>Auto-unpublish from Public Portal after Expiration Date</span>
      </label>
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>
          {form.busy ? 'Saving...' : 'Save Record'}
        </BusyButton>
        <button
          type="button"
          className="btn"
          onClick={onCancel}
        >
          Cancel
        </button>
      </div>
    </Form>
  );
}
