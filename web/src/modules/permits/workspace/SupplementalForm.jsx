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
import BusyButton from '../../../core/BusyButton.jsx';
import { api } from '../../../core/api.js';
import CustomFieldsRenderer from '../CustomFieldsRenderer.jsx';

export default function SupplementalForm({ permit, isManager, customForm, customFieldDefs, busy, setBusy, onUpdated, showToast }) {
  const { form: customData, setForm: setCustomData } = customForm;
  return (
    <div style={{ marginTop: '1.25rem', borderTop: '1px solid #e2e8f0', paddingTop: '1rem' }}>
      <div className="between" style={{ marginBottom: '.65rem' }}>
        <h2 style={{ margin: 0, fontSize: '1rem' }}>Supplemental Application Form</h2>
        {isManager && (
          <BusyButton
            type="button"
            className="btn sm primary"
            busy={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const updated = await api(`/api/permits/${permit.id}`, {
                  method: 'PATCH',
                  body: JSON.stringify({ custom_data: customData }),
                });
                customForm.markSaved();
                onUpdated?.(updated);
                showToast('Application form responses saved', 'ok');
              } catch (err) {
                showToast(err.message, 'error');
              } finally {
                setBusy(false);
              }
            }}
          >
            Save Form Responses
          </BusyButton>
        )}
      </div>
      <CustomFieldsRenderer
        fields={
          customFieldDefs.length > 0
            ? customFieldDefs
            : Object.keys(customData).map((k) => ({
                key: k,
                label: k.replace(/_/g, ' '),
                type: typeof customData[k] === 'object' && customData[k] !== null && 'answer' in customData[k] ? 'yes_no_explain' : 'text',
              }))
        }
        value={customData}
        onChange={setCustomData}
        readOnly={!isManager}
      />
    </div>
  );
}
