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
import { safeHttpUrl } from '../../../core/safeUrl.js';
import MediaTranscript from './MediaTranscript.jsx';
import { toEmbedUrl, VIDEO_FILE_RE } from './media.js';

function AudioPlayer({ url }) {
  const safeAudioUrl = safeHttpUrl(url);
  return safeAudioUrl ? (
    <audio controls style={{ width: '100%' }} src={safeAudioUrl} />
  ) : (
    <p className="muted" style={{ margin: 0 }}>
      Unsupported audio recording URL.
    </p>
  );
}

function VideoPlayer({ media: activeMedia, startSec: mediaStartSec }) {
  const embed = toEmbedUrl(activeMedia.media_url, mediaStartSec);
  const videoFile = safeHttpUrl(activeMedia.media_url);
  if (!embed && videoFile && VIDEO_FILE_RE.test(videoFile)) {
    const src = mediaStartSec ? `${videoFile}#t=${mediaStartSec}` : videoFile;
    return (
      <video key={src} controls preload="metadata" style={{ width: '100%', borderRadius: 6 }} src={src}>
        {activeMedia.has_captions && (
          <track default kind="captions" srcLang="en" label="English captions" src={`/api/agendas/public/${activeMedia.id}/captions.vtt`} />
        )}
      </video>
    );
  }
  return embed ? (
    <div style={{ position: 'relative', paddingBottom: '56.25%', height: 0, overflow: 'hidden', borderRadius: 6 }}>
      <iframe
        key={embed}
        title={activeMedia.title}
        src={embed}
        style={{ position: 'absolute', top: 0, left: 0, width: '100%', height: '100%', border: 0 }}
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
        referrerPolicy="strict-origin-when-cross-origin"
        sandbox="allow-scripts allow-same-origin allow-presentation"
        allowFullScreen
      />
    </div>
  ) : (
    <p className="muted" style={{ margin: 0 }}>
      External recording link: <a href={safeHttpUrl(activeMedia.media_url) || '#'} target="_blank" rel="noreferrer">{activeMedia.media_url}<span className="sr-only"> (opens in new tab)</span></a>
    </p>
  );
}

export default function MeetingRecording({ media: activeMedia, startSec: mediaStartSec, headingRef: mediaHeadingRef, onClose }) {
  return (
    <div style={{ marginTop: '1rem', padding: '.85rem', border: '1px solid var(--cd-slate-300)', borderRadius: 8, background: 'var(--cd-slate-50)' }}>
      <div className="between" style={{ marginBottom: '.6rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <h2 ref={mediaHeadingRef} tabIndex={-1} style={{ margin: 0, fontSize: '1rem' }}>{activeMedia.title} — Meeting Recording</h2>
        <div className="actions">
          <a className="btn sm" href={safeHttpUrl(activeMedia.media_url) || '#'} target="_blank" rel="noreferrer">Open in New Tab<span className="sr-only"> (opens in new tab)</span></a>
          <button type="button" className="btn sm" onClick={onClose}>Close</button>
        </div>
      </div>
      {activeMedia.media_type === 'audio' ? <AudioPlayer url={activeMedia.media_url} /> : <VideoPlayer media={activeMedia} startSec={mediaStartSec} />}
      {activeMedia.has_captions && (
        <p style={{ margin: '.5rem 0 0' }}>
          <a href={`/api/agendas/public/${activeMedia.id}/captions.vtt`} download={`meeting-${activeMedia.id}-captions.vtt`}>Download caption file</a>
        </p>
      )}
      {activeMedia.has_transcript && <MediaTranscript key={activeMedia.id} media={activeMedia} />}
    </div>
  );
}
