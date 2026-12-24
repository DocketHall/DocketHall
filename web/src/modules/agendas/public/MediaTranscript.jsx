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

import React, { useEffect, useState } from 'react';
import { api } from '../../../core/api.js';

/** "Read transcript" beside the player. Fetches the text unless the record already has it. */
export default function MediaTranscript({ media }) {
  const [text, setText] = useState(media.media_transcript || '');
  const [error, setError] = useState('');

  useEffect(() => {
    if (media.media_transcript) return undefined;
    let cancelled = false;
    api(`/api/agendas/public/${media.id}`)
      .then((d) => { if (!cancelled) setText(d?.media_transcript || ''); })
      .catch(() => { if (!cancelled) setError('The transcript could not be loaded. Close the recording and open it again.'); });
    return () => { cancelled = true; };
  }, [media.id, media.media_transcript]);

  return (
    <details className="u-mt-60">
      <summary className="u-cursor-pointer u-fw-600">Read transcript</summary>
      {error
        ? <p role="alert" className="muted">{error}</p>
        : <div className="u-white-space-pre-wrap u-maxh-360px u-overflow-auto u-mt-40" tabIndex={0} role="region" aria-label={`Transcript of ${media.title}`}>{text || <span role="status">Loading transcript…</span>}</div>}
    </details>
  );
}
