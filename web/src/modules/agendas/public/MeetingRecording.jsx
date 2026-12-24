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
    <audio controls className="u-w-full" src={safeAudioUrl} />
  ) : (
    <p className="muted u-m-0">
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
      <video key={src} controls preload="metadata" className="u-w-full u-radius-6px" src={src}>
        {activeMedia.has_captions && (
          <track default kind="captions" srcLang="en" label="English captions" src={`/api/agendas/public/${activeMedia.id}/captions.vtt`} />
        )}
      </video>
    );
  }
  return embed ? (
    <div className="u-position-relative u-pb-56p25pct u-h-0 u-overflow-hidden u-radius-6px">
      <iframe
        key={embed}
        title={activeMedia.title}
        src={embed}
        className="u-position-absolute u-top-0 u-left-0 u-w-full u-h-100pct u-border-0"
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
        referrerPolicy="strict-origin-when-cross-origin"
        sandbox="allow-scripts allow-same-origin allow-presentation"
        allowFullScreen
      />
    </div>
  ) : (
    <p className="muted u-m-0">
      External recording link: <a href={safeHttpUrl(activeMedia.media_url) || '#'} target="_blank" rel="noreferrer">{activeMedia.media_url}<span className="sr-only"> (opens in new tab)</span></a>
    </p>
  );
}

export default function MeetingRecording({ media: activeMedia, startSec: mediaStartSec, headingRef: mediaHeadingRef, onClose }) {
  return (
    <div className="u-mt-100 u-p-85 u-border-1px-solid-slate-300 u-radius-8px u-bg-slate-50">
      <div className="between u-mb-60 u-wrap-wrap u-gap-50">
        <h2 ref={mediaHeadingRef} tabIndex={-1} className="u-m-0 u-fs-100">{activeMedia.title} — Meeting Recording</h2>
        <div className="actions">
          <a className="btn sm" href={safeHttpUrl(activeMedia.media_url) || '#'} target="_blank" rel="noreferrer">Open in New Tab<span className="sr-only"> (opens in new tab)</span></a>
          <button type="button" className="btn sm" onClick={onClose}>Close</button>
        </div>
      </div>
      {activeMedia.media_type === 'audio' ? <AudioPlayer url={activeMedia.media_url} /> : <VideoPlayer media={activeMedia} startSec={mediaStartSec} />}
      {activeMedia.has_captions && (
        <p className="u-m-p5rem-0-0">
          <a href={`/api/agendas/public/${activeMedia.id}/captions.vtt`} download={`meeting-${activeMedia.id}-captions.vtt`}>Download caption file</a>
        </p>
      )}
      {activeMedia.has_transcript && <MediaTranscript key={activeMedia.id} media={activeMedia} />}
    </div>
  );
}
