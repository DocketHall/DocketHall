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
import type { UserPayload } from '../../core/types.js';
import type { OwnSubmission } from './types.js';
import DataTable from '../../core/DataTable.jsx';
import { formatDate } from '../../core/api.js';
import { statusBadge } from '../../core/myAccount/statusBadge.jsx';

export default function SubmittedForms({ user, items: formSubmissions }: { user: Pick<UserPayload, 'email'>; items: OwnSubmission[] }) {
  return (
        <div className="gap-below">
          <h3>Submitted Forms ({formSubmissions.length})</h3>
          {formSubmissions.length === 0 ? (
            <p className="muted">
              {user.email
                ? `No form submissions found for ${user.email}.`
                : 'Add an email address above to see form submissions matched to your email.'}
            </p>
          ) : (
            <div role="region" aria-label="Submitted Forms" tabIndex={0} className="scroll-x">
              <DataTable aria-label="Submitted Forms">
                <thead>
                  <tr>
                    <th scope="col">Form</th>
                    <th scope="col">Type</th>
                    <th scope="col">Status</th>
                    <th scope="col">Submitted</th>
                  </tr>
                </thead>
                <tbody>
                  {formSubmissions.map(f => (
                    <tr key={f.id}>
                      <td><strong>{f.form_title}</strong></td>
                      <td>{f.form_kind}</td>
                      <td>{statusBadge('form_response_status', f.status)}</td>
                      <td>{formatDate(f.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </DataTable>
            </div>
          )}
        </div>
  );
}
