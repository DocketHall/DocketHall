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
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { validationError } from '../../../core/http.js';
import { refresh } from '../../../core/loaded.js';
import type { StaffPermitTypeOut } from '../../../core/apiTypes/index.js';

export default function NewCategoryForm({ sortOrder }: { sortOrder: number }) {
  // The next category starts with the style and expiration of the one before it.
  const [blank, setBlank] = useState({ name: '', kind: 'construction', expiration_rule: 'none' });
  const form = useAppForm({
    values: blank,
    blankAfter: true,
    send: async ({ name, kind, expiration_rule }) => {
      if (!name.trim()) throw validationError([{ loc: ['body', 'name'], msg: 'Type a name for the new category.' }]);
      return api<StaffPermitTypeOut>('/api/permits/admin/types', {
        method: 'POST',
        body: JSON.stringify({ name: name.trim(), sort_order: sortOrder, kind, expiration_rule }),
      });
    },
    done: (_, { kind, expiration_rule }) => {
      setBlank({ name: '', kind, expiration_rule });
      return refresh('/api/permits');
    },
  });
  const expireYearly = () => {
    if (form.getValues('kind') === 'annual_license' && form.getValues('expiration_rule') === 'none') form.set('expiration_rule', 'calendar_year');
  };
  return (
    <Form of={form} className="row ruled gap-below">
      <div className="field field-wide">
        <label htmlFor="permitcatalogadminpage-new-permit-category">New Permit Category</label>
        <input id="permitcatalogadminpage-new-permit-category" placeholder="e.g. Small Craft Permits, Golf Cart Permits" {...form.register('name')} />
      </div>
      <div className="field field-grow">
        <label htmlFor="permitcatalogadminpage-form-style-2">Form Style</label>
        <select id="permitcatalogadminpage-form-style-2" {...form.register('kind', { onChange: expireYearly })}>
          <option value="construction">Zoning / Construction</option>
          <option value="annual_license">Annual License / Permit</option>
        </select>
      </div>
      <div className="field field-grow">
        <label htmlFor="permitcatalogadminpage-auto-expiration-on-issue">Auto-Expiration on Issue</label>
        <select id="permitcatalogadminpage-auto-expiration-on-issue" {...form.register('expiration_rule')}>
          <option value="none">None</option>
          <option value="calendar_year">End of Year (Dec 31)</option>
          <option value="one_year">1 Year (365 days)</option>
        </select>
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{form.busy ? 'Adding…' : '+ Add Category'}</BusyButton>
    </Form>
  );
}
