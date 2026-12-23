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
import FormError from '../../../core/FormError.jsx';

export default function SurveyForm({ survey }) {
  const {
    surveyError, surveyType, setSurveyType, surveyDate, setSurveyDate, surveyorName, setSurveyorName,
    surveyNotes, setSurveyNotes, surveyFile, setSurveyFile, surveyBusy, uploadSurvey,
  } = survey;
  return (
    <form
      style={{ background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, padding: '.75rem', marginBottom: '.85rem' }}
      onSubmit={uploadSurvey}
    >
      <FormError error={surveyError} />
      <div className="row" style={{ marginBottom: '.5rem' }}>
        <div className="field" style={{ flex: 1, minWidth: 150 }}>
          <label htmlFor="propertyprofilepage-survey-type">Survey Type</label>
          <select id="propertyprofilepage-survey-type" name="survey_type" value={surveyType} onChange={(e) => setSurveyType(e.target.value)}>
            <option value="boundary">Boundary</option>
            <option value="topographic">Topographic</option>
            <option value="as_built">As-Built</option>
            <option value="wetland_shoreland">Wetland / Shoreland</option>
            <option value="other">Other</option>
          </select>
        </div>
        <div className="field" style={{ flex: 1, minWidth: 140 }}>
          <label htmlFor="propertyprofilepage-survey-date">Survey Date</label>
          <input id="propertyprofilepage-survey-date" type="date" name="survey_date" value={surveyDate} onChange={(e) => setSurveyDate(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1, minWidth: 160 }}>
          <label htmlFor="propertyprofilepage-surveyor-firm">Surveyor / Firm</label>
          <input id="propertyprofilepage-surveyor-firm" placeholder="e.g. Northwoods Surveying" name="surveyor_name" value={surveyorName} onChange={(e) => setSurveyorName(e.target.value)} />
        </div>
      </div>
      <div className="row" style={{ alignItems: 'flex-end' }}>
        <div className="field" style={{ flex: 2, minWidth: 180 }}>
          <label htmlFor="propertyprofilepage-notes-optional">Notes (optional)</label>
          <input id="propertyprofilepage-notes-optional" placeholder="e.g. 2019 lot line & impervious calc" name="notes" value={surveyNotes} onChange={(e) => setSurveyNotes(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1, minWidth: 180 }}>
          <label htmlFor="propertyprofilepage-survey-pdf-file">Survey PDF / File (required)</label>
          <input id="propertyprofilepage-survey-pdf-file" type="file" required onChange={(e) => setSurveyFile(e.target.files?.[0] || null)} />
        </div>
        <BusyButton type="submit" className="btn sm primary" busy={surveyBusy || !surveyFile}>
          {surveyBusy ? 'Uploading…' : 'Save Survey'}
        </BusyButton>
      </div>
    </form>
  );
}
