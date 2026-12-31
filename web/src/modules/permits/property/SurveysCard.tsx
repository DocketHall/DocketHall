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

import { api, formatDateOnly } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import Tag from '../../../core/Tag.jsx';
import { useState } from 'react';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import SurveyForm from './SurveyForm.jsx';
import FileCheckNote from '../../../core/FileCheckNote.jsx';
import type { PropertyProfile } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';

export default function SurveysCard({ profile }: { profile: PropertyProfile }) {
  const showToast = useToast();
  const [showSurveyForm, setShowSurveyForm] = useState(false);
  const removeSurvey = async (id: number, filename: string) => {
    await api(`/api/permits/surveys/${id}`, { method: 'DELETE' });
    showToast(`Deleted ${filename}`, 'ok');
    void refresh('/api/permits/parcels');
  };
  return (
    <div className="card">
      <div className="between wraps-row">
        <h2 className="flush">Surveys on File ({(profile.surveys || []).length})</h2>
        {profile.parcel?.id && (
          <button
            type="button"
            className="btn sm primary"
            aria-expanded={showSurveyForm}
            onClick={() => setShowSurveyForm((v) => !v)}
          >
            {showSurveyForm ? 'Cancel' : '+ Upload Historical Survey'}
          </button>
        )}
      </div>
      {showSurveyForm && profile.parcel?.id && <SurveyForm key={profile.parcel.id} parcelId={profile.parcel.id} onClose={() => setShowSurveyForm(false)} />}
      {!(profile.surveys || []).length ? (
        <EmptyState>No surveys on file for this property yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Surveys on file" className="scroll-x">
        <DataTable aria-label="Surveys on file">
          <thead>
            <tr><th scope="col">Survey Date</th><th scope="col">Type</th><th scope="col">Surveyor</th><th scope="col">Source Permit #</th><th scope="col">Actions</th></tr>
          </thead>
          <tbody>
            {profile.surveys.map((s) => ( // not empty, so there
              <tr key={s.id}>
                <td>{formatDateOnly(s.survey_date, 'Not given')}</td>
                <td><Tag>{inWords('survey_type', s.survey_type || 'other')}</Tag></td>
                <td>{s.surveyor_name || '—'}</td>
                <td>{s.permit_number || 'Historical Upload'}</td>
                <td>
                  <a className="btn sm" href={`/api/permits/surveys/${s.id}/download`} target="_blank" rel="noreferrer">
                    Download PDF
                  <span className="sr-only"> (opens in new tab)</span></a>
                  {' '}
                  <button type="button" className="btn sm danger" aria-label={`Delete survey ${s.filename}`} onClick={() => removeSurvey(s.id, s.filename)}>Delete</button>
                  <FileCheckNote url={`/api/permits/surveys/${s.id}/accessibility`} name={s.filename} />
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
