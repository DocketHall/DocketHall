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
import type { FormEvent } from 'react';
import type { PropertyProfile, ShowToast } from '../detailTypes.js';

/** The survey upload form. Its entries outlast closing the form or opening another parcel. */
export type SurveyUpload = ReturnType<typeof useSurveyUpload>;

export function useSurveyUpload({ profile, loadProfile, showToast }: {
  profile: PropertyProfile | null; loadProfile: (parcelId: string, address: string) => void; showToast: ShowToast;
}) {
  const [surveyError, setSurveyError] = useState<unknown>(null);
  const [showSurveyForm, setShowSurveyForm] = useState(false);
  const [surveyType, setSurveyType] = useState('boundary');
  const [surveyDate, setSurveyDate] = useState('');
  const [surveyorName, setSurveyorName] = useState('');
  const [surveyNotes, setSurveyNotes] = useState('');
  const [surveyFile, setSurveyFile] = useState<File | null>(null);
  const [surveyBusy, setSurveyBusy] = useState(false);

  async function uploadSurvey(e: FormEvent) {
    e.preventDefault();
    setSurveyError(null);
    if (!surveyFile) return;
    setSurveyBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', surveyFile);
      fd.append('survey_type', surveyType);
      fd.append('survey_date', surveyDate);
      fd.append('surveyor_name', surveyorName.trim());
      fd.append('notes', surveyNotes.trim());
      await api(`/api/permits/parcels/${profile!.parcel.id}/surveys`, { method: 'POST', body: fd });
      setShowSurveyForm(false);
      setSurveyDate('');
      setSurveyorName('');
      setSurveyNotes('');
      setSurveyFile(null);
      loadProfile(profile!.parcel.parcel_id, profile!.parcel.address);
      showToast('Historical survey uploaded', 'ok');
    } catch (err) {
      setSurveyError(err);
    } finally {
      setSurveyBusy(false);
    }
  }

  async function removeSurvey(id: number, filename: string) {
    await api(`/api/permits/surveys/${id}`, { method: 'DELETE' });
    showToast(`Deleted ${filename}`, 'ok');
    loadProfile(profile!.parcel.parcel_id, profile!.parcel.address);
  }

  return {
    removeSurvey, surveyError, showSurveyForm, setShowSurveyForm, surveyType, setSurveyType, surveyDate, setSurveyDate,
    surveyorName, setSurveyorName, surveyNotes, setSurveyNotes, surveyFile, setSurveyFile, surveyBusy, uploadSurvey,
  };
}
