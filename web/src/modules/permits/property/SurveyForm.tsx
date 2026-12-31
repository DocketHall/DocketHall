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

import { useWatch } from 'react-hook-form';
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { api } from '../../../core/api.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import FileInput from '../../../core/FileInput.jsx';
import WordOptions from '../../../core/WordOptions.jsx';
import type { PermitSurveyOut } from '../../../core/apiTypes/index.js';

const BLANK: { file: File | null; survey_type: string; survey_date: string; surveyor_name: string; notes: string } = {
  file: null, survey_type: 'boundary', survey_date: '', surveyor_name: '', notes: '',
};

export default function SurveyForm({ parcelId, onClose }: { parcelId: number; onClose: () => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: BLANK,
    send: async ({ file, survey_type, survey_date, surveyor_name, notes }) => {
      if (!file) return NOT_SENT;
      const fd = new FormData();
      fd.append('file', file);
      fd.append('survey_type', survey_type);
      fd.append('survey_date', survey_date);
      fd.append('surveyor_name', surveyor_name.trim());
      fd.append('notes', notes.trim());
      return api<PermitSurveyOut>(`/api/permits/parcels/${parcelId}/surveys`, { method: 'POST', body: fd });
    },
    done: () => {
      onClose();
      void refresh('/api/permits/parcels');
      showToast('Historical survey uploaded', 'ok');
    },
  });
  const file = useWatch({ control: form.control, name: 'file' });
  return (
    <Form of={form} className="surface box-pad gap-below">
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-survey-type">Survey Type</label>
          <select id="propertyprofilepage-survey-type" {...form.register('survey_type')}>
            <WordOptions kind="survey_type" />
          </select>
        </div>
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-survey-date">Survey Date</label>
          <input id="propertyprofilepage-survey-date" type="date" {...form.register('survey_date')} />
        </div>
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-surveyor-firm">Surveyor / Firm</label>
          <input id="propertyprofilepage-surveyor-firm" placeholder="e.g. Northwoods Surveying" {...form.register('surveyor_name')} />
        </div>
      </div>
      <div className="row">
        <div className="field field-main">
          <label htmlFor="propertyprofilepage-notes-optional">Notes (optional)</label>
          <input id="propertyprofilepage-notes-optional" placeholder="e.g. 2019 lot line & impervious calc" {...form.register('notes')} />
        </div>
        <Field label="Survey PDF / File" className="field-md" required>
          <FileInput id="propertyprofilepage-survey-pdf-file" kind="permit_document" onChange={(e) => form.set('file', e.target.files?.[0] || null)} />
        </Field>
        <BusyButton type="submit" className="btn sm primary" busy={form.busy || !file}>
          {form.busy ? 'Uploading…' : 'Save Survey'}
        </BusyButton>
      </div>
    </Form>
  );
}
