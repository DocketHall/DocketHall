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


import React, { useState } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { api } from '../../../core/api.js';
import CustomFieldsRenderer from '../CustomFieldsRenderer.jsx';
import type { ComponentType } from 'react';
import type { CustomData, CustomField, PermitDetail, RecordForm, ShowToast } from '../detailTypes.js';

// The renderer is JavaScript, where the default `fields = []` reads as a list that holds nothing.
const FieldsRenderer = CustomFieldsRenderer as ComponentType<{
  fields?: CustomField[]; value: CustomData; onChange: (value: CustomData) => void; readOnly?: boolean; idPrefix?: string;
}>;

export default function SupplementalForm({ permit, isManager, customForm, customFieldDefs, busy, setBusy, onUpdated, showToast }: {
  permit: PermitDetail; isManager?: boolean; customForm: RecordForm<CustomData>; customFieldDefs: CustomField[];
  busy: boolean; setBusy: (busy: boolean) => void; onUpdated?: (permit: PermitDetail) => void; showToast: ShowToast;
}) {
  const { form: customData, setForm: setCustomData } = customForm;
  const [saveError, setSaveError] = useState<unknown>(null);
  return (
    <div className="divided-section">
      <div className="between card-heading">
        <h2>Supplemental Application Form</h2>
        {isManager && (
          <BusyButton
            type="button"
            className="btn sm primary"
            busy={busy}
            onClick={async () => {
              setSaveError(null);
              setBusy(true);
              try {
                const updated = await api<PermitDetail>(`/api/permits/${permit.id}`, {
                  method: 'PATCH',
                  body: JSON.stringify({ custom_data: customData }),
                });
                customForm.markSaved();
                onUpdated?.(updated);
                showToast('Application form responses saved', 'ok');
              } catch (err) {
                setSaveError(err);
              } finally {
                setBusy(false);
              }
            }}
          >
            Save Form Responses
          </BusyButton>
        )}
      </div>
      <FormError error={saveError} />
      <FieldsRenderer
        fields={
          customFieldDefs.length > 0
            ? customFieldDefs
            : Object.keys(customData).map((k) => ({
                key: k,
                label: k.replace(/_/g, ' '),
                type: typeof customData[k] === 'object' && customData[k] !== null && 'answer' in (customData[k] as object) ? 'yes_no_explain' : 'text',
              }))
        }
        value={customData}
        onChange={setCustomData}
        readOnly={!isManager}
      />
    </div>
  );
}
