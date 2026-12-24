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

export default function MeetingDetailsForm({
  agenda, setAgenda, details, changed, setDetails, markSaved, busy, setBusy,
  saveMsg, setSaveMsg, changeCaptions, bodyOpts, unreadableTime,
}) {
  return (
    <form
      data-no-unsaved // AgendaDetailPage declares these
      className="row"
      style={{ marginBottom: '1rem', alignItems: 'flex-end' }}
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy) return;
        if (!Object.keys(changed).length) {
          setSaveMsg({ text: 'No changes to save.', isError: false });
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
          setAgenda(await api(`/api/agendas/${agenda.id}`, { method: 'PATCH', body: JSON.stringify(payload) }));
          markSaved(changed);
          setSaveMsg({ text: 'Saved.', isError: false });
          announce('Meeting details saved');
        } catch (err) {
          setSaveMsg({ text: err.message, isError: true, error: err });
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
        {unreadableTime && <span id="detail-time-hint" className="muted" style={{ fontSize: '.8rem' }}>Currently &ldquo;{unreadableTime}&rdquo;; kept unless you pick a time.</span>}
      </div>
      <div className="field" style={{ minWidth: 120 }}>
        <label htmlFor="detail-media-type">Media Type</label>
        <select id="detail-media-type" value={details.media_type} onChange={(e) => setDetails({ media_type: e.target.value })}>
          <option value="">None</option>
          <option value="video">Video</option>
          <option value="audio">Audio</option>
        </select>
      </div>
      <div className="field" style={{ flex: 2, minWidth: 'min(315px, 100%)' }}>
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
        <span id="detail-media-captions-hint" className="muted" style={{ fontSize: '.8rem' }}>A published video needs captions you have reviewed; audio needs a transcript. Unchecked automatic captions are not enough.</span>
      </div>
      {details.media_url.trim() !== '' && (
        <fieldset style={{ flexBasis: '100%', border: '1px solid var(--cd-slate-300)', borderRadius: 6, padding: '.6rem' }}>
          <legend style={{ fontWeight: 600, fontSize: '.9rem' }}>Captions and transcript</legend>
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
                accept=".vtt,text/vtt"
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
              <span id="detail-captions-file-hint" className="muted" style={{ fontSize: '.8rem' }}>
                Save the media URL first. Captions from YouTube or Vimeo are reviewed on that site; upload a file for a direct video link.
              </span>
              {agenda.media_captions_name && (
                <div style={{ marginTop: '.3rem' }}>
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
              style={{ width: 'auto' }}
              checked={details.media_captions_confirmed}
              onChange={(e) => setDetails({ media_captions_confirmed: e.target.checked })}
            />
            <span>I have checked that the {details.media_type === 'audio' ? 'transcript' : 'captions'} for this recording are complete and accurate</span>
          </label>
        </fieldset>
      )}
      <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Details</BusyButton>
      {saveMsg.text && !saveMsg.isError && <span role="status" className="ok-msg" style={{ margin: 0 }}>{saveMsg.text}</span>}
      <FormError error={saveMsg.isError ? (saveMsg.error || saveMsg.text) : null} fields={{ body: 'detail-body-select', meeting_date: 'detail-date-input', meeting_time: 'detail-time-input', media_type: 'detail-media-type', media_url: 'detail-media-url' }} />
    </form>
  );
}
