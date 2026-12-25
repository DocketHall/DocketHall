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
import type { RefObject } from 'react';

/** The meeting whose recording is open, from the list or from its own page. */
export interface Media {
  id: number;
  title: string;
  media_url: string;
  media_type: string;
  media_transcript?: string;
  has_captions?: boolean;
  has_transcript?: boolean;
}

interface AudioPlayerProps {
  url: string;
}

function AudioPlayer({ url }: AudioPlayerProps) {
  const safeAudioUrl = safeHttpUrl(url);
  return safeAudioUrl ? (
    <audio controls className="w-full" src={safeAudioUrl} />
  ) : (
    <p className="muted flush">
      Unsupported audio recording URL.
    </p>
  );
}

interface VideoPlayerProps {
  media: Media;
  startSec: number;
}

function VideoPlayer({ media: activeMedia, startSec: mediaStartSec }: VideoPlayerProps) {
  const embed = toEmbedUrl(activeMedia.media_url, mediaStartSec);
  const videoFile = safeHttpUrl(activeMedia.media_url);
  if (!embed && videoFile && VIDEO_FILE_RE.test(videoFile)) {
    const src = mediaStartSec ? `${videoFile}#t=${mediaStartSec}` : videoFile;
    return (
      <video key={src} controls preload="metadata" className="w-full" src={src}>
        {activeMedia.has_captions && (
          <track default kind="captions" srcLang="en" label="English captions" src={`/api/agendas/public/${activeMedia.id}/captions.vtt`} />
        )}
      </video>
    );
  }
  return embed ? (
    <iframe
      key={embed}
      title={activeMedia.title}
      src={embed}
      className="agd-video"
      allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
      referrerPolicy="strict-origin-when-cross-origin"
      sandbox="allow-scripts allow-same-origin allow-presentation"
      allowFullScreen
    />
  ) : (
    <p className="muted flush">
      External recording link: <a href={safeHttpUrl(activeMedia.media_url) || '#'} target="_blank" rel="noreferrer">{activeMedia.media_url}<span className="sr-only"> (opens in new tab)</span></a>
    </p>
  );
}

interface MeetingRecordingProps {
  media: Media;
  startSec: number;
  headingRef: RefObject<HTMLHeadingElement | null>;
  onClose: () => void;
}

export default function MeetingRecording({ media: activeMedia, startSec: mediaStartSec, headingRef: mediaHeadingRef, onClose }: MeetingRecordingProps) {
  return (
    <div className="gap-above box-pad surface">
      <div className="between wraps-row">
        <h2 ref={mediaHeadingRef} tabIndex={-1} className="block-title">{activeMedia.title} — Meeting Recording</h2>
        <div className="actions">
          <a className="btn sm" href={safeHttpUrl(activeMedia.media_url) || '#'} target="_blank" rel="noreferrer">Open in New Tab<span className="sr-only"> (opens in new tab)</span></a>
          <button type="button" className="btn sm" onClick={onClose}>Close</button>
        </div>
      </div>
      {activeMedia.media_type === 'audio' ? <AudioPlayer url={activeMedia.media_url} /> : <VideoPlayer media={activeMedia} startSec={mediaStartSec} />}
      {activeMedia.has_captions && (
        <p className="flush-bottom gap-above-sm">
          <a href={`/api/agendas/public/${activeMedia.id}/captions.vtt`} download={`meeting-${activeMedia.id}-captions.vtt`}>Download caption file</a>
        </p>
      )}
      {activeMedia.has_transcript && <MediaTranscript key={activeMedia.id} media={activeMedia} />}
    </div>
  );
}
