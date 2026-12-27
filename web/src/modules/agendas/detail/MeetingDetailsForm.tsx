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
import { api } from '../../../core/api.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { announce } from '../../../core/announce.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { useRentalWarning } from '../rentalWarning.js';
import type useMeetingDetails from './useMeetingDetails.js';
import type { Agenda, UpdateAgenda } from '../types.js';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';

interface MeetingDetailsFormProps extends ReturnType<typeof useMeetingDetails> {
  agenda: Agenda;
  setAgenda: UpdateAgenda;
  busy: boolean;
  setBusy: (busy: boolean) => void;
  bodyOpts: string[];
  unreadableTime: string;
}

export default function MeetingDetailsForm({
  agenda, setAgenda, details, changed, setDetails, markSaved, busy, setBusy,
  saveMsg, setSaveMsg, changeCaptions, bodyOpts, unreadableTime,
}: MeetingDetailsFormProps) {
  const warnOfRental = useRentalWarning();
  return (
    <form
      data-no-unsaved // AgendaDetailPage declares these
      className="row gap-below"
     
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy) return;
        if (!Object.keys(changed).length) {
          setSaveMsg({ text: 'No changes to save.', isError: false });
          announce('No changes to save');
          return;
        }
        const payload = { ...changed };
        if ('media_url' in changed || 'media_type' in changed) {
          payload.media_url = details.media_url.trim();
          payload.media_type = payload.media_url ? (details.media_type || 'video') : '';
          // A confirmation covers one recording, so always say what it is for this one.
          payload.media_captions_confirmed = details.media_captions_confirmed;
        }
        setSaveMsg({ text: '', isError: false });
        setBusy(true);
        try {
          const saved = await api(`/api/agendas/${agenda.id}`, { method: 'PATCH', body: JSON.stringify(payload) });
          setAgenda(saved);
          warnOfRental(saved);
          markSaved(changed);
          setSaveMsg({ text: 'Saved.', isError: false });
          announce('Meeting details saved');
        } catch (err) {
          // What a failed request or upload throws is an Error.
          setSaveMsg({ text: (err as Error).message, isError: true, error: err });
        } finally {
          setBusy(false);
        }
      }}
    >
      <div className="field">
        <label htmlFor="detail-body-select">Governing Body (required)</label>
        <select id="detail-body-select" required value={details.body} onChange={(e) => setDetails({ body: e.target.value })}>
          {bodyOpts.map(b => <option key={b} value={b}>{b}</option>)}
        </select>
      </div>
      <div className="field">
        <label htmlFor="detail-date-input">Meeting Date (required)</label>
        <input id="detail-date-input" type="date" required value={details.meeting_date} onChange={(e) => setDetails({ meeting_date: e.target.value })} />
      </div>
      <div className="field">
        <label htmlFor="detail-time-input">Meeting Time</label>
        <input id="detail-time-input" type="time" aria-describedby={unreadableTime ? 'detail-time-hint' : undefined} value={details.meeting_time} onChange={(e) => setDetails({ meeting_time: e.target.value })} />
        {unreadableTime && <span id="detail-time-hint" className="muted small-text">Currently &ldquo;{unreadableTime}&rdquo;; kept unless you pick a time.</span>}
      </div>
      <div className="field field-sm">
        <label htmlFor="detail-media-type">Media Type</label>
        <select id="detail-media-type" value={details.media_type} onChange={(e) => setDetails({ media_type: e.target.value })}>
          <option value="">None</option>
          <option value="video">Video</option>
          <option value="audio">Audio</option>
        </select>
      </div>
      <div className="field field-main">
        <label htmlFor="detail-media-url">Meeting Media URL (optional)</label>
        <input
          id="detail-media-url"
          className="input"
          type="url"
          aria-describedby="detail-media-captions-hint"
          placeholder="https://youtube.com/... or recording URL"
          value={details.media_url}
          onChange={(e) => setDetails({ media_url: e.target.value, media_captions_confirmed: false })}
        />
        <span id="detail-media-captions-hint" className="muted small-text">A published video needs captions you have reviewed; audio needs a transcript. Unchecked automatic captions are not enough.</span>
      </div>
      {details.media_url.trim() !== '' && (
        <fieldset className="panel box-pad full-basis">
          <legend className="strong small-text">Captions and transcript</legend>
          <div className="field">
            <label htmlFor="detail-media-transcript">Transcript {details.media_type === 'audio' ? '(required to publish)' : '(optional)'}</label>
            <textarea
              id="detail-media-transcript"
              data-field="media_transcript"
              rows={5}
              maxLength={500000}
              value={details.media_transcript}
              onChange={(e) => setDetails({ media_transcript: e.target.value })}
            />
          </div>
          {details.media_type !== 'audio' && (
            <div className="field">
              <label htmlFor="detail-media-captions-file">Caption file (WebVTT, .vtt)</label>
              <input
                id="detail-media-captions-file"
                type="file"
                accept={UPLOAD_TYPES.captions}
                aria-describedby="detail-captions-file-hint"
                onChange={(e) => {
                  const input = e.target;
                  const file = input.files?.[0];
                  if (!file) return;
                  const fd = new FormData();
                  fd.append('file', file);
                  changeCaptions({ method: 'POST', body: fd }, 'Caption file uploaded').finally(() => { input.value = ''; });
                }}
              />
              <span id="detail-captions-file-hint" className="muted small-text">
                Save the media URL first. Captions from YouTube or Vimeo are reviewed on that site; upload a file for a direct video link.
              </span>
              {agenda.media_captions_name && (
                <div className="gap-above-sm">
                  Current file: {agenda.media_captions_name}{' '}
                  <button type="button" className="btn sm" onClick={async () => {
                    if (!(await confirmAction({ message: `Remove the caption file "${agenda.media_captions_name}"? Viewers will no longer have these captions.`, confirmLabel: 'Remove Caption File', danger: true }))) return;
                    await changeCaptions({ method: 'DELETE' }, 'Caption file removed');
                  }}>Remove caption file</button>
                </div>
              )}
            </div>
          )}
          <label className="checkbox-row">
            <input
              type="checkbox"
              data-field="media_captions_confirmed"
              className="fit-width"
              checked={details.media_captions_confirmed}
              onChange={(e) => setDetails({ media_captions_confirmed: e.target.checked })}
            />
            <span>I have checked that the {details.media_type === 'audio' ? 'transcript' : 'captions'} for this recording are complete and accurate</span>
          </label>
        </fieldset>
      )}
      <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Details</BusyButton>
      {saveMsg.text && !saveMsg.isError && <span className="ok-msg flush">{saveMsg.text}</span>}
      <FormError error={saveMsg.isError ? (saveMsg.error || saveMsg.text) : null} fields={{ body: 'detail-body-select', meeting_date: 'detail-date-input', meeting_time: 'detail-time-input', media_type: 'detail-media-type', media_url: 'detail-media-url' }} />
    </form>
  );
}
