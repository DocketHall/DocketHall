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
import FileInput from '../../../core/FileInput.jsx';
import FormError from '../../../core/FormError.jsx';
import MoreDetails from '../MoreDetails.jsx';
import type { FormEvent } from 'react';
import type useMeetingDetails from './useMeetingDetails.js';
import type { Agenda } from '../types.js';

export interface RecordingCardProps extends Pick<ReturnType<typeof useMeetingDetails>, 'details' | 'setDetails' | 'saveMsg' | 'changeCaptions'> {
  agenda: Agenda;
  busy: boolean;
  onSubmit: (e: FormEvent) => void;
}

/** The video or audio of the meeting, with its captions or transcript. */
export default function RecordingCard({ agenda, details, setDetails, saveMsg, changeCaptions, busy, onSubmit }: RecordingCardProps) {
  const msg = saveMsg.recording ? saveMsg : null;
  return (
    <MoreDetails label="Meeting recording (optional)" className="card gap-below" open={Boolean(agenda.media_url)}>
    <form
      data-no-unsaved // AgendaDetailPage declares these
      className="row gap-above-sm"
      onSubmit={onSubmit}
    >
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
              <label htmlFor="detail-media-captions-file">Caption file (WebVTT)</label>
              <FileInput
                id="detail-media-captions-file"
                kind="captions"
                aria-describedby="detail-captions-file-hint"
                onChange={(e) => {
                  const input = e.target;
                  const file = input.files?.[0];
                  if (!file) return;
                  const fd = new FormData();
                  fd.append('file', file);
                  void changeCaptions({ method: 'POST', body: fd }, 'Caption file uploaded').finally(() => { input.value = ''; });
                }}
              />
              <span id="detail-captions-file-hint" className="muted small-text">
                Save the media URL first. Captions from YouTube or Vimeo are reviewed on that site; upload a file for a direct video link.
              </span>
              {agenda.media_captions_name && (
                <div className="gap-above-sm">
                  Current file: {agenda.media_captions_name}{' '}
                  <button type="button" className="btn sm" onClick={async () => {
                    await changeCaptions({ method: 'DELETE' }, 'Caption file removed');
                  }}>Remove caption file</button>
                </div>
              )}
            </div>
          )}
          <label className="check-option">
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
      <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Recording</BusyButton>
      {msg?.text && !msg.isError && <span className="ok-msg flush">{msg.text}</span>}
      <FormError error={msg?.isError ? (msg.error || msg.text) : null} fields={{ media_type: 'detail-media-type', media_url: 'detail-media-url' }} />
    </form>
    </MoreDetails>
  );
}
